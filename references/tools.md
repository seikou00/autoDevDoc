# Java commands for offline use on Windows

Extract the archive into a new directory to avoid mixing versions. Open PowerShell at the Git root.

## Requirements

Both packages require Git and JDK 8 or later. Set `JAVA_HOME` to the JDK directory or put `java` on `PATH`. The [bundled Checkstyle libraries](../tools/SOURCES.md) run offline without Maven or third-party Python packages.

| Package | Python interpreter |
| --- | --- |
| Standard | Local Python 3.10 or later on `PATH` |
| Embedded for Windows 10 x86 | CPython 3.12.10 in `runtime\python.exe` |

## Check the installation

Set `$skill` to the extracted directory. Run `doctor` once after installation.

```powershell
$skill = 'C:\skills\code-simply'
$run = Join-Path $skill 'scripts\run.py'
$python = Join-Path $skill 'runtime\python.exe'
if (!(Test-Path $python)) { $python = 'python' }
& $python -I -B -X utf8 $run doctor
```

A successful check prints `Checkstyle 9.3: UnusedImports verified`. The command uses a temporary Java file. It does not test Maven or Spotless.

## Select the scan scope

Choose one value for `$scope`. The empty array selects working changes.

```powershell
$scope = @()
# $scope = @('--commit', '7f9149fd')
# $scope = @('--base', 'HEAD~1')
# $scope = @('--paths', 'src/main/java/Download.java')
& $python -I -B -X utf8 $run checkstyle @scope
```

| Option | Files Checkstyle reads |
| --- | --- |
| No option | Current working copies of staged, unstaged, and untracked Java files. Git excludes deleted files and ignored untracked files. |
| `--commit REF` | Changed Java files as stored in the target commit, compared with its first parent. A root commit includes all its Java files. |
| `--base REF` | Java files that differ between the named commit and the working tree, plus untracked Java files that Git does not ignore. |
| `--paths` | The files or directories you name under the current root. Directory scans skip common build outputs, dependency directories, and directory links. |

Checkstyle reads each selected Java file in full as UTF-8. If you request a review of one method, the skill limits its findings to that method.

### Review a historical commit

When the request names a commit and its parent, pass only the target to `--commit`. Verify the two printed hashes before reporting. For a merge, verify that the first parent is the intended baseline. The command reads Git objects in one batch without a checkout. It skips deleted files and scans renamed files under their new names. Missing history blocks the scan. Keep the commit, its parent and the required blobs available locally for offline use.

Each warning includes up to three numbered lines of source on either side. Overlapping excerpts share lines. To check a constant, caller, or related change, use the printed hashes and repository-relative paths. Read only the relevant lines.

```powershell
# Replace the sample hashes and paths with those from your scan.
$target = '7f9149fd'
$parent = '2725b0e5'
git grep -n -e 'EXPORT_ASYNC_MAX' $target -- 'src/main/java'
git diff --unified=0 $parent $target -- 'src/main/java/Download.java'
```

Use working files only for a working-tree scan. Never pass `--commit` to Spotless or to a rescan of local edits.

## Interpret the results

Read the status as well as the exit code. Only `CLEAN` confirms that all selected files passed the active rules.

| Status | Exit code | Meaning |
| --- | ---: | --- |
| `CLEAN` | 0 | Checkstyle found no violations in the selected files. |
| `SKIPPED` | 0 | The scope contained no Java files to scan. |
| `FINDINGS` | 1 | Each finding includes the file, line, column, rule, and message. |
| `PARTIAL` | 2 | Some files or paths could not be checked. The output includes any valid findings. |
| `BLOCKED` | 2 | The scan could not complete. The output gives the reason. |

The [Checkstyle 9.3 rules](../tools/java/checkstyle.xml) flag cyclomatic complexity above 10, methods longer than 60 lines, and more than 7 parameters. They also flag unused imports and local variables, empty `catch` blocks, and some redundant boolean expressions.

Checkstyle counts each kind of nesting separately. It flags the third level of `if` or `for` nesting and the second level of `try` nesting. An `if` inside a `for` inside another `if` can pass. A clean scan does not establish business correctness or prove that exceptions retain their causes.

## Format and verify edited files

Skip this step for a review. Before you format a partially staged file, check both the staged and unstaged changes. Spotless reads the entire working file and leaves the Git index unchanged.

The launcher uses the project's Maven wrapper or `mvn` on `PATH`. It runs Spotless per module with file filters. If the project has no Spotless configuration, the launcher uses a temporary POM with [Spotless 2.30.0 and Eclipse 4.19.0](../tools/java/spotless.xml). The original POM stays intact.

Cache Maven, the plugins, the formatter, and project dependencies before you go offline. If you use the wrapper, cache its Maven distribution too. Projects with inherited configuration may also need Maven Help 3.4.0.

For Maven 3.9 or later, set `MAVEN_ARGS` for the current session. For earlier versions, enable offline mode in your Maven settings. Replace the example path with the files you edited. Keep the original `$scope` for the rescan.

```powershell
$env:MAVEN_ARGS = "$env:MAVEN_ARGS -o"
$edited = @('src/main/java/Download.java')
& $python -I -B -X utf8 $run spotless apply --edit @edited
& $python -I -B -X utf8 $run checkstyle @scope
```

The launcher runs `spotless:apply` and `spotless:check`. If exclusions, conflicting filters, or missing dependencies prevent formatting, report the gap. Never widen the file selection to retry.

Even if Spotless fails, rescan the original scope. Run the project's existing build and test commands. For a single Maven module, the test phase includes compilation.

```powershell
mvn -o test
```

For other build systems, use the project's formatter only if it can restrict edits to the selected files. If the project has no tests, report the compilation result and identify the behavior you could not verify.
