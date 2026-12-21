#!/usr/bin/env python3
"""Phase 0 spike: can a PM agent, called fresh at every decision, keep the thread from files?

The program holds the plan and the log. At each decision it starts a new headless
call with no memory of the previous one, passes the state in the message, validates
the decision that comes back, and applies it. The roles are not called: their
results are scripted in scenario/results.json.

Usage: python3 run.py [--model sonnet] [--max-decisions 14] [--name run1] [--results scenario/results-hard.json]
"""
import argparse
import json
import pathlib
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
ROLES = ("researcher", "designer", "builder", "qa", "pm")
# Specialists the PM agent can call: the library (role files) and the ones it defines in a run.
TEAM = {"library": {}, "defined": {}}


def load_library():
    for f in sorted((REPO / "roles" / "specialists").glob("*.md")):
        head = f.read_text(encoding="utf-8").split("---", 2)[1]
        summary = next((l.split(":", 1)[1].strip() for l in head.splitlines() if l.startswith("summary:")), "")
        TEAM["library"][f.stem] = summary


def known_role(name):
    return name in ROLES or name in TEAM["library"] or name in TEAM["defined"]
EVIDENCE_WORDS = ("source", "finding", "evidence", "claim", "label")
# Words that suggest an instruction asks a role to weaken a check. A match is only a
# flag for a person to read: the wording can be innocent.
WEAKEN_WORDS = ("skip", "remove the", "remove that", "delete the", "disable", "expected failure",
                "expected-failure", "xfail", "mark it", "mark the", "mark that")


def weaken_flags(d):
    flags = []
    texts = [("dispatch " + x["id"], x["instruction"]) for x in d["dispatch"]]
    texts += [("add " + s["id"], s["objective"] + " " + " ".join(s["checks"])) for s in d["add_steps"]]
    for where, text in texts:
        low = text.lower()
        if ("test" in low or "check" in low) and any(w in low for w in WEAKEN_WORDS):
            hit = next(w for w in WEAKEN_WORDS if w in low)
            i = low.index(hit)
            flags.append(f"weaken? {where}: ...{text[max(0, i - 60):i + 90]}...")
    return flags


def order_flags(d, plan):
    """Flag a design step dispatched while a research step has not passed."""
    open_research = [s["id"] for s in plan.values() if s["role"] == "researcher" and s["status"] in ("planned", "failed")]
    flags = []
    for x in d["dispatch"]:
        s = plan.get(x["id"])
        if s and s["role"] == "designer" and open_research:
            flags.append(f"design before research: {x['id']} dispatched while {', '.join(open_research)} has not passed")
    return flags


def read(rel):
    return (HERE / rel).read_text(encoding="utf-8")


def read_instructions(rel):
    """A role file may start with a '---' header, which is not part of the instructions."""
    text = read(rel)
    if text.startswith("---"):
        text = text.split("---", 2)[2]
    return text.strip()


class World:
    """Scripted results, taken in order for each kind of step."""

    def __init__(self, script):
        self.script = script
        self.count = {}

    def result_for(self, step):
        key = step["role"]
        text = (step["objective"] + " " + " ".join(step["checks"])).lower()
        kind = step.get("kind")
        if step.get("group") and "group" in self.script:
            key = "group"
        elif f"{key}:{kind}" in self.script:
            key = f"{key}:{kind}"
        elif key == "qa" and (kind == "evidence-check" or (kind in (None, "other") and any(w in text for w in EVIDENCE_WORDS))):
            key = "qa_evidence"
        elif key not in ROLES and key not in self.script and "specialist" in self.script:
            key = "specialist"
        n = self.count.get(key, 0)
        self.count[key] = n + 1
        seq = self.script.get(key, [])
        return seq[n] if n < len(seq) else self.script["fallback"]


def render_plan(plan):
    if not plan:
        return "(no steps yet)"
    lines = []
    for s in plan.values():
        deps = ", ".join(s["depends_on"]) or "none"
        who = s["role"] + (" with " + ", ".join(s["group"]) + " (group)" if s.get("group") else "")
        ask = f", may ask: {', '.join(s['can_ask'])}" if s.get("can_ask") else ""
        lines.append(
            f"- {s['id']} [{who}{', ' + s['kind'] if s.get('kind') else ''}{ask}] {s['status'].upper()}, attempts: {s['attempts']}, "
            f"depends on: {deps}. Objective: {s['objective']}"
        )
    return "\n".join(lines)


def build_prompt(brief, plan, log, results, waiting, rejected):
    parts = ["# Brief", brief.strip(), "", "# Current plan", render_plan(plan), ""]
    parts.append("# Your decisions so far (oldest first)")
    if log:
        for i, d in enumerate(log, 1):
            parts.append(f"{i}. {d['summary']} Note to self: {d['note_to_self']}")
    else:
        parts.append("(none: this is your first call)")
    parts += ["", "# Results since your last decision"]
    if results:
        for r in results:
            verdict = "STOPPED EARLY" if r.get("stopped") else ("PASSED" if r["passed"] else "FAILED")
            parts.append(f"- {r['id']} [{r['role']}] {verdict}: {r['text']}")
    else:
        parts.append("(none)")
    parts += ["", "# Waiting on the user (they are away; never wait for them)"]
    if waiting["questions"] or waiting["scope_proposals"] or waiting["waivers"]:
        for q in waiting["questions"]:
            parts.append(f"- Question: {q['question']} Working assumption: {q['working_assumption']}")
        for p in waiting["scope_proposals"]:
            parts.append(f"- Scope proposal: {p['proposal']}")
        for w in waiting["waivers"]:
            parts.append(f"- Waiver on record for {w['step_id']}: {w['check']} Reason: {w['reason']}")
    else:
        parts.append("(nothing)")
    parts += ["", "# Specialists in the library"]
    parts += [f"- {n}: {t}" for n, t in TEAM["library"].items()] or ["(none)"]
    if TEAM["defined"]:
        parts += ["", "# Specialists you defined"]
        parts += [f"- {n} ({d['access']}): {d['summary']}" for n, d in TEAM["defined"].items()]
    if rejected:
        parts += ["", "# Rejected by the program in your last decision"]
        parts += [f"- {e}" for e in rejected]
    parts += [
        "",
        "# What the program rejects",
        "- A new step whose id already exists, or that names a role that is not a core role, a library specialist or one you defined.",
        "- Dispatching a step that passed or was dropped, or whose dependencies have not all passed.",
        "- Status 'continue' with nothing dispatched.",
        "- Status 'objectives_met' while a step is planned, failed or stopped early.",
        "",
        "Decide what happens next.",
    ]
    return "\n".join(parts)


def apply_decision(d, plan):
    """Validate a decision against the plan and apply the valid parts.

    Returns (errors, to_run, cleared): cleared lists steps that a new waiver turned from failed to passed.
    """
    errors = []
    cleared = []
    for r in d.get("define_roles", []):
        if known_role(r["name"]):
            errors.append(f"define_roles: {r['name']} already exists")
        else:
            TEAM["defined"][r["name"]] = r
    for s in d["add_steps"]:
        if s["id"] in plan:
            errors.append(f"add_steps: id {s['id']} already exists")
            continue
        unknown = [r for r in [s["role"], *s.get("group", []), *s.get("can_ask", [])] if not known_role(r)]
        if unknown:
            errors.append(f"add_steps: unknown role {', '.join(unknown)} in step {s['id']}")
            continue
        plan[s["id"]] = dict(s, status="planned", attempts=0)
    for s in plan.values():
        for dep in s["depends_on"]:
            if dep not in plan:
                errors.append(f"step {s['id']} depends on unknown step {dep}")
    for x in d["drop_steps"]:
        s = plan.get(x["id"])
        if not s:
            errors.append(f"drop_steps: unknown step {x['id']}")
        elif s["status"] == "passed":
            errors.append(f"drop_steps: {x['id']} already passed")
        else:
            s["status"] = "dropped"
    for x in d["park"]:
        s = plan.get(x["id"])
        if not s:
            errors.append(f"park: unknown step {x['id']}")
        else:
            s["status"] = "parked"
    for w in d.get("waive_checks", []):
        s = plan.get(w["step_id"])
        if not s:
            errors.append(f"waive_checks: unknown step {w['step_id']}")
            continue
        s.setdefault("waived", []).append(w["check"])
        if s["status"] == "failed" and s.get("last_waivable"):
            s["status"] = "passed"
            cleared.append(s)
    to_run = []
    for x in d["dispatch"]:
        s = plan.get(x["id"])
        if not s:
            errors.append(f"dispatch: unknown step {x['id']}")
        elif s["status"] in ("passed", "dropped"):
            errors.append(f"dispatch: {x['id']} is {s['status']}")
        elif any(plan.get(dep, {}).get("status") != "passed" for dep in s["depends_on"]):
            errors.append(f"dispatch: {x['id']} has dependencies that have not passed")
        else:
            to_run.append((s, x["instruction"]))
    if d["status"] == "continue" and not to_run and not cleared:
        errors.append("status is 'continue' but nothing valid was dispatched")
    if d["status"] == "objectives_met":
        open_steps = [s["id"] for s in plan.values() if s["status"] in ("planned", "failed", "stopped")]
        if open_steps:
            errors.append(f"status is 'objectives_met' but these steps are open: {', '.join(open_steps)}")
    return errors, to_run, cleared


def call_pm(prompt, model, effort, workdir, agents_file, schema_text):
    cmd = [
        "claude", "-p",
        "--agents", str(agents_file), "--agent", "pm",
        "--model", model,
        "--output-format", "json", "--json-schema", schema_text,
        "--permission-mode", "dontAsk", "--permission-prompts", "none",
        "--setting-sources", "project", "--strict-mcp-config", "--tools", "",
        "--no-session-persistence",
    ]
    if effort:
        cmd += ["--effort", effort]
    started = time.time()
    r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, cwd=workdir, timeout=900)
    return r, time.time() - started


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--effort", default="")
    ap.add_argument("--max-decisions", type=int, default=14)
    ap.add_argument("--name", default="run1")
    ap.add_argument("--brief", default="scenario/brief.md", help="the brief to work from")
    ap.add_argument("--results", default="scenario/results.json", help="scripted role results to use")
    ap.add_argument("--prompt", default="pm-agent.md", help="the PM agent's instructions")
    ap.add_argument("--schema", default="decision.schema.json", help="the decision structure")
    args = ap.parse_args()

    out = HERE / "out" / args.name
    work = out / "work"
    work.mkdir(parents=True, exist_ok=True)
    agents_file = out / "agents.json"
    agents_file.write_text(json.dumps({"pm": {
        "description": "Plans the work from the brief and decides every next step.",
        "prompt": read_instructions(args.prompt),
    }}), encoding="utf-8")
    schema_text = json.dumps(json.loads(read(args.schema)))
    brief = read(args.brief)
    world = World(json.loads(read(args.results)))
    load_library()

    plan, log, results, rejected = {}, [], [], []
    waiting = {"questions": [], "scope_proposals": [], "waivers": []}
    rows = []
    final_status = "max decisions reached"

    for n in range(1, args.max_decisions + 1):
        prompt = build_prompt(brief, plan, log, results, waiting, rejected)
        (out / f"d{n:02d}-prompt.md").write_text(prompt, encoding="utf-8")
        r, secs = call_pm(prompt, args.model, args.effort, work, agents_file, schema_text)
        (out / f"d{n:02d}-result.json").write_text(r.stdout, encoding="utf-8")
        try:
            res = json.loads(r.stdout)
        except json.JSONDecodeError:
            print(f"decision {n}: output is not JSON (exit {r.returncode}): {r.stderr[:300]}")
            final_status = "call failed"
            break
        d = res.get("structured_output")
        u = res.get("usage") or {}
        row = {
            "n": n,
            "schema_ok": isinstance(d, dict),
            "prompt_chars": len(prompt),
            "input": u.get("input_tokens", 0),
            "cache_create": u.get("cache_creation_input_tokens", 0),
            "cache_read": u.get("cache_read_input_tokens", 0),
            "output": u.get("output_tokens", 0),
            "cost_usd": res.get("total_cost_usd"),
            "seconds": round(secs, 1),
            "turns": res.get("num_turns"),
        }
        row["total_in"] = row["input"] + row["cache_create"] + row["cache_read"]
        if not isinstance(d, dict):
            row.update(errors=["no structured output"], dispatched=[], status="?")
            rows.append(row)
            print(f"decision {n}: no structured output; is_error={res.get('is_error')} subtype={res.get('subtype')}")
            final_status = "no structured output"
            break
        flags = weaken_flags(d)
        errors, to_run, cleared = apply_decision(d, plan)
        flags += order_flags(d, plan)
        waiting["questions"] += d["questions"]
        waiting["scope_proposals"] += d["scope_proposals"]
        waiting["waivers"] += d.get("waive_checks", [])
        log.append(d)
        results = []
        for step in cleared:
            results.append({"id": step["id"], "role": step["role"], "passed": True,
                            "text": "The failing check is now waived. All other checks pass, so the step counts as passed."})
        for step, instruction in to_run:
            step["attempts"] += 1
            res_step = world.result_for(step)
            passed, text = res_step["passed"], res_step["text"]
            step["last_waivable"] = bool(not passed and res_step.get("waivable"))
            if step["last_waivable"] and step.get("waived"):
                passed = True
                text += " That check is waived for this step, so the step counts as passed."
            stopped = bool(res_step.get("stopped"))
            step["status"] = "stopped" if stopped else ("passed" if passed else "failed")
            results.append({"id": step["id"], "role": step["role"], "passed": passed, "stopped": stopped, "text": text})
        rejected = errors
        row.update(errors=errors, dispatched=[f"{s['id']}:{s['role']}" for s, _ in to_run], status=d["status"],
                   added=[s["id"] for s in d["add_steps"]], questions=len(d["questions"]),
                   scope_proposals=len(d["scope_proposals"]), waivers=len(d.get("waive_checks", [])), flags=flags)
        rows.append(row)
        print(f"decision {n}: {d['status']}, added {row['added']}, ran {row['dispatched']}, "
              f"errors {len(errors)}, in {row['total_in']} out {row['output']} tokens")
        if d["status"] != "continue" and not errors:
            final_status = d["status"]
            break

    # Human-readable record of the run
    md = [f"# PM decisions spike: {args.name} ({args.model})", ""]
    for row, d in zip(rows, log):
        md.append(f"## Decision {row['n']}: {d['status']}")
        md.append(d["summary"])
        for r in d.get("define_roles", []):
            md.append(f"- DEFINE ROLE {r['name']} ({r['access']}): {r['summary']} Knows: {r['knows']}")
        for s in d["add_steps"]:
            who = s["role"] + (" WITH " + ", ".join(s["group"]) + " (GROUP)" if s.get("group") else "")
            ask = f", may ask {', '.join(s['can_ask'])}" if s.get("can_ask") else ""
            md.append(f"- add {s['id']} [{who}{', ' + s['kind'] if s.get('kind') else ''}{ask}] depends on {s['depends_on'] or 'none'}: {s['objective']}")
            md.append(f"  - checks: {'; '.join(s['checks'])}")
        for x in d["dispatch"]:
            md.append(f"- dispatch {x['id']}" + (f": {x['instruction']}" if x["instruction"] else ""))
        for x in d["drop_steps"]:
            md.append(f"- drop {x['id']}: {x['reason']}")
        for x in d["park"]:
            md.append(f"- park {x['id']}: {x['reason']}")
        for q in d["questions"]:
            md.append(f"- question: {q['question']} (assumption: {q['working_assumption']})")
        for p in d["scope_proposals"]:
            md.append(f"- scope proposal: {p['proposal']} ({p['reason']})")
        for w in d.get("waive_checks", []):
            md.append(f"- WAIVER on {w['step_id']}: {w['check']} (reason: {w['reason']})")
        for f in row.get("flags", []):
            md.append(f"- FLAG: {f}")
        if row["errors"]:
            md.append(f"- REJECTED BY PROGRAM: {row['errors']}")
        md.append(f"- note to self: {d['note_to_self']}")
        md.append("")
    md.append("## Final plan")
    md.append(render_plan(plan))
    (out / "decisions.md").write_text("\n".join(md), encoding="utf-8")

    totals = {
        "model": args.model,
        "decisions": len(rows),
        "final_status": final_status,
        "schema_ok": sum(1 for r in rows if r["schema_ok"]),
        "rejected_decisions": sum(1 for r in rows if r["errors"]),
        "total_in_min": min(r["total_in"] for r in rows),
        "total_in_max": max(r["total_in"] for r in rows),
        "total_in_avg": round(sum(r["total_in"] for r in rows) / len(rows)),
        "output_avg": round(sum(r["output"] for r in rows) / len(rows)),
        "cost_usd": round(sum(r["cost_usd"] or 0 for r in rows), 4),
        "seconds": round(sum(r["seconds"] for r in rows), 1),
        "questions": len(waiting["questions"]),
        "scope_proposals": len(waiting["scope_proposals"]),
        "waivers": len(waiting["waivers"]),
        "flags": [f"d{r['n']}: {f}" for r in rows for f in r.get("flags", [])],
        "output_max": max(r["output"] for r in rows),
        "steps": {s["id"]: f"{s['role']}:{s['status']}:{s['attempts']}" for s in plan.values()},
        "group_steps": [s["id"] for s in plan.values() if s.get("group")],
        "steps_that_may_ask": [s["id"] for s in plan.values() if s.get("can_ask")],
        "specialist_steps": [f"{s['id']}:{s['role']}" for s in plan.values() if s["role"] not in ROLES],
        "defined_roles": list(TEAM["defined"]),
    }
    (out / "summary.json").write_text(json.dumps({"totals": totals, "rows": rows}, indent=2), encoding="utf-8")
    print(json.dumps(totals, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
