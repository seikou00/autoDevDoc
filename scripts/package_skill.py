"""Build code-simply with local Python or the pinned Windows x86 interpreter."""

import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from run import libraries

ROOT = Path(__file__).resolve().parents[1]


def contents(embed_python):
    for name in ("SKILL.md", "LICENSE", "agents/openai.yaml", "references/tools.md",
                 "scripts/run.py", "scripts/java_scope.py", "scripts/spotless.py",
                 "tools/SOURCES.md", "tools/java/checkstyle.xml", "tools/java/SHA256SUMS",
                 "tools/java/spotless.xml", "tools/java/cmbcodestyle.eclipse.xml",
                 "tools/java/licenses/NOTICES.txt", "tools/java/licenses/Checkstyle-LGPL-2.1.txt",
                 "tools/java/licenses/checkstyle-9.3-sources.jar"):
        yield name, (ROOT / name).read_bytes()
    for jar in libraries():
        yield jar.relative_to(ROOT).as_posix(), jar.read_bytes()
    if embed_python:
        for row in (ROOT / "scripts/win32-runtime.sha256").read_text(encoding="ascii").splitlines():
            expected, name = row.split()
            data = (ROOT / "code-simply/runtime" / name).read_bytes()
            if sha256(data).hexdigest() != expected:
                raise ValueError(f"Changed Windows runtime file: {name}")
            yield "runtime/" + name, data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--embed-python", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    default = "code-simply-offline-embedded.zip" if args.embed_python else "code-simply.zip"
    output = args.output or ROOT / default
    with NamedTemporaryFile(delete=False, dir=output.parent) as tmp:
        archive = Path(tmp.name)
    try:
        with ZipFile(archive, "w") as bundle:
            for name, data in contents(args.embed_python):
                bundle.writestr(ZipInfo("code-simply/" + name), data, compress_type=ZIP_DEFLATED)
        archive.replace(output)
    finally:
        archive.unlink(missing_ok=True)
    print(output, output.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
