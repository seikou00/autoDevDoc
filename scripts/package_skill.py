"""Package the installable code-simply directory."""

import argparse
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "code-simply.zip")
    output = parser.parse_args().output
    with NamedTemporaryFile(delete=False, dir=output.parent) as tmp:
        archive = Path(tmp.name)
    try:
        with ZipFile(archive, "w") as bundle:
            for name in ("SKILL.md", "agents/openai.yaml", "LICENSE", "SOURCES.md"):
                path = Path("code-simply") / name
                bundle.writestr(ZipInfo(path.as_posix()), (ROOT / path).read_bytes(),
                                compress_type=ZIP_DEFLATED)
        archive.replace(output)
    finally:
        archive.unlink(missing_ok=True)
    print(output, output.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
