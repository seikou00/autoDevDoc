"""Exercise Checkstyle on working copies and committed blobs without Python packages."""

import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

RUN = Path(os.environ.get("REVIEW_SKILL", Path(__file__).resolve().parents[1])) / "scripts/run.py"
DISCOUNT = """import java.util.List;
import java.math.BigDecimal;
import org.springframework.stereotype.Service;

@Service
class DiscountService {
    BigDecimal discount(String level) {
        if (level == "VIP") {
            return new BigDecimal(0.1);
        }
        return BigDecimal.ZERO;
    }
}
"""


class Checkstyle(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="review test ")
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name).resolve()

    def fixture(self, name, content):
        path = self.project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
                                        *args], cwd=self.project, stderr=subprocess.PIPE)

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-qm", message)
        return self.git("rev-parse", "HEAD").decode().strip()

    def checkstyle(self, *args, status=0):
        # The default Java path must also work without site packages or a review directory.
        proc = subprocess.run([sys.executable, "-I", "-B", "-S", "-X", "utf8", RUN, "checkstyle", *args],
                              cwd=self.project, capture_output=True, encoding="utf-8")
        self.assertEqual(proc.returncode, status, proc.stderr + proc.stdout)
        return proc.stdout

    def test_checkstyle_read_only_findings_and_clean_rescan(self):
        path = "会员 API/Download.java"
        original = """class Download {
    boolean allowed(boolean loggedIn, boolean ready, boolean expired) {
        if (loggedIn) {
            if (ready) {
                if (!expired) {
                    return true;
                }
            }
        }
        return false;
    }
}
"""
        source = self.fixture(path, original)
        self.fixture("Other.java", DISCOUNT)
        before = {p: p.read_bytes() for p in self.project.rglob("*") if p.is_file()}
        output = self.checkstyle("--paths", path, status=1)
        self.assertIn(f"{path}:5:17 [NestedIfDepth]", output)
        self.assertIn("FINDINGS", output)
        self.assertNotIn("Other.java", output)
        self.assertEqual(before, {p: p.read_bytes() for p in self.project.rglob("*") if p.is_file()})
        source.write_text(original[:original.index("        if")] +
                          "        return loggedIn && ready && !expired;\n    }\n}\n", encoding="utf-8")
        self.assertIn("CLEAN", self.checkstyle("--paths", path))

    def test_checkstyle_git_scope_and_complexity_rules(self):
        self.git("init", "-q")
        self.fixture("Base.java", DISCOUNT)
        self.commit("base")
        self.fixture("note.txt", "ignore")
        self.assertIn("SKIPPED", self.checkstyle())
        branches = "".join(f"        if (n == {i}) {{ return {i}; }}\n" for i in range(10))
        self.fixture("Branches.java", "class Branches {\n    int f(int n) {\n" + branches +
                     "        return -1;\n    }\n}\n")
        self.git("add", "Branches.java")
        self.fixture("New.java", "import java.io.File;\nclass New {}\n")
        output = self.checkstyle(status=1)
        self.assertIn("Branches.java:2:5 [CyclomaticComplexity]", output)
        self.assertIn("New.java:1:8 [UnusedImports]", output)
        self.assertNotIn("Base.java", output)
        self.assertEqual(self.checkstyle("--base", "HEAD", status=1), output)

    def test_commit_pins_diagnostics_and_excerpts_without_checkout(self):
        self.git("init", "-q")
        self.fixture("Unchanged.java", DISCOUNT)
        self.fixture("Delete.java", DISCOUNT)
        path = "会员 API/Download.java"
        file = self.fixture(path, "class Download {}\n")
        parent = self.commit("base")
        (self.project / "Delete.java").unlink()
        file.write_bytes(("\ufeffimport java.util.List;\r\nimport java.io.File;\r\n"
                          "class Download {\r\n    // 目标版本\r\n\r\n    // outside context\r\n}\r\n").encode())
        self.fixture("Another.java", "class Another {}\n")
        self.fixture("notes.txt", "not a source")
        target = self.commit("target")
        self.fixture(path, "class Download {}\n")
        self.fixture("Other.java", DISCOUNT)
        head = self.commit("later edits")
        self.fixture(path, "class Staged {}\n")
        self.git("add", path)
        self.fixture(path, "class Working {}\n")
        self.fixture("Local.java", DISCOUNT)
        index = self.git("ls-files", "--stage")
        worktrees = self.git("worktree", "list", "--porcelain")
        output = self.checkstyle("--commit", target[:10], status=1)
        self.assertIn(f"Commit {target}, first parent {parent}", output)
        self.assertIn("Java files=2, findings=2", output)
        self.assertIn(f"{path}:1:8 [UnusedImports]", output)
        self.assertIn(f"{path}:2:8 [UnusedImports]", output)
        self.assertIn("1 | import java.util.List;", output)
        self.assertEqual(output.count("4 |     // 目标版本"), 1)
        self.assertNotIn("outside context", output)
        self.assertEqual(self.git("rev-parse", "HEAD").decode().strip(), head)
        self.assertEqual(self.git("ls-files", "--stage"), index)
        self.assertEqual(self.git("worktree", "list", "--porcelain"), worktrees)
        self.assertEqual(file.read_text(), "class Working {}\n")

    def test_commit_root_rename_deletion_and_no_fallback(self):
        self.git("init", "-q")
        self.fixture("Old.java", DISCOUNT)
        root = self.commit("first")
        self.git("mv", "Old.java", "New.java")
        renamed = self.commit("rename")
        (self.project / "New.java").unlink()
        self.commit("delete")
        self.fixture("Local.java", DISCOUNT)
        initial = self.checkstyle("--commit", root, status=1)
        self.assertIn("first parent (root)", initial)
        self.assertIn("Old.java:1:8", initial)
        self.assertIn("New.java:1:8", self.checkstyle("--commit", renamed, status=1))
        self.assertIn("SKIPPED", self.checkstyle("--commit", "HEAD"))
        self.assertIn("BLOCKED", self.checkstyle("--commit", "missing-commit", status=2))
        for option in ("--paths", "--base"):
            self.checkstyle("--commit", root, option, "HEAD", status=2)

    def test_commit_merge_uses_first_parent_and_reports_incomplete_scans(self):
        self.git("init", "-q")
        self.fixture("base.txt", "base")
        self.commit("base")
        self.git("branch", "side")
        self.fixture("Main.java", DISCOUNT)
        parent = self.commit("main")
        self.git("checkout", "-q", "side")
        self.fixture("Side.java", DISCOUNT)
        self.fixture("Broken.java", "class Broken { int x( { }")
        self.commit("side")
        self.git("checkout", "-q", "-")
        self.git("merge", "-q", "--no-edit", "side")
        output = self.checkstyle("--commit", "HEAD", status=2)
        self.assertIn(f"first parent {parent}", output)
        self.assertIn("PARTIAL", output)
        self.assertIn("Side.java:1:8", output)
        self.assertIn("Broken.java:", output)
        self.assertNotIn("Main.java", output)

    def test_commit_shallow_boundary_cannot_widen_to_the_whole_tree(self):
        self.git("init", "-q")
        self.fixture("Unchanged.java", DISCOUNT)
        self.commit("base")
        self.fixture("Changed.java", DISCOUNT)
        self.commit("target")
        self.git("clone", "-q", "--depth=1", self.project.as_uri(), "shallow")
        self.project = self.project / "shallow"
        result = self.checkstyle("--commit", "HEAD", status=2)
        self.assertIn("BLOCKED", result)
        self.assertIn("history", result)
        self.assertNotIn("Unchanged.java", result)

    def test_commit_never_follows_links_and_preserves_valid_findings(self):
        self.git("init", "-q")
        self.fixture("Source.java", DISCOUNT)
        self.fixture("Bad.java", "").write_bytes(b"class Bad {} //\xff\n")
        self.git("add", "-A")
        oid = self.git("hash-object", "-w", "Source.java").decode().strip()
        self.git("update-index", "--add", "--cacheinfo", f"120000,{oid},Link.java")
        self.git("commit", "-qm", "mixed file types")
        output = self.checkstyle("--commit", "HEAD", status=2)
        self.assertIn("Non-regular Java file: Link.java", output)
        self.assertIn("Bad.java:", output)
        self.assertIn("Source.java:1:8 [UnusedImports]", output)
        self.assertIn("PARTIAL", output)

    def test_checkstyle_missing_java_and_parse_failure_never_claim_clean(self):
        self.fixture("Broken.java", "class Broken { int count( { }\n")
        with patch.dict(os.environ, {"JAVA_HOME": "", "PATH": ""}):
            self.assertIn("BLOCKED", self.checkstyle("--paths", "Broken.java", status=2))
        self.assertIn("PARTIAL", self.checkstyle("--paths", "Broken.java", status=2))
        self.assertIn("BLOCKED", self.checkstyle("--paths", "Absent.java", status=2))
        self.assertIn("BLOCKED", self.checkstyle("--paths", "../Outside.java", status=2))

    def test_real_profile_thresholds_and_ordinary_checks(self):
        from compare_java import CASES
        import re
        from xml.etree import ElementTree as ET

        expected = ET.parse(RUN.parents[1] / "tools/java/checkstyle.xml")
        rules = {node.attrib["name"] for node in expected.findall("./module/module")}
        for name, method in CASES.items():
            if name in rules or name in {"OkComplexity", "OkLength", "OkParameters", "OkDepth", "MixedDepth"}:
                prefix = "import java.io.File;\n" if name == "UnusedImports" else ""
                self.fixture(name + ".java", f"{prefix}class Case {{\n    {method}\n    void work() {{}}\n}}\n")
        self.fixture("Common.java", """import java.io.File;
import java.io.File;
class Common {
    boolean test(boolean b) {
        int i, j;
        i = 1; j = 2;
        if (i == j);
        return b == true;
    }
}
""")
        self.fixture("target/Generated.java", "class Bad {\n")
        output = self.checkstyle("--paths", ".", "Common.java", status=1)
        self.assertEqual(set(re.findall(r"\[(\w+)\]", output)), rules)
        self.assertNotIn("target/", output)
        self.assertNotIn("Ok", output)
        self.assertNotIn("MixedDepth.java", output)
        self.assertEqual(output.count("[RedundantImport]"), 1)

    def test_base_renamed_unstaged_deleted_and_ignored(self):
        self.git("init", "-q")
        self.fixture("Old.java", DISCOUNT)
        removed = self.fixture("Removed.java", DISCOUNT)
        self.fixture(".gitignore", "ignored/\n")
        self.commit("base")
        self.git("mv", "Old.java", "New.java")
        self.commit("rename")
        removed.unlink()
        self.fixture("ignored/Skip.java", DISCOUNT)
        self.assertIn("SKIPPED", self.checkstyle())
        result = self.checkstyle("--base", "HEAD~1", status=1)
        self.assertIn("New.java", result)
        self.assertIn("Java files=1", result)
        self.fixture("New.java", "\ufeff" + DISCOUNT)
        self.assertIn("New.java:1:8 [UnusedImports]", self.checkstyle(status=1))
        self.assertIn("BLOCKED", self.checkstyle("--base", "missing-branch", status=2))

    def test_valid_hits_survive_partial_selection(self):
        self.fixture("a/Test.java", DISCOUNT)
        self.fixture("b/Test.java", "class Test {\n")
        self.fixture("b/Bad.java", "").write_bytes(b"class Bad {} //\xff\n")
        output = self.checkstyle("--paths", "a", "b", "missing.java", status=2)
        self.assertIn("PARTIAL", output)
        self.assertIn("missing.java", output)
        self.assertIn("a/Test.java:1:8 [UnusedImports]", output)
        self.assertIn("b/Test.java:", output)
        self.assertIn("b/Bad.java:", output)
        self.assertIn("utf-8", output)

    def test_symlinks_do_not_expand_scope(self):
        source = self.fixture("Private.java", DISCOUNT)
        try:
            (self.project / "Link.java").symlink_to(source)
        except OSError:
            self.skipTest("Cannot create file symlinks")
        self.assertIn("symlink", self.checkstyle("--paths", "Link.java", status=2))
