"""Scan Java changes with bundled Checkstyle or format selected files with Maven Spotless."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent / "tools/java"
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))  # Also works with -I and Windows embedded Python.
from java_scope import changes, collect, committed_sources, resolve_base


def libraries():
    jars = []
    for row in (TOOLS / "SHA256SUMS").read_text(encoding="ascii").splitlines():
        checksum, name = row.split()
        jar = TOOLS / name
        if hashlib.sha256(jar.read_bytes()).hexdigest() != checksum:
            raise ValueError(f"Checksum mismatch for {name}")
        jars.append(jar)
    if not jars:
        raise ValueError("Missing Checkstyle libraries")
    return jars


def checkstyle(files: dict[str, Path | bytes]):
    home = os.environ.get("JAVA_HOME")
    binary = Path(home, "bin", "java.exe" if os.name == "nt" else "java") if home else None
    if not binary or not binary.is_file():
        binary = shutil.which("java")
    if not binary:
        raise ValueError("Java runtime missing. Set JAVA_HOME or add Java to PATH.")
    classpath = os.pathsep.join(map(str, libraries()))
    with TemporaryDirectory() as tmp:
        # Keep the Windows command short and isolate the scanner from project configuration.
        # These rules do not use filenames. Numeric copies also avoid encoding and path limits.
        folder = Path(tmp).resolve()
        (folder / "src").mkdir()
        paths, gaps = {}, []
        for index, (name, source) in enumerate(files.items()):
            path = folder / "src" / f"{index}.java"
            try:
                data = source.read_bytes() if isinstance(source, Path) else source
                data = data.removeprefix(b"\xef\xbb\xbf")
                data.decode("utf-8")  # Checkstyle silently replaces malformed bytes.
            except (OSError, UnicodeDecodeError) as error:
                gaps.append(f"{name}: {error}")
                continue
            path.write_bytes(data)
            paths[path] = name
        if not paths:
            raise ValueError("\n".join(gaps))
        result = subprocess.run([binary, "-Dfile.encoding=UTF-8", "-Duser.language=en", "-cp", classpath,
                                 "com.puppycrawl.tools.checkstyle.Main", "-c", TOOLS / "checkstyle.xml",
                                 "-f", "xml", "src"], cwd=folder, capture_output=True, timeout=120)
        if not result.stdout:
            raise ValueError(f"Checkstyle exited {result.returncode}: {result.stderr.decode(errors='replace')[:500]}")
        report = ET.fromstring(result.stdout)
        hits = []
        for file in report.findall("file"):
            copy = Path(file.attrib["name"])
            name = paths.pop(copy)
            for error in file.findall("error"):
                row = error.attrib
                # The profile emits warnings only. Errors include parser failures.
                if row["severity"] != "warning":
                    message = row["message"].splitlines()[0].replace(str(copy), name)
                    gaps.append(f"{name}: {message}")
                    continue
                rule = row["source"].split(".")[-1].removesuffix("Check")
                hits.append((name, int(row["line"]), int(row.get("column", 1)), rule, row["message"]))
        gaps.extend(f"{name}: missing file report" for name in paths.values())
        if result.returncode and not gaps:
            raise ValueError(f"Unexpected Checkstyle exit {result.returncode}")
        return report.attrib["version"], sorted(hits), gaps


def doctor():
    version, hits, gaps = checkstyle({"Sample.java": b"import java.util.List;\nclass Sample {}\n"})
    if gaps or [hit[3] for hit in hits] != ["UnusedImports"]:
        raise ValueError(f"Checkstyle self-test failed: {gaps or hits}")
    print(f"Checkstyle {version}: UnusedImports verified")
    return 0


def print_findings(hits, files):
    """Include numbered context from the exact Git bytes, merging overlapping ranges."""
    previous = None
    for name, line, column, rule, message in hits:
        print(f"{name}:{line}:{column} [{rule}] {message}")
        if isinstance(files[name], bytes):
            if previous != name:
                # Java source lines end at CR, LF or CRLF, never at form feeds.
                text = files[name].decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
                lines = text.removesuffix("\n").split("\n")
                previous, end = name, 0
            start = max(end + 1, line - 3)
            end = min(len(lines), line + 3)
            for number in range(start, end + 1):
                print(f"{number:5} | {lines[number - 1]}")


def scan(args):
    parser = argparse.ArgumentParser(prog="run.py checkstyle", allow_abbrev=False)
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--paths", nargs="+", help="Select files or directories under the current root")
    scope.add_argument("--base", help="Compare the working tree to this Git revision")
    scope.add_argument("--commit", help="Read Java changes at this commit relative to its first parent")
    options = parser.parse_args(args)
    if options.commit is not None:
        files, gaps = committed_sources(options.commit)
    else:
        paths, gaps = collect(options.paths or changes(resolve_base(options.base)))
        files = {path.as_posix(): path for path in paths}
    if not files:
        if gaps:
            raise ValueError("\n".join(gaps))
        print("SKIPPED: no Java files selected")
        return 0
    version, hits, errors = checkstyle(files)
    print_findings(hits, files)
    for gap in gaps + errors:
        print(gap)
    status = "FINDINGS" if hits else "CLEAN"
    if gaps or errors:
        status = "PARTIAL"
    print(f"{status}: Checkstyle {version}, Java files={len(files)}, findings={len(hits)}")
    return 2 if status == "PARTIAL" else int(bool(hits))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("checkstyle", "spotless", "doctor"))
    parser.add_argument("args", nargs=argparse.REMAINDER)
    options = parser.parse_args()
    try:
        if options.command == "spotless":
            import spotless
            return spotless.main(options.args)
        if options.command == "doctor":
            if options.args:
                parser.error("doctor accepts no arguments")
            return doctor()
        return scan(options.args)
    except (OSError, ValueError, KeyError, ET.ParseError, subprocess.SubprocessError) as error:
        print(f"BLOCKED: {error}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
