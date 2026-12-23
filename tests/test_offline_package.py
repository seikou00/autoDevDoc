"""Check offline archives on every host and load native parsers on compatible Windows hosts."""

import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import sysconfig
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
WHEELS = ROOT / "code-simply/wheels"


class OfflinePackage(unittest.TestCase):
    def build(self, *args, wheels=WHEELS):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        output = Path(work.name) / "skill.zip"
        subprocess.run([sys.executable, "-B", ROOT / "scripts/package_skill.py",
                        "--wheels", wheels, "--output", output, *args],
                       check=True, capture_output=True)
        return output

    def check_wheel(self, bundle, wheel):
        platform = wheel.stem.rsplit("-", 1)[-1]
        with ZipFile(wheel) as source:
            for name in source.namelist():
                data = bundle.read(f"code-simply/vendor/{platform}/{name}")
                self.assertEqual(data, source.read(name))
            extension, = (name for name in source.namelist() if name.endswith(".pyd"))
            binary = source.read(extension)
        pe_offset, = struct.unpack_from("<I", binary, 0x3C)
        signature, machine = struct.unpack_from("<4sH", binary, pe_offset)
        self.assertEqual(signature, b"PE\0\0")
        self.assertEqual(machine, {"win32": 0x14C, "win_amd64": 0x8664}[platform])
        return platform, extension.split("/")[0]

    def test_local_python(self):
        archive = self.build()
        with ZipFile(archive) as bundle:
            names = bundle.namelist()
            self.assertFalse(any(n.startswith("code-simply/runtime/") or
                                 n.endswith((".whl", ".dll", ".exe")) for n in names))
            self.assertNotIn("code-simply/scripts/requirements-multi.txt", names)
            self.assertEqual(bundle.read("code-simply/SKILL.md"), (ROOT / "code-simply/SKILL.md").read_bytes())
            extensions = {self.check_wheel(bundle, wheel) for wheel in WHEELS.glob("*.whl")}
            self.assertEqual(extensions, {(platform, module) for platform in ("win32", "win_amd64")
                                          for module in ("tree_sitter", "tree_sitter_java")})
            bundle.extractall(archive.parent)
        run = archive.parent / "code-simply/scripts/run.py"
        result = subprocess.run([sys.executable, "-I", "-S", "-B", run, "spotless", "check"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("SKIPPED", result.stdout)

        # Cover a user extracting over an old standard install. Never bootstrap pip.
        (run.parent / "requirements-multi.txt").write_text("", encoding="utf-8")
        cache = archive.parent / "cache"
        command = [sys.executable, "-I", "-S", "-B", "-X", "utf8", run, "setup"]
        env = dict(os.environ, CODE_SIMPLY_CACHE=str(cache), PIP_NO_INDEX="1")
        platform = sysconfig.get_platform().replace("-", "_")
        if (platform, sys.implementation.cache_tag) in {("win_amd64", "cpython-310"), ("win32", "cpython-312")}:
            result = subprocess.run(command, capture_output=True, encoding="utf-8", env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            vendor = run.parents[1] / "vendor" / platform
            for module in ("tree_sitter", "tree_sitter_java"):
                self.assertIn(str(vendor / module), result.stdout)
            next((vendor / "tree_sitter_java").glob("*.pyd")).unlink()
        result = subprocess.run(command, capture_output=True, encoding="utf-8", env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("do not download or install dependencies", result.stderr)
        self.assertIn("64-bit CPython 3.10", result.stderr)
        self.assertIn("32-bit CPython 3.12", result.stderr)
        self.assertFalse(cache.exists())

    def test_reject_missing_or_corrupt_windows_wheel(self):
        with TemporaryDirectory() as directory:
            wheels = shutil.copytree(WHEELS, Path(directory) / "wheels")
            wheel = next(wheels.glob("tree_sitter-*-win_amd64.whl"))
            wheel.unlink()
            with self.assertRaises(subprocess.CalledProcessError) as missing:
                self.build(wheels=wheels)
            self.assertIn(b"Missing win_amd64 wheel", missing.exception.stderr)
            wheel.write_bytes(b"corrupt")
            with self.assertRaises(subprocess.CalledProcessError) as corrupt:
                self.build(wheels=wheels)
            self.assertIn(b"Unverified parser wheel", corrupt.exception.stderr)

    def test_embedded_python(self):
        with ZipFile(self.build("--embed-python")) as bundle:
            names = bundle.namelist()
            self.assertFalse(any(n.endswith(".whl") or "/vendor/" in n for n in names))
            for name in ("python.exe", "python312.zip", "python312.dll",
                         "tree_sitter/_binding.pyd", "tree_sitter_java/_binding.pyd"):
                self.assertIn("code-simply/runtime/" + name, names)
