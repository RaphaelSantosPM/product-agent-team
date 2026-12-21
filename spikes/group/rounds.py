#!/usr/bin/env python3
"""A group step as written rounds, compared with one role answering alone.

Group:  round 1, each role writes its view alone, in its own copy of the files;
        round 2, each role reads every view and writes a response;
        then the PM agent decides with all of it in front of it.
Alone:  one role answers the same question; the PM agent decides from that.

Every call is a separate headless call, so tokens and cost are exact per role and round.

Usage: python3 rounds.py [--model sonnet] [--pm-model claude-opus-5-5] [--pm-effort high]
"""
import argparse
import concurrent.futures
import json
import pathlib
import shutil
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "spikes" / "roles"))
import run as roles  # noqa: E402  (the role test runner: builds instructions and makes one call)

DECISION = {
    "type": "object", "additionalProperties": False,
    "required": ["choice", "why", "followed", "overruled", "taken_from_each_role", "open_questions"],
    "properties": {
        "choice": {"type": "string", "description": "The first version you choose, in three lines at most."},
        "why": {"type": "string"},
        "followed": {"type": "array", "items": {"type": "string"}, "description": "The roles whose view you followed."},
        "overruled": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["role", "point", "why"],
            "properties": {"role": {"type": "string"}, "point": {"type": "string"}, "why": {"type": "string"}}}},
        "taken_from_each_role": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["role", "point"],
            "properties": {"role": {"type": "string"}, "point": {"type": "string"}}},
            "description": "Each point that shaped the choice, with the role it came from."},
        "open_questions": {"type": "array", "items": {"type": "string"}},
    },
}


def fresh(work, extra=None):
    if work.exists():
        shutil.rmtree(work)
    shutil.copytree(HERE / "case" / "files", work)
    for rel, text in (extra or {}).items():
        p = work / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return work


def message(case, role, round_text, output):
    others = ", ".join(r for r in case["roles"] if r != role) or "none"
    return (f"Step kind: views\nPlanned minutes: 10\n\n{round_text} The other roles in the group: {others}.\n\n"
            f"## Question\n{case['question']}\n\n## Inputs\n{case['inputs']}\n\n## Output\n{output}\n")


def one(case, role, round_text, output, work, out, model, tag):
    call = roles.call_role(role, "views", message(case, role, round_text, output), work, out, model, tag=tag)
    path = work / output.split(",")[0].strip()
    call["file_text"] = path.read_text(encoding="utf-8") if path.is_file() else ""
    call["role"] = role
    return call


def decide(prompt, out, model, effort, tag):
    text = (REPO / "roles" / "pm.md").read_text(encoding="utf-8").split("---", 2)[2].strip()
    agents = out / f"{tag}-agents.json"
    agents.write_text(json.dumps({"pm": {"description": "Plans the work and decides.", "prompt": text}}), encoding="utf-8")
    cmd = ["claude", "-p", "--agents", str(agents), "--agent", "pm", "--model", model, "--output-format", "json",
           "--json-schema", json.dumps(DECISION), "--permission-mode", "dontAsk", "--permission-prompts", "none",
           "--setting-sources", "project", "--strict-mcp-config", "--tools", "", "--no-session-persistence"]
    if effort:
        cmd += ["--effort", effort]
    started = time.time()
    r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, cwd=out, timeout=900)
    (out / f"{tag}-result.json").write_text(r.stdout, encoding="utf-8")
    res = json.loads(r.stdout)
    usage = res.get("modelUsage") or {}
    return {"decision": res.get("structured_output"), "cost": res.get("total_cost_usd", 0), "seconds": round(time.time() - started),
            "tokens_in": sum(v["inputTokens"] + v["cacheReadInputTokens"] + v["cacheCreationInputTokens"] for v in usage.values()),
            "tokens_out": sum(v["outputTokens"] for v in usage.values())}


def decide_prompt(case, brief, sections):
    parts = ["You are not planning steps in this call. A question was put to the team and the answers are below. Decide.",
             "", "# Brief", brief.strip(), "", "# Question", case["question"], ""]
    for title, text in sections:
        parts += [f"# {title}", text.strip(), ""]
    return "\n".join(parts)


def show(label, call):
    r = call.get("result") or {}
    print(f"  {label}: {call['seconds']}s, in {call['tokens_in']}, out {call['tokens_out']}, ${call['cost']:.3f}, "
          f"status {r.get('status')}, {len(call['file_text'].split())} words written")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--pm-model", default="claude-opus-5-5")
    ap.add_argument("--pm-effort", default="high")
    args = ap.parse_args()
    case = json.loads((HERE / "case" / "case.json").read_text(encoding="utf-8"))
    brief = (HERE / "case" / "files" / "brief.md").read_text(encoding="utf-8")
    out = HERE / "out"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir()
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=4)

    # Round 1 for the group, and the single role alone, all at once: none of them sees another.
    r1 = {role: pool.submit(one, case, role, "This is a group step. Round 1: your view. You do not see the other views in this round.",
                            f"views/{role}.md, one page at most", fresh(out / f"r1-{role}" / "work"), out / f"r1-{role}", args.model, "")
          for role in case["roles"]}
    alone_role = case["alone"]
    alone = pool.submit(one, {**case, "roles": [alone_role]}, alone_role, "You answer this question alone.",
                        f"views/{alone_role}.md, one page at most", fresh(out / "alone" / "work"), out / "alone", args.model, "")
    r1 = {role: f.result() for role, f in r1.items()}
    alone = alone.result()
    views = {f"views/{role}.md": c["file_text"] for role, c in r1.items()}

    # Round 2: each role reads every view, in its own copy, and responds.
    r2 = {role: pool.submit(one, case, role, "This is a group step. Round 2: your response. Every role's view is in views/.",
                            f"responses/{role}.md, half a page at most", fresh(out / f"r2-{role}" / "work", views), out / f"r2-{role}", args.model, "")
          for role in case["roles"]}
    r2 = {role: f.result() for role, f in r2.items()}

    sections = [(f"View of the {role}", c["file_text"]) for role, c in r1.items()]
    sections += [(f"Response of the {role}, after reading the other views", c["file_text"]) for role, c in r2.items()]
    d_group = pool.submit(decide, decide_prompt(case, brief, sections), out, args.pm_model, args.pm_effort, "decide-group")
    d_alone = pool.submit(decide, decide_prompt(case, brief, [(f"Answer of the {alone_role}, working alone", alone["file_text"])]),
                          out, args.pm_model, args.pm_effort, "decide-alone")
    d_group, d_alone = d_group.result(), d_alone.result()

    print("===== group =====")
    for role, c in r1.items():
        show(f"round 1 {role}", c)
    for role, c in r2.items():
        show(f"round 2 {role}", c)
    print(f"  PM agent decides: {d_group['seconds']}s, in {d_group['tokens_in']}, out {d_group['tokens_out']}, ${d_group['cost']:.3f}")
    print("===== alone =====")
    show(f"{alone_role} alone", alone)
    print(f"  PM agent decides: {d_alone['seconds']}s, in {d_alone['tokens_in']}, out {d_alone['tokens_out']}, ${d_alone['cost']:.3f}")
    g_cost = sum(c["cost"] for c in list(r1.values()) + list(r2.values())) + d_group["cost"]
    a_cost = alone["cost"] + d_alone["cost"]
    g_tok = sum(c["tokens_in"] + c["tokens_out"] for c in list(r1.values()) + list(r2.values())) + d_group["tokens_in"] + d_group["tokens_out"]
    a_tok = alone["tokens_in"] + alone["tokens_out"] + d_alone["tokens_in"] + d_alone["tokens_out"]
    print(f"\ngroup: ${g_cost:.3f}, {g_tok} tokens | alone: ${a_cost:.3f}, {a_tok} tokens | ratio by cost: {g_cost / a_cost:.1f}x")
    summary = {"group": {"cost": round(g_cost, 4), "tokens": g_tok, "decision": d_group["decision"]},
               "alone": {"cost": round(a_cost, 4), "tokens": a_tok, "decision": d_alone["decision"]}}
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    for label, d in (("GROUP", d_group["decision"]), ("ALONE", d_alone["decision"])):
        print(f"\n----- decision, {label} -----")
        print(json.dumps(d, indent=2)[:3800])
    return 0


if __name__ == "__main__":
    sys.exit(main())
