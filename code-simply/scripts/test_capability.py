"""Detect conventional Java and web tests without loading or running project code."""

import hashlib
import json
import os
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from scan import GRAMMARS, SKIP


MARKERS = {"java": ("pom.xml", "build.gradle", "build.gradle.kts"),
           "web": ("package.json",)}
REPORTS = {"java": ("target/site/jacoco/jacoco.xml", "build/reports/jacoco/test/jacocoTestReport.xml"),
           "web": ("coverage/lcov.info", "target/coverage/typescript/lcov.info")}
WEB_SUFFIXES = {suffix for suffix, language in GRAMMARS.items()
                if language in ("javascript", "typescript", "tsx", "vue")}


def module_for(path):
    suffix = path.suffix.lower()
    if suffix == ".java":
        stack = "java"
    elif suffix in WEB_SUFFIXES:
        stack = "web"
    else:
        return "other", Path("."), None
    for directory in path.parents:
        for marker in MARKERS.get(stack, ()):
            config = directory / marker
            if config.is_file() or config.is_symlink():
                return stack, directory, config
    return stack, Path("."), None


def is_test(path, stack):
    dirs = set(path.parts[:-1])
    if stack == "java":
        if path.parts[:2] == ("src", "main"):
            return False
        return path.suffix in (".java", ".kt", ".groovy") and (
            bool(dirs & {"test", "tests", "integrationTest", "testFixtures"})
            or path.parts[:2] == ("src", "it")
            or path.stem.startswith("Test") or path.stem.endswith(("Test", "Tests", "TestCase", "IT")))
    return path.suffix in WEB_SUFFIXES and (
        bool(dirs & {"__tests__", "test", "tests", "spec", "specs", "e2e", "cypress"})
        or path.stem.endswith((".test", ".spec", ".cy")))


def find_tests(directory, stack, issues):
    """Keep nested packages independent, including packages of the same language."""
    tests = []
    for base, dirs, names in os.walk(directory, onerror=lambda e: issues.append(str(e))):
        folder = Path(base)
        if folder != directory and set(names).intersection(MARKERS[stack]):
            dirs.clear()
            continue
        dirs[:] = sorted(set(dirs) - SKIP)
        for name in dirs:
            if (folder / name).is_symlink():
                issues.append(f"Uninspected linked directory {folder / name}")
        for name in names:
            path = folder / name
            if is_test(path.relative_to(directory), stack):
                tests.append(path)
    return sorted(tests)


def inspect_build(config, stack, issues):
    content = config.read_text(encoding="utf-8-sig")
    if stack == "java":
        if config.name == "pom.xml":
            ET.fromstring(content)
        if re.search(r"testSourceDirectory|add-test-source|sourceSets|srcDirs?", content):
            issues.append("Check custom test source directories")
        build = "maven" if config.name == "pom.xml" else "gradle"
        frameworks = ("junit", "testng", "mockito", "spring-boot-starter-test")
    else:
        package = json.loads(content)
        scripts = package.get("scripts", {})
        standard = {"vitest", "vitest run", "jest", "react-scripts test", "mocha", "node --test"}
        for key, command in scripts.items():
            if key != "test" and not key.startswith("test:"):
                continue
            if command and command.strip() not in standard and "no test specified" not in command.lower():
                issues.append(f"Check configured script {key} for external or custom tests")
        directory = config.parent
        build = next((tool for lock, tool in (("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"))
                      if (directory / lock).is_file()), "npm")
        frameworks = ("vitest", "jest", "mocha", "playwright", "cypress")
    return build, [name for name in frameworks if name in content.lower()]


def record_report(module, directory):
    latest = max(Path(name).stat().st_mtime_ns for name in [*module["files"], *module["evidence"]])
    for name in REPORTS[module["stack"]]:
        path = directory / name
        if not path.is_file() or path.resolve() != path.absolute():
            continue
        if path.stat().st_mtime_ns < latest:
            module["report_note"] = f"Outdated report {path}"
            continue
        module["evidence"][path.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
        module["report"] = path.as_posix()
        module.pop("report_note", None)
        return


def inspect_module(stack, directory, config, files):
    module = {"path": directory.as_posix(), "stack": stack, "files": files,
              "discovery": "UNKNOWN", "tests": [], "report": None, "evidence": {}}
    if config is None:
        module["reason"] = "No supported module descriptor"
        return module
    issues = []
    try:
        if config.is_symlink():
            raise ValueError(f"Linked module descriptor {config}")
        module["build"], module["frameworks"] = inspect_build(config, stack, issues)
        tests = find_tests(directory, stack, issues)
        module["tests"] = [p.as_posix() for p in tests]
        for path in [config, *tests]:
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"Cannot inspect {path}")
            module["evidence"][path.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
        if tests:
            module.update(discovery="DETECTED", reason="Found test sources")
        elif issues:
            module["reason"] = "; ".join(issues)
        else:
            module.update(discovery="NO_TESTS", reason=f"No conventional {stack} test sources in {directory}")
    except (OSError, ValueError, AttributeError, TypeError, ET.ParseError) as exc:
        module["reason"] = f"Test discovery failed for {config}: {exc}"
    if module["discovery"] == "DETECTED":
        try:
            record_report(module, directory)
        except OSError as exc:
            module["report_note"] = str(exc)
    return module


def discover(files):
    groups = {}
    for name in files:
        groups.setdefault(module_for(Path(name)), []).append(name)
    return [inspect_module(*key, names) for key, names in groups.items()]
