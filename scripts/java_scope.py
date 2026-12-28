"""Select Java working copies or read changed Java blobs from a single commit."""

from io import BytesIO
import os
from pathlib import Path
import subprocess

EXCLUDE = {".git", ".gradle", ".idea", ".venv", "node_modules", "target", "build", "out", "dist", "vendor"}


def git(*args, data=None):
    return subprocess.check_output(["git", *args], input=data, stderr=subprocess.PIPE,
                                   env={**os.environ, "GIT_NO_LAZY_FETCH": "1"})


def resolve_base(ref):
    if ref is None:
        return None
    return git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()


def git_paths(*args):
    return {Path(os.fsdecode(p)) for p in git(*args, "-z", "--", ":(icase)*.java").split(b"\0") if p}


def require_root():
    if git("rev-parse", "--show-prefix").strip():
        raise ValueError("Run from the Git project root")


def committed_sources(ref):
    """Use blob IDs so a checkout, a dirty index or a moving branch cannot change the input."""
    require_root()
    try:
        commit = resolve_base(ref)
    except subprocess.CalledProcessError as error:
        raise ValueError(f"Cannot resolve local Git commit {ref!r}") from error
    # A shallow boundary still has a parent in the commit object. Fail if it is missing.
    header = git("cat-file", "commit", commit).split(b"\n\n", 1)[0]
    parent = next((s[7:].decode("ascii") for s in header.splitlines() if s.startswith(b"parent ")), None)
    print(f"Commit {commit}, first parent {parent or '(root)'}")
    try:
        raw = git("diff-tree", "--raw", "-r", "-z", "--no-commit-id", "--no-abbrev",
                  "--no-renames", "--diff-filter=AMT", parent or "--root", commit, "--", ":(icase)*.java")
    except subprocess.CalledProcessError as error:
        raise ValueError(f"Cannot compare {commit} with {parent or 'the empty tree'}. "
                         "Check that the required history is available locally.") from error
    # Without rename detection each raw record is a header followed by exactly one path.
    records = iter(raw.split(b"\0")[:-1])
    blobs, gaps = {}, []
    for record in records:
        _, mode, _, oid, _ = record.split()
        name = next(records).decode("utf-8")
        if mode in (b"100644", b"100755"):
            blobs[name] = oid
        else:
            gaps.append(f"Non-regular Java file: {name}")
    if not blobs:
        return {}, gaps

    stream = BytesIO(git("cat-file", "--batch", data=b"\n".join(blobs.values()) + b"\n"))
    sources = {}
    for name, oid in blobs.items():
        meta = stream.readline().split()
        if len(meta) != 3 or meta[:2] != [oid, b"blob"]:
            raise ValueError(f"Missing Git blob for {name} at {commit}")
        sources[name] = stream.read(int(meta[2]))
        if stream.read(1) != b"\n":
            raise ValueError(f"Incomplete Git blob for {name} at {commit}")
    return sources, gaps


def changes(commit=None):
    require_root()
    names = git_paths("ls-files", "--others", "--exclude-standard")
    # A staged edit can be reverted in the working tree. Keep both selections.
    for revision in ([(commit,)] if commit else [("--cached",), ()]):
        names.update(git_paths("diff", "--name-only", "--no-renames", "--no-ext-diff",
                               "--no-textconv", *revision))
    return sorted(path for path in names if os.path.lexists(path))


def collect(paths):
    root = Path.cwd()
    files, gaps = set(), []

    def add(path):
        if path.is_symlink() or not path.is_file():
            gaps.append(f"Missing, symlink or not a file: {path}")
        elif path.suffix.lower() == ".java":
            files.add(path.relative_to(root))

    for name in paths:
        path = Path(os.path.abspath(name))
        if not path.is_relative_to(root) or path.is_symlink() or path.resolve() != path:
            gaps.append(f"Outside project or symlink: {path}")
        elif path.is_dir():
            for folder, dirs, names in os.walk(path, onerror=lambda err: gaps.append(str(err))):
                dirs[:] = [d for d in dirs if d not in EXCLUDE and Path(folder, d).resolve() == Path(folder, d)]
                for file in names:
                    if file.lower().endswith(".java"):
                        add(Path(folder, file))
        else:
            add(path)
    return sorted(files), gaps
