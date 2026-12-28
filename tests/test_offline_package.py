"""Exercise the archives in isolation and verify the ready-to-copy Windows directory."""

from hashlib import sha256
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


class OfflinePackage(unittest.TestCase):
    def build(self, *args):
        work = TemporaryDirectory(prefix="code simply ")
        self.addCleanup(work.cleanup)
        output = Path(work.name) / "skill.zip"
        subprocess.run([sys.executable, "-B", ROOT / "scripts/package_skill.py",
                        "--output", output, *args], check=True, capture_output=True)
        return output

    def run_tool(self, folder, *args, status=0):
        run = folder / "code-simply/scripts/run.py"
        result = subprocess.run([sys.executable, "-I", "-S", "-B", "-X", "utf8", run, *args],
                                cwd=folder, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, status, result.stderr + result.stdout)
        return result.stdout

    def test_local_python_without_site_packages(self):
        archive = self.build()
        with ZipFile(archive) as bundle:
            files = bundle.namelist()
            self.assertFalse(any("/runtime/" in n or "tree_sitter" in n or "/pmd/" in n for n in files))
            self.assertEqual(sorted(n.rsplit("/", 1)[-1] for n in files if n.endswith(".py")),
                             ["java_scope.py", "run.py", "spotless.py"])
            bundle.extractall(archive.parent)
        self.assertIn("verified", self.run_tool(archive.parent, "doctor"))
        self.assertIn("SKIPPED", self.run_tool(archive.parent, "spotless", "check"))
        self.assertEqual(archive.read_bytes(), self.build().read_bytes())

    def test_windows_files_and_skill_mirror(self):
        archive = self.build("--embed-python")
        with ZipFile(archive) as bundle:
            self.assertIsNone(bundle.testzip())
            files = {p.relative_to(ROOT).as_posix() for p in (ROOT / "code-simply").rglob("*")
                     if p.is_file() and "__pycache__" not in p.parts}
            self.assertEqual(set(bundle.namelist()), files)
            for name in files:
                self.assertEqual(bundle.read(name), (ROOT / name).read_bytes(), name)
            for pin in (ROOT / "scripts/win32-runtime.sha256").read_text(encoding="ascii").splitlines():
                checksum, name = pin.split()
                data = bundle.read("code-simply/runtime/" + name)
                self.assertEqual(sha256(data).hexdigest(), checksum)
                if name.endswith((".exe", ".dll", ".pyd")):
                    offset = struct.unpack_from("<I", data, 60)[0]
                    self.assertEqual(data[offset:offset+6], b"PE\0\0L\x01", name)
            bundle.extractall(archive.parent)
        (archive.parent / "示例.java").write_bytes(b"import java.io.File;\nclass Demo {}\n")
        self.assertIn("示例.java:1:8 [UnusedImports]",
                      self.run_tool(archive.parent, "checkstyle", "--paths", "示例.java", status=1))

    def test_damaged_library_is_blocked(self):
        archive = self.build()
        with ZipFile(archive) as bundle:
            bundle.extractall(archive.parent)
        jar = next((archive.parent / "code-simply/tools/java/checkstyle").glob("*.jar"))
        jar.write_bytes(b"bad")
        self.assertIn("Checksum mismatch", self.run_tool(archive.parent, "doctor", status=2))
