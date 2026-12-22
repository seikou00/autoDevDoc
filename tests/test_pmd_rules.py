"""Require a positive finding from every rule in the bundled PMD profile."""

import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(os.environ.get("REVIEW_SKILL", Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(ROOT / "scripts"))
import review_java


class PmdRules(unittest.TestCase):
    def test_all_java_rules(self):
        profile = ET.parse(review_java.TOOLS / "pmd.xml")
        expected = {node.attrib["ref"].rsplit("/", 1)[1] for node in profile.findall("{*}rule")}
        self.assertEqual(len(expected), 23)
        fixture = Path(__file__).parent / "fixtures/PmdSignals.java"
        with TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            clean = folder / "Clean.java"
            clean.write_text("class Clean { int twice(int n) { return n * 2; } }", encoding="utf-8")
            suppressed = folder / "Suppressed.java"
            suppressed.write_text("class Suppressed { boolean test(String s) {\n"
                                  "    return s.equals(null); // NOPMD\n} }", encoding="utf-8")
            files = [str(fixture), str(clean), str(suppressed)]
            report = review_java.analyze("pmd", files, folder, profile="legacy")
        self.assertEqual(report["gaps"], [])
        findings = report["findings"]
        self.assertEqual({row["rule"] for row in findings if row["file"] == str(fixture)}, expected)
        self.assertFalse(any(row["file"] == str(clean) for row in findings))
        self.assertEqual([(row["rule"], row.get("suppressed")) for row in findings
                          if row["file"] == str(suppressed)], [("EqualsNull", "nopmd")])
