# Tool diagnostics

## Setup

### Offline Java package

Extract the ZIP into a fresh, short directory. Use JDK 8 from `JAVA_HOME` or `PATH`. The launcher selects native extensions by the running Python interpreter's architecture and version. A 64-bit Windows 10 machine can also run 32-bit Python.

- `code-simply-offline.zip` uses local **64-bit CPython 3.10** (including 3.10.6) with `vendor/win_amd64` or **32-bit CPython 3.12** with `vendor/win32`. Set `$python` to the compatible executable if it is not the default.
- `code-simply-offline-embedded.zip` includes CPython 3.12 x86 for machines without a compatible Python. Use this package if the local interpreter cannot load the parsers.

Keep the review offline. Do not run pip, create a virtual environment or fetch dependencies. If neither interpreter is available, report the blocker. On other platforms, the small ZIP can use matching [parsers](../scripts/requirements.txt) already visible to Python 3.10+ under `-I`.

```powershell
$skill = 'C:\skills\code-simply'
$python = Join-Path $skill 'runtime\python.exe'
if (!(Test-Path $python)) { $python = 'python' }
& $python -I -B -X utf8 "$skill\scripts\run.py" doctor
if ($LASTEXITCODE -ne 0) { throw 'Offline self-check failed. See the diagnostic above.' }
```

The self-check prints the interpreter and both parser paths, parses a temporary Java file and verifies a known finding from each of Checkstyle and PMD. Exit 0 confirms both tools ran. Keep reports outside the project.

### Standard package only

The standard package for mixed projects uses Python 3.10+, venv and pip. It installs `scripts/requirements-multi.txt` under `~/.cache/code-simply` or `CODE_SIMPLY_CACHE`. Use `setup --wheels DIR` for a matching local wheel directory. The POSIX examples below use `python3` for this package. Project tests need their own dependencies.

## Core and legacy reviews

`review start` and standalone `scan` default to `--profile core`. For Java and web sources, Tree-sitter locates review units and parse gaps. Checkstyle, PMD and ESLint produce the lint findings. Keep the tool configurations fixed across review rounds. Start a fresh baseline when upgrading from the former Python metrics. Use `--profile legacy` for the former nine Checkstyle and 23 PMD rules, physical-line and mixed-depth alerts, and literal checks. The profiles have different coverage. Core excludes the legacy-only defect, resource, concurrency and security checks. Use legacy when the project relies on those checks. A follow-up with `--after` inherits the baseline profile and explicit CLI overrides. Report any change in tool availability or versions.

### Offline Java checks

The core profile uses [Checkstyle](../tools/java/checkstyle.xml) for empty catches, fall-through, inner assignments, loop control changes, missing braces, double-brace initialization, unused imports, unused locals and seven complexity checks. PMD runs five [built-in rules](../tools/java/pmd-core.xml) for String equality, lost causes, pointless rethrows, stack printing and console output. Only legacy loads the [larger PMD ruleset](../tools/java/pmd.xml). The Java-only package selects Java 8 syntax. Both CLIs use local libraries and temporary source copies without a build, project classpath or network.

Inspect `java_checks`, then `metrics.json` for versions, profile, ruleset fingerprints, suppressions and errors. Treat a PMD string signal as Review until the equality contract is known. Use Checkstyle `warning` for normal checks and `info` for complexity prompts. The adapter reserves `error` for execution and parse gaps. Missing braces trigger `NeedBraces` even for one-line bodies. Spotless does not insert missing braces. Review comparisons to unknown method return types and stream overloads of stack printing manually. No custom detector substitutes for missing type information.

`SCANNED` means the tool ran. `PARTIAL` retains readable files. `BLOCKED` leaves the count unavailable. Inspect `gaps` and `errors`, run `doctor` and restore missing [bundled files](../tools/SOURCES.md) or a compatible runtime. Missing project types can limit PMD coverage. Report project lint and tests separately.

### Optional web checks

Only the standard package runs ESLint with the skill’s `tools/eslint.json` rules during core scans and reviews of JS, JSX, MJS, CJS and Vue. Provide an absolute **trusted** `CODE_SIMPLY_NODE_MODULES` directory outside the inspected checkout or preinstall the packages in the skill's own `node_modules`. The adapter loads local packages and receives selected sources through stdin. It never installs packages, loads project ESLint configuration or runs project scripts. Use the same environment for both review rounds.

| Scope | Tested local packages |
| --- | --- |
| JavaScript | Node 24, ESLint 9.39.1, globals 16.5.0 |
| React | eslint-plugin-react 7.37.5 and eslint-plugin-react-hooks 6.1.1 |
| Vue | eslint-plugin-vue 10.5.1 and vue-eslint-parser 10.2.0 |

Check `web_checks` for versions and status. A missing optional toolchain is SKIPPED and requires manual review. Missing explicitly selected tools, unsupported rules and parse errors leave gaps. Check browser globals and CommonJS assumptions against the project. The adapter ignores inline lint configuration. It checks JSX bindings and uses Vue's template parser. Check Vue key stability after reordering by reading the template and data flow. Vue script metrics cover inline JavaScript only. External or typed scripts leave gaps. Vue has no CRAP, duplicate-pair or mutation support. TypeScript and other existing languages keep their previous structural analysis.

## Inspect the structural scan

Run `scan --changed` or `scan path/to/File.java` for a standalone report. Read `java_checks`, `web_checks` and `findings`. A missing optional ESLint installation leaves a standalone gap (exit 1). During review, `SKIPPED` calls for manual inspection. For detailed tool results see `metrics.json` under `java` and `web`. The separate `scan` section holds the source index. The optional Python and TypeScript structural checks remain unchanged.

Change native rule settings in `tools/java/checkstyle.xml`, `tools/java/pmd-core.xml` or `tools/eslint.json`. CLI values override maxima for one run without editing these files. Core `thresholds` lists explicit overrides. Each tool uses its own counting conventions. Keep distinct diagnostics with their original locations and combine issues that share a fix during review.

| CLI override | Checkstyle 9.3 | ESLint 9 |
| --- | --- | --- |
| `--effective-lines` or `--lines` | MethodLength 40, including braces, skipping blank lines and // comments. Block comments count. | max-lines-per-function 40, skipping blank and comment-only lines, including arrows |
| `--max-parameters` or `--parameters` | ParameterNumber 5 | max-params 5 |
| `--if-depth`, `--loop-depth` | NestedIfDepth and NestedForDepth allow two levels each. XML max 1 counts the outer statement as zero. Only for loops count toward NestedForDepth. | Use `--web-depth` for mixed nesting |
| `--web-depth` | — | max-depth 2 |
| `--boolean-operators` | BooleanExpressionComplexity 3, logical AND and OR | No separate check |
| `--cyclomatic` | CyclomaticComplexity 10 | complexity 10 |
| `--lambda-lines` | LambdaBodyLength 15, physical body span | No separate arrow limit |

### Legacy structural scan

Choose the command that matches the request. Use a fresh output path for each run.

```sh
python3 "$skill/scripts/run.py" scan --profile legacy --files-from "$work/files.txt" --output "$work/scan.json"
python3 "$skill/scripts/run.py" scan --profile legacy --changed --output "$work/working.json"
python3 "$skill/scripts/run.py" scan --profile legacy "$file" "$other_file" --output "$work/selected.json"
```

Use one project-relative path per line in the UTF-8 file list. Paths may name files or directories. Use `--changed` only if the whole working diff is in scope. It scans the current working copies of staged, unstaged, and untracked files. For a staged-only review or a commit range, scan a copy of the requested revision. Review deleted code in the diff.

In the standard package, [the scanner](../scripts/scan.py) parses Java, Python, JavaScript, TypeScript, JSX, and TSX with Tree-sitter. It includes tests. Directory scans list skipped folders, unsupported files, and symlinks in `gaps`. Pass an excluded source file explicitly if it belongs in scope. Exit 0 means the scan finished. Exit 1 means gaps or no measured files. Exit 2 means the command failed. Read the report even when the scan returns 1.

For each file, compare `checks`, `methods`, and `parse_errors` with the source. Each method includes its range, parameter count, maximum depths, and the first path to each maximum. The report lists every threshold hit. Lines and UTF-8 byte columns start at 1. Read the entire path at each flagged location.

| Signal | Default | Interpretation |
| --- | --- | --- |
| `--lines` | 60 | Count physical lines from the declaration through the final line, including comments and blank lines. |
| `--parameters` | 7 | Count declared parameters. A variadic parameter counts once. Python counts explicit receivers and excludes separators. |
| `--depth` | 3 | Count enclosing decisions, loops, exception regions, and synchronization or context blocks. Braces alone add nothing. An `else if` chain stays at one level. Each nested function starts a new count. |
| `--try-depth` | 2 | Count enclosing `try` statements, including Java resource blocks. Handlers and cleanup share their owner's level. |
| `--repeats` and `--string-length` | 2 and 6 | Compare exact literal contents across the invocation. Inspect every location before extracting a constant. |

Legacy thresholds are inclusive. The numeric literal check ignores 0, 1, and -1. The import check cannot resolve shadowing, dynamic uses or re-exports. Inspect wildcard and side-effect imports manually.

## Inspect complexity and reuse

Set `file` to a source path. Set `module` to a directory that includes relevant unchanged implementations. The launcher prints results without updating project `.metrics/` files. Add `--edn` to either command for EDN on stdout. Save any needed output in the external review directory.

```sh
python3 "$skill/scripts/run.py" crapper --use-existing-coverage "$file"
python3 "$skill/scripts/run.py" dryer "$module"
```

Use a current coverage report from the project's test command. Without a valid report, run `crapper --no-coverage` through the launcher. Report cyclomatic complexity alone. With coverage, check whether a high CRAP score comes from many branches, weak coverage, or both. Use native lint results for nesting. Do not count the coverage tool’s complexity value as another violation.

Keep duplicate pairs with at least one side in scope. `dryer --changed` compares only changed files. A similarity of 1.0 can hide different business rules. Check callers and ownership before proposing shared code.

By default, `dryer` skips functions under four lines or 20 normalized syntax nodes. Check short methods yourself or lower `--min-lines` and `--min-nodes` for the relevant module.

## Investigate behavior preservation and regression risk

In modules without tests use only the first command. Otherwise set `test_command` to the relevant command from the project root. Use relative source paths so the tests exercise the modified copy.

```sh
python3 "$skill/scripts/run.py" mutator --scan "$file"
python3 "$skill/scripts/run.py" mutator --use-existing-coverage --test-command "$test_command" "$file"
```

The launcher runs coverage generation and mutation tests in disposable project copies. Existing coverage and prior mutation snapshots are read from the original project when requested. New snapshots are discarded. Use relative paths in trusted commands. Absolute paths can still reach the original project. Generated directories, local dependency trees and symlinks are excluded from the copy. Report missing dependencies as gaps.

A scan runs no tests. Without valid coverage, replace `--use-existing-coverage` with `--no-coverage` to test selected sites regardless of coverage. Use `--mutate-all` to retest cached kills when only tests changed. If Windows denies symbolic link creation, the worker copies ordinary files and directories. Allow space for the copies.

Report killed, survived, and uncovered counts separately. Divide killed by the sum of killed and survived. If the denominator is zero, the score is unavailable. Timeouts and compilation failures can count as kills. Inspect the output for skipped files and missing sites even on exit 0. Exit 3 signals survivors. A failed baseline or worker check invalidates the result.

## Recover missing evidence

If a command fails, keep its error and continue independent checks. Run `doctor` to locate missing dependencies. For offline Java reviews, report missing components without installing anything. Only the standard package can retry setup with compatible wheels or a writable cache.

| Missing check | Next step |
| --- | --- |
| Structural scan or unsupported syntax | Use the project's parser, compiler, or linter. Inventory the remaining methods and trace each control path in source. Record line ranges. Mark uncertain counts as unverified. |
| Complexity or coverage | Use measured paths and branch points. Report unavailable scores separately. |
| Duplicate search | Search existing methods, callers, constants, and related modules for the same rule. |
| Mutation testing | Run focused regression tests where possible. Check which assertions distinguish each boundary and failure path. Leave the mutation score unavailable. |

The standard package also supports Go, Rust, Swift and Clojure where available in the bundled tools. Apply the same manual checks to files outside the structural scanner's language set. Never infer a clean review from an empty report.
