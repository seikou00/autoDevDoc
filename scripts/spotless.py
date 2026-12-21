"""Run Spotless on an explicit subset of the Git working tree, one Maven module at a time."""

import argparse
from collections import defaultdict
from contextlib import contextmanager, ExitStack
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

TOOLS = Path(__file__).resolve().parents[1] / "tools/java"
STYLE = "cmbcodestyle.eclipse.xml"


def file_pattern(path):
    # Maven splits on commas before Java Pattern.matches. Encode punctuation,
    # including backslashes and cmd.exe metacharacters, as literal code points.
    return re.sub(r"[^a-zA-Z0-9_/-]", lambda m: r"\x{%x}" % ord(m[0]), str(path))


def git_paths(*args):
    names = subprocess.check_output(["git", *args, "-z"]).split(b"\0")
    return {Path(os.fsdecode(name)) for name in names if name}


def check_scope(options):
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
    if not commit:
        dirty = git_paths("diff", "HEAD", "--name-only", "--no-renames")
        dirty.update(git_paths("ls-files", "--others", "--exclude-standard"))
        if any(path.suffix == ".java" and path not in dirty for path in selected):
            return selected, None
    return selected, commit or "HEAD"


def modules(paths, *, working_only=True):
    groups = defaultdict(list)
    if not paths:
        return groups
    root = Path.cwd()
    if subprocess.check_output(["git", "rev-parse", "--show-prefix"]).strip():
        raise ValueError("Run Spotless from the Git project root")
    staged = git_paths("diff", "--cached", "--name-only")
    if working_only:
        dirty = git_paths("diff", "HEAD", "--name-only", "--diff-filter=ACMR")
        dirty.update(git_paths("ls-files", "--others", "--exclude-standard"))
    for name in sorted(set(paths)):
        path = Path(os.path.abspath(name))
        if path.suffix != ".java":
            continue
        if not path.is_relative_to(root) or path.resolve() != path:
            raise ValueError(f"Outside project or symlink: {name}")
        relative = path.relative_to(root)
        if (working_only and relative not in dirty) or not path.is_file():
            reason = "staged change without a working diff" if relative in staged else "unchanged or missing"
            print(f"Skip {reason}: {relative}")
            continue
        if relative in staged:
            print(f"Staged: {relative}. Spotless reads the entire working file and never stages edits.",
                  file=sys.stderr)
        for folder in relative.parents:
            pom = root / folder / "pom.xml"
            if pom.is_file():
                groups[pom].append(path)
                break
        else:
            print("Skip non-Maven file:", relative)
    return groups


def maven(pom, *args):
    wrapper = Path.cwd() / ("mvnw.cmd" if os.name == "nt" else "mvnw")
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


def run_module(pom, files, action, ratchet="HEAD"):
    if not files:
        return
    if pom.is_symlink():
        raise ValueError(f"Refusing symlink POM: {pom}")
    project = ET.parse(pom).getroot()
    if project.tag.split("}")[-1] != "project":
        raise ValueError(f"Invalid Maven project: {pom}")
    plugin = existing_plugin(pom, project)
    if plugin is not None and action == "check" and ratchet != "HEAD":
        for setting in plugin.findall(".//{*}ratchetFrom"):
            if setting.text and (not ratchet or measure.resolve_base(setting.text) != ratchet):
                raise ValueError(f"{pom}: project ratchetFrom may exclude review targets")
    style = pom.with_name(STYLE)
    with ExitStack() as stack:
        if plugin is None:
            # A sibling POM keeps basedir and relative parent paths intact.
            copy = pom.with_name(f".code-simply-{uuid4().hex}.xml")
            pom = stack.enter_context(created_file(copy, temporary_model(project, ratchet)))
        needs_style = plugin is None or any(
            node.text in (str(style), style.as_posix(), STYLE, "${project.basedir}/" + STYLE)
            for node in plugin.findall(".//{*}eclipse/{*}file"))
        if needs_style and not style.exists():
            stack.enter_context(created_file(style, (TOOLS / STYLE).read_bytes()))
        for goal in (["apply", "check"] if action == "apply" else ["check"]):
            for patterns in filters(files):
                maven(pom, "spotless:" + goal, "-DspotlessFiles=" + patterns)


def main(args):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "apply"))
    parser.add_argument("files", nargs="*", type=Path)
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--base", help="Check changes since this commit")
    scope.add_argument("--paths", nargs="+", type=Path, help="Check explicit files or directories")
    parser.add_argument("--include", nargs="+", type=Path, default=[], help="Add review targets")
    options = parser.parse_intermixed_args(args)
    if options.action == "apply" and (options.base is not None or options.paths or options.include):
        parser.error("apply only accepts working-tree file names")
    if options.paths and options.files:
        parser.error("use --paths without positional file filters")
    try:
        if options.action == "check":
            paths, ratchet = check_scope(options)
            groups = modules(paths, working_only=False)
        else:
            ratchet = "HEAD"
            groups = modules(options.files)
        if not groups:
            print("SKIPPED: no selected Maven Java changes")
        failed = False
        for pom, files in groups.items():
            try:
                run_module(pom, files, options.action, ratchet)
            except subprocess.CalledProcessError as error:
                print(f"{pom}: Maven failed ({error.returncode})", file=sys.stderr)
                failed = True
        return int(failed)
    except (OSError, ValueError, ET.ParseError, subprocess.CalledProcessError) as error:
        print(f"Spotless blocked: {error}", file=sys.stderr)
        return 2
