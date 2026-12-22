"""End-to-end tests of review gating, with local fixtures standing in for host calls."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

RUN = Path(os.environ.get("REVIEW_SKILL", Path(__file__).resolve().parents[1])) / "scripts/run.py"
ROLES = ("complexity", "maintainability", "readability", "test_effectiveness")
SOURCE = "def eligible(total):\n    return total >= 50\n"
DISCOUNT = """import java.util.List;
import java.math.BigDecimal;
import org.springframework.stereotype.Service;

@Service
class DiscountService {
    BigDecimal discount(String level) {
        if (level == "VIP") {
            return new BigDecimal(0.1);
        }
        return BigDecimal.ZERO;
    }
}
"""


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

    def request(self, role, field="prompt", *, full=False):
        mode = ["--mode", "full"] if full else []
        args = self.run_cli("dispatch", role, "--field", field, *mode)
        if full:
            self.assertEqual(args[field], self.prompt(role))
        else:
            path = self.work / "prompts" / f"{role}.md"
            self.assertIn(json.dumps(str(path), ensure_ascii=False), args[field])
            self.assertIn(hashlib.sha256(path.read_bytes()).hexdigest(), args[field])
            self.assertNotIn(self.ticket(role), args[field])
            self.assertNotIn("## Five core principles", args[field])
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

    def test_only_required_instructions_are_loaded_before_measurement(self):
        # Isolate the installed skill without examples or diagnostic guides.
        root = RUN.parents[1]
        copy = self.work.parent / "minimal skill"
        for folder in ("scripts", "tools", "references/prompts"):
            shutil.copytree(root / folder, copy / folder)
        skill = (root / "SKILL.md").read_text(encoding="utf-8")
        with patch(f"{__name__}.RUN", copy / "scripts/run.py"):
            (copy / "SKILL.md").write_text(skill.replace("\n5. ", "\n", 1), encoding="utf-8")
            result = self.run_cli("start", "--goal", "Review prices", "--paths", self.file, status=2)
            self.assertIn("five core principles", result["reason"])
            self.assertFalse(self.work.exists())
            (copy / "SKILL.md").write_text(skill, encoding="utf-8")
            self.start()
            for role in ROLES:
                self.assertEqual(self.prompt(role).count("## Five core principles"), 1)
                for other in ROLES:
                    rules = (copy / "references/prompts" / f"{other}.md").read_text(encoding="utf-8")
                    self.assertEqual(self.prompt(role).count(rules.strip()), int(role == other))

    def test_path_dispatch_is_bound_to_the_exact_assignment(self):
        self.start()
        role = "readability"
        req = self.request(role, "message")
        message = req["message"]
        explicit = self.run_cli("dispatch", role, "--mode", "path")
        self.assertEqual(message, explicit["prompt"])
        self.assertNotIn("Review all prices", message)
        digest = load(self.work / "manifest.json")["prompts"][role]["sha256"]
        path = self.work / "prompts" / f"{role}.md"
        other = self.run_cli("dispatch", "complexity", "--field", "message")
        data = self.receive(role)
        for wrong in (other, {"message": str(path)}, {"message": message[:-1]},
                      {"message": message.replace(digest, "0" * 64)},
                      {"message": message.replace(path.name, "complexity.md")},
                      {"message": message.replace("Review readability", "Review complexity")},
                      {"message": message, "prompt": self.prompt(role)}):
            dump(self.work / (role + ".outbound"), wrong)
            self.assertIn("prompt", self.submit(role, data, 2)["reason"])
        dump(self.work / (role + ".outbound"), req)
        self.submit(role, data)

    def test_full_fallback_preserves_the_assignment(self):
        self.start()
        role = "complexity"
        original = self.request(role)
        fallback = self.request(role, "message", full=True)
        self.assertNotEqual(original["prompt"], fallback["message"])
        self.assertEqual(self.request(role), original)
        self.assertFalse((self.work / f"{role}.template.json").exists())
        dump(self.work / (role + ".outbound"), fallback)
        for other in ROLES[1:]:
            self.request(other)
        self.complete()
        self.assertEqual(self.run_cli("finish")["status"], "COMPLETE")

    def test_prompt_file_integrity(self):
        self.start()
        role = "readability"
        path = self.work / "prompts" / f"{role}.md"
        self.request(role)
        data = self.receive(role)
        original = path.read_bytes()
        path.write_bytes(original[20:])
        for mode in ("path", "full"):
            error = self.run_cli("dispatch", role, "--mode", mode, status=2)
            self.assertIn("Modified prompt", error["reason"])
        self.run_cli("receive", role, "--ticket", self.ticket(role), status=2)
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
        req = self.request(role, full=True)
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
        self.request(other, "message", full=True)
        record = self.receive(other)
        self.submit(other, dict(record, candidates={}), 2)
        self.submit(other, record, 2, "host-readability")
        self.submit(other, record)
        self.assertEqual(self.run_cli("finish", status=1)["status"], "INCOMPLETE")

    def test_brief_preserves_every_decision_and_location(self):
        self.start()
        for role in ROLES:
            data = self.receive(role)
            if role in ("maintainability", "readability"):
                for row in data["units"].values():
                    row.update(status="FINDING", findings=["F1"])
                for row in data["candidates"].values():
                    row.update(status="FINDING", findings=["F1"])
                data["findings"]["F1"] = {
                    "locations": [{"unit": "U1", "line": 1}, {"unit": "U2", "line": 2}],
                    "example": "50 qualifies", "impact": "The threshold is unclear.",
                    "change": "Name the threshold.", "tradeoff": "One new local name.",
                    "verify": "确认 49 和 50 的边界行为。"}
            self.submit(role, data)
        brief = self.run_cli("status", "--brief", status=1)
        expected = load(self.work / "decisions.template.json")
        self.assertEqual(brief["findings"].keys(), expected["decisions"].keys())
        self.assertEqual(len(brief["findings"]), 2)
        finding = brief["findings"]["maintainability.F1"]
        self.assertEqual(finding["locations"], [
            {"file": self.file.name, "unit": "U1", "line": 1},
            {"file": self.file.name, "unit": "U2", "line": 2}])
        self.assertEqual(finding["candidates"], ["C1"])
        self.assertEqual(finding["verify"], "确认 49 和 50 的边界行为。")
        self.assertTrue(brief["decisions_needed"])
        self.assertNotIn("Traced the inclusive threshold", json.dumps(brief))
        self.assertNotIn("findings", self.run_cli("status", status=1))
        self.assertFalse((self.work / "report.json").exists())
        self.assertEqual(self.run_cli("finish", status=1)["status"], "INCOMPLETE")

    def test_evidence_reads_only_accepted_rows_and_rechecks_integrity(self):
        self.start()
        role = "test_effectiveness"
        data = self.receive(role)
        waiting = self.run_cli("status", "--brief", status=1)
        self.assertEqual(waiting["progress"][role]["missing_units"], 2)
        self.assertEqual(waiting["progress"][role]["missing_candidates"], 1)
        self.run_cli("status", "--evidence", role, status=2)
        self.submit(role, data)
        dump(self.work / f"{role}.result.json", {})  # The accepted snapshot is authoritative.
        view = self.run_cli("status", "--evidence", role, "U2", "C1", status=1)
        self.assertEqual(view["rows"], {"U2": data["units"]["U2"], "C1": data["candidates"]["C1"]})
        self.assertEqual(self.run_cli("status", "--evidence", role, status=1)["rows"],
                         data["units"] | data["candidates"])
        self.run_cli("status", "--evidence", role, "U2", "C999", status=2)
        self.run_cli("status", "--evidence", "unknown", status=2)
        dump(self.work / f"{role}.accepted.json", {})
        for args in [("--brief",), ("--evidence", role, "U2")]:
            self.assertIn("Modified", self.run_cli("status", *args, status=2)["reason"])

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
        self.assertEqual(self.run_cli("status", "--brief")["status"], "COMPLETE")
        before = self.work
        helper = self.project / "limits.py"
        helper.write_text("LIMIT = 50\n", encoding="utf-8")
        self.file.write_text("from limits import LIMIT\n" + SOURCE.replace("50", "LIMIT"), encoding="utf-8")
        self.run_cli("status", "--brief", status=2)
        self.run_cli("status", "--evidence", "readability", "U2", status=2)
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
        brief = self.run_cli("status", "--brief", status=1)
        self.assertEqual(brief["status"], "PARTIAL")
        self.assertEqual(brief["blocked"], ["readability U1: Cannot read caller."])
        self.assertEqual(self.run_cli("finish", status=1)["status"], "PARTIAL")
        self.submit("readability", self.receive("readability"))
        self.assertEqual(self.run_cli("finish")["status"], "COMPLETE")
        dump(self.work / "complexity.accepted.json", {})
        self.run_cli("finish", status=2)

    def test_scan_only_without_reason_is_partial(self):
        result = self.run_cli("start", "--goal", "Assess", "--paths", self.file)
        self.assertIn("test-command", result["gaps"][0]["reason"])
        self.complete()
        self.assertEqual(self.run_cli("status", "--brief", status=1)["gaps"], result["gaps"])
        self.assertEqual(self.run_cli("finish", status=1)["status"], "PARTIAL")

    def fixture(self, name, content):
        path = self.project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_java_review_uses_all_analyzers_without_tests(self):
        self.fixture("backend/pom.xml", "<project/>")
        method = """    int fee(int amount) {
        if (amount >= 50) {
            return amount + 4;
        }
        return amount - 3;
    }
"""
        java = self.fixture("backend/Price.java", "class Price {\n" + method
                            + method.replace("fee", "cost") + "}\n")
        self.fixture("backend/Preview.ts", "export const value = 1;")
        run = self.run_cli("start", "--goal", "Review Java fees", "--paths", java)
        self.assertEqual(run["gaps"], [])
        self.assertEqual(run["verification"]["tests"], "NO_TESTS")
        metrics = load(self.work / "metrics.json")
        self.assertEqual(metrics["errors"], [])
        self.assertEqual(metrics["scan"]["summary"]["methods"], 2)
        self.assertEqual(len(metrics["crapper"]["rows"]), 2)
        self.assertEqual(len(metrics["dryer"]["pairs"]), 1)
        self.assertEqual(len(metrics["mutator"]["sites"]), 6)
        self.complete()
        self.assertEqual(self.run_cli("finish")["status"], "COMPLETE")

    def test_java_offline_rules_and_review_gates(self):
        self.fixture("pom.xml", "<project/>")
        path = "会员, API/DiscountService.java"
        source = self.fixture(path, DISCOUNT)
        self.fixture("会员, API/Related.java", "class Related { int f() { return 0; } }")
        run = self.run_cli("start", "--profile", "legacy", "--goal", "Review discount", "--paths", source)
        self.assertEqual(run["gaps"], [])
        self.assertEqual(run["verification"]["tests"], "NO_TESTS")
        checks = run["java_checks"]
        self.assertEqual({k: (v["files"], v["signals"]) for k, v in checks.items()},
                         {"checkstyle": (1, 2), "pmd": (1, 1)})
        self.assertEqual(self.run_cli("status", "--brief", status=1)["java_checks"], checks)
        index = load(self.work / "inventory.json")["candidates"]
        imports = [v for v in index["maintainability"].values() if v["line"] == 1]
        self.assertEqual(len(imports), 1)
        self.assertEqual(imports[0]["confirmation"]["rule"], "UnusedImports")
        role = "test_effectiveness"
        rules = {v["rule"]: (key, v["file"], v["line"]) for key, v in index[role].items() if "rule" in v}
        self.assertEqual(rules["StringLiteralEquality"][1:], (path, 8))
        key, file, line = rules["AvoidDecimalLiteralsInBigDecimalConstructor"]
        self.assertEqual((file, line), (path, 9))
        data = self.receive(role)
        del data["candidates"][key]
        self.assertIn("candidates missing", self.submit(role, data, 2)["reason"])
        self.assertEqual(self.run_cli("finish", status=1)["status"], "INCOMPLETE")
        metrics = load(self.work / "metrics.json")
        metrics["java"]["pmd"]["findings"].clear()
        dump(self.work / "metrics.json", metrics)
        self.assertIn("Changed metrics", self.run_cli("finish", status=2)["reason"])
        self.assertEqual(source.read_text(encoding="utf-8"), DISCOUNT)

    def test_java_clean_after_and_no_synthetic_scores(self):
        self.fixture("pom.xml", "<project/>")
        source = self.fixture("DiscountService.java", DISCOUNT)
        self.run_cli("start", "--profile", "legacy", "--goal", "Review discount", "--paths", source)
        self.complete()
        self.assertEqual(self.run_cli("finish")["status"], "COMPLETE")
        before = self.work
        source.write_text(DISCOUNT.replace("import java.util.List;\n", "")
                          .replace('level == "VIP"', '"VIP".equals(level)')
                          .replace("BigDecimal(0.1)", 'BigDecimal("0.1")'), encoding="utf-8")
        self.work = before.parent / "fixed"
        run = self.run_cli("start", "--after", before)
        self.assertEqual(run["gaps"], [])
        self.assertEqual(run["verification"]["tests"], "NO_TESTS")
        self.assertEqual({tool: row["signals"] for tool, row in run["java_checks"].items()},
                         {"checkstyle": 0, "pmd": 0})
        self.assertEqual(load(self.work / "before.json")["measurements"]["java_checks"]["pmd"]["signals"], 1)
        self.assertIsNone(load(self.work / "metrics.json")["crapper"]["rows"][0]["coverage"])
        self.complete()
        self.assertEqual(self.run_cli("finish", status=1)["status"], "INCOMPLETE")
        checks = load(self.work / "decisions.template.json")["verification"]
        self.assertEqual(checks["lint"]["status"], "")
        self.assertEqual(checks["tests"]["status"], "NOT_APPLICABLE")

    def test_java_parser_errors_keep_other_results(self):
        self.fixture("pom.xml", "<project/>")
        good = self.fixture("DiscountService.java", DISCOUNT.replace("0.1);", "0.1); // NOPMD"))
        bad = self.fixture("Broken.java", "class Broken { void fail( { }")
        run = self.run_cli("start", "--profile", "legacy", "--goal", "Check both files", "--paths", good, bad)
        metrics = load(self.work / "metrics.json")["java"]
        for tool in ("pmd", "checkstyle"):
            self.assertEqual(run["java_checks"][tool]["status"], "PARTIAL")
            self.assertEqual(metrics[tool]["gaps"][0]["file"], "Broken.java")
            self.assertEqual(metrics[tool]["findings"][0]["file"], "DiscountService.java")
        self.assertEqual(metrics["pmd"]["findings"][0]["suppressed"], "nopmd")

    def test_missing_java_does_not_certify_a_clean_review(self):
        self.fixture("pom.xml", "<project/>")
        source = self.fixture("DiscountService.java", DISCOUNT)
        with patch.dict(os.environ, {"JAVA_HOME": "", "PATH": ""}):
            run = self.run_cli("start", "--goal", "Missing runtime", "--paths", source)
        self.assertEqual({g["file"] for g in run["gaps"]}, {"checkstyle", "pmd"})
        self.assertEqual(run["java_checks"]["pmd"], {"status": "BLOCKED"})
        self.assertTrue(load(self.work / "metrics.json")["crapper"]["rows"])
        self.complete()
        self.assertEqual(self.run_cli("finish", status=1)["status"], "PARTIAL")
        self.assertFalse((self.work / "report.json").exists())

    def test_static_java_and_web_before_and_after(self):
        self.fixture("api/pom.xml", "<project><artifactId>spring-boot-starter-test</artifactId></project>")
        java = self.fixture("api/src/main/java/Price.java",
                            "class Price { boolean eligible(int n) { return n >= 50; } }")
        self.fixture("ui/package.json", '{"scripts":{"test":"echo no test specified && exit 1"}}')
        web = self.fixture("ui/src/Price.tsx", "export const eligible = (n: number) => n >= 50;")
        self.fixture("ui/coverage/lcov.info", "SF:src/Price.tsx\nDA:1,9\nend_of_record\n")
        start = self.run_cli("start", "--goal", "Review prices", "--paths", java, web)
        self.assertEqual(start["gaps"], [])
        self.assertEqual(start["verification"]["mode"], "STATIC")
        self.assertEqual(start["verification"]["tests"], "NO_TESTS")
        brief = self.run_cli("status", "--brief", status=1)
        self.assertEqual(brief["verification"]["behavior"], "STATIC_REVIEW_ONLY")
        self.assertNotIn("modules", brief["verification"])
        self.assertIn("behavior preservation and regression risk", self.prompt("test_effectiveness"))
        self.assertIn("STATIC_REVIEW_ONLY", self.prompt("test_effectiveness"))
        metrics = load(self.work / "metrics.json")
        self.assertEqual(len(metrics["crapper"]["rows"]), 2)
        self.assertTrue(all(row["coverage"] is None and row["crap"] is None
                            for row in metrics["crapper"]["rows"]))
        self.assertEqual(len(metrics["mutator"]["sites"]), 2)
        self.assertNotIn("counts", metrics["mutator"])
        self.assertEqual(start["candidates"]["test_effectiveness"], 2)
        self.complete()
        self.assertEqual(self.run_cli("finish")["status"], "COMPLETE")
        before = self.work
        self.work = before.parent / "after"
        web.write_text("export const eligible = (total: number) => total >= 50;", encoding="utf-8")
        self.run_cli("start", "--after", before)
        self.complete()
        self.run_cli("finish", status=1)
        plan = load(self.work / "decisions.template.json")
        checks = plan["verification"]
        self.assertEqual(checks["tests"]["status"], "NOT_APPLICABLE")
        for key in ("build", "lint"):
            checks[key].update(status="NOT_APPLICABLE", evidence="No command configured in this fixture.")
        checks["tests"]["status"] = "PASSED"
        dump(self.work / "decision", plan)
        self.run_cli("finish", "--decisions", self.work / "decision", status=2)
        checks["tests"]["status"] = "NOT_APPLICABLE"
        dump(self.work / "decision", plan)
        self.assertEqual(self.run_cli("finish", "--decisions", self.work / "decision")["status"], "COMPLETE")
        report = load(self.work / "report.json")
        self.assertEqual(report["verification"]["behavior"], "STATIC_REVIEW_ONLY")
        self.assertEqual(report["before"]["verification"]["tests"], "NO_TESTS")

    def test_module_details_stay_in_review_files(self):
        files = []
        sizes = []
        for count in (1, 10):
            self.work = self.work.parent / f"round-{count}"
            for i in range(len(files), count):
                self.fixture(f"module{i}/package.json", "{}")
                files.append(self.fixture(f"module{i}/price.js", "export const price = n => n >= 50;"))
            run = self.run_cli("start", "--goal", "Review prices", "--paths", *files)
            verification = run["verification"]
            self.assertEqual(len(verification["modules"]), count)
            for name in ("metrics.json", "manifest.json"):
                self.assertEqual(load(self.work / name)["verification"], verification)
            prompt = self.prompt("test_effectiveness")
            self.assertIn("verification.modules", prompt)
            self.assertIn("STATIC_REVIEW_ONLY", prompt)
            sizes.append(len(prompt.split()))
        self.assertEqual(sizes[0], sizes[1])

    def test_mixed_review_exercises_only_modules_with_tests(self):
        self.fixture("package.json", "{}")
        js = self.fixture("src/price.js", "export function price(n) { return n >= 50; }")
        self.fixture("admin/package.json", '{"devDependencies":{"vitest":"1"}}')
        ts = self.fixture("admin/src/price.ts", "export function eligible(n: number) { return n >= 50; }")
        self.fixture("admin/src/price.test.ts", "it('includes 50', () => expect(eligible(50)).toBe(true));")
        self.fixture("check.py", "from pathlib import Path\n"
                     "assert '>=' in Path('admin/src/price.ts').read_text()\nprint('Tests  1 passed (1)')\n")
        run = self.run_cli("start", "--goal", "Review both packages", "--paths", js, ts,
                           "--test-command", f'"{sys.executable}" -B check.py')
        self.assertEqual(run["gaps"], [])
        self.assertEqual(run["verification"]["mode"], "MIXED")
        self.assertEqual([m["mode"] for m in run["verification"]["modules"]], ["TEST", "STATIC"])
        self.assertIn("MIXED", self.prompt("test_effectiveness"))
        self.assertEqual(load(self.work / "metrics.json")["verification"], run["verification"])
        mutations = load(self.work / "metrics.json")["mutator"]
        self.assertEqual(mutations["mode"], "mixed")
        self.assertEqual(mutations["counts"], {"killed": 1})
        self.assertEqual({s["file"]: s.get("outcome") for s in mutations["sites"]},
                         {"src/price.js": None, "admin/src/price.ts": "killed"})

    def test_coverage_matches_real_measurements_only(self):
        self.fixture("backend/build.gradle.kts", "plugins { java }")
        java = self.fixture("backend/src/main/java/Price.java",
                            "class Price { int cost() { return 42; } int fee() { return 3; } }")
        self.fixture("backend/src/test/java/PriceTest.java", "class PriceTest {}")
        self.fixture("backend/build/reports/jacoco/test/jacocoTestReport.xml",
                     '<report><class name="Price"><method name="cost" line="1">'
                     '<counter type="INSTRUCTION" missed="2" covered="0"/></method>'
                     '<method name="fee" line="1"><counter type="INSTRUCTION" missed="0" covered="0"/>'
                     '</method></class></report>')
        self.fixture("ui/package.json", "{}")
        web = self.fixture("ui/src/price.jsx", "function high() { return true; }\nfunction low() { return false; }")
        self.fixture("ui/__tests__/price.js", "test('high', () => expect(high()).toBe(true));")
        report = self.fixture("ui/coverage/lcov.info", "SF:src/price.jsx\nDA:1,2\nend_of_record\n")
        run = self.run_cli("start", "--goal", "Check coverage", "--paths", java, web,
                           "--scan-only", "Review existing evidence")
        self.assertEqual(run["verification"]["mode"], "FULL")
        rows = {r["name"]: r for r in load(self.work / "metrics.json")["crapper"]["rows"]}
        self.assertEqual(rows["cost"]["coverage"], 0)
        self.assertIsNotNone(rows["cost"]["crap"])
        self.assertEqual(rows["high"]["coverage"], 100)
        for name in ("fee", "low"):
            self.assertIsNone(rows[name]["coverage"])
            self.assertIsNone(rows[name]["crap"])
        report.write_text("", encoding="utf-8")
        self.run_cli("status", status=2)

    def test_empty_stale_and_unmatched_reports_keep_complexity(self):
        self.fixture("package.json", "{}")
        web = self.fixture("src/price.ts", "function high(n: number) { return n > 4; }")
        self.fixture("src/price.spec.ts", "it('high', () => expect(high(5)).toBe(true));")
        for n, data in enumerate(("", "SF:other.ts\nDA:1,0\n", "SF:src/price.ts\nDA:1,1\n")):
            self.work = self.work.parent / str(n)
            report = self.fixture("coverage/lcov.info", data)
            if n == 2:
                os.utime(report, (1, 1))
            run = self.run_cli("start", "--goal", "Check existing tests", "--paths", web)
            self.assertEqual(run["verification"]["mode"], "TEST")
            self.assertTrue(run["gaps"])
            row = load(self.work / "metrics.json")["crapper"]["rows"][0]
            self.assertIsNone(row["crap"])
            self.assertIsNone(row["coverage"])
            self.assertGreater(row["complexity"], 0)

    def test_jacoco_cannot_supply_coverage_for_an_unmeasured_overload(self):
        self.fixture("pom.xml", "<project/>")
        java = self.fixture("src/main/java/Price.java", "class Price {\n int fee() { return 0; }\n"
                            " int fee(int n) { return n; }\n}")
        self.fixture("src/test/java/PriceTest.java", "class PriceTest {}")
        self.fixture("target/site/jacoco/jacoco.xml",
                     '<report><class name="Price"><method name="fee" line="2">'
                     '<counter type="INSTRUCTION" missed="1" covered="0"/></method></class></report>')
        self.run_cli("start", "--goal", "Review price", "--paths", java, "--scan-only", "Local names only")
        rows = load(self.work / "metrics.json")["crapper"]["rows"]
        self.assertEqual([row["coverage"] for row in rows], [0, None])

    def test_zero_and_unverifiable_test_counts_never_score_mutants(self):
        self.fixture("pom.xml", "<project/>")
        self.fixture("src/test/java/PriceTest.java", "class PriceTest {}")
        java = self.fixture("src/main/java/Price.java",
                            "class Price { boolean eligible(int n) { return n >= 50; } }")
        for index, (output, expected) in enumerate([
                ("Tests run: 0, Failures: 0", "ZERO_TESTS"), ("No tests found", "ZERO_TESTS"),
                ("Tests run: 1, Failures: 0, Errors: 0, Skipped: 1", "ZERO_TESTS"),
                ("BUILD SUCCESS", "BLOCKED")]):
            self.work = self.work.parent / str(index)
            run = self.run_cli("start", "--goal", "Check baseline", "--paths", java,
                               "--test-command", f'"{sys.executable}" -c "print(\'{output}\')"')
            self.assertEqual(run["verification"]["tests"], expected)
            self.assertTrue(run["gaps"])
            self.assertNotIn("counts", load(self.work / "metrics.json")["mutator"])

    def test_discovery_changes_invalidate_static_review(self):
        self.fixture("api/pom.xml", "<project/>")
        java = self.fixture("api/src/main/java/Value.java", "class Value { int v() { return 1; } }")
        self.run_cli("start", "--goal", "Review module", "--paths", java)
        self.fixture("api/src/test/java/ValueTest.java", "class ValueTest {}")
        self.assertEqual(self.run_cli("status", status=2)["status"], "BLOCKED")

    def test_broken_config_does_not_authorize_static_fallback(self):
        self.fixture("package.json", "{")
        web = self.fixture("price.js", "function price(n) { return n >= 50; }")
        run = self.run_cli("start", "--goal", "Check unknown module", "--paths", web)
        self.assertEqual(run["verification"]["mode"], "UNKNOWN")
        self.assertTrue(run["gaps"])

    def test_static_review_cannot_skip_the_behavior_role(self):
        self.fixture("package.json", '{"scripts":{"test":"vitest run"}}')
        web = self.fixture("ui.js", "function price(n) { return n >= 50; }")
        run = self.run_cli("start", "--goal", "Check legacy UI", "--paths", web)
        self.assertEqual(run["verification"]["mode"], "STATIC")
        role = "test_effectiveness"
        data = self.receive(role)
        for row in [*data["units"].values(), *data["candidates"].values()]:
            row.update(status="NOT_APPLICABLE", evidence="No test files exist.")
        rejected = self.submit(role, data, status=2)
        self.assertIn("regression risk", rejected["reason"])

    def test_removed_suite_cannot_be_silently_replaced_by_static_review(self):
        self.fixture("package.json", "{}")
        web = self.fixture("ui.js", "function price(n) { return n >= 50; }")
        test = self.fixture("ui.test.js", "test('price', () => expect(price(50)).toBe(true));")
        self.run_cli("start", "--goal", "Inspect names", "--paths", web, "--scan-only", "Rename only")
        self.complete()
        self.run_cli("finish")
        before = self.work
        self.work = before.parent / "after"
        test.unlink()
        run = self.run_cli("start", "--after", before)
        self.assertIn("disappeared", run["gaps"][0]["reason"])
        self.complete()
        self.assertEqual(self.run_cli("finish", status=1)["status"], "PARTIAL")

    def test_explicit_baseline_without_mutation_sites(self):
        self.fixture("package.json", "{}")
        web = self.fixture("ui.js", "function price() { return 50; }")
        self.fixture("ui.test.js", "test('price', () => expect(price()).toBe(50));")
        for n, (message, status) in enumerate([("# pass 0", "ZERO_TESTS"), ("# pass 1", "EXECUTED"),
                                               ("Tests: 1 passed, 1 total", "EXECUTED")]):
            self.work = self.work.parent / str(n)
            run = self.run_cli("start", "--goal", "Check tests", "--paths", web, "--test-command",
                               f'"{sys.executable}" -c "print(\'{message}\')"')
            self.assertEqual(run["verification"]["tests"], status)
            self.assertEqual(run["mutator"], "scan")
            self.assertEqual(bool(run["gaps"]), status != "EXECUTED")

    def test_crapper_existing_reports_distinguish_missing_from_zero(self):
        source = self.fixture("src/price.js", "function price(n) { return n >= 50; }")
        for data, expected in [("", ":coverage nil, :crap nil"),
                               ("SF:src/price.js\nDA:1,0\nend_of_record\n", ":coverage 0.0, :crap 2.0")]:
            self.fixture("coverage/lcov.info", data)
            proc = subprocess.run([sys.executable, "-B", RUN, "crapper", "--edn", "--use-existing-coverage", source],
                                  cwd=self.project, capture_output=True, encoding="utf-8")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn(expected, proc.stdout)
            self.assertFalse((self.project / ".metrics").exists())

    def test_analysis_launcher_isolates_reports_and_cleans_up(self):
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=self.project)

        def state():
            return (git("status", "--porcelain", "-uall"),
                    {p.relative_to(self.project): p.read_bytes() if p.is_file() else None
                     for p in self.project.rglob("*") if ".git" not in p.parts})

        temp = self.work.parent / "scratch"
        temp.mkdir()
        env = dict(os.environ, TMPDIR=str(temp), TEMP=str(temp), TMP=str(temp))

        def analyze(*args, code=0):
            before = state()
            proc = subprocess.run([sys.executable, "-B", RUN, *args], cwd=self.project,
                                  capture_output=True, encoding="utf-8", env=env)
            self.assertEqual(proc.returncode, code, proc.stderr + proc.stdout)
            self.assertNotIn("Wrote ", proc.stderr)
            self.assertEqual(before, state())
            self.assertEqual(list(temp.glob("code-simply-*")), [])
            return proc.stdout

        git("init", "-q")
        self.file.rename(self.project / "price.py")
        self.fixture("test_price.py", "import price, unittest\nclass T(unittest.TestCase):\n"
                     "    def test_price(self): self.assertTrue(price.eligible(50))\n")
        self.fixture("reports.py", "from pathlib import Path\nimport sys\n"
                     "for name in ['.metrics', '.review']:\n"
                     "    Path(name).mkdir(exist_ok=True)\n"
                     "    (Path(name) / 'report.edn').write_text('temporary')\n"
                     "print('generated reports', flush=True)\nsys.exit(int(sys.argv[1]))\n")
        git("add", ".")
        git("-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "base")
        self.fixture("price.py", SOURCE + "\n")
        self.assertIn("eligible", analyze("crapper", "--no-coverage", "--changed"))
        self.assertTrue(analyze("dryer", "--edn", "price.py"))
        self.assertIn("generated reports", analyze("crapper", "--coverage-command",
                      f'"{sys.executable}" reports.py 0', "price.py"))
        for name in [".review/report.edn", ".metrics/crap.edn", ".metrics/dry.edn",
                     ".metrics/mutate/price.edn", "target/mutator-backup/price.py", ".gitignore"]:
            self.fixture(name, "preserve this file")
        for _ in range(2):
            analyze("crapper", "--no-coverage", "price.py")
            analyze("dryer", "price.py")
        analyze("mutator", "--scan", "--no-coverage", "price.py")
        analyze("mutator", "--coverage-command", f'"{sys.executable}" reports.py 7', "price.py", code=7)
        self.assertIn("100.0%", analyze("mutator", "--no-coverage", "--test-command",
                      f'"{sys.executable}" -B -m unittest', "price.py"))

    def test_review_rejects_project_work_directory(self):
        self.work = self.project / ".review"
        result = self.run_cli("start", "--goal", "Inspect", "--paths", self.file, status=2)
        self.assertIn("outside the project", result["reason"])
        self.assertFalse(self.work.exists())

    def test_interrupted_project_copy_preserves_evidence(self):
        with patch.object(sys, "path", [str(RUN.parent), *sys.path]):
            from measure import project_copy

        self.work.mkdir()
        evidence = self.work / "metrics.json"
        evidence.write_bytes(b"{}")
        with self.assertRaises(KeyboardInterrupt):
            with project_copy(self.project, [self.file], work=self.work) as (copy, targets):
                targets[0].write_bytes(b"temporary")
                (copy / ".review").mkdir()
                raise KeyboardInterrupt()
        self.assertEqual(list(self.work.iterdir()), [evidence])
        self.assertEqual(evidence.read_bytes(), b"{}")
        self.assertEqual(self.file.read_text(encoding="utf-8"), SOURCE)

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
        report = self.run_cli("start", "--profile", "legacy", "--goal", "Check duplicates", "--paths", js,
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
