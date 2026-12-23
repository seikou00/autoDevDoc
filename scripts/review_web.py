"""Optional ESLint checks. Never discover or install packages in the target project."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
EXTENSIONS = {".js", ".jsx", ".mjs", ".cjs", ".vue"}


def analyze(files, limits=None):
    directory = os.environ.get("CODE_SIMPLY_NODE_MODULES")
    modules = Path(directory).expanduser() if directory else HERE.parent / "node_modules"
    result = {"files": len(files), "findings": [], "gaps": []}
    if not directory and not modules.is_dir():
        return dict(result, status="SKIPPED", reason="ESLint packages unavailable. Review web sources manually.")
    if not modules.is_absolute() or not modules.is_dir():
        raise ValueError("CODE_SIMPLY_NODE_MODULES must name an absolute, trusted node_modules directory.")
    node = shutil.which("node")
    if not node:
        raise ValueError("Node.js unavailable for ESLint")
    config = json.loads((HERE.parent / "tools/eslint.json").read_text(encoding="utf-8"))
    for key, rule in (("effective_lines", "max-lines-per-function"), ("max_parameters", "max-params"),
                      ("web_depth", "max-depth"), ("cyclomatic", "complexity")):
        if limits and key in limits and rule in config["complexity"]:
            config["complexity"][rule][1]["max"] = limits[key]
    result["rules_sha256"] = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
    payload = []
    for name in files:
        try:
            payload.append({"file": name, "code": Path(name).read_text(encoding="utf-8-sig")})
        except (OSError, UnicodeError) as exc:
            result["gaps"].append({"file": name, "reason": str(exc)})
    run = subprocess.run([node, str(HERE / "review_web.cjs"), str(modules.resolve())],
                         cwd=HERE, input=json.dumps({"config": config, "sources": payload}), encoding="utf-8",
                         capture_output=True, timeout=120)
    if run.returncode:
        raise ValueError(f"ESLint exited {run.returncode}: {run.stderr[:400]}")
    data = json.loads(run.stdout)
    result["versions"] = data["versions"]
    result["findings"] = data["findings"]
    result["gaps"].extend(data["gaps"])
    return dict(result, status="PARTIAL" if result["gaps"] else "SCANNED")


def summary(metrics):
    data = metrics.get("web")
    if data is None:
        return {}
    if not data or "status" not in data:
        return {"status": "BLOCKED"}
    result = {k: v for k, v in data.items() if k not in ("findings", "gaps")}
    if data["status"] != "SKIPPED":
        result["signals"] = len(data["findings"])
    return result
