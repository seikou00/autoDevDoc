"""Plan isolated, scoped reviews of immutable source documents. No inference or retrieval."""

from collections import defaultdict
from pathlib import Path
import re

from measure import digest
from review_batches import encode, load_view, put_view
from review_record import read, require, source_lines, text

ROLE = "constraint_compliance"
DEFAULT_BUDGET = 24 * 1024  # UTF-8 bytes of input JSON, excluding fixed host overhead
MAX_TASKS = 64


def load_index(path):
    data = read(path)
    require(data["schema"] == "code-simply.knowledge.v1", "Unsupported knowledge index version")
    for key in ("units", "documents", "gaps"):
        require(isinstance(data[key], list), f"Invalid knowledge {key}")
    ids = set()
    for unit in data["units"]:
        ids.add(text(unit["id"], "deploy unit ID"))
        require(isinstance(unit["root"], str), "Invalid unit root")
    seen = set()
    for doc in data["documents"]:
        source = text(doc["source"], "document source")
        body = doc["text"]
        require(isinstance(body, str) and body.strip(), f"Empty document: {source}")
        require(digest(body.encode("utf-8")) == doc["sha256"], f"Changed knowledge: {source}")
        version = (source, doc["sha256"])
        require(version not in seen, f"Duplicate knowledge source and version: {source}")
        seen.add(version)
        require(isinstance(doc["units"], list) and set(doc["units"]) <= ids,
                f"Invalid unit binding: {source}")
    for gap in data["gaps"]:
        require(gap["unit"] is None or gap["unit"] in ids, "Unknown unit in knowledge gap")
        text(gap["reason"], "knowledge gap")
    return data


def scoped_files(index, bindings, gaps):
    """Unknown paths get all possible documents and an explicit coverage gap."""
    roots = [(unit["id"], Path(unit["root"]).resolve() if Path(unit["root"]).is_absolute() else None)
             for unit in bindings]
    # Git collection uses --no-renames. Keep the old unit's rules for a move
    # across roots, without pretending that a deleted file has a live location.
    removed = [Path(g["file"]).resolve() for g in gaps
               if g["reason"] == "deleted, missing or not a regular file"]
    old_units = {uid for uid, root in roots if root and any(p.is_relative_to(root) for p in removed)}
    groups = defaultdict(dict)
    for key, row in index["units"].items():
        if "name" in row:
            continue
        path = Path(row["file"]).resolve()
        matches = {uid for uid, root in roots if root and path.is_relative_to(root)}
        if roots and not matches:
            gaps.append({"file": row["file"], "reason": "No unit mapping. Reviewing all selected units."})
            matches.update(uid for uid, _ in roots)
        elif len(matches) > 1:
            roots_used = {root for uid, root in roots if uid in matches and root and path.is_relative_to(root)}
            if len(roots_used) > 1:
                gaps.append({"file": row["file"], "reason": "Overlapping component roots. Check unit scope."})
        matches.update(uid for uid, root in roots if root is None)
        matches.update(old_units)
        groups[tuple(sorted(matches))][key] = row
    return groups


def diff_sections(patch):
    """Only use unambiguous, single Git patches. Otherwise show the current source."""
    by_file = defaultdict(list)
    for section in re.split(r"(?m)^diff --git ", patch.decode("utf-8", errors="replace"))[1:]:
        header = section.partition("\n@@ ")[0]
        match = re.search(r"(?m)^\+\+\+ b/([^\n\t]+)", header)
        if match and "\n@@ " in section:
            by_file[match[1]].append("diff --git " + section)
    return {name: sections[0] for name, sections in by_file.items() if len(sections) == 1}


def slices(body, limit, *, markdown):
    """Split at a heading, then a paragraph, then a line. Never split a fenced block/table."""
    lines = body.splitlines(keepends=True)
    start = 0
    size = 0
    fence = None
    headings = []
    prefix = []
    boundaries = []
    for i, line in enumerate(lines):
        heading = re.match(r"^ {0,3}(#{1,6})\s+(.+)", line) if markdown and not fence else None
        if markdown and i and not fence and not (line.count("|") >= 2 and lines[i-1].count("|") >= 2):
            priority = 3 if heading else 2 if not lines[i-1].strip() else 1
            boundaries.append((priority, i, list(headings), size))
        elif not markdown and i:
            boundaries.append((2 if not lines[i-1].strip() else 1, i, [], size))
        if heading:
            depth = len(heading[1])
            headings = [h for h in headings if h[0] < depth] + [(depth, line.strip())]
        if markdown:
            marker = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
            if marker and not fence:
                fence = marker[1]
            elif fence and line.strip().startswith(fence) and not line.strip().strip(fence[0]):
                fence = None
        size += len(encode(line)) - 2
        while size > limit and boundaries:
            _, end, next_prefix, used = max(boundaries, key=lambda b: (b[0], b[1]))
            yield start + 1, end, "".join(lines[start:end]), [h[1] for h in prefix]
            start, prefix = end, next_prefix
            size -= used
            boundaries = [(p, j, h, n-used) for p, j, h, n in boundaries if j > end]
    if start < len(lines):
        yield start + 1, len(lines), "".join(lines[start:]), [h[1] for h in prefix]


def code_item(unit, patches):
    path = unit["file"]
    if path in patches:
        return dict(unit, diff=patches[path])
    return dict(unit, code="\n".join(source_lines(path)))


def code_groups(files, patches, limit, gaps):
    """Keep files together where possible. Large files use disjoint source ranges."""
    group, size = {}, 0
    for uid, unit in files.items():
        path = unit["file"]
        row = code_item(unit, patches)
        cost = len(encode({uid: row})) + len(encode(uid)) + 1
        if group and size + cost > limit:
            yield group
            group, size = {}, 0
        if cost <= limit:
            group[uid] = row
            size += cost
            continue
        lines = row["code"] if "code" in row else "\n".join(source_lines(path))
        for start, end, part, _ in slices(lines or "\n", limit - 256, markdown=False):
            cut = dict(unit, line=start, end=end, code=part)
            if len(encode({uid: cut})) <= limit:
                yield {uid: cut}
            else:
                gaps.append({"file": path, "reason": f"Code exceeds budget at lines {start}-{end}"})
    if group:
        yield group


def doc_item(key, doc):
    return {"source": doc["source"], "units": doc["units"], "document": key,
            "line": 1, "end": len(doc["text"].splitlines()), "text": doc["text"]}


def doc_parts(docs, limit, gaps):
    for key, doc in docs.items():
        body = doc["text"]
        row = doc_item(key, doc)
        if len(encode(row)) <= limit:
            yield row
            continue
        overhead = len(encode({**row, "text": ""})) + 64
        for start, end, part, titles in slices(body, max(1, limit-overhead), markdown=True):
            item = dict(row, line=start, end=end, text=part, headings=titles)
            if len(encode(item)) <= limit:
                yield item
            else:
                gaps.append({"file": doc["source"], "reason": f"Knowledge exceeds budget at lines {start}-{end}"})


def pack(scope, files, docs, patches, budget, gaps):
    base = {"batch": 1, "scope": list(scope), "units": {}, "candidates": {}, "individual": []}
    if budget <= len(encode(base)):
        gaps.append({"file": str(scope), "reason": "No usable input budget for this scope"})
        return
    # Measure the actual serialized one-shot request first. A split can otherwise
    # repeat a large diff even when the entire review would fit.
    if sum(len(doc["text"]) for doc in docs.values()) < budget:
        whole = dict(base, units={}, individual=list(files),
                     candidates={f"K{n}": doc_item(k, doc) for n, (k, doc) in enumerate(docs.items(), 1)})
        size = len(encode(whole))
        for key, unit in files.items():
            row = code_item(unit, patches)
            size += len(encode(row))
            if size > budget:
                break
            whole["units"][key] = row
        if len(whole["units"]) == len(files) and len(encode(whole)) <= budget:
            yield whole
            return
    # Reserve enough for a whole small knowledge set. If both sides are large,
    # keep at least half the available space for knowledge.
    available = budget - len(encode(base))
    doc_size = sum(len(encode(doc)) + 80 for doc in docs.values())
    code_limit = available - min(doc_size, available // 2) - 64
    if code_limit < 512:
        gaps.append({"file": str(scope), "reason": "No usable input budget for this scope"})
        return
    for group in code_groups(files, patches, code_limit, gaps):
        packet = dict(base, units=group, individual=list(group), candidates={})
        limit = budget - len(encode(packet)) - 24
        # Already scoped to applicable units. Include short shared documents
        # with each part so they need no task of their own, even when listed first.
        common = {k: d for k, d in docs.items() if len(d["units"]) != 1}
        scoped = {k: d for k, d in docs.items() if k not in common}
        fixed = {}
        if scoped and common and sum(len(encode(v)) for v in common.values()) < limit // 3:
            fixed = {f"K{n}": item for n, item in enumerate(doc_parts(common, limit, gaps), 1)}
            packet["candidates"] = fixed
            limit -= len(encode(fixed))
        for n, item in enumerate(doc_parts(scoped if fixed else docs, limit, gaps), 1 + len(fixed)):
            key = f"K{n}"
            proposed = dict(packet, candidates={**packet["candidates"], key: item})
            if len(encode(proposed)) > budget:
                if packet["candidates"]:
                    yield packet
                proposed = dict(packet, candidates={**fixed, key: item})
            require(len(encode(proposed)) <= budget, "Knowledge packet exceeds input budget")
            packet = proposed
        if packet["candidates"]:
            yield packet


def prepare(work, plan, index, patch, data, budget, inherited):
    require(budget > 0 and inherited >= 0, "Expected positive budget and non-negative inherited bytes")
    gaps = list(plan["inputs"]["gaps"])
    meta = {"snapshot": put_view(work / "knowledge.json", data), "budget": budget,
            "inherited": inherited, "gaps": gaps, "notes": data.get("notes", []), "tasks": {},
            "sources": {}, "excluded": []}
    plan["compliance"] = meta
    groups = scoped_files(index, data["units"], gaps)
    active = {uid for group in groups for uid in group}
    for unit in data["units"]:
        if not Path(unit["root"]).is_absolute():
            gaps.append({"file": unit["id"], "reason": "Missing absolute code root. Included conservatively."})
    for gap in data["gaps"]:
        if not gap["unit"] or gap["unit"] in active:
            gaps.append({"file": gap["unit"] or "knowledge", "reason": gap["reason"]})
    patches = diff_sections(patch)
    docs = {}
    versions = {}
    for n, doc in enumerate(data["documents"], 1):
        if doc["units"] and not active.intersection(doc["units"]):
            meta["excluded"].append(doc["source"])
            continue
        key = f"D{n}"
        if doc["source"] in versions and versions[doc["source"]] != doc["sha256"]:
            gaps.append({"file": doc["source"], "reason": "Conflicting document versions"})
        versions[doc["source"]] = doc["sha256"]
        docs[key] = doc
        meta["sources"][key] = {k: v for k, v in doc.items() if k != "text"}
    for scope, files in groups.items():
        selected = {k: v for k, v in docs.items() if not v["units"] or set(scope).intersection(v["units"])}
        if not selected:
            gaps.append({"file": str(scope), "reason": "No applicable knowledge documents"})
            continue
        for packet in pack(scope, files, selected, patches, budget-inherited, gaps):
            number = len(meta["tasks"]) + 1
            if number > MAX_TASKS:
                gaps.append({"file": "knowledge", "reason": f"More than {MAX_TASKS} tasks. Narrow review scope."})
                return
            role = ROLE if number == 1 else f"{ROLE}_{number}"
            folder = work / "batches" / role
            folder.mkdir()
            part = put_view(folder / "1.json", packet)
            part.update(units=len(packet["units"]), candidates=len(packet["candidates"]))
            plan["batches"][role] = {"context": put_view(folder / "context.json", {"role": role}),
                                     "parts": [part]}
            meta["tasks"][role] = {"scope": list(scope), "bytes": part["bytes"],
                                   "documents": sorted({r["document"] for r in packet["candidates"].values()})}


def assignment(work, plan, role):
    packet = load_view(work / "batches" / role / "1.json", plan["batches"][role]["parts"][0])
    return {"units": packet["units"], "candidates": {role: packet["candidates"]}}


def summary(plan, results, decisions=None):
    meta = plan.get("compliance")
    if not meta:
        return {"status": "NOT_REQUESTED"}
    tasks = meta["tasks"]
    pending = [role for role in tasks if role not in results]
    blocked, findings = [], []
    outstanding = {doc for role in pending for doc in tasks[role]["documents"]}
    for role in tasks:
        if role not in results:
            continue
        result = results[role]
        for key, row in {**result["units"], **result["candidates"]}.items():
            if row["status"] == "BLOCKED":
                blocked.append(f"{role}.{key}: {row['evidence']}")
                outstanding.update(tasks[role]["documents"])
        findings.extend(f"{role}.{ref}" for ref in result["findings"])
    verdicts = (decisions or {}).get("decisions", {})
    missing = [key for key in findings if key not in verdicts]
    status = "COMPLETE"
    if pending:
        status = "INCOMPLETE"
    elif blocked or meta["gaps"]:
        status = "PARTIAL"
    elif missing:
        status = "INCOMPLETE"
    assigned = {doc for task in tasks.values() for doc in task["documents"]}
    return {"status": status, "documents": len(meta["sources"]), "excluded": len(meta["excluded"]),
            "documents_with_all_assigned_replies": len(assigned - outstanding),
            "tasks": len(tasks), "submitted": len(tasks) - len(pending), "pending": pending,
            "input_bytes": sum(t["bytes"] for t in tasks.values()), "budget": meta["budget"],
            "inherited": meta["inherited"], "gaps": meta["gaps"], "notes": meta["notes"],
            "blocked": blocked, "findings": len(findings), "undecided": len(missing),
            "confirmed": sum(verdicts.get(k, {}).get("decision") == "CONFIRMED" for k in findings)}
