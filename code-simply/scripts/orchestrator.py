"""Coordinate four standard reviews and optional scoped constraint reviews."""

import argparse
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import subprocess
import sys
import time

import review_batches
import review_java
import review_knowledge
import review_web
import scan
from measure import digest, measure, snapshot
from review_record import (DIMENSIONS, check_decisions, decision_findings, decisions_template,
                           fingerprint, inventory, read, require, selected_evidence, summarize,
                           template, text, validate_result, write)

SCRIPTS = Path(__file__).resolve().parent
PROMPTS = SCRIPTS.parent / "references" / "prompts"


def prompt_text(name):
    return (PROMPTS / (name + ".md")).read_text(encoding="utf-8").strip()


def core_principles():
    """Embed the lead's five rules so reviewers need no additional skill context."""
    skill = (SCRIPTS.parent / "SKILL.md").read_text(encoding="utf-8")
    heading = "## Five core principles"
    _, start, rest = skill.partition(heading + "\n")
    body, end, _ = rest.partition("\n## ")
    numbers = re.findall(r"^(\d+)\. \S", body, re.MULTILINE)
    require(start and end and numbers == ["1", "2", "3", "4", "5"],
            "Missing or incomplete five core principles in SKILL.md.")
    return (heading + "\n" + body).strip()


def role_name(role):
    return "behavior preservation and regression risk" if role == "test_effectiveness" else role


def emit(value):
    print(json.dumps(value, ensure_ascii=True, indent=2))


def emit_compact(value):
    print(json.dumps(value, ensure_ascii=sys.stdout.encoding != "utf-8", separators=(",", ":")))


def save(path, value):
    temp = path.with_name(path.name + "." + secrets.token_hex(5))
    write(temp, value)
    temp.replace(path)


def protected(work, name):
    item = read(work / name)
    require(fingerprint(item) == (work / (name + ".sha256")).read_text().strip(),
            f"Modified {name}. Start a fresh review.")
    return item


def seal(work, name, item):
    save(work / name, item)
    save_hash = work / (name + ".sha256")
    save_hash.write_text(fingerprint(item), encoding="ascii")


def command_line(plan, action, role, *args):
    command = [plan["python"], "-I", "-B", "-X", "utf8", str(SCRIPTS / "run.py"),
               "review", action, "--work", plan["work"], role, *args]
    if os.name == "nt":
        return "& " + " ".join("'" + s.replace("'", "''") + "'" for s in command)
    return shlex.join(command)


def render_prompt(plan, role, ticket, shared):
    invocation = command_line(plan, "receive", role, "--batches", "--ticket", ticket)
    if role not in DIMENSIONS:
        return "\n\n".join([
            f"Review {role} only. Project root = {plan['root']}\nUser goal = {plan['goal']}",
            prompt_text("constraint_compliance"),
            "Run this yourself first from the project root.\n" + invocation])
    name = role_name(role)
    lines = [f"Review {name} only. You are the assigned subagent.",
             f"Project root = {plan['root']}\nReview directory = {plan['work']}",
             f"User goal = {plan['goal']}\nProject rules and tests = {plan['context']}",
             prompt_text(role)]
    if plan.get("profile") == "core":
        suffixes = {Path(f).suffix.lower() for f in plan["inputs"]["files"]}
        if ".java" in suffixes and role in ("maintainability", "test_effectiveness"):
            lines.append(prompt_text("spring" if role == "maintainability" else "java"))
        if suffixes & review_web.EXTENSIONS and role == "test_effectiveness":
            lines.append(prompt_text("web"))
    if role == "test_effectiveness":
        evidence = plan["verification"]
        lines.append(f"Run evidence = {evidence['mode']}, {evidence['tests']}, "
                     f"{evidence['mutation']}, {evidence['behavior']}")
    if plan["after"]:
        lines.append("Check prior_findings against the final code. Consult before.json for specific earlier evidence. Follow extracted helpers and callers.")
    lines.append(shared)
    lines.append("Run this yourself first from the project root.\n" + invocation)
    return "\n\n".join(lines)


def prepare_prompts(work, plan, shared):
    folder = work / "prompts"
    folder.mkdir()
    records = {}
    for role in plan["batches"]:
        ticket = secrets.token_hex(16)
        data = render_prompt(plan, role, ticket, shared).encode("utf-8")
        (folder / f"{role}.md").write_bytes(data)
        records[role] = {"ticket": ticket, "sha256": digest(data)}
    return records


def start(args, work):
    begin = time.perf_counter()
    require(not work.exists() or (work.is_dir() and not any(work.iterdir())),
            "Choose an empty review directory.")
    scope = {"paths": args.paths, "base": args.base, "extra": args.include, "related": args.related}
    profile = args.profile or "core"
    previous = {}
    goal = args.goal
    context = args.context or "Inspect the project's rules and relevant tests."
    knowledge = None
    budget, inherited = args.knowledge_budget, args.knowledge_inherited
    if args.after:
        before = args.after.resolve()
        prior = protected(before, "manifest.json")
        previous = protected(before, "report.json")
        require(previous["status"] == "COMPLETE" and previous["run"] == prior["run"]
                and prior["root"] == str(Path.cwd()), "Finish the same project's baseline first.")
        require(not (args.paths or args.base or args.related or args.goal or args.context or
                     args.profile or args.knowledge_index or budget is not None or inherited is not None
                     or any(getattr(args, key) for key in scan.ALL_LIMITS)),
                "Reuse the baseline settings.")
        scope = prior["scope"]
        scope["extra"] = sorted(set(scope["extra"] + prior["inputs"]["files"] + args.include))
        profile = prior.get("profile", "legacy")
        limits, goal, context = prior["limits"], prior["goal"], prior["context"]
        require(args.test_command == prior["test_command"], "Repeat the baseline test command.")
        if "compliance" in prior:
            meta = prior["compliance"]
            knowledge = review_batches.load_view(before / "knowledge.json", meta["snapshot"])
            budget, inherited = meta["budget"], meta["inherited"]
    else:
        args.profile = profile
        limits = scan.thresholds(args)
        path = args.knowledge_index or os.environ.get("CODE_SIMPLY_KNOWLEDGE_INDEX")
        if path:
            knowledge = review_knowledge.load_index(Path(path).expanduser())
            budget = budget if budget is not None else review_knowledge.DEFAULT_BUDGET
            inherited = inherited or 0
            require(budget > 0 and inherited >= 0, "Invalid knowledge budget")
        else:
            require(budget is None and inherited is None, "Supply --knowledge-index to set a budget.")
    text(goal, "--goal")
    shared = core_principles() + "\n\n" + prompt_text("common")
    inputs, patch = snapshot(scope)
    require(inputs["files"], f"No readable files in scope. Gaps: {inputs['gaps']}")
    work.mkdir(mode=0o700, parents=True, exist_ok=True)
    metrics = measure(inputs, work, limits, args.test_command, args.scan_only, profile)
    if previous:
        current = {(m["stack"], m["path"]): m for m in inputs["modules"]}
        for old in prior["inputs"]["modules"]:
            new = current.get((old["stack"], old["path"]))
            if old["tests"] and (not new or not new["tests"]):
                metrics["gaps"].append({"file": old["path"], "reason": "Baseline test sources disappeared."})
    index = inventory(inputs, metrics)
    require(snapshot(scope)[0] == inputs, "Inputs changed while measuring. Start a fresh review.")
    (work / "changes.diff").write_bytes(patch)
    write(work / "metrics.json", metrics)
    write(work / "inventory.json", index)
    if previous:
        write(work / "before.json", previous)
    manifest = {"run": secrets.token_hex(16), "root": str(Path.cwd()), "work": str(work),
                "scope": scope, "goal": goal, "context": context, "limits": limits, "profile": profile,
                "python": sys.executable,
                "test_command": args.test_command, "verification": metrics["verification"],
                "inputs": inputs, "metrics": fingerprint(metrics),
                "inventory": fingerprint(index), "before": fingerprint(previous),
                "after": bool(previous)}
    manifest["batches"] = review_batches.prepare(work, manifest, index, metrics, previous)
    if knowledge is not None:
        review_knowledge.prepare(work, manifest, index, patch, knowledge, budget, inherited)
    manifest["prompts"] = prepare_prompts(work, manifest, shared)
    manifest["start_seconds"] = round(time.perf_counter() - begin, 3)
    seal(work, "manifest.json", manifest)
    emit({"work": str(work), "status": "INCOMPLETE", "units_per_role": len(index["units"]),
          "batches": {r: len(v["parts"]) for r, v in manifest["batches"].items()},
          "start_seconds": manifest["start_seconds"],
          "prompts": {role: str(work / "prompts" / f"{role}.md") for role in manifest["prompts"]},
          "compliance": review_knowledge.summary(manifest, {}),
          "candidates": {r: len(c) for r, c in index["candidates"].items()},
          "profile": profile, "java_checks": review_java.summary(metrics),
          "web_checks": review_web.summary(metrics),
          "mutator": metrics["mutator"]["mode"], "verification": metrics["verification"],
          "gaps": metrics["gaps"]})


class Review:
    def __init__(self, work, *, checkpoint=False):
        self.begin = time.perf_counter()
        self.work = work
        self.plan = protected(work, "manifest.json")
        plan = self.plan
        self.roles = tuple(plan["prompts"])
        require(set(DIMENSIONS) <= set(self.roles), "Missing standard review role")
        require(plan["root"] == str(Path.cwd()) and plan["work"] == str(work), "Wrong project or run.")
        self.index = None
        if not checkpoint:
            self.load_full()

    def load_full(self):
        work, plan = self.work, self.plan
        self.metrics = read(work / "metrics.json")
        self.index = read(work / "inventory.json")
        self.previous = read(work / "before.json") if plan["after"] else {}
        if "compliance" in plan:
            review_batches.load_view(work / "knowledge.json", plan["compliance"]["snapshot"])
        for label, value in (("metrics", self.metrics), ("inventory", self.index),
                             ("before", self.previous)):
            require(fingerprint(value) == plan[label], f"Changed {label}. Start a fresh review.")
        require(digest((work / "changes.diff").read_bytes()) == plan["inputs"]["diff"], "Changed diff.")
        require(snapshot(plan["scope"])[0] == plan["inputs"],
                "Source, comparison files or scope changed. Start a fresh review.")

    def path(self, role, suffix):
        return self.work / f"{role}.{suffix}.json"

    def index_for(self, role):
        if role in DIMENSIONS:
            return self.index
        return review_knowledge.assignment(self.work, self.plan, role)

    def prompt_path(self, role):
        return self.work / "prompts" / f"{role}.md"

    def assignment(self, role):
        record = self.plan["prompts"][role]
        data = self.prompt_path(role).read_bytes()
        require(digest(data) == record["sha256"], f"Modified prompt for {role}. Start a fresh review.")
        return record, data.decode("utf-8")

    def path_message(self, role):
        path = json.dumps(str(self.prompt_path(role)), ensure_ascii=False)
        checksum = self.plan["prompts"][role]["sha256"]
        return (f"Review {role}. Verify the file hash, read the entire UTF-8 assignment and follow it, "
                "starting with its receive command. If unreadable, request the full text. "
                "Stop and report any hash mismatch.\n"
                f"File = {path}\nSHA-256 = {checksum}")

    def timing(self, role, stage):
        path = self.path(role, "timing")
        times = read(path) if path.is_file() else {}
        times[stage] = {"at": time.time(), "seconds": round(time.perf_counter()-self.begin, 3)}
        save(path, times)

    def dispatch(self, args):
        roles = self.roles if args.all else [args.role]
        tasks = {}
        for role in roles:
            _, full = self.assignment(role)
            prompt = full if args.mode == "full" else self.path_message(role)
            if args.field == "prompt":
                tasks[role] = {"description": f"Review code {role_name(role)}", "prompt": prompt}
            else:
                tasks[role] = {"task_name": f"{role}_{self.plan['run'][:8]}", "message": prompt}
                if role not in DIMENSIONS:
                    tasks[role]["fork_turns"] = "none"
        for role in roles:
            self.timing(role, "dispatch")
        emit(tasks if args.all else tasks[args.role])

    def receive(self, args):
        role = args.role
        record, _ = self.assignment(role)
        require(record["ticket"] == args.ticket, f"Wrong dispatch ticket for {role}")
        path = self.path(role, "template")
        if not path.exists():
            receipt = secrets.token_hex(16)
            data = ({"role": role, "receipt": receipt, "batches": True}
                    if args.batches or role not in DIMENSIONS else template(self.index, role, receipt))
            seal(self.work, path.name, data)
            self.timing(role, "receive")
        else:
            data = protected(self.work, path.name)
        if data.get("batches"):
            self.next_batch(role, data["receipt"])
            return
        emit({"role": role, "template": str(path), "output": str(self.path(role, "result")),
              "units": len(self.index["units"]), "candidates": len(self.index["candidates"][role])})

    def checkpoint(self, args):
        role = args.role
        self.assignment(role)
        data = protected(self.work, self.path(role, "template").name)
        require(data.get("batches"), "Run the assigned batched receive command first.")
        batches = review_batches.ReviewBatches(self.work, self.plan, role)
        accepted = self.path(role, "accepted")
        if accepted.exists():
            self.load_full()
            require(self.validate(role, protected(self.work, accepted.name)),
                    f"{role} already submitted. Only blocked reviews can be corrected.")
        record = batches.checkpoint(data["receipt"], args.number)
        save(batches.saved(args.number), record)
        self.next_batch(role, data["receipt"])

    def next_batch(self, role, receipt):
        batches = review_batches.ReviewBatches(self.work, self.plan, role)
        pending = batches.pending()
        if pending:
            n = pending[0]
            task = batches.next_task(receipt, n)
            emit({"role": role, **task, "checkpoint": command_line(self.plan, "checkpoint", role, str(n))})
            return
        if self.index is None:
            self.load_full()
        result = batches.merge(receipt)
        blocked = validate_result(self.index_for(role), role, receipt, result)
        path = self.path(role, "result")
        save(path, result)
        self.timing(role, "merged")
        emit({"role": role, "output": str(path), "units": len(result["units"]),
              "candidates": len(result["candidates"]), "findings": len(result["findings"]),
              "blocked": blocked})

    def validate(self, role, submission):
        record, expected = self.assignment(role)
        require(submission["prompt_sha256"] == record["sha256"], f"Wrong prompt for {role}")
        if "request" in submission:
            request = submission["request"]
            if role not in DIMENSIONS and "message" in request:
                require(request.get("fork_turns") == "none", "Use a fresh compliance context.")
            fields = [key for key in ("prompt", "message") if key in request]
            require(len(fields) == 1 and request[fields[0]] in (self.path_message(role), expected),
                    f"Missing or mismatched prompt for {role}. Resend the exact dispatch output.")
        agent = text(submission["agent"], "host agent or run ID")
        require(agent.strip().lower() not in ("lead", "self", "parent", "main", "unknown", role),
                "A distinct subagent or run ID is required.")
        path = self.path(role, "template")
        require(path.exists(), f"The {role} reviewer must run receive first.")
        receipt = protected(self.work, path.name)["receipt"]
        return validate_result(self.index_for(role), role, receipt, submission["result"])

    def submit(self, args):
        role = args.role
        submission = {"agent": args.agent_id.strip(), "prompt_sha256": self.plan["prompts"][role]["sha256"],
                      "result": read(args.result or self.path(role, "result"))}
        if args.request:
            submission["request"] = read(args.request)
        blocked = self.validate(role, submission)
        received = protected(self.work, self.path(role, "template").name)
        if received.get("batches"):
            batches = review_batches.ReviewBatches(self.work, self.plan, role)
            require(not batches.pending(), "Missing checkpoints")
            require(submission["result"] == batches.merge(received["receipt"]),
                    "Result differs from checkpoints. Repeat the affected checkpoint.")
        for other in self.roles:
            path = self.path(other, "accepted")
            if path.exists():
                old = protected(self.work, path.name)
                if role == other:
                    require(self.validate(role, old) and old["agent"] == submission["agent"],
                            f"{role} already submitted. Only its reviewer can resolve blocked items.")
                else:
                    require(old["agent"] != submission["agent"], f"Agent already used for {other}")
        seal(self.work, f"{role}.accepted.json", submission)
        self.timing(role, "submit")
        emit({"accepted": role, "blocked": blocked, "findings": len(submission["result"]["findings"])})

    def report(self, args):
        progress, agents, results, blocked = {}, {}, {}, []
        missing = len if getattr(args, "brief", False) else list
        for role in self.roles:
            if not self.path(role, "accepted").exists():
                state = "IN_PROGRESS" if self.path(role, "template").exists() else "PENDING"
                scoped = self.index_for(role)
                progress[role] = {"status": state, "missing_units": missing(scoped["units"]),
                                  "missing_candidates": missing(scoped["candidates"][role])}
                continue
            item = protected(self.work, f"{role}.accepted.json")
            require(item["agent"] not in agents.values(), "Repeated subagent ID")
            gaps = self.validate(role, item)
            blocked.extend(gaps)
            agents[role], results[role] = item["agent"], item["result"]
            result = results[role]
            state = "PASSED"
            if gaps:
                state = "BLOCKED"
            elif result["findings"]:
                state = "FINDING"
            elif all(row["status"] == "NOT_APPLICABLE"
                     for group in ("units", "candidates") for row in result[group].values()):
                state = "NOT_APPLICABLE"
            progress[role] = {"status": state, "units": len(result["units"]),
                              "candidates": len(result["candidates"]), "findings": len(result["findings"])}

        for role, entry in progress.items():
            path = self.path(role, "timing")
            if path.exists():
                entry["timing"] = read(path)
            template_path = self.path(role, "template")
            if not template_path.exists():
                entry["stage"] = "DISPATCH_EXPORTED" if "dispatch" in entry.get("timing", {}) else "PENDING"
                continue
            received = protected(self.work, template_path.name)
            if received.get("batches"):
                batches = review_batches.ReviewBatches(self.work, self.plan, role)
                batches.progress(entry, received["receipt"], getattr(args, "brief", False))
        key = fingerprint([self.plan["run"], results])
        previous = self.previous.get("lead", {})
        expected = decisions_template(key, results, previous, self.metrics["verification"])
        template_path = self.work / "decisions.template.json"
        if len(results) == len(self.roles):
            save(template_path, expected)
        decisions = {}
        report_path = self.work / "report.json"
        if report_path.exists():
            decisions = protected(self.work, "report.json")["lead"]
        if getattr(args, "decisions", None):
            require(len(results) == len(self.roles), "Wait for all reviewers before deciding.")
            decisions = read(args.decisions)
        needs_decisions = any(expected[k] for k in ("decisions", "previous", "verification"))
        if decisions:
            blocked.extend(check_decisions(expected, decisions))
        gaps = self.metrics["gaps"]
        compliance = review_knowledge.summary(self.plan, results, decisions)
        if len(results) < len(self.roles):
            state = "INCOMPLETE"
        elif blocked or gaps or compliance.get("gaps"):
            state = "PARTIAL"
        elif needs_decisions and not decisions:
            state = "INCOMPLETE"
        elif args.action == "status" and not report_path.exists():
            state = "READY"
        else:
            state = "COMPLETE"
        summary = {"status": state, "run": self.plan["run"], "progress": progress,
                   "compliance": compliance,
                   "profile": self.plan.get("profile", "legacy"), "java_checks": review_java.summary(self.metrics),
                   "web_checks": review_web.summary(self.metrics),
                   "gaps": gaps, "blocked": blocked, "verification": self.metrics["verification"],
                   "decisions_needed": needs_decisions and not decisions}
        summary["start_seconds"] = self.plan.get("start_seconds")
        if state == "COMPLETE" and args.action == "finish":
            report = {**summary, "scope": self.plan["scope"], "source": self.plan["inputs"],
                      **self.index, "agents": agents, "reviews": results,
                      "goal": self.plan["goal"], "limits": self.plan["limits"],
                      "lead": decisions or expected, "measurements": summarize(self.metrics),
                      "before": self.previous.get("measurements")}
            if "compliance" in self.plan:
                report["knowledge"] = self.plan["compliance"]
            seal(self.work, "report.json", report)
        if args.action == "status" and args.brief:
            summary["verification"] = {k: v for k, v in summary["verification"].items() if k != "modules"}
            summary["findings"] = decision_findings(self.index, results)
            emit_compact(summary)
        elif args.action == "status" and args.evidence:
            rows = selected_evidence(results, *args.evidence)
            emit_compact({"status": state, "run": self.plan["run"], "role": args.evidence[0], "rows": rows})
        else:
            emit(summary)
        return 0 if state in ("COMPLETE", "READY") else 1


def arguments(argv):
    parser = argparse.ArgumentParser(prog="run.py review", description=__doc__)
    actions = parser.add_subparsers(required=True, dest="action")
    commands = {}
    for action in ("start", "dispatch", "receive", "checkpoint", "submit", "status", "finish"):
        cmd = actions.add_parser(action)
        commands[action] = cmd
        cmd.add_argument("--work", type=Path, required=True, help="Review directory outside the project")
        if action == "dispatch":
            cmd.add_argument("role", nargs="?")
            cmd.add_argument("--all", action="store_true", help="Export all assigned host requests")
        if action in ("receive", "checkpoint", "submit"):
            cmd.add_argument("role")
    init = commands["start"]
    init.add_argument("--goal", help="Requested review or change")
    init.add_argument("--context", help="Project rules, behavior and tests to share with reviewers")
    init.add_argument("--knowledge-index", type=Path, help="Review an exported code-simply.knowledge.v1 snapshot")
    init.add_argument("--knowledge-budget", type=int, help="UTF-8 bytes per compliance input after fixed reserves (default 24576)")
    init.add_argument("--knowledge-inherited", type=int, help="Additional inherited context in bytes to subtract")
    scope = init.add_mutually_exclusive_group()
    scope.add_argument("--paths", nargs="+", default=[], help="Files or folders instead of Git changes")
    scope.add_argument("--base", help="Compare this revision with the current working tree")
    scope.add_argument("--after", type=Path, help="Completed baseline directory")
    init.add_argument("--include", nargs="+", default=[], help="Additional files or folders to review")
    init.add_argument("--related", nargs="+", default=[], help="Extra comparison sources and tests")
    mutation = init.add_mutually_exclusive_group()
    mutation.add_argument("--test-command", type=lambda s: text(s, "test command"),
                          help="Run this trusted project command on a temporary copy")
    mutation.add_argument("--scan-only", type=lambda s: text(s, "reason"), help="Why mutation tests do not apply")
    scan.limit_options(init)
    commands["dispatch"].add_argument("--field", choices=("prompt", "message"), default="prompt")
    commands["dispatch"].add_argument("--mode", choices=("path", "full"), default="path",
                                      help="Send a path and SHA-256 (default) or the full assignment")
    commands["receive"].add_argument("--ticket", required=True)
    commands["receive"].add_argument("--batches", action="store_true")
    commands["checkpoint"].add_argument("number", type=int)
    commands["submit"].add_argument("--request", type=Path, help="Also verify host-recorded JSON arguments")
    commands["submit"].add_argument("--agent-id", required=True)
    commands["submit"].add_argument("--result", type=Path)
    view = commands["status"].add_mutually_exclusive_group()
    view.add_argument("--brief", action="store_true", help="Show all findings and gaps without row evidence")
    view.add_argument("--evidence", nargs="+", metavar=("ROLE", "ROW"),
                      help="Show accepted evidence for one role, optionally restricted to unit or candidate IDs")
    commands["finish"].add_argument("--decisions", type=Path)
    args = parser.parse_args(argv)
    if args.action == "dispatch" and bool(args.role) == args.all:
        parser.error("dispatch requires one role or --all")
    return args


def main(argv):
    args = arguments(argv)
    try:
        work = args.work.expanduser().resolve()
        require(not work.is_relative_to(Path.cwd()), "Keep the review directory outside the project.")
        if args.action == "start":
            start(args, work)
            return 0
        review = Review(work, checkpoint=args.action == "checkpoint")
        if getattr(args, "role", None) is not None:
            require(args.role in review.roles, f"Unknown review role: {args.role}")
        if args.action in ("status", "finish"):
            return review.report(args)
        getattr(review, args.action)(args)
        return 0
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, subprocess.CalledProcessError) as exc:
        detail = exc.stderr.decode(errors="replace") if isinstance(exc, subprocess.CalledProcessError) else str(exc)
        emit({"status": "BLOCKED", "reason": detail})
        return 2


if __name__ == "__main__":
    from run import main as launch
    sys.argv.insert(1, "review")
    raise SystemExit(launch())
