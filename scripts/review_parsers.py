"""One parser provider for the scanner, crapper, dryer and mutator."""

from functools import lru_cache
from pathlib import Path


HERE = Path(__file__).resolve().parent
MULTI = HERE / "requirements-multi.txt"
# Prefer offline mode even when an older mixed-language install left files behind.
JAVA_ONLY = not MULTI.is_file() or any((HERE.parent / name).is_dir() for name in ("wheels", "vendor", "runtime"))
WINDOWS_ABIS = {"win_amd64": "310", "win32": "312"}
REQUIREMENTS = HERE / "requirements.txt" if JAVA_ONLY else MULTI
LANGUAGES = ("java",) if JAVA_ONLY else (
    "java", "python", "typescript", "tsx", "javascript", "vue", "go", "clojure", "rust", "swift")


@lru_cache(maxsize=None)
def parser_for(language):
    if JAVA_ONLY:
        if language != "java":
            raise LookupError(f"The Java offline package cannot parse {language}. Use the standard package.")
        from tree_sitter import Language, Parser
        import tree_sitter_java

        return Parser(Language(tree_sitter_java.language()))

    from tree_sitter_language_pack import get_parser

    return get_parser(language)


if __name__ == "__main__":
    for grammar in LANGUAGES:
        parser_for(grammar)
