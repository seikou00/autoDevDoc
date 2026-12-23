"""Use real Git repositories. Set TEST_SPOTLESS_MAVEN=1 to run the Maven integration test."""

from contextlib import redirect_stderr, redirect_stdout
import io
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

SCRIPTS = Path(os.environ.get("REVIEW_SKILL", Path(__file__).resolve().parents[1])) / "scripts"
sys.path.insert(0, str(SCRIPTS))
import spotless
import measure

POM = """<project xmlns="http://maven.apache.org/POM/4.0.0">
<modelVersion>4.0.0</modelVersion><groupId>demo</groupId><artifactId>test</artifactId>
<version>1</version><!-- original --></project>"""
PLUGIN = """<plugin><groupId>com.diffplug.spotless</groupId>
<artifactId>spotless-maven-plugin</artifactId><version>2.30.0</version>
<configuration><java><trimTrailingWhitespace/></java></configuration></plugin>"""


def with_plugin(plugin):
    return POM.replace("</project>", f"<build><plugins>{plugin}</plugins></build></project>")


def git(*args):
    return subprocess.check_output(["git", *args])


class Spotless(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory(prefix="spotless test ")
        self.addCleanup(work.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(work.name)
        self.pom = Path.cwd() / "pom.xml"
        self.style = Path(spotless.STYLE)
        self.pom.write_bytes(POM.replace("\n", "\r\n").encode())
        self.src = Path("src/main/java")
        self.src.mkdir(parents=True)
        self.java = self.src / "A.java"
        self.java.write_bytes(b"class A {}\n")
        git("init", "-q")
        git("add", ".")
        git("-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "base")
        self.java.write_bytes(b"class A{int i;}\n")

    def clean(self):
        self.assertFalse(list(Path.cwd().glob(".code-simply-*.xml")))
        self.assertFalse(self.style.exists())

    def commit(self):
        git("add", ".")
        git("-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "change")

    def trace(self, *args, status=0):
        """Capture the actual module, goal, ratchet and absolute Maven filters."""
        calls = []

        def record(pom, goal, files):
            self.assertTrue(files.startswith("-DspotlessFiles="))
            ratchet = ET.parse(pom).findtext(".//{*}ratchetFrom")
            calls.append((pom.parent, goal, ratchet, files.split("=", 1)[1].split(",")))

        with patch.object(spotless, "maven", record):
            self.assertEqual(spotless.main(list(map(str, args))), status)
        self.clean()
        return calls

    def expected(self, goal, ratchet, *paths, module=Path(".")):
        return (module.resolve(), "spotless:" + goal, ratchet,
                [spotless.file_pattern(p.resolve()) for p in sorted(paths)])

    def test_same_scope_checks_once_and_never_writes_review_only_files(self):
        b, unrelated = self.src / "B.java", self.src / "C.java"
        b.touch()
        unrelated.touch()
        for scope in ([self.java, b], ["--base", "HEAD", self.java, b]):
            with self.subTest(scope=scope):
                baseline = self.trace("check", *scope)
                self.assertEqual(len(baseline), 1)
                self.assertEqual(self.trace("apply", *scope, "--edit", self.java, self.java),
                                 [self.expected("apply", "HEAD", self.java), *baseline])

    def test_revision_keeps_distinct_ratchets_and_write_scope(self):
        self.commit()
        b = self.src / "B.java"
        b.touch()
        self.commit()
        self.java.write_bytes(b"class A {}\n")  # Equals the review base, differs from HEAD.
        base = git("rev-parse", "HEAD~2").decode().strip()
        expected = [self.expected("apply", "HEAD", self.java),
                    self.expected("check", "HEAD", self.java),
                    self.expected("check", base, b)]
        self.assertEqual(self.trace("apply", "--base", "HEAD~2", self.java, b), expected)
        self.assertEqual(self.trace("apply", "--base", "HEAD~2", "--edit", self.java), expected)
        self.assertEqual(self.trace("apply", "--base", "HEAD~2", "--edit", b), expected[-1:])
        self.pom.write_text(with_plugin(PLUGIN))
        self.assertEqual(self.trace("apply", "--base", "HEAD~2", "--edit", self.java),
                         [self.expected("apply", None, self.java), self.expected("check", None, self.java, b)])
        self.pom.write_text(with_plugin(PLUGIN.replace("<java>", "<ratchetFrom>HEAD~2</ratchetFrom><java>")))
        self.assertEqual(self.trace("apply", "--base", "HEAD~2", "--edit", self.java, status=2), [])
        self.java.write_text("class A { int k; }")
        self.assertEqual(self.trace("apply", "--base", "HEAD~2", "--edit", self.java),
                         [self.expected("apply", "HEAD~2", self.java),
                          self.expected("check", "HEAD~2", self.java, b)])

    def test_explicit_and_included_targets_are_read_only_by_default(self):
        self.commit()
        b = self.src / "B.java"
        b.touch()
        for scope in (["--paths", self.java], ["--paths", self.src], ["--base", "HEAD", "--include", self.java]):
            self.assertEqual(self.trace("apply", *scope, "--edit", b),
                             [self.expected("apply", "HEAD", b), self.expected("check", None, self.java, b)])
        self.pom.write_text(with_plugin(PLUGIN.replace("<java>", "<ratchetFrom>HEAD</ratchetFrom><java>")))
        self.assertEqual(self.trace("apply", "--paths", self.java, "--edit", b, status=2), [])
        self.assertEqual(self.trace("apply", "--base", "invalid-rev", "--edit", b, status=2), [])
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            spotless.main(["check", "--edit", str(b)])

    def test_staged_restore_skips_writes_but_checks_the_review(self):
        git("add", str(self.java))
        index = git("write-tree")
        self.java.write_bytes(b"class A {}\n")
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(self.trace("apply", self.java, "--edit", self.java),
                             [self.expected("check", None, self.java)])
        self.assertIn("apply=0 check=1", out.getvalue())
        self.assertEqual(git("write-tree"), index)
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(self.trace("apply", self.java), [])
        self.assertIn("SKIPPED", out.getvalue())

    def test_review_only_module_and_new_edit_in_another_module(self):
        child = Path("module")
        child.mkdir()
        (child / "pom.xml").write_text(POM)
        new = child / "New.java"
        new.touch()
        self.assertCountEqual(self.trace("apply", "--paths", self.java, "--edit", new),
                              [self.expected("check", None, self.java),
                               self.expected("apply", "HEAD", new, module=child),
                               self.expected("check", "HEAD", new, module=child)])
        self.assertFalse(list(child.glob(".code-simply-*.xml")))
        self.assertFalse((child / spotless.STYLE).exists())

    def test_apply_and_final_check_failures_propagate(self):
        for failing in ("spotless:apply", "spotless:check"):
            def fail(pom, goal, files):
                if goal == failing:
                    raise subprocess.CalledProcessError(1, goal)

            with patch.object(spotless, "maven", side_effect=fail) as call:
                self.assertEqual(spotless.main(["apply", str(self.java), "--edit", str(self.java)]), 1)
                self.assertEqual(call.call_count, 1 if failing.endswith("apply") else 2)
            self.clean()

    def test_revision_scope_matches_review_and_keeps_apply_local(self):
        self.commit()
        second = self.src / "B.java"
        second.write_text("class B {}")
        self.commit()
        for base in ("HEAD~1", "HEAD~2"):
            inputs, _ = measure.snapshot(dict(base=base, paths=[], extra=[], related=[]))
            expected = [Path(name).resolve() for name in inputs["files"]]
            self.assertEqual(len(expected), 1 if base == "HEAD~1" else 2)
            with patch.object(spotless, "run_module") as run:
                self.assertEqual(spotless.main(["check", "--base", base]), 0)
                run.assert_called_once_with(self.pom, spotless.Targets(expected), git("rev-parse", base).decode().strip())
        with patch.object(spotless, "run_module") as run:
            self.assertEqual(spotless.main(["check", "--base", "HEAD~2", str(self.java)]), 0)
            self.assertEqual(run.call_args.args[1], spotless.Targets([self.java.resolve()]))
            run.reset_mock()
            self.assertEqual(spotless.main(["apply", str(self.java), str(second)]), 0)
            self.assertEqual(spotless.main(["check", "--base", "HEAD"]), 0)
            self.assertEqual(spotless.main(["check", "--base", "missing-revision"]), 2)
            for flag in ("--base", "--paths", "--include"):
                with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                    spotless.main(["apply", flag, str(self.java)])
            run.assert_not_called()

    def test_base_uses_resolved_ratchet_and_excludes_deleted_files(self):
        git("mv", str(self.java), str(self.src / "Renamed.java"))
        self.commit()
        untracked = self.src / "New.java"
        untracked.write_text("class New {}")
        base = git("rev-parse", "HEAD~1").decode().strip()

        def inspect(pom, goal, files):
            self.assertEqual(goal, "spotless:check")
            self.assertEqual(ET.parse(pom).findtext(".//{*}ratchetFrom"), base)
            expected = [untracked, self.src / "Renamed.java"]
            self.assertEqual(files, "-DspotlessFiles=" + ",".join(
                spotless.file_pattern(path.resolve()) for path in expected))

        with patch.object(spotless, "maven", side_effect=inspect) as call:
            self.assertEqual(spotless.main(["check", "--base", "HEAD~1"]), 0)
            call.assert_called_once()
        self.clean()

    def test_explicit_and_additional_targets_bypass_head(self):
        self.commit()
        extra = self.src / "B.java"
        extra.write_text("class B {}")
        for args in (["--paths", str(self.src)], ["--base", "HEAD", "--include", str(self.java)]):
            with patch.object(spotless, "run_module") as run:
                self.assertEqual(spotless.main(["check", *args]), 0)
                run.assert_called_once_with(self.pom, spotless.Targets([self.java.resolve(), extra.resolve()]), None)
        self.pom.write_text(with_plugin(PLUGIN.replace("<java>", "<ratchetFrom>HEAD</ratchetFrom><java>")))
        with patch.object(spotless, "maven") as call:
            self.assertEqual(spotless.main(["check", "--base", "HEAD~1"]), 2)
            call.assert_not_called()

    def test_fixed_configuration_and_failure_cleanup(self):
        before = self.pom.read_bytes()

        def fail(pom, goal, files):
            self.assertEqual(goal, "spotless:check")
            self.assertEqual(pom.parent, self.pom.parent)
            self.assertEqual(self.pom.read_bytes(), before)
            self.assertEqual(files, "-DspotlessFiles=" + spotless.file_pattern(self.java.resolve()))
            plugin = ET.parse(pom).find("{*}build/{*}plugins/{*}plugin")
            self.assertEqual(plugin.findtext("{*}version"), "2.30.0")
            config = plugin.find("{*}configuration")
            self.assertEqual(config.findtext("{*}ratchetFrom"), "HEAD")
            self.assertEqual(config.findtext("{*}lineEndings"), "WINDOWS")
            self.assertEqual(config.findtext("{*}encoding"), "UTF-8")
            eclipse = config.find("{*}java/{*}eclipse")
            self.assertEqual(eclipse.findtext("{*}version"), "4.19.0")
            self.assertEqual(eclipse.findtext("{*}file"), "${project.basedir}/" + spotless.STYLE)
            self.assertEqual(self.style.read_bytes(), (spotless.TOOLS / spotless.STYLE).read_bytes())
            raise subprocess.CalledProcessError(1, goal)

        with patch.object(spotless, "maven", fail):
            self.assertEqual(spotless.main(["check", str(self.java)]), 1)
        self.assertEqual(self.pom.read_bytes(), before)
        self.clean()

    def test_concurrent_edits_and_interrupt(self):
        def interrupt(*args):
            self.pom.write_bytes(b"concurrent")
            raise KeyboardInterrupt

        with patch.object(spotless, "maven", interrupt), self.assertRaises(KeyboardInterrupt):
            spotless.run_module(self.pom, spotless.Targets(edits=[self.java]), "HEAD")
        self.assertEqual(self.pom.read_bytes(), b"concurrent")
        self.clean()

    def test_concurrent_style_change_preserved(self):
        def edit(*args):
            self.style.write_bytes(b"new style")
        with patch.object(spotless, "maven", edit), self.assertRaisesRegex(ValueError, "Concurrent"):
            spotless.run_module(self.pom, spotless.Targets([self.java]), "HEAD")
        self.assertEqual(self.style.read_bytes(), b"new style")
        self.assertFalse(list(Path.cwd().glob(".code-simply-*.xml")))

    def test_preserve_existing_style_and_recheck(self):
        self.style.write_bytes(b"custom")
        with patch.object(spotless, "maven") as call:
            self.assertEqual(spotless.main(["apply", str(self.java)]), 0)
        self.assertEqual([c.args[1] for c in call.call_args_list], ["spotless:apply", "spotless:check"])
        self.assertEqual(self.style.read_bytes(), b"custom")

    def test_existing_or_inherited(self):
        def inspect(pom, goal, arg):
            self.assertEqual(pom, self.pom)
            self.clean()
            if goal.endswith(":effective-pom"):
                Path(arg.split("=", 1)[1]).write_text(with_plugin(PLUGIN))
            else:
                self.assertEqual(goal, "spotless:check")
        with patch.object(spotless, "maven", inspect):
            for model in (with_plugin(PLUGIN), POM.replace("</project>", "<parent/></project>")):
                self.pom.write_text(model)
                self.assertEqual(spotless.main(["check", str(self.java)]), 0)
                self.assertEqual(self.pom.read_text(), model)

    def test_unsafe_filter_or_unresolved_parent_blocks(self):
        for plugin in (PLUGIN.replace("2.30.0", "1.21.0"),
                       PLUGIN.replace("<java>", "<filePatterns>.*</filePatterns><java>")):
            self.pom.write_text(with_plugin(plugin))
            with patch.object(spotless, "maven") as call:
                self.assertEqual(spotless.main(["apply", str(self.java)]), 2)
                call.assert_not_called()
        self.pom.write_text(POM.replace("</project>", "<parent/></project>"))
        with patch.object(spotless, "maven", side_effect=subprocess.CalledProcessError(1, "help")) as call:
            self.assertNotEqual(spotless.main(["apply", str(self.java)]), 0)
            self.assertEqual(call.call_count, 1)
        self.clean()

    def test_scope_index_and_empty(self):
        git("add", str(self.java))
        staged = git("write-tree")
        with redirect_stderr(io.StringIO()) as warnings:
            self.assertEqual(spotless.modules([], [self.java], spotless.working_changes()),
                             {self.pom: spotless.Targets(edits=[self.java.resolve()])})
            self.java.write_bytes(b"class A{int j;}\n")
            self.assertIn(self.pom, spotless.modules([], [self.java], spotless.working_changes()))
        self.assertIn("entire working file", warnings.getvalue())
        self.java.write_bytes(b"class A {}\n")
        with patch.object(spotless, "run_module") as run:
            self.assertEqual(spotless.main(["check", str(self.java)]), 0)
            run.assert_called_once_with(self.pom, spotless.Targets([self.java.resolve()]), None)
        with patch.object(spotless, "maven") as call:
            self.assertEqual(spotless.main(["apply", str(self.java)]), 0)
            self.assertEqual(spotless.main(["check"]), 0)
            call.assert_not_called()
        self.assertEqual(git("write-tree"), staged)
        child = Path("child")
        child.mkdir()
        (child / "pom.xml").write_text(POM)
        file = child / "New.java"
        file.touch()
        self.assertEqual(spotless.modules([], [file, file], spotless.working_changes()),
                         {(child / "pom.xml").resolve(): spotless.Targets(edits=[file.resolve()])})

    def test_long_selection_has_no_empty_or_lost_patterns(self):
        files = [f"src/Long File,{i}.java" for i in range(400)]
        chunks = list(spotless.filters(files))
        self.assertGreater(len(chunks), 1)
        self.assertEqual(",".join(chunks).split(","), list(map(spotless.file_pattern, files)))
        self.assertEqual(list(spotless.filters([])), [])

    def test_windows_path(self):
        self.assertEqual(spotless.file_pattern(r"C:\a,b\C$.java"),
                         r"C\x{3a}\x{5c}a\x{2c}b\x{5c}C\x{24}\x{2e}java")

    def test_offline_maven_never_bootstraps_wrapper(self):
        wrapper = Path.cwd() / ("mvnw.cmd" if os.name == "nt" else "mvnw")
        wrapper.touch()
        with patch.object(spotless, "JAVA_ONLY", True), patch("shutil.which") as which, patch("subprocess.run") as run:
            which.return_value = None
            with self.assertRaisesRegex(ValueError, "local Maven"):
                spotless.maven(self.pom, "spotless:check")
            run.assert_not_called()
            which.return_value = "mvn"
            spotless.maven(self.pom, "spotless:check")
            run.assert_called_once_with(["mvn", "-B", "-N", "-f", str(self.pom), "--offline", "spotless:check"],
                                        check=True)
        with patch.object(spotless, "JAVA_ONLY", False), patch("subprocess.run") as run:
            spotless.maven(self.pom, "spotless:check")
            run.assert_called_once_with([str(wrapper), "-B", "-N", "-f", str(self.pom), "spotless:check"],
                                        check=True)

    @unittest.skipUnless(os.environ.get("TEST_SPOTLESS_MAVEN"), "requires Maven and plugin cache")
    def test_maven_working_scope_reports_only_selected_violations(self):
        b, other = self.src / "B.java", self.src / "Other.java"
        b.write_bytes(b"class B{int bad;}\n")
        other.write_bytes(b"class Other{int bad;}\n")
        cmd = [sys.executable, "-I", "-B", SCRIPTS / "run.py", "spotless", "apply",
               self.java, b, "--edit", self.java]
        run = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(run.returncode, 1, run.stdout)
        self.assertIn(b"format violations", run.stdout)
        self.assertIn(b"B.java", run.stdout)
        self.assertNotIn(b"Other.java", run.stdout)
        self.assertIn(b"    int i;", self.java.read_bytes())
        self.assertEqual(b.read_bytes(), b"class B{int bad;}\n")
        self.assertEqual(other.read_bytes(), b"class Other{int bad;}\n")
        self.clean()

    @unittest.skipUnless(os.environ.get("TEST_SPOTLESS_MAVEN"), "requires Maven and plugin cache")
    def test_maven_scoped_apply_finds_committed_violation_without_editing_it(self):
        b = self.src / "B.java"
        b.write_bytes(b"class B{int bad;}\n")
        self.commit()
        self.java.write_bytes(b"class A{int j;}\n")
        index = git("write-tree")
        cmd = [sys.executable, "-I", "-B", SCRIPTS / "run.py", "spotless", "apply",
               "--base", "HEAD~1", "--edit", self.java]
        run = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(run.returncode, 1, run.stdout)
        self.assertIn(b"format violations", run.stdout)
        self.assertIn(b"B.java", run.stdout)
        self.assertIn(b"    int j;", self.java.read_bytes())
        self.assertEqual(b.read_bytes(), b"class B{int bad;}\n")
        self.assertEqual(git("write-tree"), index)
        self.clean()

    @unittest.skipUnless(os.environ.get("TEST_SPOTLESS_MAVEN"), "requires Maven and plugin cache")
    def test_maven_committed_violation(self):
        self.commit()
        (self.src / "B.java").write_bytes(b"class B {}\r\n")
        self.commit()
        cmd = [sys.executable, "-I", "-B", SCRIPTS / "run.py", "spotless", "check"]
        for args in (["--base", "HEAD~2"], ["--paths", self.java]):
            check = subprocess.run([*cmd, *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            self.assertEqual(check.returncode, 1, check.stdout)
            self.assertIn(b"A.java", check.stdout)
            self.assertIn(b"format violations", check.stdout)
            self.assertEqual(git("diff", "HEAD"), b"")
            self.clean()

    @unittest.skipUnless(os.environ.get("TEST_SPOTLESS_MAVEN"), "requires Maven and plugin cache")
    def test_maven(self):
        git("add", str(self.java))
        staged = git("write-tree")
        self.java.write_bytes(b"class A{int j;}\n")
        extra = self.src / "B, $.java"
        other = self.src / "C.java"
        extra.write_bytes(b"class B{int x;}")
        other.write_bytes(b"class C{int y;}")
        cmd = [sys.executable, "-I", "-B", SCRIPTS / "run.py", "spotless"]
        self.assertNotEqual(subprocess.call([*cmd, "check", self.java, extra]), 0)
        self.clean()
        self.assertEqual(self.java.read_bytes(), b"class A{int j;}\n")
        subprocess.check_call([*cmd, "apply", self.java, extra])
        self.assertEqual(self.java.read_bytes(), b"class A {\r\n    int j;\r\n}\r\n")
        self.assertIn(b"    int x;", extra.read_bytes())
        self.assertEqual(other.read_bytes(), b"class C{int y;}")
        self.assertEqual(git("write-tree"), staged)
        self.clean()

    @unittest.skipUnless(os.environ.get("TEST_SPOTLESS_MAVEN"), "requires Maven and plugin cache")
    def test_maven_inherited(self):
        # A parent with only a whitespace rule must not acquire the JDT formatter.
        self.pom.write_text(with_plugin(PLUGIN).replace("<build>", "<packaging>pom</packaging><build>"))
        child = Path("child")
        source = child / self.src / "Child.java"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"class Child{int j;}   \n")
        (child / "pom.xml").write_text("""<project><modelVersion>4.0.0</modelVersion>
        <parent><groupId>demo</groupId><artifactId>test</artifactId><version>1</version></parent>
        <artifactId>child</artifactId></project>""")
        subprocess.check_call([sys.executable, "-I", "-B", SCRIPTS / "run.py", "spotless", "apply", source])
        self.assertEqual(source.read_text(), "class Child{int j;}\n")
        self.assertFalse(list(child.glob(".code-simply-*.xml")))
        self.assertFalse((child / spotless.STYLE).exists())
