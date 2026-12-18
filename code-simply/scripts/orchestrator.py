"""Coordinate a four-dimensional review. Only finish can certify coverage."""

import argparse
import json
import os
from pathlib import Path
import secrets
import shlex
import subprocess
import sys

import scan
from measure import digest, measure, snapshot
from review_record import (DIMENSIONS, check_decisions, decisions_template, fingerprint, inventory,
                           read, require, summarize, template, text, validate_result, write)

SCRIPTS = Path(__file__).resolve().parent
PROMPTS = SCRIPTS.parent / "references" / "prompts"


def prompt_text(name):
    return (PROMPTS / (name + ".md")).read_text(encoding="utf-8").strip()


def emit(value):
    print(json.dumps(value, ensure_ascii=True, indent=2))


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


def render_prompt(plan, role, ticket):
    name = role.replace("_", " ")
    lines = [f"Review {name} only. You are the assigned subagent.",
             f"Project root = {plan['root']}\nReview directory = {plan['work']}",
             f"User goal = {plan['goal']}\nProject rules and tests = {plan['context']}",
             prompt_text(role), prompt_text("common")]
    if plan["after"]:
        lines.append("Compare before.json with the final code. Follow extracted helpers and callers.")
    command = [plan["python"], "-I", "-B", "-X", "utf8", str(SCRIPTS / "run.py"),
               "review", "receive", "--work", plan["work"], role, "--ticket", ticket]
    if os.name == "nt":
        invocation = "& " + " ".join("'" + s.replace("'", "''") + "'" for s in command)
    else:
        invocation = shlex.join(command)
    lines.append("From the project root run this first.\n" + invocation)
    return "\n\n".join(lines)


def prepare_prompts(work, plan):
    folder = work / "prompts"
    folder.mkdir()
    records = {}
    for role in DIMENSIONS:
        ticket = secrets.token_hex(16)
        data = render_prompt(plan, role, ticket).encode("utf-8")
        (folder / f"{role}.md").write_bytes(data)
        records[role] = {"ticket": ticket, "sha256": digest(data)}
    return records


def start(args, work):
    require(not work.exists() or (work.is_dir() and not any(work.iterdir())),
            "Choose an empty review directory.")
    scope = {"paths": args.paths, "base": args.base, "extra": args.include, "related": args.related}
    limits = {key: getattr(args, key) or default for key, default in scan.LIMITS.items()}
    previous = {}
    goal = args.goal
    context = args.context or "Inspect the project's rules and relevant tests."
    if args.after:
        before = args.after.resolve()
        prior = protected(before, "manifest.json")
        previous = protected(before, "report.json")
        require(previous["status"] == "COMPLETE" and previous["run"] == prior["run"]
                and prior["root"] == str(Path.cwd()), "Finish the same project's baseline first.")
        require(not (args.paths or args.base or args.related or args.goal or args.context or
                     any(getattr(args, key) for key in scan.LIMITS)), "Reuse the baseline settings.")
        scope = prior["scope"]
        scope["extra"] = sorted(set(scope["extra"] + prior["inputs"]["files"] + args.include))
        limits, goal, context = prior["limits"], prior["goal"], prior["context"]
        require(args.test_command == prior["test_command"], "Repeat the baseline test command.")
    text(goal, "--goal")
    inputs, patch = snapshot(scope)
    require(inputs["files"], f"No readable files in scope. Gaps: {inputs['gaps']}")
    work.mkdir(parents=True, exist_ok=True)
    metrics = measure(inputs, work, limits, args.test_command, args.scan_only)
    index = inventory(inputs, metrics)
    require(snapshot(scope)[0] == inputs, "Inputs changed while measuring. Start a fresh review.")
    (work / "changes.diff").write_bytes(patch)
    write(work / "metrics.json", metrics)
    write(work / "inventory.json", index)
    if previous:
        write(work / "before.json", previous)
    manifest = {"run": secrets.token_hex(16), "root": str(Path.cwd()), "work": str(work),
                "scope": scope, "goal": goal, "context": context, "limits": limits,
                "python": sys.executable,
                "test_command": args.test_command, "inputs": inputs, "metrics": fingerprint(metrics),
                "inventory": fingerprint(index), "before": fingerprint(previous),
                "after": bool(previous)}
    manifest["prompts"] = prepare_prompts(work, manifest)
    seal(work, "manifest.json", manifest)
    emit({"work": str(work), "status": "INCOMPLETE", "units_per_role": len(index["units"]),
          "prompts": {role: str(work / "prompts" / f"{role}.md") for role in DIMENSIONS},
          "candidates": {r: len(c) for r, c in index["candidates"].items()},
          "mutator": metrics["mutator"]["mode"], "gaps": metrics["gaps"]})


class Review:
    def __init__(self, work):
        self.work = work
        self.plan = protected(work, "manifest.json")
        plan = self.plan
        require(plan["root"] == str(Path.cwd()) and plan["work"] == str(work), "Wrong project or run.")
        self.metrics = read(work / "metrics.json")
        self.index = read(work / "inventory.json")
        self.previous = read(work / "before.json") if plan["after"] else {}
        for label, value in (("metrics", self.metrics), ("inventory", self.index),
                             ("before", self.previous)):
            require(fingerprint(value) == plan[label], f"Changed {label}. Start a fresh review.")
        require(digest((work / "changes.diff").read_bytes()) == plan["inputs"]["diff"], "Changed diff.")
        require(snapshot(plan["scope"])[0] == plan["inputs"],
                "Source, comparison files or scope changed. Start a fresh review.")

    def path(self, role, suffix):
        return self.work / f"{role}.{suffix}.json"

    def assignment(self, role):
        record = self.plan["prompts"][role]
        path = self.work / "prompts" / f"{role}.md"
        data = path.read_bytes()
        require(digest(data) == record["sha256"], f"Modified prompt for {role}. Start a fresh review.")
        return record, data.decode("utf-8")

    def dispatch(self, args):
        """Export the same prompt for hosts that accept JSON arguments."""
        _, prompt = self.assignment(args.role)
        if args.field == "prompt":
            name = args.role.replace("_", " ")
            emit({"description": f"Review code {name}", "prompt": prompt})
        else:
            emit({"task_name": f"{args.role}_{self.plan['run'][:8]}", "message": prompt})

    def receive(self, args):
        role = args.role
        record, _ = self.assignment(role)
        require(record["ticket"] == args.ticket, f"Wrong dispatch ticket for {role}")
        path = self.path(role, "template")
        if not path.exists():
            receipt = secrets.token_hex(16)
            seal(self.work, path.name, template(self.index, role, receipt))
        else:
            protected(self.work, path.name)
        emit({"role": role, "template": str(path), "output": str(self.path(role, "result")),
              "units": len(self.index["units"]), "candidates": len(self.index["candidates"][role])})

    def validate(self, role, submission):
        record, expected = self.assignment(role)
        require(submission["prompt_sha256"] == record["sha256"], f"Wrong prompt for {role}")
        if "request" in submission:
            request = submission["request"]
            fields = [key for key in ("prompt", "message") if key in request]
            require(len(fields) == 1 and request[fields[0]] == expected,
                    f"Missing, shortened or mismatched prompt for {role}. Resend the full prompt.")
        agent = text(submission["agent"], "host agent or run ID")
        require(agent.strip().lower() not in ("lead", "self", "parent", "main", "unknown", role),
                "A distinct subagent or run ID is required.")
        path = self.path(role, "template")
        require(path.exists(), f"The {role} reviewer must run receive first.")
        receipt = protected(self.work, path.name)["receipt"]
        return validate_result(self.index, role, receipt, submission["result"])

    def submit(self, args):
        role = args.role
        submission = {"agent": args.agent_id.strip(), "prompt_sha256": self.plan["prompts"][role]["sha256"],
                      "result": read(args.result or self.path(role, "result"))}
        if args.request:
            submission["request"] = read(args.request)
        blocked = self.validate(role, submission)
        for other in DIMENSIONS:
            path = self.path(other, "accepted")
            if path.exists():
                old = protected(self.work, path.name)
                if role == other:
                    require(self.validate(role, old) and old["agent"] == submission["agent"],
                            f"{role} already submitted. Only its reviewer can resolve blocked items.")
                else:
                    require(old["agent"] != submission["agent"], f"Agent already used for {other}")
        seal(self.work, f"{role}.accepted.json", submission)
        emit({"accepted": role, "blocked": blocked, "findings": len(submission["result"]["findings"])})

    def report(self, args):
        progress, agents, results, blocked = {}, {}, {}, []
        for role in DIMENSIONS:
            if not self.path(role, "accepted").exists():
                state = "IN_PROGRESS" if self.path(role, "template").exists() else "PENDING"
                progress[role] = {"status": state, "missing_units": list(self.index["units"]),
                                  "missing_candidates": list(self.index["candidates"][role])}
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

        key = fingerprint([self.plan["run"], results])
        previous = self.previous.get("lead", {})
        expected = decisions_template(key, results, previous)
        template_path = self.work / "decisions.template.json"
        if len(results) == len(DIMENSIONS):
            save(template_path, expected)
        decisions = {}
        report_path = self.work / "report.json"
        if report_path.exists():
            decisions = protected(self.work, "report.json")["lead"]
        if getattr(args, "decisions", None):
            require(len(results) == len(DIMENSIONS), "Wait for all reviewers before deciding.")
            decisions = read(args.decisions)
        needs_decisions = any(expected[k] for k in ("decisions", "previous", "verification"))
        if decisions:
            blocked.extend(check_decisions(expected, decisions))
        gaps = self.metrics["gaps"]
        if len(results) < len(DIMENSIONS):
            state = "INCOMPLETE"
        elif blocked or gaps:
            state = "PARTIAL"
        elif needs_decisions and not decisions:
            state = "INCOMPLETE"
        elif args.action == "status" and not report_path.exists():
            state = "READY"
        else:
            state = "COMPLETE"
        summary = {"status": state, "run": self.plan["run"], "progress": progress,
                   "gaps": gaps, "blocked": blocked,
                   "decisions_needed": needs_decisions and not decisions}
        if state == "COMPLETE" and args.action == "finish":
            report = {**summary, "scope": self.plan["scope"], "source": self.plan["inputs"],
                      **self.index, "agents": agents, "reviews": results,
                      "goal": self.plan["goal"], "limits": self.plan["limits"],
                      "lead": decisions or expected, "measurements": summarize(self.metrics),
                      "before": self.previous.get("measurements")}
            seal(self.work, "report.json", report)
        emit(summary)
        return 0 if state in ("COMPLETE", "READY") else 1


def arguments(argv):
    parser = argparse.ArgumentParser(prog="run.py review", description=__doc__)
    actions = parser.add_subparsers(required=True, dest="action")
    commands = {}
    for action in ("start", "dispatch", "receive", "submit", "status", "finish"):
        cmd = actions.add_parser(action)
        commands[action] = cmd
        cmd.add_argument("--work", type=Path, required=True, help="Review directory outside the project")
        if action in ("dispatch", "receive", "submit"):
            cmd.add_argument("role", choices=DIMENSIONS)
    init = commands["start"]
    init.add_argument("--goal", help="Requested review or change")
    init.add_argument("--context", help="Project rules, behavior and tests to share with reviewers")
    scope = init.add_mutually_exclusive_group()
    scope.add_argument("--paths", nargs="+", default=[], help="Files or folders instead of Git changes")
    scope.add_argument("--base", help="Compare this revision with the current working tree")
    scope.add_argument("--after", type=Path, help="Completed baseline directory")
    init.add_argument("--include", nargs="+", default=[], help="Additional files or folders to review")
    init.add_argument("--related", nargs="+", default=[], help="Extra comparison sources and tests")
    mutation = init.add_mutually_exclusive_group()
    mutation.add_argument("--test-command", help="Run this trusted project command on a temporary copy")
    mutation.add_argument("--scan-only", type=lambda s: text(s, "reason"), help="Why mutation tests do not apply")
    for key in scan.LIMITS:
        init.add_argument("--" + key.replace("_", "-"), type=scan.positive)
    commands["dispatch"].add_argument("--field", choices=("prompt", "message"), default="prompt")
    commands["receive"].add_argument("--ticket", required=True)
    commands["submit"].add_argument("--request", type=Path, help="Also verify host-recorded JSON arguments")
    commands["submit"].add_argument("--agent-id", required=True)
    commands["submit"].add_argument("--result", type=Path)
    commands["finish"].add_argument("--decisions", type=Path)
    return parser.parse_args(argv)


def main(argv):
    args = arguments(argv)
    try:
        work = args.work.expanduser().resolve()
        require(not work.is_relative_to(Path.cwd()), "Keep the review directory outside the project.")
        if args.action == "start":
            start(args, work)
            return 0
        review = Review(work)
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
