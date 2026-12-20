"""Build the two Windows x86 wheels from unpacked upstream trees. Maintainers only."""

from base64 import urlsafe_b64encode
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED


def wheel(out, name, version, tag, source, package, extension, queries=None):
    dist = f"{name}-{version}"
    info = dist + ".dist-info/"
    files = {f"{name}/{file}": (package / file).read_bytes()
             for file in ("__init__.py", "__init__.pyi", "py.typed")}
    files[name + "/_binding.pyd"] = extension.read_bytes()
    if queries:
        for query in sorted(queries.glob("*.scm")):
            files[f"{name}/queries/{query.name}"] = query.read_bytes()
    files[info + "LICENSE"] = (source / "LICENSE").read_bytes()
    files[info + "METADATA"] = (source / "PKG-INFO").read_bytes()
    files[info + "WHEEL"] = (f"Wheel-Version: 1.0\nGenerator: code-simply (Zig 0.13.0)\n"
                            f"Root-Is-Purelib: false\nTag: {tag}\n").encode()
    record = []
    for path, body in files.items():
        checksum = urlsafe_b64encode(sha256(body).digest()).decode().rstrip("=")
        record.append(f"{path},sha256={checksum},{len(body)}\n")
    files[info + "RECORD"] = ("".join(record) + info + "RECORD,,\n").encode()
    with ZipFile(out / f"{dist}-{tag}.whl", "w") as archive:
        for path, body in files.items():
            archive.writestr(ZipInfo(path), body, compress_type=ZIP_DEFLATED)


def build(out):
    # Run in a scratch directory containing the sources and the pythonx86 NuGet SDK.
    out.mkdir(exist_ok=True, parents=True)
    cc = ["zig", "cc", "-target", "x86-windows-gnu", "-mcpu=baseline", "-std=c11", "-shared",
          "-O2", "-s", "-fno-sanitize=undefined", "-DNDEBUG", "-DPY_SSIZE_T_CLEAN",
          "-DTREE_SITTER_HIDE_SYMBOLS", "-Ipydev/tools/include"]
    core = Path("tree-sitter-0.25.2")
    pkg = core / "tree_sitter"
    lib = pkg / "core/lib"
    subprocess.run([*cc, "-D_POSIX_C_SOURCE=200112L", "-D_DEFAULT_SOURCE", f"-I{pkg}/binding",
                    f"-I{lib}/include", f"-I{lib}/src", lib / "src/lib.c",
                    *sorted((pkg / "binding").glob("*.c")), "pydev/tools/libs/python312.lib",
                    "-o", "core.pyd"], check=True)
    wheel(out, "tree_sitter", "0.25.2", "cp312-cp312-win32", core, pkg, Path("core.pyd"))
    java = Path("tree-sitter-java-0.23.5")
    pkg = java / "bindings/python/tree_sitter_java"
    subprocess.run([*cc, "-DPy_LIMITED_API=0x03090000", f"-I{java}/src", java / "src/parser.c",
                    pkg / "binding.c", "pydev/tools/libs/python3.lib", "-o", "grammar.pyd"], check=True)
    wheel(out, "tree_sitter_java", "0.23.5", "cp39-abi3-win32", Path("tree_sitter_java-0.23.5"),
          pkg, Path("grammar.pyd"), java / "queries")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
