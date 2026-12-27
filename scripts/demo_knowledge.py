"""Create a disposable two-unit Java example and real dispatch files. No model calls."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch


def export(snapshot, kb, selected, kanban):
    if kanban:
        sys.path.insert(0, str(kanban.resolve()))
        from hooks import collect_knowledge, render_collected_session_context
        with patch.object(collect_knowledge, "get_app_type_info", return_value="backend"):
            result = render_collected_session_context.render(
                selected, knowledge_path=str(kb), knowledge_index=snapshot)
        if not result["ok"] or len(result) != 5:
            raise RuntimeError("Unexpected session response")
        return "kanban"

    # Standalone fixture for testing the skill without a kanban checkout.
    units = [{"id": u["deployUnitId"], "root": u["localRepoPath"]} for u in selected]
    docs = []
    for name, ids in (("public", ["A", "B"]), ("A", ["A"]), ("B", ["B"])):
        path = kb / (name + ".md")
        body = path.read_text(encoding="utf-8")
        docs.append({"source": str(path), "units": ids, "origin": "demo", "text": body,
                     "sha256": sha256(body.encode()).hexdigest()})
    data = {"schema": "code-simply.knowledge.v1", "units": units, "documents": docs, "gaps": []}
    snapshot.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return "fixture"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kanban", type=Path, help="Use a trusted kanban checkout instead of the fixture")
    parser.add_argument("--skill", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--budget", type=int, default=4096)
    args = parser.parse_args()
    folder = Path(tempfile.mkdtemp(prefix="code-simply-demo-")).resolve()
    project, kb, work = folder / "app", folder / "knowledge", folder / "review"
    project.mkdir()
    kb.mkdir()
    (folder / "other").mkdir()
    (kb / "AGENTS.md").write_text("Demo catalogue root", encoding="utf-8")
    shared = "---\ntype: Product Knowledge\ntitle: Public guide\n---\n# Naming\nUse meaningful names.\n"
    (kb / "public.md").write_text(shared, encoding="utf-8")
    for uid, rule in (("A", "禁止在日志中写入完整账号。"), ("B", "Unrelated demo unit.")):
        header = f"---\ntype: Service Knowledge\ndeploy_unit: [{uid}]\ntitle: {uid} conventions\n---\n"
        body = "".join(f"## {i} 面向用户的文案\n请使用清晰的提示信息。\n" for i in range(90)) if uid == "A" else ""
        (kb / f"{uid}.md").write_text(header + body + "# Audit\n" + rule, encoding="utf-8")
    (project / "Payment.java").write_text(
        'class Payment {\n    void pay(String account) {\n'
        '        System.out.println("account=" + account);\n    }\n}\n', encoding="utf-8")
    selected = [{"deployUnitId": "A", "localRepoPath": str(project)},
                {"deployUnitId": "B", "localRepoPath": str(folder / "other")}]
    snapshot = folder / "index.json"
    source = export(snapshot, kb, selected, args.kanban)
    run = args.skill.resolve() / "scripts" / "run.py"

    def review(action, *flags):
        raw = subprocess.check_output([sys.executable, "-I", "-B", "-X", "utf8", str(run),
                                       "review", action, "--work", str(work), *flags], cwd=project)
        return json.loads(raw.decode("utf-8"))

    started = review("start", "--goal", "Review the payment change", "--paths", "Payment.java",
                     "--knowledge-index", str(snapshot), "--knowledge-budget", str(args.budget),
                     "--scan-only", "Standalone demo with no test suite")
    tasks = review("dispatch", "--all", "--field", "message")
    info = started["compliance"]
    if info["gaps"] or info["documents"] != 2 or info["excluded"] != 1 or len(tasks) != 4 + info["tasks"]:
        raise RuntimeError(f"Unexpected plan: {info}")
    packets = []
    for role in tasks:
        if role.startswith("constraint_compliance"):
            path = work / "batches" / role / "1.json"
            if path.stat().st_size > args.budget:
                raise RuntimeError("Oversize packet")
            packets.append(path.read_text(encoding="utf-8"))
    if sum("禁止在日志中写入完整账号" in s for s in packets) != 1 or any("Unrelated demo" in s for s in packets):
        raise RuntimeError("Missing or mis-scoped knowledge")
    requests = folder / "dispatch.json"
    requests.write_text(json.dumps(tasks, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"project": str(project), "work": str(work), "dispatch": str(requests),
                      "knowledge_source": source, "snapshot": str(snapshot),
                      "plan_only": True, "compliance": info}, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
