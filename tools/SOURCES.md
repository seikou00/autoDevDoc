# Bundled software

## Checkstyle

The package includes [Checkstyle 9.3](https://repo.maven.apache.org/maven2/com/puppycrawl/tools/checkstyle/9.3/) and its unmodified [runtime dependencies](java/SHA256SUMS). The launcher verifies each JAR against its SHA-256 checksum before a scan.

The package includes the [LGPL 2.1 license](java/licenses/Checkstyle-LGPL-2.1.txt), the [Checkstyle source](java/licenses/checkstyle-9.3-sources.jar), and [third-party notices](java/licenses/NOTICES.txt). Checkstyle uses the LGPL 2.1 or later. The JARs contain additional licenses.

## Python

The standard package uses local Python 3.10 or later. The embedded package includes the original [CPython 3.12.10 Windows x86 runtime](https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-win32.zip) and its license in `runtime/LICENSE.txt`.

The upstream ZIP has SHA-256 checksum `084b9eb24cb848605c895d05b738fbc2572efc8b4c18c415a824065864a2b853`. The build script verifies each runtime file against `scripts/win32-runtime.sha256` in the source repository.

## Local tools

Both packages use the host's Git and JDK. Spotless uses the project's Maven environment and locally cached plugins. See the [offline requirements](../references/tools.md).

## Code Simplification

`SKILL.md` adapts [Code Simplification by Addy Osmani](https://github.com/addyosmani/agent-skills/blob/702dac3bb2282d8c88c003acb15070e21331cd08/skills/code-simplification/SKILL.md) for Java and adds the Code Simply report format.

MIT License

Copyright (c) 2025 Addy Osmani

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
