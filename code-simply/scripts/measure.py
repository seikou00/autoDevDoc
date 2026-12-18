"""Measure the working tree without leaving reports or mutants in the project."""

from argparse import Namespace
from collections import Counter
from dataclasses import asdict
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

import scan


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], stderr=subprocess.PIPE)


def changes(base):
    if git("rev-parse", "--show-prefix").strip():
        raise ValueError("Start the review at the Git project root.")
    if base:
        base = git("rev-parse", "--verify", "--end-of-options", base + "^{commit}").decode().strip()
        diffs = [[base]]
    else:
        diffs = [["--cached"], []]
    names = set(git("ls-files", "--others", "--exclude-standard", "-z").split(b"\0"))
    patches = []
    for args in diffs:
        cmd = ["diff", "--no-ext-diff", "--no-textconv", "--no-renames", *args]
        names.update(git(*cmd, "--name-only", "-z", "--").split(b"\0"))
        patches.append(git(*cmd, "--"))
    return sorted(os.fsdecode(name) for name in names if name), b"\n".join(patches)


def collect(paths, gaps):
    options = Namespace(paths=list(map(Path, paths)), files_from=None, changed=False)
    return scan.collect(options, gaps)


def snapshot(scope):
    paths, patch = scope["paths"], b""
    if not paths:
        paths, patch = changes(scope["base"])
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
        try:
            if not path.is_file():
                gaps.append({"file": name, "reason": "deleted, missing or not a regular file"})
                continue
            hashes[name] = digest(path.read_bytes())
        except OSError as error:
            gaps.append({"file": name, "reason": str(error)})
    return {"files": [p.as_posix() for p in selected if p.as_posix() in hashes],
            "sha256": hashes, "diff": digest(patch), "excluded": excluded,
            "gaps": sorted(gaps, key=lambda g: (g["file"], g["reason"]))}, patch


def complexity(files, root):
    from crapper.analyze import analyze_files
    from crapper.discover import language_of

    return {"rows": [asdict(row) for row in analyze_files(files, root, None)],
            "unsupported": [p.relative_to(root).as_posix() for p in files if not language_of(p)]}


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


def mutation_sites(files, root):
    from mutator.crapper_link import ensure_crapper
    from mutator.functions import sites_in_file
    from mutator.sources import is_mutable_source

    crapper = ensure_crapper()
    sites, excluded = [], []
    for path in files:
        name = path.relative_to(root).as_posix()
        if not is_mutable_source(path, root, crapper):
            excluded.append(name)
            continue
        source = path.read_bytes().decode("utf-8")
        sites.extend(asdict(site) for site in sites_in_file(source, path, root, name))
    return {"sites": sites, "excluded": excluded}


def ignore_generated(folder, names):
    return [name for name in names if name in scan.SKIP or (Path(folder) / name).is_symlink()]


def exercise(sites, root, work, command):
    from mutator.engine import mutate_file
    from mutator.runner import CommandRunner

    outcomes, baselines = {}, {}
    with TemporaryDirectory(dir=work) as tmp:
        copy = Path(tmp) / "project"
        shutil.copytree(root, copy, ignore=ignore_generated)
        for name in sorted({s["file"] for s in sites}):
            path = copy / name
            if not path.is_file() or path.read_bytes() != (root / name).read_bytes():
                raise ValueError(f"Missing or changed mutation target {name}")
            result = mutate_file(path, copy, runner=CommandRunner(verbose=False),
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


def measure(inputs, work, limits, test_command, reason):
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

    opts = Namespace(paths=files, changed=False, files_from=None, **limits)
    structure = run("scan", lambda: scan.scan(opts))
    gaps.extend(structure.get("gaps", []))
    cc = run("crapper", lambda: complexity(files, root))
    dry = run("dryer", lambda: duplicates(files, root, inputs))
    for tool, result in (("crapper", cc), ("dryer", dry)):
        gaps.extend({"file": path, "reason": f"{tool} does not support this file"}
                    for path in result.get("unsupported", []))
        gaps.extend({"file": tool, "reason": warning} for warning in result.get("warnings", []))

    mutations = run("mutator", lambda: mutation_sites(files, root))
    sites = mutations.get("sites", [])
    mutations["mode"] = "scan"
    mutations["reason"] = reason
    if test_command and sites:
        # Never replay an arbitrary project test command on retry or resume.
        try:
            mutations["counts"] = exercise(sites, root, work, test_command)
            mutations["mode"] = "tested"
        except Exception as exc:
            gaps.append({"file": "mutator", "reason": str(exc)})
    elif sites and not reason:
        gaps.append({"file": "mutator", "reason": "Supply --test-command or explain --scan-only."})
    return {"scan": structure, "crapper": cc, "dryer": dry, "mutator": mutations,
            "gaps": gaps, "errors": errors}
