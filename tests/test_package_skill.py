from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "code-simply"


class SkillPackage(unittest.TestCase):
    def build(self, folder):
        output = folder / "code simply.zip"
        subprocess.run([sys.executable, ROOT / "scripts/package_skill.py", "--output", output],
                       cwd=folder, check=True, stdout=subprocess.PIPE)
        return output

    def test_single_entry_point(self):
        self.assertFalse((ROOT / "SKILL.md").exists())
        self.assertFalse((ROOT / "agents/openai.yaml").exists())
        self.assertIn("name: code-simply", (SKILL / "SKILL.md").read_text(encoding="utf-8"))
        self.assertIn("$code-simply", (SKILL / "agents/openai.yaml").read_text(encoding="utf-8"))

    def test_archive_matches_installable_directory(self):
        with TemporaryDirectory() as folder:
            with ZipFile(self.build(Path(folder))) as bundle:
                expected = ["code-simply/" + name for name in
                            ("SKILL.md", "agents/openai.yaml", "LICENSE", "SOURCES.md")]
                self.assertCountEqual(bundle.namelist(), expected)
                for name in expected:
                    self.assertEqual(bundle.read(name), (ROOT / name).read_bytes(), name)
                self.assertIn(b"Copyright (c) 2025 Addy Osmani", bundle.read("code-simply/SOURCES.md"))

    def test_reproducible_build(self):
        with TemporaryDirectory() as folder:
            first = self.build(Path(folder)).read_bytes()
            self.assertEqual(first, self.build(Path(folder)).read_bytes())
