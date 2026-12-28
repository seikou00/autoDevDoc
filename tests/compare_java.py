"""One-off rule comparison, outside the skill. See docs/research/code-simply-java-offline.md."""
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
import json
import subprocess
import sys
import xml.etree.ElementTree as ET

TOOLS = Path(__file__).resolve().parents[1] / "tools/java"
PMD = ("bestpractices/PreserveStackTrace", "bestpractices/UnusedAssignment",
       "errorprone/BrokenNullCheck",
       "errorprone/AvoidDecimalLiteralsInBigDecimalConstructor")


def branch(count):
    return "int f(int i) {\n" + "".join(
        f"    if (i == {j}) {{ return {j}; }}\n" for j in range(count)) + "    return -1;\n}"


def length(lines):
    return "int f(int i) {\n" + ("    i++;\n" * (lines - 3)) + "    return i;\n}"


# One target per class. The last two controls require the documented semantics.
CASES = {
    "UnusedImports": "void f() {}",
    "StringLiteralEquality": 'boolean f(String s) { return s == "VIP"; }',
    "SimplifyBooleanReturn": "boolean f(boolean ok) { if (ok) {\n        return true;\n    } else {\n        return false;\n    } }",
    "EmptyCatchBlock": "void f() { try { work(); }\n    catch (Exception e) {} }",
    "CyclomaticComplexity": branch(10),
    "NestedIfDepth": "void f(boolean a, boolean b, boolean c) { if (a) { if (b) { if (c) { work(); } } } }",
    "NestedForDepth": "void f(int[][][] a) { for (int[][] b : a) { for (int[] c : b) { for (int d : c) { System.out.println(d); } } } }",
    "NestedTryDepth": "void f() { try { try { work(); }\n        finally { work(); } }\n    finally { work(); } }",
    "MethodLength": length(61),
    "ParameterNumber": "void f(int a,int b,int c,int d,int e,int g,int h,int i) {}",
    "PreserveStackTrace": 'void f() { try { work(); }\n    catch (Exception e) { throw new IllegalStateException("failed"); } }',
    "UnusedAssignment": "int f() {\n    int i = 1;\n    i = 2;\n    return i;\n}",
    "UnusedLocalVariable": "void f() { int count = 42; }",
    "BrokenNullCheck": "boolean f(String s) { return s == null && s.isEmpty(); }",
    "AvoidDecimalLiteralsInBigDecimalConstructor": "Object f() { return new java.math.BigDecimal(0.1); }",
    "MixedDepth": "void f(int[] a) { if (a != null) { for (int i : a) { if (i > 0) { work(); } } } }",
    "OkComplexity": branch(9),
    "OkLength": length(60),
    "OkParameters": "void f(int a,int b,int c,int d,int e,int g,int h) {}",
    "OkDepth": "void f(boolean a, boolean b) { if (a) { if (b) { work(); } } }",
    "OkNull": "boolean f(String s) { return s == null || s.isEmpty(); }",
    "OkMoney": 'Object f() { return new java.math.BigDecimal("0.1"); }',
    "OkCause": "void f() { try { work(); }\n    catch (Exception e) { throw new IllegalStateException(e); } }",
    "OkIdentity": '// Test whether the object is the interned sentinel.\nboolean f(String s) { return s == "TOKEN"; }',
    "OkBoundary": '// This boundary must strip internal causes.\nvoid f() { try { work(); }\n    catch (Exception e) { throw new IllegalStateException("public"); } }',
}


def mixed(folder):
    import tree_sitter_java
    from tree_sitter import Language, Parser

    parser = Parser(Language(tree_sitter_java.language()))

    def visit(node, ancestors=()):
        if node.type in ("if_statement", "for_statement", "enhanced_for_statement", "while_statement"):
            ancestors += (node.type,)
            if len(ancestors) == 3 and len(set(ancestors)) > 1:
                print(path.stem, node.start_point.row + 1, "MixedDepth")
        for child in node.named_children:
            visit(child, ancestors)

    for path in folder.glob("*.java"):
        tree = parser.parse(path.read_bytes())
        assert not tree.root_node.has_error
        visit(tree.root_node)


def scan(folder, tools):
    def run(*args):
        return subprocess.check_output(args, cwd=folder, timeout=90)

    hits = []
    start = perf_counter()
    cs = run("java", "-cp", str(TOOLS / "checkstyle/*"), "com.puppycrawl.tools.checkstyle.Main",
             "-c", TOOLS / "checkstyle.xml", "-f", "xml", "src")
    for file in ET.fromstring(cs).findall("file"):
        for issue in file.findall("error"):
            hits.append((Path(file.get("name")).stem, int(issue.get("line")),
                         issue.get("source").split(".")[-1].removesuffix("Check")))
    if "P" in tools:
        pmd = run("java", "-cp", str(Path(sys.argv[1]).resolve() / "*"), "net.sourceforge.pmd.cli.PmdCli",
                  "check", "--no-cache", "--no-progress", "--no-fail-on-violation", "--use-version", "java-1.8",
                  "-t", "1", "-f", "json", "-R", "pmd.xml", "-d", "src")
        report = json.loads(pmd)
        assert not (report["configurationErrors"] or report["processingErrors"])
        for file in report["files"]:
            for issue in file["violations"]:
                hits.append((Path(file["filename"]).stem, issue["beginline"], issue["rule"]))
    if "A" in tools:
        for row in run(sys.executable, Path(__file__).resolve(), "ast").decode().splitlines():
            name, line, rule = row.split()
            hits.append((name, int(line), rule))
    return sorted(hits), perf_counter() - start


def compare(folder):
    src = folder / "src"
    src.mkdir()
    sources = {}
    for index, (key, method) in enumerate(CASES.items()):
        prefix = "import java.io.File;\n" if key == "UnusedImports" else ""
        helpers = "".join(f"    int rule{i}(int n) {{ return n >= {i} ? 1 : 0; }}\n"
                          for i in range(11 if index < 15 else 10))
        text = prefix + f"class Case{key} {{\n    {method}\n    void work() {{}}\n{helpers}}}\n"
        (src / f"{key}.java").write_text(text, encoding="utf-8")
        sources[key] = text.splitlines(keepends=True)
    subprocess.run(["javac", "-d", folder, *sorted(src.glob("*.java"))], check=True)
    (folder / "pmd.xml").write_text('<ruleset name="sample" xmlns="http://pmd.sourceforge.net/ruleset/2.0.0">'
                                    '<description>Trial</description>' + "".join(
        f'<rule ref="category/java/{name.replace("/", ".xml/")}"/>' for name in PMD) + '</ruleset>')
    expected = {k for k in CASES if not k.startswith("Ok")}
    print("Total source lines, bytes", sum(map(len, sources.values())), sum(p.stat().st_size for p in src.iterdir()))
    samples = {"all": "".join("".join(sources[k]) for k in sorted(sources))}
    profiles = ["C", "CP", "CA", "CPA"]
    times = {k: [] for k in profiles}
    results = {}
    for i in range(4):
        for profile in profiles[i:] + profiles[:i]:
            hits, elapsed = scan(folder, profile)
            assert results.setdefault(profile, hits) == hits
            times[profile].append(round(elapsed, 3))
    for profile, hits in results.items():
        found = {key for key, _, rule in hits if key == rule}
        extra = [(key, rule) for key, _, rule in hits if key != rule]
        context = {(key, j) for key, line, _ in hits
                   for j in range(max(0, line - 4), min(line + 3, len(sources[key])))}
        samples[profile] = ''.join(sources[key][j] for key, j in sorted(context))
        print(profile, "TP", len(found), "FN", sorted(expected - found), "FP", extra, "lines", len(context),
              "bytes", len(samples[profile].encode()), "seconds", times[profile], "median", median(times[profile]))

    # Tokenizer is used only for this experiment, after all timing measurements.
    subprocess.run(["node", "-e", """
        const enc = require('js-tiktoken').getEncoding('o200k_base');
        const data = JSON.parse(require('fs').readFileSync(0, 'utf8'));
        for (const [key, code] of Object.entries(data)) console.log(key, enc.encode(code).length);
    """], input=json.dumps(samples).encode(), check=True)


if __name__ == "__main__":
    if sys.argv[1] == "ast":
        mixed(Path("src"))
    else:
        with TemporaryDirectory() as work:
            compare(Path(work))
