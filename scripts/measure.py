"""Measure the working tree without leaving reports or mutants in the project."""

from argparse import Namespace
from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory, gettempdir
import xml.etree.ElementTree as ET

import review_java
import review_web
import scan
from test_capability import discover


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], stderr=subprocess.PIPE)


def resolve_base(base):
    if base is None:
        return None
    return git("rev-parse", "--verify", "--end-of-options", base + "^{commit}").decode().strip()


def changes(commit, *, with_patch=True):
    if git("rev-parse", "--show-prefix").strip():
        raise ValueError("Start the review at the Git project root.")
    diffs = [[commit]] if commit else [["--cached"], []]
    names = set(git("ls-files", "--others", "--exclude-standard", "-z").split(b"\0"))
    patches = []
    for args in diffs:
        cmd = ["diff", "--no-ext-diff", "--no-textconv", "--no-renames", *args]
        names.update(git(*cmd, "--name-only", "-z", "--").split(b"\0"))
        if with_patch:
            patches.append(git(*cmd, "--"))
    return sorted(os.fsdecode(name) for name in names if name), b"\n".join(patches)


def collect(paths, gaps):
    options = Namespace(paths=list(map(Path, paths)), files_from=None, changed=False)
    return scan.collect(options, gaps)


def snapshot(scope):
    paths, patch = scope["paths"], b""
    if not paths:
        paths, patch = changes(resolve_base(scope["base"]))
    gaps = []
    selected = collect(paths + scope["extra"], gaps)
    related = set(collect(scope["related"], gaps))
    excluded = sorted(g["file"] for g in gaps if g["reason"] == "excluded directory"
                      and Path(g["file"]).name in scan.SKIP)
    gaps = [g for g in gaps if g["file"] not in excluded]
    for folder in {p.parent for p in selected if p.is_file()}:
        related.update(p for p in folder.iterdir()
                       if p.suffix.lower() in scan.GRAMMARS and p.is_file() and not p.is_symlink())
    hashes = {}
    for path in sorted(set(selected) | related):
        name = path.as_posix()
        if scan.JAVA_ONLY and path.suffix.lower() not in scan.GRAMMARS:
            gaps.append({"file": name, "reason": "Java-only offline package. Use the standard package for other files."})
            continue
        try:
            if not path.is_file():
                gaps.append({"file": name, "reason": "deleted, missing or not a regular file"})
                continue
            hashes[name] = digest(path.read_bytes())
        except OSError as error:
            gaps.append({"file": name, "reason": str(error)})
    files = [p.as_posix() for p in selected if p.as_posix() in hashes]
    return {"files": files, "modules": discover(files),
            "sha256": hashes, "diff": digest(patch), "excluded": excluded,
            "gaps": sorted(gaps, key=lambda g: (g["file"], g["reason"]))}, patch


def report_bundle(module):
    from crapper.coverage import CoverageBundle, parse_jacoco_index, parse_lcov

    if not module["report"]:
        return None
    content = Path(module["report"]).read_text(encoding="utf-8-sig")
    if module["stack"] == "java":
        return CoverageBundle(jacoco=parse_jacoco_index(content))
    return CoverageBundle(lcov=parse_lcov(content))


def complexity(modules, root):
    from crapper.analyze import analyze_files
    from crapper.crap import sort_entries
    from crapper.discover import language_of

    rows, unsupported, reports = [], [], []
    for module in modules:
        files = [root / name for name in module["files"]]
        unsupported.extend(name for name in module["files"] if not language_of(name))
        note = module.get("report_note")
        try:
            bundle = report_bundle(module)
        except (OSError, ValueError, ET.ParseError) as exc:
            bundle, note = None, f"Invalid coverage report: {exc}"
        entries = analyze_files(files, root, bundle)
        measured = sum(row.coverage is not None for row in entries)
        if bundle and not measured:
            note = "No matching coverage measurements"
        reports.append({"coverage": module["report"] if measured else None,
                        "measured_methods": measured, "report_note": note})
        rows.extend(entries)
    return {"rows": [asdict(row) for row in sort_entries(rows)],
            "unsupported": unsupported, "reports": reports}


def duplicates(files, root, inputs):
    from dryer.discover import language_of
    from dryer.scan import find_duplicates, scan_files

    selected = set(inputs["files"])
    sources = [root / name for name in inputs["sha256"] if language_of(Path(name))]
    rows, warnings = scan_files(sources, root, 4, 20)
    pairs = [asdict(pair) for pair in find_duplicates(rows, 0.82)
             if pair.left.file in selected or pair.right.file in selected]
    return {"pairs": pairs, "warnings": warnings, "forms": len(rows),
            "unsupported": [p.relative_to(root).as_posix() for p in files if not language_of(p)]}


def mutation_sites(files, root, tests):
    from mutator.crapper_link import ensure_crapper
    from mutator.functions import sites_in_file
    from mutator.sources import is_mutable_source

    crapper = ensure_crapper()
    sites, excluded = [], []
    for path in files:
        name = path.relative_to(root).as_posix()
        if name in tests or not is_mutable_source(path, root, crapper):
            excluded.append(name)
            continue
        source = path.read_bytes().decode("utf-8")
        sites.extend(asdict(site) for site in sites_in_file(source, path, root, name))
    return {"sites": sites, "excluded": excluded}


def ignore_generated(folder, names):
    return [name for name in names
            if name in scan.SKIP or name == ".review" or (Path(folder) / name).is_symlink()]


@contextmanager
def project_copy(root, files, *, work=None):
    """Select files in the real checkout, then run writing tools on private copies."""
    parent = Path(work or gettempdir()).resolve()
    if parent.is_relative_to(root) or parent.is_relative_to(Path.cwd()):
        raise ValueError("Choose a temporary directory outside the project.")
    with TemporaryDirectory(prefix="code-simply-", dir=parent) as tmp:
        copy = Path(tmp) / "project"
        shutil.copytree(root, copy, ignore=ignore_generated)
        targets = []
        for source in files:
            target = copy / source.resolve().relative_to(root)
            if not target.is_file() or target.read_bytes() != source.read_bytes():
                raise ValueError(f"Missing or changed analysis target {source}")
            targets.append(target)
        yield copy, targets


def exercise(sites, root, work, command):
    from mutator.engine import mutate_file
    from mutator.runner import CommandRunner, run_baseline

    outcomes, baselines = {}, {}
    runner = CommandRunner(require_evidence=True)
    names = sorted({site["file"] for site in sites})
    with project_copy(root, [root / name for name in names], work=work) as (copy, targets):
        if not sites:
            _, problem = run_baseline(runner, command, copy)
            if problem:
                raise ValueError(problem)
        for name, path in zip(names, targets):
            result = mutate_file(path, copy, runner=runner,
                                 covered_lines=None, ignore_coverage=True, mutate_all=True,
                                 lines=None, test_command=command, timeout_factor=10,
                                 mutation_warning=50, baselines=baselines, max_workers=1)
            if result.skipped or result.baseline_failed:
                raise ValueError(result.skipped or result.baseline_message or "Baseline failed")
            for site in sites:
                if site["file"] == name:
                    status = result.statuses.get(site["mutation_id"])
                    if status not in ("killed", "survived", "uncovered"):
                        raise ValueError(f"Missing mutation outcome at {name}:{site['line']}")
                    outcomes[(name, site["mutation_id"])] = status
    for site in sites:
        site["outcome"] = outcomes[site["file"], site["mutation_id"]]
    return dict(Counter(s["outcome"] for s in sites))


def verification_plan(modules, cc):
    plans = []
    for index, module in enumerate(modules):
        report = cc["reports"][index] if "reports" in cc else {"coverage": None}
        mode = {"NO_TESTS": "STATIC", "DETECTED": "TEST", "UNKNOWN": "UNKNOWN"}[module["discovery"]]
        plans.append({**{key: module[key] for key in ("path", "stack", "discovery", "reason")},
                      **report, "mode": "FULL" if report["coverage"] else mode,
                      "mutation": "SCAN_ONLY"})
    return plans


def verify(modules, cc, mutations, work, command, reason, gaps):
    plans = verification_plan(modules, cc)
    static = {name for module in modules if module["discovery"] == "NO_TESTS"
              for name in module["files"]}
    all_static = all(plan["mode"] == "STATIC" for plan in plans)
    # An explicit command can identify an external suite in an otherwise test-free project.
    if all_static and command:
        static.clear()
        for plan in plans:
            plan["mode"] = "TEST"
    sites = mutations.get("sites", [])
    selected = [site for site in sites if site["file"] not in static]
    mutations.update(mode="scan", reason=reason)
    tests = "NOT_RUN"
    if command:
        # Never replay a project command on analyzer retry or review resume.
        try:
            counts = exercise(selected, Path.cwd(), work, command)
            tests = "EXECUTED"
            if selected:
                mutations.update(counts=counts, mode="tested" if len(selected) == len(sites) else "mixed")
                exercised = {site["file"] for site in selected}
                for module, plan in zip(modules, plans):
                    if exercised.intersection(module["files"]):
                        plan["mutation"] = "TESTED"
        except Exception as exc:
            message = str(exc)
            tests = next((state for state in ("ZERO_TESTS", "BLOCKED") if f"{state}:" in message), "FAILED")
            gaps.append({"file": "mutator", "reason": message})
    elif all_static:
        tests = "NO_TESTS"
        mutations["reason"] = reason or "No test sources detected in the selected modules"
    elif selected and not reason:
        gaps.append({"file": "mutator", "reason": "Supply --test-command or explain --scan-only."})
    modes = {plan["mode"] for plan in plans}
    return {"mode": next(iter(modes)) if len(modes) == 1 else "MIXED",
            "modules": plans, "tests": tests,
            "mutation": {"scan": "SCAN_ONLY", "tested": "TESTED", "mixed": "MIXED"}[mutations["mode"]],
            "behavior": "REVIEW_WITH_TESTS" if tests == "EXECUTED" else "STATIC_REVIEW_ONLY"}


def measure(inputs, work, limits, test_command, reason, profile="core"):
    root = Path.cwd()
    files = [root / name for name in inputs["files"]]
    gaps = list(inputs["gaps"])
    errors = []

    def run(name, action):
        for attempt in (1, 2):
            try:
                return action()
            except Exception as exc:
                # One analyzer must not suppress the evidence from the others.
                detail = f"{type(exc).__name__}: {exc}"
                errors.append({"tool": name, "attempt": attempt, "error": detail})
                if attempt == 2:
                    gaps.append({"file": name, "reason": detail})
        return {}

    opts = Namespace(paths=files, changed=False, files_from=None, profile=profile, **limits)
    structure = run("scan", lambda: scan.scan(opts))
    gaps.extend(structure.get("gaps", []))
    modules = inputs["modules"]
    cc = run("crapper", lambda: complexity(modules, root))
    dry = run("dryer", lambda: duplicates(files, root, inputs))
    for tool, result in (("crapper", cc), ("dryer", dry)):
        gaps.extend({"file": path, "reason": f"{tool} does not support this file"}
                    for path in result.get("unsupported", []) if Path(path).suffix.lower() != ".vue")
        gaps.extend({"file": tool, "reason": warning} for warning in result.get("warnings", []))

    java = {}
    sources = [name for name in inputs["files"] if Path(name).suffix.lower() == ".java"]
    if sources:
        for tool in review_java.COMMANDS:
            java[tool] = run(tool, lambda: review_java.analyze(tool, sources, work, profile))
            gaps.extend(java[tool].get("gaps", []))

    web = None
    frontend = [name for name in inputs["files"] if Path(name).suffix.lower() in review_web.EXTENSIONS]
    if profile == "core" and frontend:
        web = run("eslint", lambda: review_web.analyze(frontend))
        gaps.extend(web.get("gaps", []))
        if web and any(Path(name).suffix.lower() == ".vue" for name in frontend):
            web["vue_limits"] = "Script metrics only. No Vue coverage, duplicate pairs or mutations."
    tests = {name for module in modules for name in module["tests"]}
    mutations = run("mutator", lambda: mutation_sites(files, root, tests))
    verification = verify(modules, cc, mutations, work, test_command, reason, gaps)
    return {"scan": structure, "crapper": cc, "dryer": dry, "mutator": mutations, "java": java, "web": web,
            "verification": verification, "gaps": gaps, "errors": errors}
