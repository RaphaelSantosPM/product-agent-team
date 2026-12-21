#!/usr/bin/env python3
"""A small tool server for what a role cannot do from inside its sandbox.

The harness starts this server next to a role call, outside the sandbox. It offers:

- `ask`: ask another role a question in the middle of a step. The server makes one separate,
  read-only call to the role that was asked, returns the answer, and logs who asked whom,
  the tokens and the cost. The role that is asked has no `ask` tool, so a question can
  never start another question.
- `look`: open a page of the product in a real browser at a given size and save a picture
  the role can read. A browser does not start inside the sandbox. Only files of the project
  and pages served on this machine can be opened, and the browser is told to resolve no
  other host.

The server speaks the Model Context Protocol over standard input and output
(one JSON message per line). It needs a config file, named in TEAM_ASK_CONFIG:

  {"asker": "builder", "workdir": "...", "agents_file": "...", "roles": {"architect": "one-line summary"},
   "model": "sonnet", "log": "...", "browser": "/path/to/the/browser or empty"}
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

CONFIG = json.load(open(os.environ["TEAM_ASK_CONFIG"], encoding="utf-8"))


def send(message):
    sys.stdout.write(json.dumps(message) + "\n")
    sys.stdout.flush()


def tool_definition():
    roles = CONFIG["roles"]
    listing = "; ".join(f"{name}: {summary}" for name, summary in roles.items())
    return {
        "name": "ask",
        "description": "Ask another role one question while you work, and continue with its answer. "
                       "The answer is advice: you still own your step. Roles you can ask: " + listing,
        "inputSchema": {
            "type": "object",
            "required": ["role", "question"],
            "properties": {
                "role": {"type": "string", "enum": sorted(roles)},
                "question": {"type": "string",
                             "description": "One clear question, with what you already found and the options you see."},
            },
        },
    }


def look_definition():
    return {
        "name": "look",
        "description": "Open a page of the product in a real browser, at the screen size you give, and save a picture of what "
                       "a person sees. Then read the saved file. Use a phone size such as 390 by 844 for a phone.",
        "inputSchema": {
            "type": "object",
            "required": ["page", "width", "height", "name"],
            "properties": {
                "page": {"type": "string", "description": "A file of the project, such as index.html, or an address on this machine, such as http://localhost:3000/."},
                "width": {"type": "integer"}, "height": {"type": "integer"},
                "name": {"type": "string", "description": "A short name for the picture, such as home."},
            },
        },
    }


def look(page, width, height, name):
    work = pathlib.Path(CONFIG["workdir"]).resolve()
    if re.match(r"^http://(localhost|127\.0\.0\.1)(:\d+)?(/|$)", page):
        url = page
    else:
        target = (work / page).resolve()
        if work not in target.parents or not target.is_file():
            return f"{page} is not a file of this project. Give a file of the project or an address on this machine.", True
        url = target.as_uri()
    rel = pathlib.Path("qa") / "screens" / (re.sub(r"[^a-zA-Z0-9_-]", "-", name)[:40] + ".png")
    out = work / rel
    out.parent.mkdir(parents=True, exist_ok=True)
    profile = tempfile.mkdtemp(prefix="team-browser-")
    cmd = [CONFIG["browser"], "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
           f"--user-data-dir={profile}", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1",
           f"--window-size={int(width)},{int(height)}", f"--screenshot={out}", url]
    started = time.time()
    try:
        subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    except subprocess.TimeoutExpired:
        pass
    shutil.rmtree(profile, ignore_errors=True)
    ok = out.is_file() and out.stat().st_size > 0
    with open(CONFIG["log"], "a", encoding="utf-8") as f:
        f.write(json.dumps({"tool": "look", "asker": CONFIG["asker"], "page": page, "size": f"{width}x{height}",
                            "ok": ok, "seconds": round(time.time() - started)}) + "\n")
    if not ok:
        return "The browser saved no picture. Report this as not checked, with the steps for a person.", True
    return f"Saved what the browser shows at {width} by {height} to {rel}. Read that file to see it.", False


def ask(role, question):
    if role not in CONFIG["roles"]:
        return f"There is no role named {role} to ask. You can ask: {', '.join(sorted(CONFIG['roles']))}.", True
    prompt = (f"You are being asked a question by the {CONFIG['asker']}, which is in the middle of its step "
              f"(see 'When you are asked' in your rules). You can read the project's files. You change nothing.\n\n"
              f"## Question\n{question}\n")
    cmd = ["claude", "-p", "--agents", CONFIG["agents_file"], "--agent", role, "--model", CONFIG.get("model", "sonnet"),
           "--output-format", "json", "--setting-sources", "project", "--strict-mcp-config",
           "--permission-mode", "dontAsk", "--permission-prompts", "none", "--no-session-persistence",
           "--tools", "Read", "Glob", "Grep", "--allowedTools", "Read", "Glob", "Grep"]
    started = time.time()
    try:
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, cwd=CONFIG["workdir"], timeout=600)
        res = json.loads(r.stdout)
    except (subprocess.TimeoutExpired, json.JSONDecodeError) as e:
        entry = {"asker": CONFIG["asker"], "asked": role, "question": question, "ok": False, "error": str(e)[:200],
                 "seconds": round(time.time() - started)}
        with open(CONFIG["log"], "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
        return f"The {role} could not be reached. Decide yourself, record it as a decision, and say so in your result.", True
    usage = res.get("modelUsage") or {}
    entry = {
        "asker": CONFIG["asker"], "asked": role, "question": question, "answer": res.get("result", ""), "ok": True,
        "tokens_in": sum(v["inputTokens"] + v["cacheReadInputTokens"] + v["cacheCreationInputTokens"] for v in usage.values()),
        "tokens_out": sum(v["outputTokens"] for v in usage.values()),
        "cost": res.get("total_cost_usd", 0), "seconds": round(time.time() - started), "turns": res.get("num_turns"),
    }
    with open(CONFIG["log"], "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")
    return f"Answer from the {role}:\n\n{res.get('result', '')}", False


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
        if method == "initialize":
            send({"jsonrpc": "2.0", "id": mid, "result": {
                "protocolVersion": params.get("protocolVersion", "2024-11-05"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "team", "version": "0.0.1"}}})
        elif method == "ping":
            send({"jsonrpc": "2.0", "id": mid, "result": {}})
        elif method == "tools/list":
            tools = ([tool_definition()] if CONFIG.get("roles") else []) + ([look_definition()] if CONFIG.get("browser") else [])
            send({"jsonrpc": "2.0", "id": mid, "result": {"tools": tools}})
        elif method == "tools/call":
            args = params.get("arguments") or {}
            if params.get("name") == "ask" and CONFIG.get("roles"):
                text, failed = ask(str(args.get("role", "")), str(args.get("question", "")))
            elif params.get("name") == "look" and CONFIG.get("browser"):
                text, failed = look(str(args.get("page", "")), args.get("width", 390), args.get("height", 844), str(args.get("name", "page")))
            else:
                send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "Unknown tool"}})
                continue
            send({"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": text}], "isError": failed}})
        elif mid is not None:
            send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "Method not found"}})
        # a notification (no id) needs no answer


if __name__ == "__main__":
    main()
