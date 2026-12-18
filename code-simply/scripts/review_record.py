"""Build review assignments and verify evidence against the selected source."""

import json
from pathlib import Path

from check_review import DIMENSIONS
from measure import digest


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(items):
    result = {}
    for key, value in items:
        require(key not in result, f"Duplicate JSON key {key}")
        result[key] = value
    return result


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def write(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False)
        stream.write("\n")


def fingerprint(data):
    return digest(json.dumps(data, sort_keys=True, ensure_ascii=False).encode("utf-8"))


def text(value, field):
    require(isinstance(value, str) and value.strip().lower() not in
            ("", "-", "...", "todo", "pending", "tbd", "n/a", "ok", "clear", "passed", "none"),
            f"Missing {field}")
    return value


def inventory(inputs, metrics):
    units, candidates = {}, {role: {} for role in DIMENSIONS}
    methods = {f["file"]: f["methods"] for f in metrics["scan"].get("files", [])}
    for name in inputs["files"]:
        lines = source_lines(name)
        units[f"U{len(units)+1}"] = {"file": name, "line": 1, "end": max(1, len(lines))}
        for method in methods.get(name, []):
            units[f"U{len(units)+1}"] = {"file": name, **method}

    def add(role, item):
        rows = candidates[role]
        rows[f"C{len(rows)+1}"] = item

    for item in metrics["scan"].get("findings", []):
        check = item["check"]
        if check in ("lines", "parameters", "depth", "try_depth"):
            role = "complexity"
        elif check in ("todo", "qualified_name"):
            role = "readability"
        elif check == "empty_handler":
            role = "test_effectiveness"
        else:
            role = "maintainability"
        for location in item.get("locations", [{}]):
            add(role, {k: v for k, v in item.items() if k != "locations"} | location)
    for pair in metrics["dryer"].get("pairs", []):
        add("maintainability", {"check": "duplicate", **pair})
    for site in metrics["mutator"].get("sites", []):
        if site.get("outcome") != "killed":
            add("test_effectiveness", {"check": "mutation", **site})
    return {"units": units, "candidates": candidates}


def source_lines(name):
    return Path(name).read_bytes().decode("utf-8-sig", errors="replace").splitlines()


def template(index, role, receipt):
    return {"role": role, "receipt": receipt,
            "units": {key: {"status": "PENDING", "line": unit["line"], "quote": "",
                            "evidence": "", "findings": []}
                      for key, unit in index["units"].items()},
            "candidates": {key: {"status": "PENDING", "evidence": "", "findings": []}
                           for key in index["candidates"][role]},
            "findings": {}}


def matching_keys(expected, actual, label):
    require(isinstance(actual, dict), f"Expected an object for {label}")
    missing, extra = expected.keys() - actual.keys(), actual.keys() - expected.keys()
    require(not missing and not extra, f"{label} missing {sorted(missing)}, unexpected {sorted(extra)}")


def validate_result(index, role, receipt, result):
    require(result["role"] == role and result["receipt"] == receipt, f"Wrong receipt for {role}")
    findings = result["findings"]
    require(isinstance(findings, dict), "findings must be an object")
    linked, blocked = set(), []
    sources = {}
    for key, finding in findings.items():
        text(key, "finding ID")
        for field in ("example", "impact", "change", "tradeoff", "verify"):
            text(finding[field], f"{key}.{field}")
        locations = finding["locations"]
        require(isinstance(locations, list) and locations, f"Missing locations for {key}")
        for location in locations:
            unit, line = index["units"][location["unit"]], location["line"]
            require(type(line) is int and unit["line"] <= line <= unit["end"], f"{key} outside unit")
            require(key in result["units"][location["unit"]]["findings"],
                    f"{key} missing from {location['unit']}")
    for label, expected in (("units", index["units"]), ("candidates", index["candidates"][role])):
        rows = result[label]
        matching_keys(expected, rows, label)
        pending = [key for key, row in rows.items() if row.get("status") in (None, "", "PENDING", "IN_PROGRESS")]
        require(not pending, f"{role} unresolved {label} {pending}")
        for key, row in rows.items():
            status = row["status"]
            require(status in ("PASSED", "FINDING", "NOT_APPLICABLE", "BLOCKED"),
                    f"{role} {key} unresolved ({status})")
            text(row["evidence"], f"{key}.evidence or reason")
            refs = row["findings"]
            require(isinstance(refs, list) and bool(refs) == (status == "FINDING")
                    and all(ref in findings for ref in refs), f"Invalid finding links at {key}")
            if status == "BLOCKED":
                blocked.append(f"{role} {key}: {row['evidence']}")
            if label == "units":
                for ref in refs:
                    require(any(loc["unit"] == key for loc in findings[ref]["locations"]),
                            f"{ref} has no location in {key}")
                linked.update(refs)
                if status != "BLOCKED":
                    unit = expected[key]
                    name, line = unit["file"], row["line"]
                    if name not in sources:
                        sources[name] = source_lines(name)
                    lines = sources[name]
                    require(type(line) is int and unit["line"] <= line <= unit["end"],
                            f"{key} outside source range")
                    if any(s.strip() for s in lines[unit["line"]-1:unit["end"]]):
                        quote = row["quote"]
                        require(isinstance(quote, str) and quote.strip() and quote in lines[line-1],
                                f"{key} quote differs from {name}:{line}")
    require(linked == findings.keys(), f"Unlinked findings {sorted(findings.keys()-linked)}")
    return blocked


def summarize(metrics):
    report = metrics["scan"].get("summary", {})
    return {**report, "gaps": len(metrics["gaps"]),
            "complexity": metrics["crapper"].get("rows", []),
            "duplicates": len(metrics["dryer"].get("pairs", [])),
            "mutation_mode": metrics["mutator"]["mode"],
            "scan_only_reason": metrics["mutator"].get("reason"),
            "mutation_sites": len(metrics["mutator"].get("sites", [])),
            "mutation_counts": metrics["mutator"].get("counts")}


def decisions_template(key, results, baseline):
    return {"review": key, "decisions": {
        f"{role}.{ref}": {"decision": "", "reason": ""}
        for role, result in results.items() for ref in result["findings"]},
        "previous": {ref: {"decision": "", "reason": ""} for ref in baseline.get("decisions", {})},
        "verification": {check: {"status": "", "evidence": ""}
                         for check in (("tests", "build", "lint") if baseline else ())}}


def check_decisions(expected, actual):
    require(expected["review"] == actual["review"], "Decisions belong to another review")
    blocked = []
    for section, allowed in (("decisions", ("CONFIRMED", "DISMISSED")),
                             ("previous", ("FIXED", "OPEN", "DISMISSED")),
                             ("verification", ("PASSED", "FAILED", "NOT_APPLICABLE", "BLOCKED"))):
        matching_keys(expected[section], actual[section], section)
        for key, item in actual[section].items():
            verification = section == "verification"
            status = item["status" if verification else "decision"]
            require(status in allowed, f"Missing or invalid decision for {key}")
            text(item["evidence" if verification else "reason"], f"{key} explanation")
            if status in ("BLOCKED", "FAILED"):
                blocked.append(f"{key} {status}: {item['evidence']}")
    return blocked
