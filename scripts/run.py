"""Run the bundled tools in one cached environment. Keep the project's working directory."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TOOLS = ("crapper", "dryer", "mutator")
MIN_PYTHON = (3, 10)

sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE)] + [str(ROOT / "tools" / name / "src") for name in TOOLS]
from review_parsers import JAVA_ONLY, LANGUAGES, REQUIREMENTS, WINDOWS_ABIS, parser_for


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
        import venv
        venv.create(folder, with_pip=True, symlinks=os.name == "posix")
    install = [str(python), "-I", "-m", "pip", "install", "--disable-pip-version-check",
               "--only-binary=:all:", "--retries", "1", "-r", str(REQUIREMENTS)]
    local = ROOT / "wheels"
    if wheels or local.is_dir():
        install += ["--no-index", "--find-links", str(wheels or local)]
    subprocess.run(install, stdout=sys.stderr, check=True)
    subprocess.run([str(python), "-I", "-B", str(HERE / "review_parsers.py")], check=True)
    marker.touch()
    return python


def dispatch(tool, args):
    if tool in ("setup", "doctor"):
        import importlib
        import review_java

        for name in TOOLS:
            print(name, importlib.import_module(name + ".cli").__file__)
        for grammar in LANGUAGES:
            parser_for(grammar)
        print("Parsers ready:", ", ".join(LANGUAGES), "Python:", sys.executable)
        print("Java runtime:", review_java.java() or "unavailable (Java review will have gaps)")
        if JAVA_ONLY:
            import tree_sitter
            import tree_sitter_java
            for module in (tree_sitter, tree_sitter_java):
                print(module.__name__, module.__file__)
        if tool == "doctor" and JAVA_ONLY:
            return review_java.doctor(parser_for("java"))
        for name in review_java.COMMANDS:
            try:
                print(name, len(review_java.libraries(name)), "bundled JARs verified")
            except (OSError, ValueError) as error:
                print(name, "unavailable:", error)
    elif tool == "review":
        import orchestrator
        return orchestrator.main(args)
    elif tool == "scan":
        import scan
        return scan.main(args)
    else:
        import importlib
        from measure import project_copy

        cli = importlib.import_module(tool + ".cli")
        if tool == "dryer":
            return cli.run(args, save_metrics=False)
        try:
            return cli.run(args, project_copy=project_copy)
        except (OSError, ValueError) as error:
            print(f"{tool} blocked: {error}", file=sys.stderr)
            return 2
    return 0


def load_local_parsers():
    """Load the matching native extensions directly, without pip or a cache."""
    import sysconfig
    from importlib.metadata import version

    platform = sysconfig.get_platform().replace("-", "_")
    abi = WINDOWS_ABIS.get(platform)
    bundled = abi and sys.implementation.cache_tag == f"cpython-{abi}"
    folder = ROOT / "vendor" / platform
    try:
        if bundled:
            if not folder.is_dir():
                raise ValueError(f"Missing bundled directory {folder}")
            sys.path.insert(0, str(folder))
        if sys.version_info < MIN_PYTHON:
            raise ValueError("Python 3.10 or later required")
        for pin in REQUIREMENTS.read_text(encoding="utf-8").splitlines():
            name, expected = pin.split("==")
            if version(name) != expected:
                raise ValueError(f"Expected {pin}")
        parser_for("java")
        if bundled:
            for name in ("tree_sitter", "tree_sitter_java"):
                if not Path(sys.modules[name].__file__).resolve().is_relative_to(folder):
                    raise ValueError(f"{name} was not loaded from {folder}")
    except (ImportError, OSError, ValueError, TypeError) as error:
        raise SystemExit(
            f"Java parser unavailable for {sys.implementation.cache_tag} {platform}: {error}. "
            "Offline mode: do not download or install dependencies. Use 64-bit CPython 3.10 "
            "or 32-bit CPython 3.12 with a fresh offline ZIP, or use the embedded ZIP."
        ) from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", choices=("setup", "doctor", "scan", "review", "spotless") + TOOLS)
    parser.add_argument("args", nargs=argparse.REMAINDER)
    options = parser.parse_args()
    if options.tool == "spotless":
        import spotless
        return spotless.main(options.args)
    if JAVA_ONLY:
        # Offline distributions never enter the standard venv/pip bootstrap.
        if os.name == "nt" and not (ROOT / "vendor").is_dir():
            python = ROOT / "runtime/python.exe"
            if not python.is_file():
                raise SystemExit("Incomplete offline ZIP. Extract it into a fresh directory. Do not install packages.")
            if Path(sys.executable).resolve() != python:
                return subprocess.call([str(python), "-I", "-B", "-X", "utf8", str(HERE / "run.py"), *sys.argv[1:]])
        elif options.tool != "review" or options.args[:1] == ["start"]:
            load_local_parsers()
        return dispatch(options.tool, options.args)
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
