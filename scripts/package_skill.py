"""Pass --wheels code-simply/wheels for the Windows 10 x86 / Java 8 offline package."""

import argparse
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, ZIP_STORED
from tempfile import NamedTemporaryFile
import review_java

ROOT = Path(__file__).resolve().parents[1]


def add_runtime(bundle, wheels):
    # Read only the pinned original CPython files. Ignore any local site or cache files.
    for row in (ROOT / "scripts/win32-runtime.sha256").read_text(encoding="ascii").splitlines():
        expected, name = row.split()
        data = (ROOT / "code-simply/runtime" / name).read_bytes()
        if sha256(data).hexdigest() != expected:
            raise ValueError(f"Changed Windows runtime file: {name}")
        bundle.writestr("code-simply/runtime/" + name, data)
    for wheel in wheels:
        bundle.write(wheel, "code-simply/wheels/" + wheel.name, compress_type=ZIP_STORED)
        # The embedded interpreter imports from its own directory without pip.
        with ZipFile(wheel) as package:
            for name in package.namelist():
                if ".." in Path(name).parts or name.startswith(("/", "\\")) or "\\" in name:
                    raise ValueError(f"Unexpected wheel path: {name}")
                bundle.writestr("code-simply/runtime/" + name, package.read(name))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheels", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    default = "code-simply-offline.zip" if args.wheels else "code-simply.zip"
    output = args.output or ROOT / default
    files = [ROOT / name for name in (
        "SKILL.md", "agents/openai.yaml", "references/examples.md", "references/tools.md",
        "references/diagnostics.md",
        "scripts/run.py", "scripts/requirements.txt", "scripts/review_parsers.py", "scripts/review_java.py",
        "scripts/scan.py", "scripts/structure.py",
        "scripts/check_review.py", "scripts/orchestrator.py", "scripts/measure.py",
        "scripts/review_record.py", "scripts/test_capability.py", "tools/SOURCES.md", "LICENSE",
    )]
    files.append(review_java.TOOLS / "SHA256SUMS")
    files.extend(sorted((review_java.TOOLS / "licenses").glob("*")))
    for tool in review_java.COMMANDS:
        files.append(review_java.TOOLS / (tool + ".xml"))
        files.extend(review_java.libraries(tool))
    for role in ("common", "complexity", "maintainability", "readability", "test_effectiveness"):
        files.append(ROOT / "references" / "prompts" / (role + ".md"))
    for name in ("crapper", "dryer", "mutator"):
        folder = ROOT / "tools" / name
        files.append(folder / "LICENSE")
        sources = folder / "src" / name
        if not (sources / "cli.py").is_file():
            parser.error(f"Missing tool: {name}")
        files.extend(sorted(sources.rglob("*.py")))
    wheels = []
    if args.wheels:
        for pin in (ROOT / "scripts/requirements.txt").read_text(encoding="utf-8").splitlines():
            name, version = pin.split("==")
            tag = "cp312-cp312" if name == "tree-sitter" else "cp39-abi3"
            wheel = args.wheels / f"{name.replace('-', '_')}-{version}-{tag}-win32.whl"
            if not wheel.is_file():
                parser.error(f"Missing Windows x86 wheel for {pin}: {wheel}")
            wheels.append(wheel)
    else:
        files.append(ROOT / "scripts/requirements-multi.txt")
    with NamedTemporaryFile(delete=False, dir=output.parent) as tmp:
        archive = Path(tmp.name)
    try:
        with ZipFile(archive, "w", compression=ZIP_DEFLATED) as bundle:
            for path in files:
                bundle.write(path, "code-simply/" + path.relative_to(ROOT).as_posix())
            if wheels:
                add_runtime(bundle, wheels)
        archive.replace(output)
    finally:
        archive.unlink(missing_ok=True)
    print(output, output.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
