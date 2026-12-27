"""Pass --wheels code-simply/wheels for the Windows 10 x64 and x86 / Java 8 offline package."""

import argparse
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from tempfile import NamedTemporaryFile
import review_java
from review_parsers import WINDOWS_ABIS

ROOT = Path(__file__).resolve().parents[1]


def add_runtime(bundle):
    # Read only the pinned original CPython files. Ignore any local site or cache files.
    for row in (ROOT / "scripts/win32-runtime.sha256").read_text(encoding="ascii").splitlines():
        expected, name = row.split()
        data = (ROOT / "code-simply/runtime" / name).read_bytes()
        if sha256(data).hexdigest() != expected:
            raise ValueError(f"Changed Windows runtime file: {name}")
        bundle.writestr("code-simply/runtime/" + name, data)


def parser_wheels(folder, platform):
    pins = (ROOT / "scripts/windows-wheels.sha256").read_text(encoding="ascii").splitlines()
    checksums = {name: checksum for checksum, name in (line.split() for line in pins)}
    cp = "cp" + WINDOWS_ABIS[platform]
    for pin in (ROOT / "scripts/requirements.txt").read_text(encoding="utf-8").splitlines():
        name, version = pin.split("==")
        tag = f"{cp}-{cp}" if name == "tree-sitter" else "cp39-abi3"
        wheel = folder / f"{name.replace('-', '_')}-{version}-{tag}-{platform}.whl"
        if not wheel.is_file():
            raise ValueError(f"Missing {platform} wheel for {pin}: {wheel}")
        if sha256(wheel.read_bytes()).hexdigest() != checksums.get(wheel.name):
            raise ValueError(f"Unverified parser wheel: {wheel.name}")
        yield wheel


def add_parsers(bundle, wheels, destination):
    # Ship each native extension once, ready to import without pip.
    for wheel in wheels:
        with ZipFile(wheel) as package:
            for name in package.namelist():
                if ".." in Path(name).parts or name.startswith(("/", "\\")) or "\\" in name:
                    raise ValueError(f"Unexpected wheel path: {name}")
                bundle.writestr(f"code-simply/{destination}/{name}", package.read(name))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheels", type=Path)
    parser.add_argument("--embed-python", action="store_true", help="Include the pinned Windows x86 interpreter")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.embed_python and not args.wheels:
        parser.error("--embed-python requires --wheels")
    default = "code-simply-offline.zip" if args.wheels else "code-simply.zip"
    if args.embed_python:
        default = "code-simply-offline-embedded.zip"
    output = args.output or ROOT / default
    files = [ROOT / name for name in (
        "agents/openai.yaml", "references/examples.md", "references/tools.md",
        "references/diagnostics.md",
        "scripts/run.py", "scripts/requirements.txt", "scripts/review_parsers.py", "scripts/review_java.py", "scripts/review_web.py",
        "scripts/spotless.py", "tools/java/spotless.xml", "tools/java/cmbcodestyle.eclipse.xml",
        "scripts/scan.py", "scripts/structure.py", "tools/java/pmd-core.xml",
        "scripts/check_review.py", "scripts/orchestrator.py", "scripts/measure.py", "scripts/review_knowledge.py",
        "scripts/review_batches.py", "scripts/review_record.py", "scripts/test_capability.py", "tools/SOURCES.md", "LICENSE",
    )]
    files.append(review_java.TOOLS / "SHA256SUMS")
    files.extend(sorted((review_java.TOOLS / "licenses").glob("*")))
    for tool in review_java.COMMANDS:
        files.append(review_java.TOOLS / (tool + ".xml"))
        files.extend(review_java.libraries(tool))
    for role in ("common", "complexity", "maintainability", "readability", "test_effectiveness",
                 "java", "spring", "web", "constraint_compliance"):
        files.append(ROOT / "references" / "prompts" / (role + ".md"))
    for name in ("crapper", "dryer", "mutator"):
        folder = ROOT / "tools" / name
        files.append(folder / "LICENSE")
        sources = folder / "src" / name
        if not (sources / "cli.py").is_file():
            parser.error(f"Missing tool: {name}")
        files.extend(sorted(sources.rglob("*.py")))
    parsers = {}
    if args.wheels:
        for platform in (("win32",) if args.embed_python else WINDOWS_ABIS):
            destination = "runtime" if args.embed_python else "vendor/" + platform
            parsers[destination] = list(parser_wheels(args.wheels, platform))
    else:
        files.extend([ROOT / "scripts/requirements-multi.txt", ROOT / "scripts/review_web.cjs",
                      ROOT / "tools/eslint.json"])
    with NamedTemporaryFile(delete=False, dir=output.parent) as tmp:
        archive = Path(tmp.name)
    try:
        with ZipFile(archive, "w", compression=ZIP_DEFLATED) as bundle:
            guide = ROOT / "code-simply" if args.wheels else ROOT
            bundle.write(guide / "SKILL.md", "code-simply/SKILL.md")
            for path in files:
                bundle.write(path, "code-simply/" + path.relative_to(ROOT).as_posix())
            if args.embed_python:
                add_runtime(bundle)
            for destination, wheels in parsers.items():
                add_parsers(bundle, wheels, destination)
        archive.replace(output)
    finally:
        archive.unlink(missing_ok=True)
    print(output, output.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
