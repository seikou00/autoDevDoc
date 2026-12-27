"""Build review assignments and verify evidence against the selected source."""

import json
from pathlib import Path

from check_review import DIMENSIONS
from measure import digest
import review_java
import review_web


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


def java_role(rule):
    if rule in ("UnusedImports", "UnusedLocalVariable", "RedundantImport", "UnusedAssignment",
                "AvoidDoubleBraceInitialization", "AvoidRethrowingException"):
        return "maintainability"
    if rule in ("NeedBraces", "OneStatementPerLine", "MultipleVariableDeclarations",
                "SimplifyBooleanExpression", "SimplifyBooleanReturn"):
        return "readability"
    return "test_effectiveness"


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
        if check in ("complexity", "lines", "parameters", "depth", "try_depth"):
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
    # Attach independent confirmation to the existing row without removing its ID.
    overlap = {"UnusedImports": "unused_import", "EmptyCatchBlock": "empty_handler"}
    existing = {(row["check"], row["file"], row["line"]): row
                for rows in candidates.values() for row in rows.values() if row["check"] in overlap.values()}
    for tool, result in metrics.get("java", {}).items():
        for finding in result.get("findings", []):
            rule = finding["rule"]
            row = existing.pop((overlap.get(rule), finding["file"], finding["line"]), None)
            if row is not None:
                row["confirmation"] = {"tool": tool, **finding}
            else:
                role = "complexity" if tool == "checkstyle" and finding["level"] == "Review" else java_role(rule)
                add(role, {"check": tool, **finding})
    for finding in (metrics.get("web") or {}).get("findings", []):
        role = "maintainability" if finding["rule"] == "no-unused-vars" else "test_effectiveness"
        add(finding.get("role", role), {"check": "eslint", **finding})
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


def citation(row, ref):
    if "citations" in row:
        return row["citations"][ref]
    require(len(row["findings"]) == 1, "Provide a separate citation for each finding on this document")
    return row


def validate_knowledge(candidates, result):
    cited = set()
    for key, doc in candidates.items():
        row = result["candidates"][key]
        require(row["source"] == doc["source"] and row["document"] == doc["document"],
                f"Changed knowledge source for {key}")
        if row["status"] != "FINDING":
            continue
        lines = doc["text"].splitlines()
        if "citations" in row:
            matching_keys(dict.fromkeys(row["findings"]), row["citations"], f"citations for {key}")
        for ref in row["findings"]:
            evidence = citation(row, ref)
            line, quote = evidence.get("line"), evidence.get("quote")
            require(type(line) is int and doc["line"] <= line <= doc["end"],
                    f"{key} outside knowledge range")
            require(isinstance(quote, str) and quote.strip() and quote in lines[line-doc["line"]],
                    f"{key} quote differs from {doc['source']}:{line}")
        cited.update(row["findings"])
    require(cited == result["findings"].keys(), "Each compliance finding needs a knowledge citation")
    require(any(r["status"] != "NOT_APPLICABLE" for r in result["units"].values()),
            "Trace the assigned changes even if every document is out of scope")


def validate_result(index, role, receipt, result, *, partial=False):
    """A checkpoint can refer to another batch. Merge and submit always check all links."""
    require(result["role"] == role and result["receipt"] == receipt, f"Wrong receipt for {role}")
    findings = result["findings"]
    require(isinstance(findings, dict), "findings must be an object")
    linked, blocked = set(), []
    sources = {}
    for key, finding in findings.items():
        text(key, "finding ID")
        require(finding.get("level", "Review") in ("Error", "Warning", "Review"), f"Invalid level for {key}")
        for field in ("example", "impact", "change", "tradeoff", "verify"):
            text(finding[field], f"{key}.{field}")
        locations = finding["locations"]
        require(isinstance(locations, list) and locations, f"Missing locations for {key}")
        for location in locations:
            if partial and location["unit"] not in index["units"]:
                continue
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
                    and all(isinstance(ref, str) and (partial or ref in findings) for ref in refs),
                    f"Invalid finding links at {key}")
            if status == "BLOCKED":
                blocked.append(f"{role} {key}: {row['evidence']}")
            if label == "units":
                for ref in refs:
                    if partial and ref not in findings:
                        continue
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
    if role not in DIMENSIONS:
        validate_knowledge(index["candidates"][role], result)
    if partial:
        return blocked
    require(linked == findings.keys(), f"Unlinked findings {sorted(findings.keys()-linked)}")
    if role == "test_effectiveness":
        behavior = [result["units"][key] for key, unit in index["units"].items() if "name" in unit]
        behavior.extend(result["candidates"].values())
        require(not behavior or any(row["status"] != "NOT_APPLICABLE" for row in behavior),
                "Trace behavior and regression risk even when automated tests are absent.")
    return blocked


def decision_findings(index, results):
    """Expose every decision and its source locations without repeating the row ledger."""
    findings = {}
    for role, result in results.items():
        for ref, finding in result["findings"].items():
            item = {k: finding[k] for k in ("example", "impact", "change", "tradeoff", "verify")}
            item["level"] = finding.get("level", "Review")
            item["locations"] = [
                {"file": index["units"][loc["unit"]]["file"], "unit": loc["unit"], "line": loc["line"]}
                for loc in finding["locations"]
            ]
            findings[f"{role}.{ref}"] = item
        for key, row in result["candidates"].items():
            for ref in row["findings"]:
                findings[f"{role}.{ref}"].setdefault("candidates", []).append(key)
                if role not in DIMENSIONS:
                    evidence = citation(row, ref)
                    findings[f"{role}.{ref}"].setdefault("citations", []).append(
                        {"source": row["source"], "line": evidence["line"], "quote": evidence["quote"]})
    return findings


def selected_evidence(results, role, *ids):
    """Read only validated rows, including passed checks with no finding."""
    require(role in DIMENSIONS or role in results, f"Unknown review role: {role}")
    require(role in results, f"No accepted result for {role}.")
    result = results[role]
    rows = {**result["units"], **result["candidates"]}
    missing = set(ids) - rows.keys()
    require(not missing, f"Unknown rows for {role}: {sorted(missing)}")
    return {key: rows[key] for key in ids} if ids else rows


def summarize(metrics):
    report = metrics["scan"].get("summary", {})
    return {**report, "gaps": len(metrics["gaps"]), "java_checks": review_java.summary(metrics),
            "web_checks": review_web.summary(metrics),
            "verification": metrics["verification"],
            "complexity": metrics["crapper"].get("rows", []),
            "duplicates": len(metrics["dryer"].get("pairs", [])),
            "mutation_mode": metrics["mutator"]["mode"],
            "scan_only_reason": metrics["mutator"].get("reason"),
            "mutation_sites": len(metrics["mutator"].get("sites", [])),
            "mutation_counts": metrics["mutator"].get("counts")}


def decisions_template(key, results, baseline, verification):
    checks = {check: {"status": "", "evidence": ""}
              for check in (("tests", "build", "lint") if baseline else ())}
    if baseline and verification["tests"] == "NO_TESTS":
        checks["tests"] = {"status": "NOT_APPLICABLE",
                           "evidence": "No test sources detected. Behavior reviewed statically only."}
    decisions = {f"{role}.{ref}": {"decision": "", "reason": ""}
                 for role, result in results.items() for ref in result["findings"]}
    return {"review": key, "decisions": decisions,
            "previous": {ref: {"decision": "", "reason": ""} for ref in baseline.get("decisions", {})},
            "verification": checks}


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
            if verification and key == "tests" and expected[section][key]["status"] == "NOT_APPLICABLE":
                require(status != "PASSED", "No tests detected. Do not mark unexecuted tests as passed.")
            text(item["evidence" if verification else "reason"], f"{key} explanation")
            if status in ("BLOCKED", "FAILED"):
                blocked.append(f"{key} {status}: {item['evidence']}")
    return blocked
