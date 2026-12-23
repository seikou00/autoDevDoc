"""Public CLI regression cases for the compact review profile."""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(os.environ.get("REVIEW_SKILL", Path(__file__).resolve().parents[1]))
RUN = ROOT / "scripts/run.py"


def example(language, metric, value):
    java = language == "java"
    args = "int a" if java else "a"
    if metric == "effective_lines":
        code = "\n".join(["a++;"] * (value - 2))
    elif metric == "max_parameters":
        args = ", ".join(("int " if java else "") + f"x{i}" for i in range(value))
        code = "return;"
    elif metric == "if_depth":
        code = "if (a > 0) {" * value + "a++;" + "}" * value
    elif metric == "loop_depth":
        code = "for (; a > 1;) {" * value
        code += "a--;" + "}" * value
    elif metric == "boolean_operators":
        code = "if (" + " && ".join(["a > 0"] * (value + 1)) + ") { a++; }"
    elif metric == "cyclomatic":
        code = "if (a > 0) { return; }\n" * (value - 1)
    else:
        code = ("Runnable task = () -> {" if java else "const task = () => {")
        code += "\n" + "\n".join(["run();"] * (value - 2)) + "\n};"
    prefix = "class Sample { void f(" if java else "function f("
    return prefix + args + ") {\n// note\n\n" + code + "\n}" + ("}" if java else "")


class CoreReview(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name).resolve() / "review"
        self.project = self.work.parent / "project"
        self.project.mkdir()

    def fixture(self, name, source):
        (self.project / name).write_text(source, encoding="utf-8")

    def cli(self, *args, code=0, env=None):
        run = subprocess.run([sys.executable, "-B", RUN, *args], cwd=self.project, env=env,
                             encoding="utf-8", capture_output=True)
        self.assertEqual(run.returncode, code, run.stderr + run.stdout)
        return json.loads(run.stdout)

    def start(self, *paths, env=None, options=()):
        return self.cli("review", "start", "--goal", "Check behavior", "--work", self.work,
                        "--scan-only", "Source only", *options, "--paths", *paths, env=env)

    def read(self, name):
        return json.loads((self.work / name).read_text(encoding="utf-8"))

    def verify_boundaries(self, lang, tool, limits):
        expected = []
        for metric, (rule, limit) in limits.items():
            for n in (limit - 1, limit, limit + 1):
                filename = f"{metric}{n}.{lang}"
                self.fixture(filename, example(lang, metric, n))
                if n > limit:
                    expected.append((filename, rule))
        report = self.cli("scan", ".")
        self.assertEqual(report["profile"], "core")
        self.assertEqual(report["summary"]["files"], 3 * len(limits))
        rows = [r for r in report["findings"] if r["rule"] in {v[0] for v in limits.values()}]
        self.assertCountEqual([(r["file"], r["rule"]) for r in rows], expected)
        self.assertTrue(all(r["level"] == "Review" and r["check"] == tool for r in rows))
        self.assertTrue(all("cyclomatic" not in row for f in report["files"] for row in f["methods"]))

    def test_checkstyle_boundaries(self):
        self.verify_boundaries("java", "checkstyle", {
            "effective_lines": ("MethodLength", 40), "max_parameters": ("ParameterNumber", 5),
            "if_depth": ("NestedIfDepth", 2), "loop_depth": ("NestedForDepth", 2),
            "boolean_operators": ("BooleanExpressionComplexity", 3),
            "cyclomatic": ("CyclomaticComplexity", 10), "lambda_lines": ("LambdaBodyLength", 15)})

    @unittest.skipUnless(os.environ.get("CODE_SIMPLY_NODE_MODULES"), "requires local ESLint")
    def test_eslint_boundaries(self):
        self.verify_boundaries("js", "eslint", {
            "effective_lines": ("max-lines-per-function", 40), "max_parameters": ("max-params", 5),
            "if_depth": ("max-depth", 2), "cyclomatic": ("complexity", 10)})

    @unittest.skipUnless(os.environ.get("CODE_SIMPLY_NODE_MODULES"), "requires local ESLint")
    def test_eslint_overrides_and_nested_units(self):
        self.fixture("Price.js", """export function price(a,b,c,d,e,f) {
  if (a) return b;
  else if (c) return d;
  else if (e) return f;
  const fee = x => { if (x && (b || c) && (d || e)) return x; };
  return fee(a);
}""")
        self.start("Price.js", options=("--cyclomatic", "3", "--parameters", "6"))
        result = self.read("metrics.json")
        outer, inner = result["scan"]["files"][0]["methods"]
        self.assertEqual((outer["name"], inner["name"]), ("price", "price.fee"))
        rows = self.read("inventory.json")["candidates"]["complexity"].values()
        self.assertCountEqual([(r["check"], r["rule"], r["line"]) for r in rows],
                              [("eslint", "complexity", 1), ("eslint", "complexity", 5)])

    def test_checkstyle_overrides_and_legacy_isolation(self):
        self.fixture("Sample.java", example("java", "if_depth", 2))
        self.start("Sample.java", options=("--if-depth", "1", "--cyclomatic", "2"))
        metrics = self.read("metrics.json")
        self.assertEqual(metrics["scan"]["findings"], [])
        rows = self.read("inventory.json")["candidates"]["complexity"].values()
        self.assertCountEqual([r["rule"] for r in rows], ["NestedIfDepth", "CyclomaticComplexity"])
        self.assertTrue(all(r["level"] == "Review" for r in rows))
        self.work = self.work.parent / "legacy"
        self.fixture("Sample.java", example("java", "if_depth", 3))
        self.start("Sample.java", options=("--profile", "legacy"))
        self.assertEqual(self.read("metrics.json")["java"]["checkstyle"]["findings"], [])

    def test_no_python_replacement_for_mixed_loops_or_bitwise_operations(self):
        self.fixture("Sample.java", """class Sample {
    void f(int a) {
        for (;;) { while (a > 0) { do { a--; } while (a > 1); } }
    }
    int bits(int n) { return n & 1 | 2 ^ 3 | 4; }
}""")
        result = self.cli("scan", "Sample.java")
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["java_checks"]["checkstyle"]["status"], "SCANNED")

    def test_checkstyle_counts_block_comments_and_requires_braces(self):
        self.fixture("Block.java", example("java", "effective_lines", 40).replace("// note", "/* note */"))
        self.fixture("Control.java", """class Control { void f(int n) {
            if (n < 0) return;
            for (int i = 0; i < n; i++) n--;
            while (n > 0) n--;
            do n++; while (n < 1);
        }}""")
        rows = self.cli("scan", ".")["findings"]
        self.assertCountEqual([(r["file"], r["rule"]) for r in rows],
                              [("Block.java", "MethodLength")] + [("Control.java", "NeedBraces")] * 4)

    def test_bodyless_contracts_keep_their_review_unit_without_a_fictitious_cc(self):
        self.fixture("Store.java", "interface Store { void put(int a, int b, int c, int d, int e, int f); }")
        result = self.cli("scan", "--profile", "core", "Store.java")
        method, = result["files"][0]["methods"]
        self.assertEqual(method["name"], "Store.put")
        self.assertNotIn("cyclomatic", method)
        self.assertEqual(result["findings"][0]["rule"], "ParameterNumber")

    def test_java_owners_without_python_fallback(self):
        self.fixture("Price.java", """import java.util.List;
class Price {
    boolean match(String a, String b) {
        int charge = 3;
        if (a.trim() == "VIP" || Remote.code() == "GOLD") return true;
        return a == b;
    }
    void bill(Runnable submit, boolean a, boolean b) {
        if (a = b) { submit.run(); }
        for (int i = 0; i < 5; i++) { i++; }
        switch (1) {
            case 1: submit.run();
            default: break;
        }
        Object o = new Object() {{ submit.run(); }};
        try { submit.run(); } catch (Exception ex) { /* TODO */ }
        try { submit.run(); } catch (Exception ex) { throw new IllegalStateException(ex.getMessage()); }
        try { submit.run(); } catch (RuntimeException ex) { throw ex; }
        try { submit.run(); } catch (Exception ex) { ex.printStackTrace(); }
        try { submit.run(); } catch (Exception ex) { ex.printStackTrace(System.err); }
        System.err.println("billing");
    }
}
""")
        self.fixture("Related.java", "class Related { void f(){ int x; } }")
        run = self.start("Price.java")
        self.assertEqual(run["profile"], "core")
        self.assertEqual(run["web_checks"], {})
        self.assertFalse(run["gaps"])
        data = self.read("metrics.json")
        self.assertEqual({r["rule"] for r in data["java"]["checkstyle"]["findings"]}, {
            "NeedBraces", "ModifiedControlVariable", "UnusedLocalVariable", "UnusedImports",
            "EmptyCatchBlock", "AvoidDoubleBraceInitialization", "InnerAssignment", "FallThrough"})
        self.assertEqual({r["rule"] for r in data["java"]["pmd"]["findings"]}, {
            "UseEqualsToCompareStrings", "SystemPrintln", "AvoidPrintStackTrace",
            "AvoidRethrowingException", "PreserveStackTrace"})
        rows = [r for group in self.read("inventory.json")["candidates"].values() for r in group.values()]
        self.assertEqual({r["file"] for r in rows}, {"Price.java"})
        self.assertEqual(sum(r.get("rule") == "UseEqualsToCompareStrings" for r in rows), 2)
        self.assertEqual(data["scan"]["findings"], [])
        self.assertTrue({r["check"] for r in rows} <= {"checkstyle", "pmd", "mutation", "duplicate"})
        self.assertEqual(sum(r.get("rule") == "EmptyCatchBlock" for r in rows), 1)
        self.assertNotIn("magic_number", {r["check"] for r in rows})
        prompt = (self.work / "prompts/test_effectiveness.md").read_text(encoding="utf-8")
        self.assertIn("cause preservation", prompt)
        self.assertNotIn("For React", prompt)

    def test_vue_coordinates_and_unsupported_script(self):
        self.fixture("App.vue", '<template><b>{{n}}</b></template>\n<script setup>\n'
                     'const step = n => n + 1\n</script>')
        self.fixture("Typed.vue", '<script lang="ts">const x: number = 1</script>')
        result = self.cli("scan", "--profile", "core", ".", code=1)
        self.assertEqual(result["files"][0]["methods"][0]["line"], 3)
        self.assertIn("Typed.vue", [gap["file"] for gap in result["gaps"]])
        self.assertTrue(all(g["file"] in ("Typed.vue", "eslint") for g in result["gaps"]))

    def test_missing_explicit_eslint_tools_record_a_gap(self):
        self.fixture("Fee.js", "export function fee(a,b,c,d,e,f) { return a+b+c+d+e+f }")
        env = dict(os.environ, CODE_SIMPLY_NODE_MODULES=str(self.project / "absent"))
        run = self.start("Fee.js", env=env)
        self.assertEqual(run["web_checks"]["status"], "BLOCKED")
        self.assertEqual([gap["file"] for gap in run["gaps"]], ["eslint"])
        self.assertEqual(self.read("metrics.json")["scan"]["summary"]["methods"], 1)
        self.assertFalse(self.read("inventory.json")["candidates"]["complexity"])
        report = self.cli("scan", "Fee.js", code=1, env=env)
        self.assertEqual(report["web_checks"]["status"], "BLOCKED")
        self.assertFalse(report["findings"])

    @unittest.skipUnless(os.environ.get("CODE_SIMPLY_NODE_MODULES"), "requires trusted local ESLint plugins")
    def test_web_plugins_and_incremental_scope(self):
        self.fixture("Fee.js", "export const fee = () => missing")
        self.fixture("View.jsx", """import {useState} from 'react'
export function View({enabled}) { if (enabled) useState(1); return null }""")
        self.fixture("List.vue", """<template><div v-for="(v,i) in rows" :key="i">{{ v }}</div></template>
<script>export default {computed:{async fee(){return await fetch('/fee')}}}</script>""")
        self.fixture("ignored.js", "unknown()")
        self.fixture("eslint.config.js", "throw Error('Do not run project code')")
        run = self.start("Fee.js", "List.vue", "View.jsx")
        self.assertEqual(run["web_checks"]["status"], "SCANNED")
        self.assertEqual(run["web_checks"]["files"], 3)
        self.assertFalse(run["gaps"])
        rows = self.read("metrics.json")["web"]["findings"]
        self.assertCountEqual([r["rule"] for r in rows], [
            "no-undef", "react-hooks/rules-of-hooks", "vue/no-async-in-computed-properties"])
        self.assertEqual(sum(row["check"] == "eslint" for row in
                             self.read("inventory.json")["candidates"]["test_effectiveness"].values()), 3)
        self.assertIn("For React", (self.work / "prompts/test_effectiveness.md").read_text(encoding="utf-8"))
