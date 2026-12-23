"""Exercise the public CLI from a project outside the skill directory."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(os.environ.get("REVIEW_SKILL", Path(__file__).resolve().parents[1])) / "scripts"
JAVA = """import java.util.Map;
import java.net.Socket;
import static java.util.Objects.requireNonNull;
class Download {
    static final int LIMIT = 4096;
    void process(
        Map<String, Object> entries, int n, int a, int b,
        int c, int d, String... options) throws Exception {
        requireNonNull(entries);
        String note = "not a } try {"; // try { Socket
        try (var src = open()) {
            if (n > 0) {
                try {
                    for (var row : entries.entrySet()) {
                        try { write("export row", 42); }
                        catch (Exception ignored) { /* TODO */ }
                    }
                } finally { close(); }
            }
        } catch (Exception e) { throw e; }
    }
    void empty() {}
}
"""


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="review case ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "Download.java").write_text(JAVA, encoding="utf-8")

    def invoke(self, *args, code=0):
        proc = subprocess.run([sys.executable, *args], cwd=self.root, capture_output=True,
                              encoding="utf-8")
        self.assertEqual(proc.returncode, code, proc.stderr + proc.stdout)
        return json.loads(proc.stdout) if proc.stdout else None

    def scan(self, *args, code=0):
        return self.invoke(SCRIPTS / "run.py", "scan", "--profile", "legacy", *args, code=code)

    def test_method_bounds_and_independent_try_depth(self):
        report = self.scan("Download.java", "--lines", "16")
        main, empty = report["files"][0]["methods"]
        self.assertEqual((main["line"], main["end"], main["lines"]), (6, 21, 16))
        self.assertEqual((main["parameters"], main["depth"], main["try_depth"]), (7, 5, 3))
        self.assertEqual(main["try_path"], [11, 13, 15])
        self.assertEqual(empty["depth"], 0)
        flags = report["findings"]
        self.assertEqual([f["value"] for f in flags if f["check"] == "unused_import"], ["Socket"])
        self.assertEqual([f["value"] for f in flags if f["check"] == "magic_number"], ["42"])
        self.assertEqual([f["line"] for f in flags if f["check"] == "empty_handler"], [16])
        self.assertEqual([f["line"] for f in flags if f["check"] == "lines"], [6])

    def test_group_literals_without_truncating_occurrences(self):
        (self.root / "Notes.java").write_text('class Notes { void f(){' +
            'log("export row");' * 9 + '} }', encoding="utf-8")
        result = self.scan("Download.java", "Notes.java", "Notes.java")
        duplicates = [f for f in result["findings"] if f["check"] == "repeated_string"]
        self.assertEqual(len(duplicates), 1)
        self.assertEqual(len(duplicates[0]["locations"]), 10)
        self.assertEqual(len({p["column"] for p in duplicates[0]["locations"][1:]}), 9)

    def test_typescript_and_python_aliases_and_nested_callables(self):
        (self.root / "ui.tsx").write_text(
            'import type {T as Props, X as Unused} from "ui";\n'
            'export const Card = (props: Props) => <div>{props.name}</div>', encoding="utf-8")
        (self.root / "worker.py").write_text(
            'import os as stale, sys\n'
            'def run(x, /, *, y):\n    if x:\n        def nested():\n'
            '            if y: print(sys.argv)\n', encoding="utf-8")
        result = self.scan("ui.tsx", "worker.py")
        flags = [f["value"] for f in result["findings"] if f["check"] == "unused_import"]
        self.assertEqual(flags, ["Unused", "stale"])
        outer, inner = result["files"][1]["methods"]
        self.assertEqual((outer["parameters"], outer["depth"], inner["depth"]), (2, 1, 1))

    def test_incomplete_inputs_do_not_look_clean(self):
        (self.root / "Broken.java").write_text("class Broken { void f( {", encoding="utf-8")
        data = self.scan("Broken.java", "unknown.xyz", "absent.py", code=1)
        self.assertTrue(data["files"][0]["parse_errors"])
        self.assertEqual(len(data["gaps"]), 3)
        self.scan("Download.java", "--output", "saved.json")
        self.scan("Download.java", "--output", "saved.json", code=2)

    def test_changed_scope_and_review_record(self):
        def git(*args):
            subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)
        git("init")
        git("add", "Download.java")
        (self.root / "x y.js").write_text('export function v(){return 10;}', encoding="utf-8")
        data = self.scan("--changed")
        self.assertEqual({f["file"] for f in data["files"]}, {"Download.java", "x y.js"})
        scan = self.root / "result.json"
        scan.write_text(json.dumps(data), encoding="utf-8")
        log = self.root / "record.json"
        check = (SCRIPTS / "check_review.py", scan, log)
        self.invoke(*check, "--init")
        record = json.loads(log.read_text(encoding="utf-8"))
        self.assertTrue(self.invoke(*check, code=1)["unresolved"])
        for row in record["units"].values():
            row.update(dict.fromkeys(row, "clear"))
        record["candidates"] = dict.fromkeys(record["candidates"], "dismissed fixture")
        log.write_text(json.dumps(record), encoding="utf-8")
        self.assertFalse(self.invoke(*check)["unresolved"])
        record["units"].popitem()
        record["candidates"].popitem()
        log.write_text(json.dumps(record), encoding="utf-8")
        self.assertEqual(len(self.invoke(*check, code=1)["unresolved"]), 5)


if __name__ == "__main__":
    unittest.main()
