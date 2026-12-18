"""End-to-end tests of review gating, with local fixtures standing in for host calls."""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

RUN = Path(os.environ.get("REVIEW_SKILL", Path(__file__).resolve().parents[1])) / "scripts/run.py"
ROLES = ("complexity", "maintainability", "readability", "test_effectiveness")
SOURCE = "def eligible(total):\n    return total >= 50\n"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="review test ")
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name).resolve() / "审查 before"
        self.project = self.work.parent / "project"
        self.project.mkdir()
        self.file = self.project / "price list.py"
        self.file.write_text(SOURCE, encoding="utf-8")

    def run_cli(self, action, *args, status=0):
        proc = subprocess.run([sys.executable, "-B", RUN, "review", action, "--work", self.work, *args],
                              cwd=self.project, capture_output=True, encoding="utf-8")
        self.assertEqual(proc.returncode, status, proc.stderr + proc.stdout)
        return json.loads(proc.stdout)

    def start(self, *args):
        return self.run_cli("start", "--goal", "Review all prices", "--paths", self.file,
                            "--scan-only", "Only names changed", *args)

    def request(self, role, field="prompt"):
        args = self.run_cli("dispatch", role, "--field", field)
        self.assertEqual(args[field], self.prompt(role))
        dump(self.work / (role + ".outbound"), args)
        return args

    def prompt(self, role):
        return (self.work / "prompts" / f"{role}.md").read_text(encoding="utf-8")

    def ticket(self, role):
        return self.prompt(role).split()[-1].strip("'")

    def receive(self, role):
        self.run_cli("receive", role, "--ticket", self.ticket(role))
        data = load(self.work / f"{role}.template.json")
        index = load(self.work / "inventory.json")
        for key, unit in index["units"].items():
            lines = (self.project / unit["file"]).read_text(encoding="utf-8").splitlines()
            data["units"][key].update(status="PASSED", quote=lines[unit["line"] - 1],
                                      evidence="Traced the inclusive threshold and false branch.")
        for item in data["candidates"].values():
            item.update(status="PASSED", evidence="The 50 threshold belongs to this one rule.")
        return data

    def submit(self, role, data, status=0, agent=None):
        dump(self.work / (role + ".result.json"), data)
        outbound = self.work / (role + ".outbound")
        args = ["--request", outbound] if outbound.exists() else []
        return self.run_cli("submit", role, "--agent-id", agent or "host-" + role, *args, status=status)

    def complete(self, blocked=False):
        for role in ROLES:
            data = self.receive(role)
            if blocked and role == "readability":
                data["units"]["U1"].update(status="BLOCKED", evidence="Cannot read caller.")
            self.submit(role, data)

    def test_send_files_without_dispatch_or_request_json(self):
        start = self.start("--context", "Keep the lower bound inclusive.")
        self.assertEqual(set(start["prompts"]), set(ROLES))
        root = RUN.parents[1]
        skill = (root / "SKILL.md").read_text(encoding="utf-8")
        principles = skill[skill.index("## Five core principles"):skill.index("## Simplification process")].strip()
        for role in ROLES:
            self.assertEqual(Path(start["prompts"][role]), self.work / "prompts" / f"{role}.md")
            prompt = self.prompt(role)
            self.assertEqual(prompt.count(principles), 1)
            special = root / "references" / "prompts" / f"{role}.md"
            self.assertIn(special.read_text(encoding="utf-8").strip(), prompt)
            self.assertIn("Keep the lower bound inclusive.", prompt)
            self.assertIn("Review all prices", prompt)
            self.assertIn(str(self.project), prompt)
            self.assertIn("without a count limit", prompt)
            self.assertIn("--ticket", prompt.splitlines()[-1])
        self.assertEqual(len({self.ticket(role) for role in ROLES}), 4)
        self.run_cli("receive", "readability", "--ticket", self.ticket("complexity"), status=2)
        self.complete()
        self.assertEqual(self.run_cli("finish")["status"], "COMPLETE")

    def test_prompt_file_integrity(self):
        self.start()
        role = "readability"
        path = self.work / "prompts" / f"{role}.md"
        data = self.receive(role)
        original = path.read_bytes()
        path.write_bytes(original[20:])
        self.assertIn("Modified prompt", self.submit(role, data, 2)["reason"])
        path.write_bytes(original)
        self.submit(role, data)
        path.write_text(self.prompt("complexity"), encoding="utf-8")
        self.assertIn("Modified prompt", self.run_cli("finish", status=2)["reason"])

    def test_no_shortcuts(self):
        start = self.start()
        self.assertEqual(start["units_per_role"], 2)
        self.assertEqual(start["candidates"]["test_effectiveness"], 1)
        self.assertEqual(self.run_cli("finish", status=1)["status"], "INCOMPLETE")
        self.assertFalse((self.work / "report.json").exists())
        role = "readability"
        self.run_cli("receive", role, "--ticket", "fake", status=2)
        req = self.request(role)
        self.assertIn("clarity (50%)", req["prompt"])
        self.assertIn("without a count limit", req["prompt"])
        self.assertIn("--ticket", req["prompt"])
        self.submit(role, {}, status=2)
        self.run_cli("receive", role, "--ticket", "wrong", status=2)
        data = self.receive(role)
        for wrong in ({}, {"prompt": req["description"]}, {"prompt": req["prompt"][:-1]}):
            dump(self.work / (role + ".outbound"), wrong)
            self.assertIn("prompt", self.submit(role, data, 2)["reason"])
        dump(self.work / (role + ".outbound"), req)
        self.submit(role, dict(data, receipt="other"), 2)
        self.submit(role, dict(data, units={"U1": data["units"]["U1"]}), 2)
        self.submit(role, data, 2, "lead")
        saved = data["units"]["U2"].copy()
        for invalid in ({"quote": "not source"}, {"line": 10}, {"status": "PENDING"},
                        {"status": "NOT_APPLICABLE", "evidence": ""}, {"status": "FINDING"}):
            data["units"]["U2"] = saved | invalid
            self.submit(role, data, 2)
        data["units"]["U2"] = saved
        self.submit(role, data)
        other = "maintainability"
        self.request(other, "message")
        record = self.receive(other)
        self.submit(other, dict(record, candidates={}), 2)
        self.submit(other, record, 2, "host-readability")
        self.submit(other, record)
        self.assertEqual(self.run_cli("finish", status=1)["status"], "INCOMPLETE")

    def test_final_decisions_and_new_helpers(self):
        self.start()
        for role in ROLES:
            self.request(role)
            data = self.receive(role)
            if role == "maintainability":
                data["units"]["U2"].update(status="FINDING", findings=["F1"])
                data["candidates"]["C1"].update(status="FINDING", findings=["F1"])
                data["findings"]["F1"] = {"locations": [{"unit": "U2", "line": 2}],
                                          "example": "50", "impact": "Unclear eligibility rule",
                                          "change": "Name the limit", "tradeoff": "One more name",
                                          "verify": "Test 49 and 50"}
            self.submit(role, data)
        self.assertTrue(self.run_cli("finish", status=1)["decisions_needed"])
        plan = load(self.work / "decisions.template.json")
        plan["decisions"]["maintainability.F1"] = {"decision": "CONFIRMED", "reason": "Shared policy"}
        dump(self.work / "lead.json", plan)
        self.assertEqual(self.run_cli("finish", "--decisions", self.work / "lead.json")["status"], "COMPLETE")
        self.assertEqual(self.run_cli("status")["status"], "COMPLETE")
        before = self.work
        helper = self.project / "limits.py"
        helper.write_text("LIMIT = 50\n", encoding="utf-8")
        self.file.write_text("from limits import LIMIT\n" + SOURCE.replace("50", "LIMIT"), encoding="utf-8")
        self.run_cli("finish", status=2)
        old_ticket = self.ticket("readability")
        self.work = before.parent / "after"
        result = self.run_cli("start", "--after", before, "--include", helper, "--scan-only", "Rename")
        self.assertEqual(result["units_per_role"], 3)
        self.assertIn("before.json", self.prompt("readability"))
        self.run_cli("receive", "readability", "--ticket", old_ticket, status=2)
        self.complete()
        self.run_cli("finish", status=1)
        plan = load(self.work / "decisions.template.json")
        plan["previous"]["maintainability.F1"] = {"decision": "FIXED", "reason": "limits.py now owns it"}
        for item in plan["verification"].values():
            item.update(status="NOT_APPLICABLE", evidence="No project command in this fixture")
        dump(self.work / "decision", plan)
        self.run_cli("finish", "--decisions", self.work / "decision")
        self.assertEqual(load(self.work / "report.json")["before"]["methods"], 1)
        self.assertFalse((self.project / ".metrics").exists())

    def test_blocked_review_can_resume(self):
        self.start()
        self.complete(blocked=True)
        self.assertEqual(self.run_cli("finish", status=1)["status"], "PARTIAL")
        self.submit("readability", self.receive("readability"))
        self.assertEqual(self.run_cli("finish")["status"], "COMPLETE")
        dump(self.work / "complexity.accepted.json", {})
        self.run_cli("finish", status=2)

    def test_scan_only_without_reason_is_partial(self):
        result = self.run_cli("start", "--goal", "Assess", "--paths", self.file)
        self.assertIn("test-command", result["gaps"][0]["reason"])
        self.complete()
        self.assertEqual(self.run_cli("finish", status=1)["status"], "PARTIAL")

    def test_git_inputs_and_report_integrity(self):
        def git(*args):
            subprocess.run(["git", *args], cwd=self.project, check=True, capture_output=True)
        git("init")
        git("add", ".")
        git("-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-m", "base")
        self.file.write_text(SOURCE.replace("50", "51"), encoding="utf-8")
        git("add", ".")
        self.file.write_text(SOURCE.replace("50", "52"), encoding="utf-8")
        extra = self.project / "second.py"
        extra.write_text("LIMIT = 5\n", encoding="utf-8")
        run = self.run_cli("start", "--goal", "Working changes", "--scan-only", "Inspection only")
        self.assertEqual(run["units_per_role"], 3)
        self.assertIn("51", (self.work / "changes.diff").read_text())
        extra.unlink()
        self.run_cli("status", status=2)
        self.file.unlink()
        self.work = self.work.parent / "range"
        extra.write_text("LIMIT = 5\n", encoding="utf-8")
        run = self.run_cli("start", "--goal", "Working changes", "--base", "HEAD")
        self.assertTrue(run["gaps"])
        dump(self.work / "metrics.json", {})
        self.run_cli("finish", status=2)

    def test_mutations_on_a_disposable_copy(self):
        source = self.project / "price.py"
        self.file.rename(source)
        (self.project / "test_price.py").write_text(
            "import price\nimport unittest\nclass T(unittest.TestCase):\n"
            "    def test_price(self):\n        self.assertTrue(price.eligible(50))\n",
            encoding="utf-8")
        self.run_cli("start", "--goal", "Check amount", "--paths", source,
                     "--test-command", f'"{sys.executable}" -B -m unittest')
        mutator = load(self.work / "metrics.json")["mutator"]
        self.assertEqual(mutator["counts"], {"killed": 1})
        self.assertEqual(source.read_text(), SOURCE)
        self.assertFalse((self.project / ".metrics").exists())

    def test_each_literal_occurrence_and_related_duplicate(self):
        js = self.project / "label.js"
        related = self.project / "other.js"
        script = """function label(item) {
  if (item.stock > 15) {
    return item.name + " in stock";
  }
  return item.code + " in stock";
}
"""
        js.write_text(script, encoding="utf-8")
        related.write_text(script, encoding="utf-8")
        report = self.run_cli("start", "--goal", "Check duplicates", "--paths", js,
                              "--scan-only", "Only a label changed")
        self.assertEqual(report["gaps"], [])
        index = load(self.work / "inventory.json")
        items = list(index["candidates"]["maintainability"].values())
        self.assertEqual([c["line"] for c in items if c["check"] == "repeated_string"], [3, 5])
        self.assertEqual(sum(c["check"] == "duplicate" for c in items), 1)
        self.assertEqual({unit["file"] for unit in index["units"].values()}, {"label.js"})
        related.write_text(script.replace("15", "13"), encoding="utf-8")
        self.run_cli("finish", status=2)

    def test_baseline_failure_is_a_gap(self):
        self.run_cli("start", "--goal", "Check amount", "--paths", self.file,
                     "--test-command", f'"{sys.executable}" -c "raise SystemExit(1)"')
        metrics = load(self.work / "metrics.json")
        self.assertTrue(any(gap["file"] == "mutator" for gap in metrics["gaps"]))
        self.assertNotIn("counts", metrics["mutator"])
        self.assertEqual(self.file.read_text(), SOURCE)

    def test_windows_copy_fallback(self):
        with patch.object(sys, "path", [str(RUN.parents[1] / "tools/mutator/src"), *sys.path]):
            from mutator.workers import symlink
        denied = OSError("A required privilege is not held by the client")
        denied.winerror = 1314
        with patch.object(Path, "symlink_to", side_effect=denied):
            symlink(self.work / "plain.txt", self.file)
            symlink(self.work / "copy", self.project)
        self.assertEqual((self.work / "plain.txt").read_text(), SOURCE)
        self.assertEqual((self.work / "copy" / self.file.name).read_text(), SOURCE)
        with patch.object(Path, "symlink_to", side_effect=OSError("unexpected")):
            with self.assertRaises(OSError):
                symlink(self.work / "other", self.file)
