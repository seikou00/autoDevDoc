"""Exercise the compact protocol with real CLI runs and synthetic stress cases."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(os.environ.get("REVIEW_SKILL", Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(ROOT / "scripts"))
import review_batches as batches
from review_record import DIMENSIONS, read


def write(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def passing(task):
    packet = read(Path(task["input"]))
    passed = {key: [unit["line"], "Checked the returned value and callers."]
              for key, unit in packet["units"].items()}
    passed.update({key: "Checked the bound against the inclusive contract."
                   for key in packet["candidates"]})
    return {"receipt": task["receipt"], "batch": task["batch"], "passed": passed}


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="review batches ")
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name).resolve() / "work"
        self.root = self.work.parent / "project"
        self.root.mkdir()
        self.file = self.root / "prices.py"
        self.file.write_text("def eligible(price):\n    return price >= 50\n", encoding="utf-8")

    def cli(self, action, *args, status=0):
        run = ROOT / "scripts/run.py"
        proc = subprocess.run([sys.executable, "-B", run, "review", action, "--work", self.work, *args],
                              cwd=self.root, capture_output=True, encoding="utf-8")
        self.assertEqual(proc.returncode, status, proc.stderr + proc.stdout)
        return json.loads(proc.stdout)

    def start(self):
        return self.cli("start", "--paths", self.file, "--goal", "Review prices", "--scan-only", "Static review")

    def receive(self, role):
        prompt = (self.work / "prompts" / f"{role}.md").read_text(encoding="utf-8")
        self.assertIn("--batches", prompt.splitlines()[-1])
        self.assertNotIn("Read manifest.json", prompt)
        return self.cli("receive", role, "--batches", "--ticket", prompt.split()[-1].strip("'"))

    def save(self, task, reply, status=0):
        write(task["reply"], reply)
        return self.cli("checkpoint", task["role"], str(task["batch"]), status=status)

    def test_dispatch_projection_and_complete(self):
        self.start()
        requests = self.cli("dispatch", "--all", "--field", "message")
        self.assertEqual(set(requests), set(DIMENSIONS))
        exported = self.cli("status", "--brief", status=1)["progress"]
        self.assertTrue(all(e["stage"] == "DISPATCH_EXPORTED" for e in exported.values()))
        for role, request in requests.items():
            self.assertEqual(request, self.cli("dispatch", role, "--field", "message"))
            outbound = self.work / (role + ".outbound")
            write(outbound, request)
            task = self.receive(role)
            packet = read(Path(task["input"]))
            context = read(Path(task["context"]))
            self.assertEqual(context["role"], role)
            self.assertEqual("modules" in context, role == "test_effectiveness")
            self.assertEqual(packet["candidates"], read(self.work / "inventory.json")["candidates"][role])
            self.assertEqual(task["total"], 1)
            self.assertIn("checkpoint", task["checkpoint"])
            result = self.save(task, passing(task))
            self.assertEqual(result["units"], 2)
            self.assertIn("def eligible", read(Path(result["output"]))["units"]["U2"]["quote"])
            self.cli("submit", role, "--agent-id", "host-" + role, "--request", outbound)
        report = self.cli("finish")
        self.assertEqual(report["status"], "COMPLETE")
        for detail in report["progress"].values():
            self.assertEqual(detail["stage"], "SUBMITTED")
            self.assertEqual(detail["batches"]["saved"], 1)
            self.assertGreater(detail["batches"]["reply_bytes"], 0)
            self.assertEqual(set(detail["timing"]), {"dispatch", "receive", "merged", "submit"})

    def test_grouping_resume_and_tamper(self):
        self.file.write_text("".join(f"def read{i}(x):\n    return x\n" for i in range(35)))
        role = "readability"
        self.assertEqual(self.start()["batches"][role], 2)
        task = self.receive(role)
        reply = passing(task)
        a, b = (reply["passed"].pop(k)[0] for k in ("U2", "U3"))
        reply["groups"] = [{"units": {"U2": a, "U3": b}, "evidence": "Both return x unchanged."}]
        for bad in (dict(reply, receipt="wrong"), dict(reply, batch=2), dict(reply, groups=[]),
                    dict(reply, groups=reply["groups"] * 2)):
            self.save(task, bad, status=2)
        second = self.save(task, reply)
        self.assertEqual(second, self.receive(role))
        self.assertEqual(second["batch"], 2)
        detail = self.cli("status", "--brief", status=1)["progress"][role]
        self.assertEqual(detail["stage"], "REVIEWING")
        self.assertEqual(detail["missing_units"], 4)
        self.assertEqual(detail["batches"]["saved"], 1)
        self.assertEqual(self.cli("status", status=1)["progress"][role]["missing_units"],
                         ["U33", "U34", "U35", "U36"])
        self.assertEqual(self.cli("finish", status=1)["status"], "INCOMPLETE")
        self.assertFalse((self.work / f"{role}.result.json").exists())
        path = Path(second["input"])
        original = path.read_bytes()
        good = passing(second)
        path.write_text("{}")
        self.assertIn("Modified", self.save(second, good, 2)["reason"])
        path.write_bytes(original)
        result = self.save(second, good)
        self.assertEqual(result["units"], 36)
        waiting = self.cli("status", "--brief", status=1)["progress"][role]
        self.assertEqual(waiting["stage"], "AWAITING_SUBMIT")
        self.assertEqual(waiting["missing_units"], 0)
        self.assertEqual(self.receive(role), result)
        saved = path.parent / "1.saved.json"
        data = read(saved)
        data["data"]["result"]["units"]["U2"]["evidence"] = "edited"
        write(saved, data)
        self.assertIn("checkpoint", self.cli("submit", role, "--agent-id", "host1", status=2)["reason"])

    def test_blocked_batch_and_fixed_review(self):
        self.start()
        role = "readability"
        task = self.receive(role)
        good = passing(task)
        blocked = passing(task)
        blocked["passed"].pop("U2")
        blocked["rows"] = {"U2": {"status": "BLOCKED", "evidence": "Missing caller", "findings": []}}
        self.assertTrue(self.save(task, blocked)["blocked"])
        self.cli("submit", role, "--agent-id", "owner")
        self.save(task, good)
        self.cli("submit", role, "--agent-id", "other", status=2)
        self.cli("submit", role, "--agent-id", "owner")
        self.assertIn("already submitted", self.save(task, good, 2)["reason"])

    def test_dispatch_all_fails_closed(self):
        self.start()
        (self.work / "prompts/maintainability.md").write_bytes(b"modified")
        self.assertIn("Modified prompt", self.cli("dispatch", "--all", status=2)["reason"])
        self.assertFalse(list(self.work.glob("*.timing.json")))

    def test_changed_inputs_and_cross_batch_finding(self):
        self.file.write_text("".join(f"def read{i}(x):\n    return x\n" for i in range(33)))
        self.start()
        role = "readability"
        first = self.receive(role)
        reply = passing(first)
        original = self.file.read_bytes()
        self.file.write_bytes(original + b"# changed\n")
        self.assertIn("Changed", self.save(first, reply, 2)["reason"])
        self.file.write_bytes(original)
        row = {"status": "FINDING", "evidence": "The name omits the unit.", "findings": ["F1"]}
        def flag(data, key):
            line, _ = data["passed"].pop(key)
            data.setdefault("rows", {})[key] = dict(row, line=line)
            return {"unit": key, "line": line}

        loc = flag(reply, "U2")
        second = self.save(first, reply)
        last = passing(second)
        other = flag(last, "U33")
        self.assertIn("finding links", self.save(second, last, 2)["reason"])
        self.assertEqual(self.cli("status", "--brief", status=1)["progress"][role]["stage"], "CHECK_MERGE")
        last["findings"] = {"F1": {"locations": [loc, other], "example": "read0", "impact": "Ambiguous unit",
                                   "change": "Add units", "tradeoff": "Longer names", "verify": "Check callers"}}
        result = self.save(second, last)
        self.assertEqual(result["findings"], 1)
        path = Path(result["output"])
        tampered = read(path)
        tampered["units"]["U2"]["evidence"] = "Rewritten evidence."
        write(path, tampered)
        self.cli("submit", role, "--agent-id", "host1", status=2)
        self.receive(role)
        self.cli("submit", role, "--agent-id", "host1")
        brief = self.cli("status", "--brief", status=1)
        self.assertEqual(len(brief["findings"]["readability.F1"]["locations"]), 2)


class Packets(unittest.TestCase):
    def test_315_units_and_high_mutation_count(self):
        units = {f"U{i}": {"file": "Prices.java", "name": f"read{i}", "line": i, "end": i}
                 for i in range(1, 316)}
        sites = {f"C{i}": {"file": "Prices.java", "check": "mutation", "line": 1, "original": "0"}
                 for i in range(1, 700)}
        role = "test_effectiveness"
        index = {"units": units, "candidates": {role: sites}}
        pages = list(batches.packets(index, role, {"crapper": {}, "mutator": {}}))
        self.assertCountEqual([k for page in pages for k in page["units"]], units)
        self.assertCountEqual([k for page in pages for k in batches.candidate_ids(page)], sites)
        for page in pages:
            self.assertLessEqual(len(page["units"]), batches.UNIT_LIMIT)
            self.assertLessEqual(len(page["candidates"]), batches.CANDIDATE_LIMIT)
            self.assertCountEqual(page["units"], page["individual"])
        first = dict(pages[0], batch=1)
        bad = {"receipt": "r", "batch": 1,
               "groups": [{"candidates": ["C1", "C2"], "evidence": "Same shape."}]}
        with self.assertRaisesRegex(ValueError, "high-risk"):
            batches.expand(first, bad, role, "r")
        bad["groups"] = [{"units": {"U1": 1, "U2": 2}, "evidence": "Same shape."}]
        with self.assertRaisesRegex(ValueError, "Individual"):
            batches.expand(first, bad, role, "r")

    def test_lossless_pairs_and_repeated_ids(self):
        def span(i):
            return {"file": f"{i}.java", "start_line": 1, "end_line": 5}
        role = "maintainability"
        pairs = {}
        for i in range(125):
            for j in range(i+1, 125):
                pairs[f"C{len(pairs)+1}"] = dict(check="duplicate", left=span(i), right=span(j),
                                                  score=0.99, language="java", left_nodes=25, right_nodes=27)
        index = {"units": {}, "candidates": {role: pairs}}
        restored = {}
        for n, packet in enumerate(batches.packets(index, role, {}), 1):
            packet["batch"] = n
            for group in packet["duplicates"].values():
                a = packet["spans"][group["left"]]
                for key, right in group["links"].items():
                    b = packet["spans"][right]
                    self.assertNotIn(key, restored)
                    restored[key] = dict(check="duplicate", score=group["score"], language=group["language"],
                                         left=pairs[key]["left"], right=pairs[key]["right"],
                                         left_nodes=a["nodes"], right_nodes=b["nodes"])
                    self.assertEqual(a, dict(pairs[key]["left"], nodes=25))
                    self.assertEqual(b, dict(pairs[key]["right"], nodes=27))
            reply = dict(receipt="r", batch=n, passed={g: "Each belongs to its own policy."
                                                       for g in packet["duplicates"]})
            result = batches.expand(packet, reply, role, "r")
            self.assertCountEqual(result["candidates"], batches.candidate_ids(packet))
            reply["passed"][next(iter(result["candidates"]))] = "Outside ownership."
            with self.assertRaisesRegex(ValueError, "Repeated"):
                batches.expand(packet, reply, role, "r")
        self.assertEqual(restored, pairs)

    def test_non_transitive_similarity(self):
        rows = []
        for key, a, b, score in [("C1", "a", "b", .9), ("C2", "b", "c", .88)]:
            rows.append((key, dict(language="java", score=score, left_nodes=15, right_nodes=15,
                                  left=dict(file=a, start_line=1, end_line=3),
                                  right=dict(file=b, start_line=1, end_line=3))))
        result = batches.group_pairs(rows)
        self.assertEqual(len(result["duplicates"]), 2)
        self.assertEqual(batches.candidate_ids(dict(result, candidates={})), ["C1", "C2"])
