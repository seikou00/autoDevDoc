"""Small role-specific views and resumable replies over the canonical review index."""

from collections import defaultdict
import json
from pathlib import Path
import time

import review_web
from measure import digest
from review_record import (DIMENSIONS, fingerprint, read, require, source_lines,
                           validate_result)

# Count work requiring separate judgments separately from compact duplicate links.
UNIT_LIMIT = 32
CANDIDATE_LIMIT = 48
PAIR_LIMIT = 512
TARGET_BYTES = 24 * 1024


def encode(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def context(role, plan, metrics, previous):
    verification = metrics["verification"]
    view = {"role": role, "limits": plan["limits"], "gaps": metrics["gaps"],
            "errors": metrics["errors"], "verification": {k: v for k, v in verification.items()
                                                          if k != "modules"}}
    if role == "test_effectiveness":
        if metrics.get("web") is not None:
            view["web_checks"] = review_web.summary(metrics)
        view["verification"] = verification
        view["modules"] = [{k: v for k, v in module.items() if k != "evidence"}
                           for module in plan["inputs"]["modules"]]
        view["mutation"] = {k: v for k, v in metrics["mutator"].items() if k != "sites"}
    if role in ("complexity", "test_effectiveness"):
        view["coverage_reports"] = metrics["crapper"].get("reports", [])
    if previous:
        view["prior_findings"] = previous["reviews"][role]["findings"]
    return view


def group_pairs(pairs):
    """Factor out repeated spans, retaining the exact scored edges, including non-cliques."""
    spans, ids, groups = {}, {}, {}
    by_anchor = {}

    def intern(span, nodes):
        key = (span["file"], span["start_line"], span["end_line"], nodes)
        if key not in ids:
            tag = f"S{len(ids)+1}"
            ids[key] = tag
            spans[tag] = dict(span, nodes=nodes)
        return ids[key]

    for key, row in pairs:
        left = intern(row["left"], row["left_nodes"])
        right = intern(row["right"], row["right_nodes"])
        anchor = (left, row["language"], row["score"])
        if anchor not in by_anchor:
            tag = f"G{len(groups)+1}"
            by_anchor[anchor] = tag
            groups[tag] = {"left": left, "language": row["language"], "score": row["score"], "links": {}}
        groups[by_anchor[anchor]]["links"][key] = right
    return {"spans": spans, "duplicates": groups}


def owner_map(units, candidates):
    """Place ordinary signals near the narrowest enclosing method, including nested methods."""
    by_file = defaultdict(list)
    for key, unit in units.items():
        by_file[unit["file"]].append(key)
    attached = defaultdict(list)
    for key, row in candidates.items():
        if row["check"] == "duplicate":
            continue
        line = row.get("line", 1)
        keys = by_file[row["file"]]
        owner = min((k for k in keys if units[k]["line"] <= line <= units[k]["end"]),
                    key=lambda k: ("name" not in units[k], units[k]["end"]-units[k]["line"]),
                    default=keys[0])
        attached[owner].append((key, row))
    return attached


def measurements(units, role, metrics):
    """Put unambiguous measurements by the method. Keep overloads at file level."""
    info = defaultdict(list)
    if role not in ("complexity", "test_effectiveness"):
        return info
    files, methods = {}, defaultdict(list)
    for key, unit in units.items():
        if "name" in unit:
            methods[unit["file"], unit["name"].split(".")[-1]].append(key)
        else:
            files[unit["file"]] = key
    rows = list(metrics["crapper"].get("rows", []))
    if role == "test_effectiveness":
        rows.extend(site for site in metrics["mutator"].get("sites", []) if site.get("outcome") == "killed")
    for row in rows:
        name = row.get("path") or row["file"]
        matches = methods[name, row["name"]]
        owner = matches[0] if len(matches) == 1 else files[name]
        # Core methods already carry a structural CC. Keep the raw coverage tool
        # entry in metrics.json, and only send it when it adds coverage evidence.
        if "cyclomatic" in units[owner] and "crap" in row and row.get("coverage") is None:
            continue
        info[owner].append(row)
    return info


def packets(index, role, metrics, limit=UNIT_LIMIT):
    units = index["units"]
    candidates = index["candidates"][role]
    attached = owner_map(units, candidates)
    info = measurements(units, role, metrics)

    def events():
        for key, unit in units.items():
            if role != "complexity" and "cyclomatic" in unit:
                unit = {k: unit[k] for k in ("file", "name", "line", "column", "end")}
            elif role != "complexity":
                unit = {k: v for k, v in unit.items() if not k.endswith("_path")}
            if key in info:
                unit = dict(unit, measurements=info[key])
            yield "units", key, unit
            for cid, row in attached[key]:
                yield "candidates", cid, row

    packet, size = {}, 0
    for kind, key, row in events():
        cost = len(encode(row)) + 12
        bound = limit if kind == "units" else CANDIDATE_LIMIT
        if packet and (size + cost > TARGET_BYTES or len(packet[kind]) >= bound):
            yield packet
            packet, size = {}, 0
        if not packet:
            packet = {"units": {}, "candidates": {}, "individual": []}
        packet[kind][key] = row
        if kind == "units" and (role == "test_effectiveness" or attached[key] or
                                "name" not in row or units[key].get("try_depth") or units[key].get("depth", 0) >= 3):
            packet["individual"].append(key)
        size += cost
    if packet:
        yield packet

    # Bound sparse pairs too. A page with hundreds of different spans can be
    # much larger than the same number of edges in a dense cluster.
    pairs = [(k, v) for k, v in candidates.items() if v["check"] == "duplicate"]
    offset = 0
    while offset < len(pairs):
        count = min(PAIR_LIMIT, len(pairs) - offset)
        group = group_pairs(pairs[offset:offset+count])
        while count > 1 and len(encode(group)) > TARGET_BYTES:
            count //= 2
            group = group_pairs(pairs[offset:offset+count])
        yield {"units": {}, "candidates": {}, **group}
        offset += count


def candidate_ids(packet):
    ids = list(packet["candidates"])
    for group in packet.get("duplicates", {}).values():
        ids.extend(group["links"])
    return ids


def put_view(path, data):
    content = encode(data)
    path.write_bytes(content)
    return {"sha256": digest(content), "bytes": len(content)}


def prepare(work, plan, index, metrics, previous):
    result = {}
    for role in DIMENSIONS:
        folder = work / "batches" / role
        folder.mkdir(parents=True)
        shared = put_view(folder / "context.json", context(role, plan, metrics, previous))
        parts = []
        for number, packet in enumerate(packets(index, role, metrics), 1):
            packet["batch"] = number
            part = put_view(folder / f"{number}.json", packet)
            parts.append(dict(part, units=len(packet["units"]), candidates=len(candidate_ids(packet))))
        result[role] = {"context": shared, "parts": parts}
    return result


def load_view(path, meta):
    content = path.read_bytes()
    require(digest(content) == meta["sha256"], f"Modified {path.name}. Start a fresh review.")
    return json.loads(content)


def expand(packet, reply, role, receipt):
    """Only explicit assignments produce rows. The reviewer selects every source line."""
    require(reply["receipt"] == receipt and type(reply["batch"]) is int and
            reply["batch"] == packet["batch"], "Wrong receipt or batch")
    require(isinstance(reply.get("groups", []), list), "Expected an array of groups")
    require(not set(reply) - {"receipt", "batch", "passed", "groups", "rows", "findings"},
            "Unknown batch reply field")
    units, candidates, sources = {}, {}, {}
    ids = dict.fromkeys(candidate_ids(packet))
    aliases = packet.get("duplicates", {})

    def add(key, row):
        require(key not in units and key not in candidates, f"Repeated row {key}")
        if key in ids:
            candidates[key] = row
            return
        require(key in packet["units"], f"Unknown row {key}")
        unit = packet["units"][key]
        if row["status"] != "BLOCKED":
            line, name = row["line"], unit["file"]
            require(type(line) is int and unit["line"] <= line <= unit["end"], f"{key} outside source range")
            if name not in sources:
                sources[name] = source_lines(name)
            if "quote" not in row:
                row["quote"] = sources[name][line-1].strip() if sources[name] else ""
        units[key] = row

    def passed(key, evidence, line=None):
        item = {"status": "PASSED", "evidence": evidence, "findings": []}
        if line is not None:
            item["line"] = line
        add(key, item)

    for key, value in reply.get("passed", {}).items():
        if key in aliases:
            for cid in aliases[key]["links"]:
                passed(cid, value)
        elif key in packet["units"]:
            require(isinstance(value, list) and len(value) == 2, f"Expected [line,evidence] for {key}")
            passed(key, value[1], value[0])
        else:
            passed(key, value)
    for group in reply.get("groups", []):
        require(set(group) in ({"units", "evidence"}, {"candidates", "evidence"}), "Invalid group")
        if "units" in group:
            members = group["units"]
            require(isinstance(members, dict) and len(members) >= 2, "Expected grouped methods")
            require(not set(members).intersection(packet["individual"]), "Individual evidence required")
            require(len({packet["units"][k]["file"] for k in members}) == 1, "Group methods within one file")
            for key, line in members.items():
                passed(key, group["evidence"], line)
        else:
            keys = group["candidates"]
            require(isinstance(keys, list) and len(keys) >= 2, "Expected candidate IDs")
            signals = [packet["candidates"][k] for k in keys]
            require(all(s["check"] in ("magic_number", "repeated_string") and
                        (s["check"], s["value"]) == (signals[0]["check"], signals[0]["value"])
                        for s in signals), "Separate different or high-risk candidates")
            for key in keys:
                passed(key, group["evidence"])
    for key, row in reply.get("rows", {}).items():
        if key in aliases:
            for cid in aliases[key]["links"]:
                add(cid, dict(row))
        else:
            add(key, dict(row))
    result = dict(role=role, receipt=receipt, units=units, candidates=candidates,
                  findings=reply.get("findings", {}))
    subset = {"units": packet["units"], "candidates": {role: ids}}
    validate_result(subset, role, receipt, result, partial=True)
    return result


class ReviewBatches:
    def __init__(self, work, plan, role):
        self.role = role
        self.folder = work / "batches" / role
        self.meta = plan["batches"][role]
        self.parts = self.meta["parts"]
        self.numbers = range(1, len(self.parts) + 1)
        self.context = self.folder / "context.json"
        self.inputs = plan["inputs"]

    def saved(self, n):
        return self.folder / f"{n}.saved.json"

    def reply(self, n):
        return self.folder / f"{n}.reply.json"

    def pending(self):
        return [n for n in self.numbers if not self.saved(n).exists()]

    def next_task(self, receipt, number):
        load_view(self.context, self.meta["context"])
        path = self.folder / f"{number}.json"
        load_view(path, self.parts[number-1])
        return {"batch": number, "total": len(self.parts), "context": str(self.context),
                "input": str(path), "reply": str(self.reply(number)), "receipt": receipt}

    def checkpoint(self, receipt, number):
        begin = time.perf_counter()
        require(number in self.numbers, "Unknown batch")
        if self.saved(number).exists():
            self.load_saved(number, receipt)
        part = self.parts[number-1]
        packet = load_view(self.folder / f"{number}.json", part)
        load_view(self.context, self.meta["context"])
        paths = {u["file"] for u in packet["units"].values()}
        paths.update(row["file"] for row in packet["candidates"].values())
        paths.update(span["file"] for span in packet.get("spans", {}).values())
        for name in paths:
            require(digest(Path(name).read_bytes()) == self.inputs["sha256"][name],
                    f"Changed {name}. Start a fresh review.")
        reply = read(self.reply(number))
        result = expand(packet, reply, self.role, receipt)
        data = {"result": result, "number": number, "input": part["sha256"],
                "at": time.time(), "seconds": round(time.perf_counter() - begin, 3),
                "reply_bytes": self.reply(number).stat().st_size}
        return {"data": data, "sha256": fingerprint(data)}

    def load_saved(self, n, receipt):
        record = read(self.saved(n))
        data = record["data"]
        part = data["result"]
        require(record["sha256"] == fingerprint(data) and data["number"] == n and
                data["input"] == self.parts[n-1]["sha256"] and
                part["role"] == self.role and part["receipt"] == receipt,
                f"Modified or stale checkpoint {n}")
        return data

    def merge(self, receipt):
        load_view(self.context, self.meta["context"])
        result = dict(role=self.role, receipt=receipt, units={}, candidates={}, findings={})
        for n in self.numbers:
            load_view(self.folder / f"{n}.json", self.parts[n-1])
            part = self.load_saved(n, receipt)["result"]
            for label in ("units", "candidates", "findings"):
                repeated = result[label].keys() & part[label].keys()
                require(not repeated, f"Duplicate {label} in batch {n}: {sorted(repeated)[:5]}")
                result[label].update(part[label])
        return result

    def progress(self, entry, receipt, brief):
        pending = self.pending()
        complete = set(self.numbers) - set(pending)
        saved = [self.load_saved(n, receipt) for n in complete]
        stats = {"total": len(self.parts), "saved": len(saved),
                 "input_bytes": self.meta["context"]["bytes"] + sum(p["bytes"] for p in self.parts),
                 "reply_bytes": sum(item["reply_bytes"] for item in saved),
                 "checkpoint_seconds": round(sum(item["seconds"] for item in saved), 3)}
        if saved:
            stats["last_checkpoint"] = max(item["at"] for item in saved)
        entry["batches"] = stats
        if "missing_units" not in entry:
            entry["stage"] = "SUBMITTED"
            return
        if pending:
            entry["stage"] = "REVIEWING"
            stats["next"] = pending[0]
        else:
            merged_at = entry.get("timing", {}).get("merged", {}).get("at", 0)
            entry["stage"] = ("AWAITING_SUBMIT" if merged_at >= stats["last_checkpoint"]
                              else "CHECK_MERGE")
        if brief:
            for field in ("units", "candidates"):
                entry["missing_" + field] = sum(self.parts[n-1][field] for n in pending)
        else:
            views = [load_view(self.folder / f"{n}.json", self.parts[n-1]) for n in pending]
            entry["missing_units"] = [k for view in views for k in view["units"]]
            entry["missing_candidates"] = [k for view in views for k in candidate_ids(view)]
