"""Real review CLI, deterministic host replies. No network or model is used for judging."""

from hashlib import sha256
from pathlib import Path
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

import test_workflow as workflow

sys.path.insert(0, str(workflow.RUN.parent))
import review_knowledge as knowledge

ROLE = knowledge.ROLE
RULE = "Orders must be audited."


def doc(body=RULE, source="rules.md", units=("A",)):
    return {"text": body, "source": source, "units": list(units), "origin": "collector",
            "sha256": sha256(body.encode()).hexdigest()}


class KnowledgeReview(unittest.TestCase):
    setUp = workflow.Workflow.setUp
    run_cli = workflow.Workflow.run_cli
    start = workflow.Workflow.start
    request = workflow.Workflow.request
    prompt = workflow.Workflow.prompt
    ticket = workflow.Workflow.ticket
    receive = workflow.Workflow.receive
    submit = workflow.Workflow.submit
    complete = workflow.Workflow.complete

    def index(self, *docs, gaps=None):
        self.path = self.project.parent / "knowledge-source.json"
        workflow.dump(self.path, {
            "schema": "code-simply.knowledge.v1",
            "units": [{"id": "A", "root": str(self.project)},
                      {"id": "B", "root": str(self.project.parent / "other")}],
            "documents": list(docs), "gaps": gaps or []})
        return self.path

    def packet(self, role=ROLE):
        request = self.request(role, "message")
        self.assertEqual(request["fork_turns"], "none")
        self.assertNotIn(RULE, request["message"])
        task = self.run_cli("receive", role, "--ticket", self.ticket(role), "--batches")
        payload = workflow.load(Path(task["input"]))
        response = {"receipt": task["receipt"], "batch": 1,
                    "passed": {k: [u["line"], "Current behavior is preserved."] for k, u in payload["units"].items()}}
        response["passed"].update({k: "Reviewed each applicable change against the document."
                                   for k in payload["candidates"]})
        return Path(task["reply"]), response, payload

    def test_finding_requires_dual_evidence_lead_decision_and_after(self):
        result = self.start("--knowledge-index", self.index(doc(), doc("Second site", "b.md", ["B"])))
        self.assertEqual(result["compliance"]["documents"], 1)
        self.assertEqual(result["compliance"]["excluded"], 1)
        roles = self.run_cli("dispatch", "--all")
        self.assertEqual(set(roles), {*workflow.ROLES, ROLE})
        self.assertTrue(all(RULE not in self.prompt(r) for r in roles))
        self.complete()
        self.assertEqual(self.run_cli("finish", status=1)["status"], "INCOMPLETE")
        path, reply, packet = self.packet()
        self.assertEqual(packet["scope"], ["A"])
        self.assertEqual(packet["candidates"]["K1"]["text"], RULE)
        self.assertNotIn("Second site", json.dumps(packet))
        reply.pop("passed")
        reply["rows"] = {
            "U1": {"status": "FINDING", "line": 2, "evidence": "Missing audit when eligible.", "findings": ["F"]},
            "K1": {"status": "FINDING", "line": 1, "quote": "fake", "evidence": "Audit required.", "findings": ["F"]}}
        reply["findings"] = {"F": {"locations": [{"unit": "U1", "line": 2}], "example": "total=50",
                                    "impact": "Missing audit.", "change": "Record decision.",
                                    "tradeoff": "More writes.", "verify": "Check audit record."}}
        workflow.dump(path, reply)
        self.assertIn("quote differs", self.run_cli("checkpoint", ROLE, "1", status=2)["reason"])
        reply["rows"]["K1"]["quote"] = RULE
        workflow.dump(path, reply)
        submitted = self.run_cli("checkpoint", ROLE, "1")
        self.assertEqual(submitted["findings"], 1)
        self.run_cli("submit", ROLE, "--agent-id", "host-readability", status=2)
        self.run_cli("submit", ROLE, "--agent-id", "independent")
        result = self.run_cli("status", "--brief", status=1)
        finding = result["findings"][ROLE + ".F"]
        self.assertEqual(finding["citations"], [{"source": "rules.md", "line": 1, "quote": RULE}])
        self.assertEqual(finding["locations"][0]["line"], 2)
        self.assertEqual(result["compliance"]["undecided"], 1)
        decisions = workflow.load(self.work / "decisions.template.json")
        decisions["decisions"][ROLE + ".F"] = {"decision": "CONFIRMED", "reason": "Checked caller."}
        decision_file = self.work / "approved.json"
        workflow.dump(decision_file, decisions)
        result = self.run_cli("finish", "--decisions", decision_file)
        self.assertEqual(result["compliance"]["confirmed"], 1)
        self.assertEqual(result["status"], "COMPLETE")
        self.assertEqual(self.run_cli("status", "--evidence", ROLE, "K1")["rows"]["K1"]["quote"], RULE)
        before = self.work
        self.work = before.parent / "after"
        self.index(doc("different"))
        with patch.dict(os.environ, CODE_SIMPLY_KNOWLEDGE_INDEX=str(self.path)):
            self.run_cli("start", "--after", before, "--scan-only", "No tests")
        self.assertEqual(self.packet()[2]["candidates"]["K1"]["text"], RULE)

    def test_multiple_tasks_exact_coverage_and_frozen_input(self):
        long = "".join(f"## Section {i}\n" + ("审核记录需带订单号。\n" * 12) for i in range(12))
        self.index(doc(long))
        with patch.dict(os.environ, CODE_SIMPLY_KNOWLEDGE_INDEX=str(self.path)):
            result = self.start("--knowledge-budget", "2600", "--knowledge-inherited", "400")
        self.assertGreater(result["compliance"]["tasks"], 1)
        recovered = []
        for role in result["prompts"]:
            if role in workflow.ROLES:
                continue
            path, reply, payload = self.packet(role)
            self.assertLessEqual((path.parent / "1.json").stat().st_size, 2200)
            recovered.extend(item["text"] for item in payload["candidates"].values())
            workflow.dump(path, reply)
            self.run_cli("checkpoint", role, "1")
            self.run_cli("submit", role, "--agent-id", "worker-" + role)
        self.assertEqual("".join(recovered), long)
        self.assertEqual(self.run_cli("status", status=1)["compliance"]["status"], "COMPLETE")
        (self.work / "knowledge.json").write_text("{}", encoding="utf-8")
        self.run_cli("status", status=2)

    def test_two_violations_in_one_document_need_separate_citations(self):
        self.start("--knowledge-index", self.index(doc(RULE + "\nMask identifiers.")))
        path, reply, _ = self.packet()
        reply.pop("passed")
        row = {"status": "FINDING", "evidence": "No safeguards.", "findings": ["A", "B"]}
        refs = {"A": {"line": 1, "quote": RULE}}
        reply["rows"] = {"U1": dict(row, line=2), "K1": dict(row, citations=refs)}
        reply["findings"] = {key: {"locations": [{"unit": "U1", "line": 2}], "example": "total=50",
                                  "impact": "Missing safeguard.", "change": "Protect orders.",
                                  "tradeoff": "Extra work.", "verify": "Check audit."} for key in ("A", "B")}
        workflow.dump(path, reply)
        self.assertIn("citations", self.run_cli("checkpoint", ROLE, "1", status=2)["reason"])
        refs["B"] = {"line": 2, "quote": "Mask identifiers."}
        workflow.dump(path, reply)
        self.run_cli("checkpoint", ROLE, "1")
        outbound = self.work / "inherited.json"
        workflow.dump(outbound, dict(self.request(ROLE, "message"), fork_turns="all"))
        error = self.run_cli("submit", ROLE, "--agent-id", "worker", "--request", outbound, status=2)
        self.assertIn("fresh compliance context", error["reason"])
        self.run_cli("submit", ROLE, "--agent-id", "worker")
        findings = self.run_cli("status", "--brief", status=1)["findings"]
        self.assertEqual(findings[ROLE + ".B"]["citations"][0]["quote"], "Mask identifiers.")

    def test_deleted_side_of_move_keeps_both_unit_bindings(self):
        first, second = self.project / "from", self.project / "to"
        data = {"units": {"U1": {"file": str(second / "live.py")}}}
        units = [{"id": "A", "root": str(first)}, {"id": "B", "root": str(second)}]
        gaps = [{"file": str(first / "old.py"), "reason": "deleted, missing or not a regular file"}]
        self.assertEqual(list(knowledge.scoped_files(data, units, gaps)), [("A", "B")])
        self.assertEqual(len(gaps), 1)

    def test_gaps_and_no_budget_prevent_complete(self):
        self.index(doc(), gaps=[{"unit": "A", "reason": "required reference unavailable"}])
        result = self.start("--knowledge-index", self.path, "--knowledge-budget", "2048",
                            "--knowledge-inherited", "2048")
        self.assertEqual(result["compliance"]["status"], "PARTIAL")
        self.assertEqual(len(result["compliance"]["gaps"]), 2)
        self.complete()
        self.assertEqual(self.run_cli("finish", status=1)["status"], "PARTIAL")
        self.assertFalse((self.work / "report.json").exists())

    def test_no_forged_text_or_hidden_role(self):
        source = doc()
        source["text"] = "tampered"
        self.run_cli("start", "--goal", "Audit", "--paths", self.file, "--knowledge-index",
                     self.index(source), status=2)
        self.assertEqual(self.start()["compliance"]["status"], "NOT_REQUESTED")
        self.run_cli("dispatch", "../escape", status=2)
        self.run_cli("submit", ROLE, "--agent-id", "test", status=2)

    def test_git_diff_used_and_mismatched_scope_never_silently_excluded(self):
        def git(*args):
            subprocess.run(["git", *args], cwd=self.project, check=True, capture_output=True)
        git("init")
        git("add", ".")
        git("-c", "user.name=Reviewer", "-c", "user.email=dev@example.test", "commit", "-m", "base")
        self.file.write_text(workflow.SOURCE.replace("50", "51"), encoding="utf-8")
        data = workflow.load(self.index(doc(), doc("global requirement", "root.md", [])))
        data["units"][0]["root"] = str(self.project / "missing")
        workflow.dump(self.path, data)
        result = self.run_cli("start", "--goal", "Review threshold", "--knowledge-index", self.path)
        self.assertIn("No unit mapping", result["compliance"]["gaps"][0]["reason"])
        path, reply, packet = self.packet()
        self.assertIn("-    return total >= 50", packet["units"]["U1"]["diff"])
        self.assertEqual(len(packet["candidates"]), 2)
        reply["passed"].pop("K1")
        workflow.dump(path, reply)
        self.assertIn("missing", self.run_cli("checkpoint", ROLE, "1", status=2)["reason"])

    def test_two_components_shared_documents_and_repeated_system(self):
        first = self.project / "ui"
        second = self.project / "api"
        first.mkdir()
        second.mkdir()
        self.file.rename(first / "new.py")
        (second / "service.py").write_text(workflow.SOURCE, encoding="utf-8")
        snapshot = workflow.load(self.index(
            doc("System safety", "system.md", []),
            doc("Shared guide", "shared.md", ["A", "B"]),
            doc("Frontend.\n" * 110, "front.md"),
            doc("Extra ui.\n" * 115, "more.md"),
            doc("Backend.", "backend.md", ["B"])))
        snapshot["units"][0]["root"] = str(first)
        snapshot["units"][1]["root"] = str(second)
        workflow.dump(self.path, snapshot)
        self.run_cli("start", "--goal", "Check both", "--knowledge-index", self.path,
                     "--knowledge-budget", "2350", "--paths", first, second)
        plan = workflow.load(self.work / "manifest.json")["compliance"]
        self.assertGreaterEqual(len(plan["tasks"]), 3)
        self.assertEqual(plan["gaps"], [])
        scopes = {"A": set(), "B": set()}
        for role in plan["tasks"]:
            packet = workflow.load(self.work / "batches" / role / "1.json")
            scope, = packet["scope"]
            names = {item["source"] for item in packet["candidates"].values()}
            self.assertIn("system.md", names)
            self.assertIn("shared.md", names)
            scopes[scope].update(names)
        self.assertEqual(scopes["A"], {"system.md", "shared.md", "front.md", "more.md"})
        self.assertEqual(scopes["B"], {"system.md", "shared.md", "backend.md"})

    def test_large_source_ranges_and_blocked_document(self):
        self.file.write_text("# tested\n" * 650, encoding="utf-8")
        result = self.start("--knowledge-index", self.index(doc()), "--knowledge-budget", "2500")
        coverage = []
        for role in result["prompts"]:
            if role in workflow.ROLES:
                continue
            packet = workflow.load(self.work / "batches" / role / "1.json")
            unit = packet["units"]["U1"]
            coverage.extend(range(unit["line"], unit["end"] + 1))
        self.assertEqual(coverage, list(range(1, 651)))
        path, response, _ = self.packet()
        response["passed"].pop("K1")
        response["rows"] = {"K1": {"status": "BLOCKED", "evidence": "Missing referenced file.", "findings": []}}
        workflow.dump(path, response)
        self.run_cli("checkpoint", ROLE, "1")
        self.assertTrue(self.run_cli("submit", ROLE, "--agent-id", "first")["blocked"])
        self.assertIn("Missing referenced file", str(self.run_cli("status", "--brief", status=1)["compliance"]))

    def test_budget_split_preserves_fences_and_flags_indivisible_content(self):
        body = "# 注意\n\n```python\n" + "line\n"*120 + "```\n\n# End\nText"
        parts = list(knowledge.slices(body, 80, markdown=True))
        self.assertEqual("".join(p[2] for p in parts), body)
        self.assertEqual(sum("```" in p[2] for p in parts), 1)
        gaps = []
        list(knowledge.doc_parts({"D1": doc(body)}, 400, gaps))
        self.assertTrue(gaps)
