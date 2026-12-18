"""Create or verify a private review record against a structural scan."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

DIMENSIONS = ("complexity", "maintainability", "readability", "test_effectiveness")


def template(data):
    report = json.loads(data)
    units = {}
    for entry in report["files"]:
        path = entry["file"]
        units[path] = dict.fromkeys(DIMENSIONS, "")
        for method in entry["methods"]:
            key = f"{path}:{method['line']}:{method['column']} {method['name']}"
            units[key] = dict.fromkeys(DIMENSIONS, "")
    candidates = {}
    for i, item in enumerate(report["findings"], 1):
        location = item["locations"][0] if "locations" in item else item
        key = f"{i} {item['check']} {location['file']}:{location['line']}"
        candidates[key] = ""
    gaps = {f"{i} {gap['file']} {gap['reason']}": "" for i, gap in enumerate(report["gaps"], 1)}
    return {"scan_sha256": hashlib.sha256(data).hexdigest(), "units": units,
            "candidates": candidates, "gaps": gaps}


def missing(expected, actual):
    if actual.get("scan_sha256") != expected["scan_sha256"]:
        yield "The record belongs to a different scan."
    if not expected["units"]:
        yield "No files were measured."
    for unit in expected["units"]:
        row = actual.get("units", {}).get(unit, {})
        for dimension in DIMENSIONS:
            result = row.get(dimension, "").strip()
            if result == "clear" or result.startswith(("finding ", "outside ")):
                continue
            yield f"{unit} [{dimension}] {result or 'unchecked'}"
    for section, prefixes in (("candidates", ("finding ", "dismissed ", "outside ")),
                              ("gaps", ("checked ", "outside "))):
        for key in expected[section]:
            result = actual.get(section, {}).get(key, "").strip()
            if not result.startswith(prefixes):
                yield f"{key} [{section}] {result or 'unchecked'}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scan", type=Path)
    parser.add_argument("record", type=Path)
    parser.add_argument("--init", action="store_true", help="Create a blank record without overwriting work")
    args = parser.parse_args()
    try:
        expected = template(args.scan.read_bytes())
        if args.init:
            with args.record.open("x", encoding="utf-8") as stream:
                json.dump(expected, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
            return 0
        actual = json.loads(args.record.read_text(encoding="utf-8-sig"))
        gaps = list(missing(expected, actual))
    except (OSError, ValueError, KeyError, AttributeError, TypeError) as error:
        print(f"Invalid scan or record: {error}", file=sys.stderr)
        return 2
    print(json.dumps({"units": len(expected["units"]), "candidates": len(expected["candidates"]),
                      "unresolved": gaps}, ensure_ascii=True, indent=2))
    return int(bool(gaps))


if __name__ == "__main__":
    raise SystemExit(main())
