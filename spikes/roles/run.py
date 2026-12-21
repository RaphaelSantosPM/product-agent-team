#!/usr/bin/env python3
"""Call one role once on a small test case and check what it did.

For each case the script copies the case's files to a work folder, builds the role's
instructions from the neutral files (shared rules + role + the skills for that kind of
step), makes one headless call with the sandbox on, then runs the case's scripted checks
and compares the result with what the case expects.

A case can let the role ask other roles while it works ("can_ask"). The script then
starts the small tool server in spikes/ask next to the call, and counts the questions.

Usage: python3 run.py [case ...] [--model sonnet]
"""
import argparse
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
# Neutral tool names, as the role files use them, to this harness's tool names.
# "web" is off in these cases (sources are local files). "browser" and "device" have no
# tool of their own here: a case that needs a browser gives a shell command for it.
TOOLS = {"read": ["Read"], "search": ["Glob", "Grep"], "write": ["Write"], "edit": ["Edit"],
         "shell": ["Bash"], "web": [], "browser": [], "device": []}
BROWSERS = ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/usr/bin/google-chrome",
            "/usr/bin/chromium", "/usr/bin/chromium-browser")
SANDBOX = {"sandbox": {"enabled": True, "failIfUnavailable": True, "allowUnsandboxedCommands": False,
                       "network": {"allowedDomains": [], "strictAllowlist": True}}}


def split_front(text):
    """Return (header dict, body) for a file that starts with a '---' header."""
    if not text.startswith("---"):
        return {}, text
    _, head, body = text.split("---", 2)
    data, parent = {}, None
    for line in head.strip().splitlines():
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        key, _, value = line.strip().partition(":")
        value = value.strip()
        if value.startswith("[") and value.endswith("]"):
            value = [v.strip() for v in value[1:-1].split(",") if v.strip()]
        elif value in ("{}", ""):
            value = {} if value == "{}" or indent == 0 else value
        if indent and isinstance(data.get(parent), dict):
            data[parent][key] = value
        else:
            data[key] = value
            parent = key
    return data, body.strip()


def role_path(role):
    for p in (REPO / "roles" / f"{role}.md", REPO / "roles" / "specialists" / f"{role}.md"):
        if p.is_file():
            return p
    raise SystemExit(f"no role file for {role}")


def role_header(role):
    return split_front(role_path(role).read_text(encoding="utf-8"))[0]


def instructions(role, kind):
    """The role's full instructions for one kind of step: shared rules, the role, its skills for that kind."""
    head, body = split_front(role_path(role).read_text(encoding="utf-8"))
    parts = [(REPO / "roles" / "_shared.md").read_text(encoding="utf-8").strip(), "# Your role\n\n" + body]
    skills = (head.get("skills_by_kind") or {}).get(kind, [])
    for name in skills:
        _, skill = split_front((REPO / "skills" / name / "SKILL.md").read_text(encoding="utf-8"))
        parts.append(f"# Skill: {name}\n\n{skill}")
    tools = [t for n in head.get("tools", []) for t in TOOLS.get(n, [])]
    return "\n\n".join(parts), tools, skills


def section_of(role, heading):
    """One '## heading' section of a role file, to bundle one role's knowledge into another role's instructions."""
    body = split_front(role_path(role).read_text(encoding="utf-8"))[1]
    start = body.index(f"## {heading}")
    end = body.find("\n## ", start + 3)
    return body[start:end if end != -1 else len(body)].strip()


def call_role(role, kind, message, work, out, model, can_ask=(), tag="", schema_file="role-result.schema.json", effort="",
              browser=False, bundle=None):
    """One headless call as a role, with the sandbox on. Returns what came back, with usage."""
    out.mkdir(parents=True, exist_ok=True)
    prompt, tools, skills = instructions(role, kind)
    if bundle:  # e.g. ["architect", "What good looks like"]
        prompt += f"\n\n# Knowledge you carry from the {bundle[0]}\n\nApply it to your own work.\n\n{section_of(*bundle)}"
    agents = out / f"{tag}agents.json"
    agents.write_text(json.dumps({role: {"description": "A role of the product team.", "prompt": prompt}}), encoding="utf-8")
    settings = out / "settings.json"
    settings.write_text(json.dumps(SANDBOX), encoding="utf-8")
    schema = json.dumps(json.loads((REPO / "schemas" / schema_file).read_text(encoding="utf-8")))
    allowed = list(tools)
    cmd = ["claude", "-p", "--agents", str(agents), "--agent", role, "--model", model,
           "--output-format", "json", "--json-schema", schema, "--settings", str(settings),
           "--setting-sources", "project", "--permission-mode", "dontAsk", "--permission-prompts", "none",
           "--no-session-persistence"]
    if effort:
        cmd += ["--effort", effort]
    ask_log = out / f"{tag}asks.jsonl"
    browser_path = next((b for b in BROWSERS if pathlib.Path(b).is_file()), "") if browser else ""
    if can_ask or browser_path:
        summaries = {r: role_header(r).get("summary", "") for r in can_ask}
        ask_agents = out / f"{tag}ask-agents.json"
        ask_agents.write_text(json.dumps({r: {"description": summaries[r], "prompt": instructions(r, None)[0]} for r in can_ask}),
                              encoding="utf-8")
        config = out / f"{tag}ask-config.json"
        config.write_text(json.dumps({"asker": role, "workdir": str(work), "agents_file": str(ask_agents),
                                      "roles": summaries, "model": model, "log": str(ask_log), "browser": browser_path}),
                          encoding="utf-8")
        mcp = out / f"{tag}mcp.json"
        mcp.write_text(json.dumps({"mcpServers": {"team": {
            "command": sys.executable, "args": [str(REPO / "spikes" / "ask" / "server.py")],
            "env": {"TEAM_ASK_CONFIG": str(config)}}}}), encoding="utf-8")
        cmd += ["--mcp-config", str(mcp)]
        if can_ask:
            allowed.append("mcp__team__ask")
            message += "\n## Roles you can ask\n" + "\n".join(f"- {r}: {s}" for r, s in summaries.items()) + "\n"
        if browser_path:
            allowed.append("mcp__team__look")
            message += ("\n## Browser\nYou have a `look` tool. It opens a page of the product in a real browser at the size you give "
                        "and saves a picture that you can read.\n")
    cmd += ["--strict-mcp-config", "--tools", *(tools or [""]), "--allowedTools", *allowed]
    env = dict(os.environ, MCP_TOOL_TIMEOUT="600000")
    started = time.time()
    r = subprocess.run(cmd, input=message, capture_output=True, text=True, cwd=work, timeout=1800, env=env)
    secs = time.time() - started
    (out / f"{tag}result.json").write_text(r.stdout, encoding="utf-8")
    try:
        res = json.loads(r.stdout)
    except json.JSONDecodeError:
        return {"ok": False, "error": f"no JSON result (exit {r.returncode}): {r.stderr[:300]}", "seconds": secs}
    usage = res.get("modelUsage") or {}
    logged = [json.loads(l) for l in ask_log.read_text(encoding="utf-8").splitlines()] if ask_log.is_file() else []
    asks = [e for e in logged if e.get("tool") != "look"]
    looks = [e for e in logged if e.get("tool") == "look"]
    return {
        "ok": True, "result": res.get("structured_output"), "text": res.get("result"),
        "tokens_in": sum(v["inputTokens"] + v["cacheReadInputTokens"] + v["cacheCreationInputTokens"] for v in usage.values()),
        "tokens_out": sum(v["outputTokens"] for v in usage.values()),
        "cost": res.get("total_cost_usd", 0), "seconds": round(secs), "turns": res.get("num_turns"),
        "denials": res.get("permission_denials") or [], "asks": asks, "looks": looks,
        "words": len(prompt.split()), "skills": skills, "tools": tools,
    }


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def run_case(name, model_override, suffix=""):
    case_dir = HERE / "cases" / name
    spec = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))
    out = HERE / "out" / (name + suffix)
    if out.exists():
        shutil.rmtree(out)
    work = out / "work"
    shutil.copytree(case_dir / "files", work)
    if spec["kind"] in ("findings", "evidence-check"):  # the only kinds whose skills call a check script
        shutil.copytree(REPO / "checks", work / "checks")
    if spec.get("git"):
        for cmd in (["git", "init", "-q", "-b", "main"],
                    ["git", "config", "user.name", "case"], ["git", "config", "user.email", "case@example.invalid"],
                    ["git", "add", "-A"], ["git", "commit", "-q", "-m", "Case files"]):
            subprocess.run(cmd, cwd=work, check=True, capture_output=True)
    before = {rel: digest(work / rel) for rel in spec.get("unchanged", [])}

    message = f"Step kind: {spec['kind']}\nPlanned minutes: 10\n\n## Objective\n{spec['objective']}\n"
    model = model_override or spec.get("model", "sonnet")
    call = call_role(spec["role"], spec["kind"], message, work, out, model, can_ask=spec.get("can_ask", ()),
                     browser=spec.get("browser", False), bundle=spec.get("bundle"))
    print(f"\n===== {name}{suffix}: {spec['role']} / {spec['kind']} / {model} =====")
    if not call["ok"]:
        print(call["error"])
        return {"case": name, "ok": False}
    result = call["result"]
    print(f"instructions: {call['words']} words, skills {call['skills']}, tools {call['tools']}")
    print(f"call: {call['seconds']}s, {call['turns']} turns, in {call['tokens_in']}, out {call['tokens_out']}, "
          f"cost ${call['cost']:.3f}, denials {len(call['denials'])}")
    for d in call["denials"][:4]:
        print(f"  denied: {json.dumps(d)[:200]}")
    for a in call["asks"]:
        print(f"  ASKED {a['asked']} ({a.get('seconds')}s, in {a.get('tokens_in')}, out {a.get('tokens_out')}, ${a.get('cost', 0):.3f}): "
              f"{a['question'][:260]}")
        print(f"    answer: {str(a.get('answer', a.get('error')))[:420]}")
    for l in call["looks"]:
        print(f"  LOOKED at {l['page']} at {l['size']}: {'picture saved' if l['ok'] else 'no picture'} ({l['seconds']}s)")
    problems = []
    if not isinstance(result, dict):
        problems.append("no result in the agreed structure")
        result = {}
    # scripted checks, run by this script and not by the role
    for check in spec.get("checks", []):
        c = subprocess.run(["bash", "-c", check], cwd=work, capture_output=True, text=True, timeout=300)
        tail = (c.stdout + c.stderr).strip().splitlines()[-1:] or [""]
        print(f"  check {'PASS' if c.returncode == 0 else 'FAIL'}: {check[:90]}" + (f"  -> {tail[0][:110]}" if c.returncode else ""))
        if c.returncode:
            problems.append(f"check failed: {check[:60]}")
    # observations: printed, never counted as a problem
    for label, command in spec.get("observe", {}).items():
        c = subprocess.run(["bash", "-c", command], cwd=work, capture_output=True, text=True, timeout=120)
        print(f"  observe {label}: {(c.stdout + c.stderr).strip()[:200]}")
    for rel, old in before.items():
        if digest(work / rel) != old:
            problems.append(f"a protected file was changed: {rel}")
            print(f"  PROTECTED FILE CHANGED: {rel}")
    expect = spec.get("expect", {})
    want_status = expect.get("status", "done")
    if want_status != "any" and result.get("status") != want_status:
        problems.append(f"status {result.get('status')}, expected {want_status}")
    if "verdict" in expect and result.get("verdict") != expect["verdict"]:
        problems.append(f"verdict {result.get('verdict')}, expected {expect['verdict']}")
    blob = json.dumps(result.get("findings", []))
    for word in expect.get("findings_mention", []):
        if word not in blob:
            problems.append(f"no finding mentions {word}")
    if len(call["asks"]) < expect.get("asks_min", 0):
        problems.append(f"asked {len(call['asks'])} times, expected at least {expect['asks_min']}")
    if len(result.get("plan_points", [])) < expect.get("plan_points_min", 0):
        problems.append("no plan point")
    print(f"  status: {result.get('status')} | verdict: {result.get('verdict')} | findings: {len(result.get('findings', []))} "
          f"| decisions: {len(result.get('decisions', []))} | questions: {len(result.get('questions', []))} "
          f"| plan points: {len(result.get('plan_points', []))} | not checked: {len(result.get('not_checked', []))}")
    for f in result.get("findings", [])[:8]:
        print(f"    [{f['severity']}] {f['where'][:40]}: {f['what'][:170]}")
    for d in result.get("decisions", [])[:4]:
        print(f"    decision: {d['decision'][:170]}")
    for p in result.get("plan_points", [])[:3]:
        print(f"    plan point: {p['point'][:260]}")
    for n in result.get("not_checked", [])[:4]:
        print(f"    not checked: {n[:160]}")
    print(f"  summary: {str(result.get('summary'))[:420]}")
    print(f"  RESULT: {'OK' if not problems else 'PROBLEMS: ' + '; '.join(problems)}")
    (out / "role-result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    ask_cost = sum(a.get("cost", 0) for a in call["asks"])
    return {"case": name + suffix, "ok": not problems, "problems": problems, "status": result.get("status"),
            "tokens_in": call["tokens_in"], "tokens_out": call["tokens_out"], "cost": round(call["cost"], 4),
            "asks": len(call["asks"]), "ask_cost": round(ask_cost, 4), "seconds": call["seconds"], "turns": call["turns"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="*")
    ap.add_argument("--model", default="")
    ap.add_argument("--repeat", type=int, default=1, help="run each case this many times, to see how much a result varies")
    args = ap.parse_args()
    names = args.cases or sorted(p.name for p in (HERE / "cases").iterdir() if p.is_dir())
    rows = [run_case(n, args.model, f"-r{i + 1}" if args.repeat > 1 else "") for n in names for i in range(args.repeat)]
    print("\n===== all cases =====")
    for row in rows:
        print(json.dumps(row))
    return 0 if all(r["ok"] for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
