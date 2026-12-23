"""Run the packaged Java analyzers on the selected source files only."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from review_parsers import JAVA_ONLY


TOOLS = Path(__file__).resolve().parents[1] / "tools/java"
# Preserve the former Java profile without duplicating the shared checks.
LEGACY_CHECKSTYLE = ["-Dsimply.core=ignore", "-Dsimply.metrics=ignore",
                     "-Dsimply.legacy=warning", "-Dsimply.catch=.*"]
COMMANDS = {
    "checkstyle": ["com.puppycrawl.tools.checkstyle.Main", "-c", "checkstyle.xml", "-f", "xml", "src"],
    "pmd": ["net.sourceforge.pmd.cli.PmdCli", "check", "--no-cache", "--no-progress",
            "--no-fail-on-violation", "--show-suppressed", "-t", "1", "-f", "json",
            "-R", "pmd.xml", "-d", "src"],
}
if JAVA_ONLY:
    COMMANDS["pmd"].extend(["--use-version", "java-1.8"])


def libraries(tool):
    jars = []
    for row in (TOOLS / "SHA256SUMS").read_text(encoding="ascii").splitlines():
        checksum, name = row.split()
        if not name.startswith(tool + "/"):
            continue
        jar = TOOLS / name
        if hashlib.sha256(jar.read_bytes()).hexdigest() != checksum:
            raise ValueError(f"Checksum mismatch for {name}")
        jars.append(jar)
    if not jars:
        raise ValueError(f"No bundled libraries for {tool}")
    return jars


def java():
    home = os.environ.get("JAVA_HOME")
    if home:
        binary = Path(home) / "bin" / ("java.exe" if os.name == "nt" else "java")
        if binary.is_file():
            return str(binary.resolve())
    return shutil.which("java")


def checkstyle(output, paths):
    report = ET.fromstring(output)
    findings, gaps, seen = [], [], set()
    for file in report.findall("file"):
        name = paths[Path(file.attrib["name"])]
        seen.add(name)
        for node in file.findall("error"):
            row = node.attrib
            # Checkstyle reports parse failures through the error channel.
            if row["severity"] not in ("info", "warning"):
                gaps.append({"file": name, "reason": "checkstyle: " + row["message"].splitlines()[0]})
                continue
            rule = row["source"].split(".")[-1].removesuffix("Check")
            findings.append({"file": name, "line": int(row["line"]), "column": int(row.get("column", 1)),
                             "rule": rule, "message": row["message"],
                             "level": "Review" if row["severity"] == "info" else "Warning"})
    for name in sorted(set(paths.values()) - seen):
        gaps.append({"file": name, "reason": "checkstyle: missing file report"})
    return report.attrib["version"], findings, gaps


def pmd(output, paths, folder):
    report = json.loads(output)
    findings, gaps = [], []
    for error in report["configurationErrors"]:
        gaps.append({"file": "pmd", "reason": str(error)})
    for error in report["processingErrors"]:
        gaps.append({"file": paths[folder / error["filename"]], "reason": "pmd: " + error["message"]})
    for section in ("files", "suppressedViolations"):
        for file in report[section]:
            name = paths[folder / file["filename"]]
            for row in file["violations"]:
                item = {"file": name, "line": row["beginline"], "column": row["begincolumn"],
                        "rule": row["rule"], "message": row["description"]}
                if row["rule"] in ("SystemPrintln", "UseEqualsToCompareStrings") or section == "suppressedViolations":
                    item["level"] = "Review"
                else:
                    item["level"] = "Error" if row["rule"] == "PreserveStackTrace" else "Warning"
                if section == "suppressedViolations":
                    item["suppressed"] = row["suppressiontype"]
                findings.append(item)
    return report["pmdVersion"], findings, gaps


def analyze(tool, files, work, profile="core", limits=None):
    binary = java()
    if not binary:
        raise ValueError("Java runtime missing. Set JAVA_HOME or add Java to PATH.")
    classpath = os.pathsep.join(map(str, libraries(tool)))
    config = "pmd-core.xml" if tool == "pmd" and profile == "core" else tool + ".xml"
    rule_data = (TOOLS / config).read_bytes()
    jvm = []
    if tool == "checkstyle":
        if profile == "legacy":
            jvm = LEGACY_CHECKSTYLE
        else:
            for key, value in sorted((limits or {}).items()):
                # CLI counts the outermost statement as one.
                if key in ("if_depth", "loop_depth"):
                    value -= 1
                jvm.append(f"-Dsimply.{key}={value}")
    with TemporaryDirectory(dir=work) as tmp:
        folder = Path(tmp)
        (folder / (tool + ".xml")).write_bytes(rule_data)
        # Neither a project classpath nor a project ruleset is loaded. A short directory
        # argument also avoids shell limits and PMD's comma-separated path syntax.
        paths = {}
        for index, name in enumerate(files):
            source = Path(name)
            path = folder / "src" / str(index) / source.with_suffix(".java").name
            path.parent.mkdir(parents=True)
            path.write_bytes(source.read_bytes().removeprefix(b"\xef\xbb\xbf"))
            paths[path] = name
        command = [binary, "-Dfile.encoding=UTF-8", "-Duser.language=en", *jvm, "-cp", classpath,
                   *COMMANDS[tool]]
        result = subprocess.run(command, cwd=folder, capture_output=True, timeout=120)
        if not result.stdout or (tool == "pmd" and result.returncode not in (0, 5)):
            raise ValueError(f"{tool} exited {result.returncode}: " + result.stderr.decode(errors="replace")[:500])
        if tool == "checkstyle":
            version, findings, gaps = checkstyle(result.stdout, paths)
        else:
            version, findings, gaps = pmd(result.stdout, paths, folder)
        if result.returncode and not gaps:
            raise ValueError(f"Unexpected {tool} exit {result.returncode}")
        return {"version": version, "profile": profile,
                "rules_sha256": hashlib.sha256(rule_data + " ".join(jvm).encode()).hexdigest(),
                "files": len(files), "findings": findings, "gaps": gaps,
                "status": "PARTIAL" if gaps else "SCANNED"}


def summary(metrics):
    return {tool: {"status": data["status"], "version": data["version"],
                   "files": data["files"], "signals": len(data["findings"])}
            if data else {"status": "BLOCKED"} for tool, data in metrics.get("java", {}).items()}


def doctor(parser):
    """Exercise both CLIs and the native parser without reading a project."""
    sample = b'''import java.util.List;
class Price { boolean free(String code) { return code == "FREE"; } }
'''
    if parser.parse(sample).root_node.has_error:
        print("Tree-sitter failed to parse the Java fixture.")
        return 2
    failed = False
    with TemporaryDirectory() as tmp:
        source = Path(tmp).resolve() / "Price.java"
        source.write_bytes(sample)
        for tool, rule in (("checkstyle", "UnusedImports"), ("pmd", "UseEqualsToCompareStrings")):
            try:
                result = analyze(tool, [str(source)], source.parent)
                if result["gaps"] or rule not in {row["rule"] for row in result["findings"]}:
                    raise ValueError(result["gaps"] or f"Missing expected {rule}")
                print(tool, result["version"], rule, "verified")
            except (OSError, ValueError, subprocess.SubprocessError, ET.ParseError, KeyError) as error:
                print(tool, "failed:", error)
                failed = True
    return 2 if failed else 0
