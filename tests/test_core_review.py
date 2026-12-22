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
        code = "\n".join(["a++;"] * value)
    elif metric == "max_parameters":
        args = ", ".join(("int " if java else "") + f"x{i}" for i in range(value))
        code = "return;"
    elif metric == "if_depth":
        code = "if (a > 0) {" * value + "a++;" + "}" * value
    elif metric == "loop_depth":
        code = "".join("while (a > 0) {" if i % 2 else "for (; a > 1;) {" for i in range(value))
        code += "a--;" + "}" * value
    elif metric == "boolean_operators":
        code = "if (" + " && ".join(["a > 0"] * (value + 1)) + ") { a++; }"
    elif metric == "cyclomatic":
        code = "if (a > 0) { return; }\n" * (value - 1)
    else:
        code = ("Runnable task = () -> {" if java else "const task = () => {")
        code += "\n" + "\n".join(["run();"] * value) + "\n};"
    prefix = "class Sample { void f(" if java else "function f("
    return prefix + args + ") {\n/* note */\n\n" + code + "\n}" + ("}" if java else "")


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

    def start(self, *paths, env=None):
        return self.cli("review", "start", "--goal", "Check behavior", "--work", self.work,
                        "--scan-only", "Source only", "--paths", *paths, env=env)

    def read(self, name):
        return json.loads((self.work / name).read_text(encoding="utf-8"))

    def test_all_boundaries_are_exclusive(self):
        limits = dict(effective_lines=40, max_parameters=5, if_depth=2, loop_depth=2,
                      boolean_operators=3, cyclomatic=10, lambda_lines=15)
        expected = {}
        for lang in ("java", "js"):
            for metric, limit in limits.items():
                for n in (limit - 1, limit, limit + 1):
                    filename = f"{metric}{n}.{lang}"
                    self.fixture(filename, example(lang, metric, n))
                    if n > limit:
                        expected[filename] = {metric: n}
        report = self.cli("scan", "--profile", "core", ".")
        self.assertEqual(report["summary"]["files"], 42)
        self.assertEqual(len(report["findings"]), len(expected))
        self.assertEqual({f["file"]: f["exceeded"] for f in report["findings"]}, expected)
        self.assertTrue(all(f["level"] == "Review" for f in report["findings"]))

    def test_callable_ownership_and_grouping(self):
        self.fixture("Price.js", """function price(a,b,c,d,e,f) {
  if (a) return b;
  else if (c) return d;
  else if (e) return f;
  const fee = x => { if (x && (b || c) && (d || e)) return x; };
  return fee(a);
}""")
        result = self.cli("scan", "--profile", "core", "--cyclomatic", "3", "Price.js")
        outer, inner = result["files"][0]["methods"]
        self.assertEqual((outer["if_depth"], outer["cyclomatic"], outer["boolean_operators"]), (1, 4, 0))
        self.assertEqual((inner["if_depth"], inner["cyclomatic"], inner["boolean_operators"]), (1, 6, 4))
        self.assertEqual([x["exceeded"] for x in result["findings"]],
                         [{"max_parameters": 6, "cyclomatic": 4}, {"boolean_operators": 4, "cyclomatic": 6}])

    def test_bodyless_contracts_keep_their_review_unit_without_a_fictitious_cc(self):
        self.fixture("Store.java", "interface Store { void put(int a, int b, int c, int d, int e, int f); }")
        result = self.cli("scan", "--profile", "core", "Store.java")
        method, = result["files"][0]["methods"]
        self.assertEqual(method["name"], "Store.put")
        self.assertNotIn("cyclomatic", method)
        self.assertEqual(result["findings"][0]["exceeded"], {"max_parameters": 6})

    def test_java_owners_and_semantic_fallback(self):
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
        self.assertEqual(sum(r["check"] == "string_result_comparison" for r in rows), 1)
        self.assertEqual(sum(r["check"] == "stack_trace_overload" for r in rows), 1)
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
        self.assertEqual([gap["file"] for gap in result["gaps"]], ["Typed.vue"])

    def test_missing_explicit_eslint_tools_record_a_gap(self):
        self.fixture("Fee.js", "export const fee = n => n * 3")
        env = dict(os.environ, CODE_SIMPLY_NODE_MODULES=str(self.project / "absent"))
        run = self.start("Fee.js", env=env)
        self.assertEqual(run["web_checks"]["status"], "BLOCKED")
        self.assertEqual([gap["file"] for gap in run["gaps"]], ["eslint"])
        self.assertEqual(self.read("metrics.json")["scan"]["summary"]["methods"], 1)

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
            "no-undef", "react-hooks/rules-of-hooks", "vue/no-async-in-computed-properties", "v-for-index-key"])
        self.assertEqual(sum(row["check"] == "eslint" for row in
                             self.read("inventory.json")["candidates"]["test_effectiveness"].values()), 4)
        self.assertIn("For React", (self.work / "prompts/test_effectiveness.md").read_text(encoding="utf-8"))
