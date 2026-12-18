"""Build a portable code-simply archive. Pass --wheels DIR for an offline build."""

import argparse
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, ZIP_STORED
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheels", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    default = "code-simply-offline.zip" if args.wheels else "code-simply.zip"
    output = args.output or ROOT / default
    files = [ROOT / name for name in (
        "SKILL.md", "agents/openai.yaml", "references/examples.md", "references/tools.md",
        "scripts/run.py", "scripts/requirements.txt", "scripts/scan.py", "scripts/structure.py",
        "scripts/check_review.py", "scripts/orchestrator.py", "scripts/measure.py",
        "scripts/review_record.py", "tools/SOURCES.md", "LICENSE",
    )]
    for role in ("common", "complexity", "maintainability", "readability", "test_effectiveness"):
        files.append(ROOT / "references" / "prompts" / (role + ".md"))
    for name in ("crapper", "dryer", "mutator"):
        folder = ROOT / "tools" / name
        files.append(folder / "LICENSE")
        sources = folder / "src" / name
        if not (sources / "cli.py").is_file():
            parser.error(f"Missing tool: {name}")
        files.extend(sorted(sources.rglob("*.py")))
    wheels = sorted(args.wheels.glob("*.whl")) if args.wheels else []
    if args.wheels and not wheels:
        parser.error("The offline wheel directory is empty.")
    with NamedTemporaryFile(delete=False, dir=output.parent) as tmp:
        archive = Path(tmp.name)
    try:
        with ZipFile(archive, "w", compression=ZIP_DEFLATED) as bundle:
            for path in files:
                bundle.write(path, "code-simply/" + path.relative_to(ROOT).as_posix())
            for wheel in wheels:
                bundle.write(wheel, "code-simply/wheels/" + wheel.name, compress_type=ZIP_STORED)
        archive.replace(output)
    finally:
        archive.unlink(missing_ok=True)
    print(output, output.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
