# Why Code Simply uses Checkstyle for Java

> Historical experiment. Run the commands below in a checkout of `b7fd0bf`. The [current skill](../../code-simply/SKILL.md) no longer bundles the scanner or a Python runtime.

Checkstyle 9.3 covers the requested complexity, nesting, method length, and parameter limits in one scan. On the sample below, the first set of excerpts contained 702 source tokens. Reading every file would take 7,012 source tokens.

Git selects files. Checkstyle scans them. One model examines the findings and edits code only on request. Spotless formats the edited files before the second scan and project tests. See the [skill instructions](https://github.com/seikou00/autoDevDoc/blob/b7fd0bf8ebdbebe66e52abec2dffb689d2d92fe2/SKILL.md) and [Windows offline guide](https://github.com/seikou00/autoDevDoc/blob/b7fd0bf8ebdbebe66e52abec2dffb689d2d92fe2/references/tools.md).

## What the comparison measured

The [comparison script](https://github.com/seikou00/autoDevDoc/blob/b7fd0bf8ebdbebe66e52abec2dffb689d2d92fe2/tests/compare_java.py) generates 25 Java files with 315 methods. Each file has one case to judge. Sixteen cases contain a target issue. The other nine document behavior that the reviewer should preserve.

The sample matches the file and method counts of the earlier review. It contains synthetic code and excludes the business code in commit `7f9149fd`. The results cannot predict the false positive rate in that project or the time a full review would take.

The experiment compared Checkstyle alone with three combinations of additional checks. PMD ran four selected rules. The extra abstract syntax tree scan used Tree-sitter to detect mixed nesting.

| Checks | Correct findings | Misses | False positives | Accuracy | Median time in seconds | Source lines read first | Source tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Checkstyle | 11 | 5 | 1 | 76% | 1.764 | 61 | 702 |
| Checkstyle and PMD | 15 | 1 | 2 | 88% | 4.232 | 90 | 1,043 |
| Checkstyle and Tree-sitter | 12 | 4 | 1 | 80% | 1.421 | 66 | 791 |
| All three | 16 | 0 | 2 | 92% | 4.528 | 95 | 1,132 |

A correct finding matched both the expected file and the rule. Accuracy counts correct findings and correctly accepted controls, divided by 25. A warning counted as a false positive if the documented contract required the original behavior.

The script compiled the sample with Temurin JDK 8u472 on Linux x86_64. It started a fresh process for each tool and rotated the order of the four combinations. All four runs produced the same findings for each combination.

Times include process startup, scanning, and result parsing. They exclude Git, sample generation, compilation, model work, formatting, tests, and token counts.

| Checks | Run 1 in seconds | Run 2 | Run 3 | Run 4 |
| --- | ---: | ---: | ---: | ---: |
| Checkstyle | 1.569 | 1.959 | 0.922 | 2.253 |
| Checkstyle and PMD | 4.756 | 5.022 | 3.708 | 3.580 |
| Checkstyle and Tree-sitter | 1.326 | 1.332 | 1.509 | 1.821 |
| All three | 4.195 | 4.274 | 4.782 | 5.651 |

The two combinations without PMD had overlapping run times. The difference in medians does not establish that Tree-sitter speeds up a scan.

The full sample has 524 lines. For each finding, the script took the flagged line and three lines on each side. It removed duplicates by file and line number. The script used `o200k_base` in js-tiktoken 1.0.21 to count tokens. Checkstyle alone cut the initial source input by about 90%. The count excludes prompts, diagnostics, and later checks of callers or contracts. It does not measure billed tokens.

## What each tool caught

### Checkstyle covers the requested thresholds

The [16 Checkstyle rules](https://github.com/seikou00/autoDevDoc/blob/b7fd0bf8ebdbebe66e52abec2dffb689d2d92fe2/tools/java/checkstyle.xml) flagged a cyclomatic complexity of 11, a 61-line method, and a method with eight parameters. They also flagged three levels of `if`, three levels of `for`, and two levels of `try`. The controls at complexity 10, 60 lines, seven parameters, and two levels of `if` passed.

An earlier trial used five PMD rules. Only PMD caught the unused local variable in that trial. Enabling Checkstyle's `UnusedLocalVariable` raised its count of correct findings from 10 to 11. The final comparison dropped the duplicate PMD rule.

### PMD caught four more issues

PMD 7.17.0 added 2.468 seconds to the median scan and 341 tokens to the initial excerpts. These four rules account for the extra findings.

| Rule | Finding |
| --- | --- |
| `PreserveStackTrace` | A wrapper exception lost the original cause. |
| `UnusedAssignment` | The next statement overwrote a value before any code read it. |
| `BrokenNullCheck` | `s == null && s.isEmpty()` dereferences a null value. |
| `AvoidDecimalLiteralsInBigDecimalConstructor` | `new java.math.BigDecimal(0.1)` takes the binary floating-point approximation of 0.1. |

These rules are useful if routine reviews must cover those risks. The current package omits PMD to avoid starting a second JVM.

### Tree-sitter caught one mixed nesting case

In `MixedDepth.java`, method `f` contains an `if` inside a `for` inside another `if`. Checkstyle counts each kind separately. Neither count exceeds its threshold.

The prototype counted mixed nesting across `if`, `for`, enhanced `for`, and `while` statements. The sample tests one mixed case. It cannot establish how the prototype handles other language constructs. A team still needs to decide whether three mixed levels warrant a change. The package omits the extra native parser and Windows extensions.

## Why two warnings need no fix

The sample defines two contracts that the rules cannot infer.

- In `OkIdentity.java`, lines 2 and 3, method `f` must recognize the interned object. Checkstyle flags `return s == "TOKEN";`. Switching to `.equals` would also accept a different object with the same text.
- In `OkBoundary.java`, lines 2 through 4, method `f` must hide internal exceptions. PMD flags `catch (Exception e) { throw new IllegalStateException("public"); }`. Attaching the cause would expose the internal exception to the caller.

## How to reproduce the comparison

Use Java 8 for both `java` and `javac`. The comparison requires tree-sitter 0.25.2 and tree-sitter-java 0.23.5 in Python. Node must resolve js-tiktoken 1.0.21. These dependencies belong to the experiment and stay out of the skill package.

Run these commands at the repository root to recover the pinned PMD libraries and repeat the comparison.

```sh
work=$(mktemp -d)
git archive 448a684 tools/java/pmd tools/java/SHA256SUMS | tar -x -C "$work"
(cd "$work/tools/java" && grep '  pmd/' SHA256SUMS | sha256sum -c -)
python tests/compare_java.py "$work/tools/java/pmd"
```

## Package and test the skill

Maintain the source files at the repository root. Extract the standard package there to update the shared files in the Windows directory, `code-simply/`. The package tests compare that directory with the embedded archive file by file.

```sh
python -B scripts/package_skill.py
python -m zipfile -e code-simply.zip .
python -B scripts/package_skill.py --embed-python
TEST_SPOTLESS_MAVEN=1 MAVEN_ARGS=-o python -B -m unittest discover -s tests -v
```

The standard package uses local Python 3.10 or later. The embedded package includes 32-bit CPython 3.12.10. Both use only the Python standard library. The launcher supports `checkstyle`, `spotless`, and `doctor`. The model follows the skill instructions to edit code. The launcher never calls a model. The old `setup`, `scan`, and `review` commands and the `--wheels` build option are gone.

All 33 regression tests passed on Linux with JDK 8u472, Maven 3.9.9, and a populated offline cache. Five tests ran Maven. The package tests verified checksums for 34 runtime files and checked 30 Windows binary headers for x86. The tests did not run on Windows. Use [the installation check](https://github.com/seikou00/autoDevDoc/blob/b7fd0bf8ebdbebe66e52abec2dffb689d2d92fe2/references/tools.md#check-the-installation) on the target machine.

## Example of a verified fix

In a temporary Maven project, Checkstyle flagged `NestedIfDepth` at line 5 in `src/main/java/Download.java`. Method `allowed` spans lines 2 through 11 before the fix and lines 2 through 4 afterward. The method returns true only when the user has logged in, the file is ready, and the file has not expired.

```diff
     boolean allowed(boolean loggedIn, boolean ready, boolean expired) {
-        if (loggedIn) {
-            if (ready) {
-                if (!expired) {
-                    return true;
-                }
-            }
-        }
-        return false;
+        return loggedIn && ready && !expired;
     }
```

Each condition reads a boolean parameter. The expression preserves the evaluation order and stops at the first failed condition. If the branches logged separate reasons for denial, the same edit would lose those logs.

The read-only scan left the source unchanged. After the edit, Spotless applied and checked formatting on this file alone. The second scan found no violations. Before and after the edit, `mvn -o test` compiled the project and passed one JUnit test covering all eight input combinations. The Git index stayed unchanged. The test covers the sample method. It does not exercise the production download service.
