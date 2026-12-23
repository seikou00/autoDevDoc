"""Run Spotless on an explicit subset of the Git working tree, one Maven module at a time."""

import argparse
from contextlib import contextmanager, ExitStack
from copy import deepcopy
from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4
import xml.etree.ElementTree as ET

import measure
from review_parsers import JAVA_ONLY

TOOLS = Path(__file__).resolve().parents[1] / "tools/java"
STYLE = "cmbcodestyle.eclipse.xml"


def file_pattern(path):
    # Maven splits on commas before Java Pattern.matches. Encode punctuation,
    # including backslashes and cmd.exe metacharacters, as literal code points.
    return re.sub(r"[^a-zA-Z0-9_/-]", lambda m: r"\x{%x}" % ord(m[0]), str(path))


def git_paths(*args):
    names = subprocess.check_output(["git", *args, "-z"]).split(b"\0")
    return {Path(os.fsdecode(name)) for name in names if name}


def working_changes():
    dirty = git_paths("diff", "HEAD", "--name-only", "--no-renames", "--diff-filter=ACMR")
    dirty.update(git_paths("ls-files", "--others", "--exclude-standard"))
    return dirty


def check_scope(options, dirty):
    if not (options.files or options.paths or options.include or options.base is not None):
        return [], "HEAD"
    commit = measure.resolve_base(options.base)
    paths = options.paths
    if not paths:
        changed, _ = measure.changes(commit, with_patch=False)
        paths = list(map(Path, changed))
        if options.files:
            requested = {Path(os.path.abspath(name)).relative_to(Path.cwd()) for name in options.files}
            paths = [path for path in paths if path in requested]
    gaps = []
    selected = measure.collect(paths + options.include, gaps)
    for gap in gaps:
        print(f"Skip {gap['reason']}: {gap['file']}")
    # Explicit targets and staged changes reverted in the working tree can equal HEAD.
    if options.paths or options.include:
        return selected, None
    if not commit and any(path.suffix == ".java" and path not in dirty for path in selected):
        return selected, None
    return selected, commit or "HEAD"


@dataclass
class Targets:
    review: list[Path] = field(default_factory=list)
    edits: list[Path] = field(default_factory=list)

    @property
    def files(self):
        return sorted(set(self.review).union(self.edits))


def modules(review, edits, dirty):
    """Group both selections in one pass. Only explicitly listed edits can be written."""
    groups = {}
    root = Path.cwd()
    requested = {Path(os.path.abspath(name)) for name in edits}
    selected = {root / name for name in review}
    staged = git_paths("diff", "--cached", "--name-only")
    for path in sorted(selected | requested):
        if path.suffix != ".java":
            continue
        if not path.is_relative_to(root) or path.resolve() != path:
            raise ValueError(f"Outside project or symlink: {path}")
        relative = path.relative_to(root)
        writable = path in requested and relative in dirty
        if not path.is_file():
            print(f"Skip missing file: {relative}")
            continue
        if path in requested and not writable:
            reason = "staged change without a working diff" if relative in staged else "unchanged"
            print(f"Skip apply ({reason}): {relative}")
            if path not in selected:
                continue
        if relative in staged:
            print(f"Staged: {relative}. Spotless reads the entire working file and never stages edits.",
                  file=sys.stderr)
        for folder in relative.parents:
            pom = root / folder / "pom.xml"
            if pom.is_file():
                break
        else:
            print("Skip non-Maven file:", relative)
            continue
        targets = groups.setdefault(pom, Targets())
        if path in selected:
            targets.review.append(path)
        if writable:
            targets.edits.append(path)
    return groups


def maven(pom, *args):
    wrapper = Path.cwd() / ("mvnw.cmd" if os.name == "nt" else "mvnw")
    # A wrapper can download Maven before Maven sees --offline.
    if JAVA_ONLY:
        executable = shutil.which("mvn")
        if not executable:
            raise ValueError("Offline Spotless requires a local Maven on PATH. No downloads allowed.")
        args = ("--offline", *args)
    else:
        executable = str(wrapper) if wrapper.is_file() else shutil.which("mvn")
        if not executable:
            raise ValueError("Maven or Maven wrapper required")
    subprocess.run([executable, "-B", "-N", "-f", str(pom), *args], check=True)


def existing_plugin(pom, project):
    # Maven resolves parent inheritance, active profiles and plugin management.
    if (project.find("{*}parent") is not None or project.find("{*}profiles") is not None
            or project.find("{*}build/{*}pluginManagement") is not None
            or any(p.findtext("{*}artifactId") == "spotless-maven-plugin" and
                   not re.fullmatch(r"\d+\.\d+\.\d+", p.findtext("{*}version", ""))
                   for p in project.findall("{*}build/{*}plugins/{*}plugin"))):
        with TemporaryDirectory() as work:
            output = Path(work) / "effective.xml"
            maven(pom, "org.apache.maven.plugins:maven-help-plugin:3.4.0:effective-pom", f"-Doutput={output}")
            project = ET.parse(output).getroot()
            if project.tag.split("}")[-1] != "project":
                raise ValueError(f"Unexpected effective model for {pom}")
    for managed in project.findall("{*}build/{*}pluginManagement/{*}plugins/{*}plugin"):
        if (managed.findtext("{*}artifactId") == "spotless-maven-plugin" and
                managed.find(".//{*}filePatterns") is not None):
            raise ValueError("Managed filePatterns may override the task scope")
    for plugin in project.findall("{*}build/{*}plugins/{*}plugin"):
        if (plugin.findtext("{*}groupId") == "com.diffplug.spotless" and
                plugin.findtext("{*}artifactId") == "spotless-maven-plugin"):
            version = plugin.findtext("{*}version", "")
            match = re.fullmatch(r"(\d+)\.(\d+)\.\d+", version)
            if not match or tuple(map(int, match.groups())) < (1, 22):
                raise ValueError(f"Cannot guarantee spotlessFiles support for {version!r}")
            if plugin.find(".//{*}filePatterns") is not None:
                raise ValueError("Configured filePatterns may override the task scope")
            return plugin
    return None


def temporary_model(project, ratchet):
    namespace = project.tag[:-len("project")]
    if namespace:
        ET.register_namespace("", namespace[1:-1])
    node = project
    for tag in ("build", "plugins"):
        child = node.find(namespace + tag)
        node = child if child is not None else ET.SubElement(node, namespace + tag)
    plugin = ET.parse(TOOLS / "spotless.xml").getroot()
    if ratchet:
        ET.SubElement(plugin.find("configuration"), "ratchetFrom").text = ratchet
    node.append(plugin)
    return ET.tostring(project, encoding="utf-8", xml_declaration=True)


@contextmanager
def created_file(path, data):
    # Exclusive creation and identity/content checks protect concurrent edits.
    stream = path.open("xb")
    original = path.stat()
    complete = False
    try:
        with stream:
            stream.write(data)
        complete = True
        yield path
    finally:
        if path.is_symlink() or (path.exists() and not os.path.samestat(original, path.stat())):
            raise ValueError(f"Concurrent change preserved. Inspect {path}")
        current = path.read_bytes() if path.exists() else data
        if current != data and (complete or not data.startswith(current)):
            raise ValueError(f"Concurrent change preserved. Inspect {path}")
        path.unlink(missing_ok=True)


def filters(files):
    # Keep Windows batch invocations below cmd.exe's command length limit.
    batch = ""
    for pattern in map(file_pattern, files):
        if batch and len(batch) + len(pattern) >= 6000:
            yield batch
            batch = ""
        batch = f"{batch},{pattern}" if batch else pattern
    if batch:
        yield batch


def validate_ratchet(pom, plugin, targets, ratchet):
    """A project ratchet applies to the entire filter, including extra edits."""
    for setting in plugin.findall(".//{*}ratchetFrom"):
        if not setting.text:
            continue
        base = measure.resolve_base(setting.text)
        if targets.review and ratchet != "HEAD" and base != ratchet:
            raise ValueError(f"{pom}: project ratchetFrom may exclude review targets")
        if base != measure.resolve_base("HEAD"):
            changed, _ = measure.changes(base, with_patch=False)
            covered = {Path.cwd() / name for name in changed}
            for path in targets.files:
                if path not in covered:
                    raise ValueError(f"{pom}: project ratchetFrom excludes {path}")


def goals(targets, ratchet, project_plugin):
    """Keep HEAD for writes. A check with no ratchet also covers working changes."""
    edits, review = targets.edits, targets.review
    if edits:
        yield "apply", edits, "HEAD"
    if not review:
        yield "check", edits, "HEAD"
    elif (not edits or project_plugin or ratchet in (None, "HEAD")
          or ratchet == measure.resolve_base("HEAD")):
        yield "check", targets.files, ratchet
    else:
        # A working edit may restore the base revision and disappear from its ratchet.
        yield "check", edits, "HEAD"
        yield "check", review, ratchet


def run_module(pom, targets, ratchet):
    if pom.is_symlink():
        raise ValueError(f"Refusing symlink POM: {pom}")
    project = ET.parse(pom).getroot()
    if project.tag.split("}")[-1] != "project":
        raise ValueError(f"Invalid Maven project: {pom}")
    plugin = existing_plugin(pom, project)
    if plugin is not None:
        validate_ratchet(pom, plugin, targets, ratchet)
    style = pom.with_name(STYLE)
    with ExitStack() as stack:
        needs_style = plugin is None or any(
            node.text in (str(style), style.as_posix(), STYLE, "${project.basedir}/" + STYLE)
            for node in plugin.findall(".//{*}eclipse/{*}file"))
        if needs_style and not style.exists():
            stack.enter_context(created_file(style, (TOOLS / STYLE).read_bytes()))
        models = {}
        for goal, files, base in goals(targets, ratchet, plugin is not None):
            if plugin is None and base not in models:
                # Each temporary ratchet needs its own unmodified project model.
                copy = pom.with_name(f".code-simply-{uuid4().hex}.xml")
                data = temporary_model(deepcopy(project), base)
                models[base] = stack.enter_context(created_file(copy, data))
            for patterns in filters(files):
                maven(models.get(base, pom), "spotless:" + goal, "-DspotlessFiles=" + patterns)


def arguments(args):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("check", "apply"))
    parser.add_argument("files", nargs="*", type=Path,
                        help="Review filters, or working files for apply [--base REF] FILE...")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--base", help="Check changes since this commit")
    scope.add_argument("--paths", nargs="+", type=Path, help="Check explicit files or directories")
    parser.add_argument("--include", nargs="+", type=Path, default=[], help="Add review targets")
    parser.add_argument("--edit", nargs="+", type=Path, help="Only these working files may be formatted")
    options = parser.parse_intermixed_args(args)
    if options.action == "check" and options.edit:
        parser.error("--edit requires apply")
    if options.action == "apply" and options.edit is None:
        # Only positional files grant write access in the short form.
        options.edit, options.files = options.files, []
        if options.paths or options.include or (options.base is not None and not options.edit):
            parser.error("specify the working files to format with --edit")
    if options.paths and options.files:
        parser.error("use --paths without positional file filters")
    return options


def selection(options):
    if not (options.files or options.edit or options.paths or options.include or options.base is not None):
        return {}, "HEAD"
    if subprocess.check_output(["git", "rev-parse", "--show-prefix"]).strip():
        raise ValueError("Run Spotless from the Git project root")
    working_scope = not (options.base or options.paths or options.include)
    dirty = working_changes() if options.edit or working_scope else set()
    paths, ratchet = check_scope(options, dirty)
    return modules(paths, options.edit or [], dirty), ratchet


def main(args):
    try:
        groups, ratchet = selection(arguments(args))
        if not groups:
            print("SKIPPED: no selected Maven Java changes")
            return 0
        failed = False
        for pom, targets in groups.items():
            print(f"Spotless {pom.relative_to(Path.cwd())}: "
                  f"apply={len(targets.edits)} check={len(targets.files)}", flush=True)
            try:
                run_module(pom, targets, ratchet)
            except subprocess.CalledProcessError as error:
                print(f"{pom}: Maven failed ({error.returncode})", file=sys.stderr)
                failed = True
        return int(failed)
    except (OSError, ValueError, ET.ParseError, subprocess.CalledProcessError) as error:
        print(f"Spotless blocked: {error}", file=sys.stderr)
        return 2
