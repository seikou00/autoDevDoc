"""Measure complete source files and emit a JSON report. Run through run.py scan."""

import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import review_java
import review_web
from review_parsers import JAVA_ONLY

GRAMMARS = {
    ".java": "java", ".py": "python", ".pyi": "python",
    ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript", ".jsx": "javascript", ".vue": "vue",
    ".ts": "typescript", ".mts": "typescript", ".cts": "typescript", ".tsx": "tsx",
}
if JAVA_ONLY:
    GRAMMARS = {".java": "java"}
SKIP = {".git", ".hg", ".svn", "node_modules", "vendor", ".venv", "venv", "__pycache__",
        ".metrics", ".gradle", "target", "build", "dist", "out", "coverage", ".next"}
LIMITS = {"lines": 60, "parameters": 7, "depth": 3, "try_depth": 2, "string_length": 6, "repeats": 2}


# These are CLI overrides only. The native defaults live in the tool configs.
JAVA_LIMITS = ("effective_lines", "max_parameters", "if_depth", "loop_depth",
               "boolean_operators", "cyclomatic", "lambda_lines")
ALL_LIMITS = (*LIMITS, *JAVA_LIMITS, "web_depth")


def limit_options(parser, default_profile=None):
    parser.add_argument("--profile", choices=("core", "legacy"), default=default_profile)
    for key in ALL_LIMITS:
        parser.add_argument("--" + key.replace("_", "-"), type=positive)


def thresholds(opts):
    if opts.profile != "core":
        return {key: getattr(opts, key, None) or default for key, default in LIMITS.items()}
    values = {key: getattr(opts, key) for key in ALL_LIMITS if getattr(opts, key, None)}
    for old, new in (("lines", "effective_lines"), ("parameters", "max_parameters")):
        if old in values:
            values.setdefault(new, values[old])
    return values


def positive(value):
    n = int(value)
    if n < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return n


def arguments(args):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", type=Path, help="Files or directories under the project root")
    parser.add_argument("--changed", action="store_true", help="Include staged, unstaged and untracked files")
    parser.add_argument("--files-from", type=Path, help="UTF-8 list of project-relative paths, one per line")
    parser.add_argument("--output", type=Path, help="Write the report here instead of stdout")
    limit_options(parser, "core")
    opts = parser.parse_args(args)
    if not (opts.paths or opts.files_from or opts.changed):
        parser.error("supply paths, --changed or --files-from (use . for the whole project)")
    return opts


def changed_files():
    if subprocess.check_output(["git", "rev-parse", "--show-prefix"]).strip():
        raise ValueError("run --changed from the Git project root")
    for args in (["diff", "--cached", "--name-only", "--diff-filter=ACMR"],
                 ["diff", "--name-only", "--diff-filter=ACMR"],
                 ["ls-files", "--others", "--exclude-standard"]):
        for name in subprocess.check_output(["git", *args, "-z"]).split(b"\0"):
            if name:
                yield Path(os.fsdecode(name))


def collect(opts, gaps):
    roots = list(opts.paths)
    if opts.files_from:
        roots.extend(Path(s) for s in opts.files_from.read_text(encoding="utf-8-sig").splitlines() if s)
    if opts.changed:
        roots.extend(changed_files())
    root = Path.cwd()
    files = set()

    def on_error(exc):
        gaps.append({"file": str(exc.filename), "reason": str(exc)})

    for path in roots:
        path = Path(os.path.abspath(path))
        if path.is_symlink() or not path.is_relative_to(root) or not path.resolve().is_relative_to(root):
            gaps.append({"file": str(path), "reason": "symlink or outside project"})
            continue
        if not path.is_dir():
            files.add(path.relative_to(root))
            continue
        for current, dirs, names in os.walk(path, onerror=on_error):
            for name in list(dirs):
                child = Path(current, name)
                if name in SKIP or child.is_symlink():
                    dirs.remove(name)
                    gaps.append({"file": child.relative_to(root).as_posix(), "reason": "excluded directory"})
            for name in names:
                source = Path(current, name).relative_to(root)
                if source.is_symlink():
                    gaps.append({"file": source.as_posix(), "reason": "symlink"})
                else:
                    files.add(source)
    return sorted(files)


def scan(opts):
    from structure import analyze, index_source

    limits = thresholds(opts)
    report = {"profile": opts.profile, "thresholds": limits, "files": [], "findings": [], "gaps": []}
    gaps = report["gaps"]
    strings = defaultdict(list)
    for path in collect(opts, gaps):
        name = path.as_posix()
        language = GRAMMARS.get(path.suffix.lower())
        if not path.is_file():
            gaps.append({"file": name, "reason": "missing or not a regular file"})
            continue
        if not language:
            gaps.append({"file": name, "reason": "unsupported extension"})
            continue
        try:
            raw = path.read_bytes()
            source = raw.decode("utf-8-sig")
            use_core = language == "vue" or (opts.profile == "core" and language in ("java", "javascript"))
            if use_core:
                record = index_source(name, source, language)
                findings, literals = [], []
            else:
                record, findings, literals = analyze(name, source, language, LIMITS | limits)
            record["sha256"] = hashlib.sha256(raw).hexdigest()
        except (OSError, UnicodeError, LookupError, ValueError, ImportError) as error:
            gaps.append({"file": name, "reason": str(error)})
            continue
        report["files"].append(record)
        report["findings"].extend(findings)
        if record["parse_errors"]:
            gaps.append({"file": name, "reason": "partial parse", "lines": record["parse_errors"]})
        for value, location in literals:
            strings[value].append(location)
    for value, locations in strings.items():
        if len(locations) >= limits.get("repeats", LIMITS["repeats"]):
            report["findings"].append({"check": "repeated_string", "value": value,
                                       "count": len(locations), "locations": locations})
    report["summary"] = {"files": len(report["files"]),
                         "methods": sum(len(f["methods"]) for f in report["files"]),
                         "findings": len(report["findings"]), "gaps": len(gaps)}
    return report


def native_checks(files, work, profile, limits, run, gaps):
    """Use the same batched tool invocations for review and standalone scans."""
    java = {}
    sources = [name for name in files if Path(name).suffix.lower() == ".java"]
    if sources:
        overrides = {key: limits[key] for key in JAVA_LIMITS if key in limits}
        for tool in review_java.COMMANDS:
            java[tool] = run(tool, lambda: review_java.analyze(tool, sources, work, profile, overrides))
            gaps.extend(java[tool].get("gaps", []))

    web = None
    frontend = [name for name in files if Path(name).suffix.lower() in review_web.EXTENSIONS]
    if profile == "core" and frontend:
        web = run("eslint", lambda: review_web.analyze(frontend, limits))
        gaps.extend(web.get("gaps", []))
        if web and any(Path(name).suffix.lower() == ".vue" for name in frontend):
            web["vue_limits"] = "ESLint and inline JS indexing only. No Vue coverage, duplicate pairs or mutations."
    return java, web


def add_tool_findings(report):
    gaps = report["gaps"]

    def run(name, action):
        try:
            return action()
        except Exception as exc:
            gaps.append({"file": name, "reason": str(exc)})
            return {}

    files = [row["file"] for row in report["files"]]
    with TemporaryDirectory() as work:
        java, web = native_checks(files, work, "core", report["thresholds"], run, gaps)
    metrics = {"java": java, "web": web}
    report["java_checks"] = review_java.summary(metrics)
    report["web_checks"] = review_web.summary(metrics)
    if web and web.get("status") == "SKIPPED":
        gaps.append({"file": "eslint", "reason": web["reason"]})
    for tool, result in {**java, "eslint": web or {}}.items():
        report["findings"].extend({"check": tool, **row} for row in result.get("findings", []))
    report["summary"].update(findings=len(report["findings"]), gaps=len(gaps))


def main(args=None):
    opts = arguments(args)
    try:
        report = scan(opts)
        if opts.profile == "core":
            add_tool_findings(report)
        data = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        if opts.output:
            with opts.output.open("x", encoding="utf-8") as stream:
                stream.write(data)
            print(json.dumps(report["summary"]), file=sys.stderr)
        else:
            sys.stdout.buffer.write(data.encode("utf-8"))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        return 2
    return 1 if report["gaps"] or not report["files"] else 0


if __name__ == "__main__":
    from run import main as launch
    sys.argv.insert(1, "scan")
    raise SystemExit(launch())
