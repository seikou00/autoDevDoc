"""Verify both Java-only distributions without executing Windows binaries."""

from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


class OfflinePackage(unittest.TestCase):
    def build(self, *args):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        output = Path(work.name) / "skill.zip"
        subprocess.run([sys.executable, "-B", ROOT / "scripts/package_skill.py",
                        "--wheels", ROOT / "code-simply/wheels", "--output", output, *args],
                       check=True, capture_output=True)
        return output

    def test_local_python(self):
        archive = self.build()
        with ZipFile(archive) as bundle:
            names = bundle.namelist()
            self.assertFalse(any(n.startswith("code-simply/runtime/") or
                                 n.endswith((".whl", ".dll", ".exe")) for n in names))
            self.assertNotIn("code-simply/scripts/requirements-multi.txt", names)
            self.assertEqual(bundle.read("code-simply/SKILL.md"), (ROOT / "code-simply/SKILL.md").read_bytes())
            for wheel in (ROOT / "code-simply/wheels").glob("*.whl"):
                with ZipFile(wheel) as source:
                    for name in source.namelist():
                        self.assertEqual(bundle.read("code-simply/vendor/win32/" + name), source.read(name))
            bundle.extractall(archive.parent)
        run = archive.parent / "code-simply/scripts/run.py"
        result = subprocess.run([sys.executable, "-I", "-S", "-B", run, "spotless", "check"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("SKIPPED", result.stdout)
        if sys.platform != "win32":
            result = subprocess.run([sys.executable, "-I", "-S", "-B", run, "doctor"],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("32-bit CPython 3.12", result.stderr)

    def test_embedded_python(self):
        with ZipFile(self.build("--embed-python")) as bundle:
            names = bundle.namelist()
            self.assertFalse(any(n.endswith(".whl") or "/vendor/" in n for n in names))
            for name in ("python.exe", "python312.zip", "python312.dll",
                         "tree_sitter/_binding.pyd", "tree_sitter_java/_binding.pyd"):
                self.assertIn("code-simply/runtime/" + name, names)
