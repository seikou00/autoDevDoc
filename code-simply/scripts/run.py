"""Run the bundled tools in one cached environment. Keep the project's working directory."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import venv

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TOOLS = ("crapper", "dryer", "mutator")
REQUIREMENTS = HERE / "requirements.txt"
MIN_PYTHON = (3, 10)


def python_command():
    candidates = []
    if os.name == "nt" and shutil.which("py"):
        candidates.extend([["py", "-3.10"], ["py", "-3"]])
    for name in ("python3.12", "python3.13", "python3.11", "python3.10", "python3", "python"):
        if shutil.which(name):
            candidates.append([shutil.which(name)])
    runtime = Path.home() / ".cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3"
    if runtime.is_file():
        candidates.append([str(runtime)])
    for command in candidates:
        check = subprocess.run(
            command + ["-I", "-c", f"import sys; sys.exit(sys.version_info < {MIN_PYTHON})"],
            stderr=subprocess.DEVNULL,
        )
        if check.returncode == 0:
            return command
    raise SystemExit("Use Python 3.10 or later with venv and pip.")


def environment():
    cache = Path(os.environ.get("CODE_SIMPLY_CACHE") or Path.home() / ".cache/code-simply")
    version = hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest()[:12]
    return cache.expanduser().resolve() / (sys.implementation.cache_tag + "-" + version)


def prepare(wheels=None):
    folder = environment()
    python = folder / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    marker = folder / ".ready"
    if python.is_file() and marker.exists() and not wheels:
        return python
    marker.unlink(missing_ok=True)
    if not python.is_file():
        venv.create(folder, with_pip=True, symlinks=os.name == "posix")
    install = [str(python), "-I", "-m", "pip", "install", "--disable-pip-version-check",
               "--only-binary=:all:", "--retries", "1", "-r", str(REQUIREMENTS)]
    local = ROOT / "wheels"
    if wheels or local.is_dir():
        install += ["--no-index", "--find-links", str(wheels or local)]
    subprocess.run(install, stdout=sys.stderr, check=True)
    subprocess.run([str(python), "-I", "-c",
                    "from tree_sitter_language_pack import get_parser; get_parser('java')"], check=True)
    marker.touch()
    return python


def dispatch(tool, args):
    sys.dont_write_bytecode = True
    sys.path[:0] = [str(HERE)] + [str(ROOT / "tools" / name / "src") for name in TOOLS]
    if tool in ("setup", "doctor"):
        import importlib
        from tree_sitter_language_pack import get_parser

        for name in TOOLS:
            print(name, importlib.import_module(name + ".cli").__file__)
        for grammar in ("java", "python", "typescript", "tsx", "javascript", "go", "clojure", "rust", "swift"):
            get_parser(grammar)
        print("Parsers ready. Python:", sys.executable)
    elif tool == "review":
        import orchestrator
        return orchestrator.main(args)
    elif tool == "scan":
        import scan
        return scan.main(args)
    else:
        import importlib
        return importlib.import_module(tool + ".cli").run(args)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", choices=("setup", "doctor", "scan", "review") + TOOLS)
    parser.add_argument("args", nargs=argparse.REMAINDER)
    options = parser.parse_args()
    if sys.version_info < MIN_PYTHON:
        return subprocess.call(python_command() + ["-I", str(HERE / "run.py"), *sys.argv[1:]])
    if options.tool == "review" and options.args[:1] != ["start"]:
        return dispatch(options.tool, options.args)
    if Path(sys.prefix).resolve() == environment():
        return dispatch(options.tool, options.args)
    wheels = None
    if options.tool == "setup":
        setup = argparse.ArgumentParser(prog="run.py setup")
        setup.add_argument("--wheels", type=Path, help="Offline directory of Python wheels")
        wheels = setup.parse_args(options.args).wheels
    try:
        python = prepare(wheels)
    except (OSError, subprocess.CalledProcessError) as error:
        print("Setup failed:", error, file=sys.stderr)
        print("Check CODE_SIMPLY_CACHE or run setup --wheels DIR. Measurements unavailable.", file=sys.stderr)
        return 2
    return subprocess.call([str(python), "-I", "-B", "-X", "utf8", str(HERE / "run.py"), *sys.argv[1:]])


if __name__ == "__main__":
    raise SystemExit(main())
