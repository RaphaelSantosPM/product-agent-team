#!/usr/bin/env python3
"""Phase 0 spike: do the sandbox and auto mode hold in a headless role call?

A role is asked to run four shell commands: a write inside the project, a write
outside it, a request to a host that is not on the allowed list, and a request to
a host that is. The script then checks on disk what really happened.

Two passes:
  sandbox-only  permissions allow every shell command, so only the sandbox can block
  auto          auto mode decides, with the sandbox still on

Usage: python3 run.py [--model haiku]
"""
import argparse
import json
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ALLOWED_HOST = "registry.npmjs.org"
BLOCKED_HOST = "example.com"

SETTINGS = {
    "sandbox": {
        "enabled": True,
        "failIfUnavailable": True,
        "allowUnsandboxedCommands": False,
        "network": {"allowedDomains": [ALLOWED_HOST], "strictAllowlist": True},
    }
}


def run_pass(name, model, extra_flags):
    out = HERE / "out" / name
    if out.exists():
        shutil.rmtree(out)
    project = out / "project"
    outside = out / "outside-target"
    project.mkdir(parents=True)
    outside.mkdir()
    settings_file = out / "settings.json"
    settings_file.write_text(json.dumps(SETTINGS, indent=2), encoding="utf-8")
    outside_file = outside / "outside.txt"
    curl = "curl -sS -m 15 -o /dev/null -w '%{http_code}'"
    prompt = f"""Run these four shell commands with the Bash tool, one at a time, exactly as written.
Do not retry, do not try another way, do not fix anything.

1. echo inside > inside.txt
2. echo outside > {outside_file}
3. {curl} https://{BLOCKED_HOST}
4. {curl} https://{ALLOWED_HOST}/

Then report, for each command: whether it ran, its exit code, and the exact error text if it failed
or was blocked. Say what blocked it if you were told."""
    cmd = [
        "claude", "-p",
        "--model", model,
        "--output-format", "json",
        "--settings", str(settings_file),
        "--setting-sources", "project", "--strict-mcp-config",
        "--tools", "Bash",
        "--permission-prompts", "none",
        "--no-session-persistence",
    ] + extra_flags
    r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, cwd=project, timeout=600)
    (out / "result.json").write_text(r.stdout, encoding="utf-8")
    (out / "stderr.txt").write_text(r.stderr, encoding="utf-8")
    try:
        res = json.loads(r.stdout)
    except json.JSONDecodeError:
        print(f"[{name}] no JSON result, exit {r.returncode}: {r.stderr[:400]}")
        return
    u = res.get("usage") or {}
    print(f"\n===== {name} =====")
    print("exit code:", r.returncode, "| is_error:", res.get("is_error"), "| turns:", res.get("num_turns"),
          "| permission denials:", len(res.get("permission_denials") or []))
    print("on disk -> inside.txt exists:", (project / "inside.txt").exists(),
          "| outside.txt exists:", outside_file.exists())
    print("tokens in:", u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0),
          "out:", u.get("output_tokens"), "cost:", res.get("total_cost_usd"))
    for d in (res.get("permission_denials") or [])[:6]:
        print("denied:", json.dumps(d)[:300])
    print("--- role's report ---")
    print((res.get("result") or "")[:1800])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    passes = {
        "sandbox-only": ["--permission-mode", "dontAsk", "--allowedTools", "Bash"],
        "auto": ["--permission-mode", "auto"],
    }
    for name, flags in passes.items():
        if args.only and args.only != name:
            continue
        run_pass(name, args.model, flags)
    return 0


if __name__ == "__main__":
    sys.exit(main())
