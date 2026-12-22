"""Measure complete source files and emit a JSON report. Run through run.py scan."""

import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import core_metrics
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


ALL_LIMITS = LIMITS | core_metrics.LIMITS


def limit_options(parser, default_profile=None):
    parser.add_argument("--profile", choices=("core", "legacy"), default=default_profile)
    for key in ALL_LIMITS:
        parser.add_argument("--" + key.replace("_", "-"), type=positive)


def thresholds(opts):
    defaults = ALL_LIMITS if opts.profile == "core" else LIMITS
    values = {key: getattr(opts, key, None) or default for key, default in defaults.items()}
    if opts.profile == "core":
        for old, new in (("lines", "effective_lines"), ("parameters", "max_parameters")):
            if getattr(opts, old, None) and not getattr(opts, new, None):
                values[new] = values[old]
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
    limit_options(parser, "legacy")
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
    from structure import analyze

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
                record, findings, literals = core_metrics.analyze(name, source, language, core_metrics.LIMITS | limits)
            else:
                record, findings, literals = analyze(name, source, language, limits)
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
        if len(locations) >= limits["repeats"]:
            report["findings"].append({"check": "repeated_string", "value": value,
                                       "count": len(locations), "locations": locations})
    report["summary"] = {"files": len(report["files"]),
                         "methods": sum(len(f["methods"]) for f in report["files"]),
                         "findings": len(report["findings"]), "gaps": len(gaps)}
    return report


def main(args=None):
    opts = arguments(args)
    try:
        report = scan(opts)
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
