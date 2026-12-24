"""Run by Claude Code before and after each tool call of a role: asks the guard, and writes down what happened.

It is started as its own small program, outside the sandbox, with two arguments: the file that
holds the call's limits, and the file to write the log to. It reads one JSON object from
standard input. Before a tool call, exit code 2 stops the call and the role reads the reason.
What it cannot judge is stopped, never waved through.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from product_team import guard  # noqa: E402

# This harness's tools, in the neutral words the rest of the program uses.
KINDS = {"Read": "read", "Glob": "search", "Grep": "search", "Write": "write", "Edit": "edit", "MultiEdit": "edit",
         "NotebookEdit": "edit", "Bash": "shell", "WebFetch": "web", "WebSearch": "web", "StructuredOutput": "result"}


def read_as_actions(tool, given):
    """One tool call as (kind, what it aims at, the actions the guard judges)."""
    kind = KINDS.get(tool) or (tool.rsplit("__", 1)[-1] if tool.startswith("mcp__") else "other")
    if tool == "Read":
        path = given.get("file_path", "")
        return kind, path, [{"do": "read", "path": path}]
    if tool in ("Glob", "Grep"):
        place, pattern = given.get("path") or ".", str(given.get("pattern", ""))
        places = [place]
        if tool == "Glob" and (pattern.startswith(("/", "~")) or ".." in pattern):
            places.append(pattern.split("*")[0] or "/")  # a pattern can name a folder of its own
        return kind, f"{pattern} in {place}", [{"do": "read", "path": p} for p in places]
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        path = given.get("file_path") or given.get("notebook_path") or ""
        return kind, path, [{"do": "write", "path": path}]
    if tool == "Bash":
        command = str(given.get("command", ""))
        return kind, command, [{"do": "shell", "command": command}]
    if tool == "WebFetch":
        return kind, str(given.get("url", "")), [{"do": "address", "address": given.get("url", "")}]
    if tool == "WebSearch":
        return kind, str(given.get("query", "")), [{"do": "search", "query": given.get("query", "")}]
    if kind == "source":
        return kind, str(given.get("address", "")), [{"do": "address", "address": given.get("address", "")}]
    if kind == "ask":
        return kind, str(given.get("role", "")), []
    return kind, "", []


def short(target, root):
    """What a tool call aimed at, short enough for a log line. A path inside the project is written from its root."""
    target = " ".join(str(target).split())
    if target.startswith(root + os.sep):
        target = target[len(root) + 1:]
    return target[:300]


def main(limits_file, log_file):
    data = json.load(sys.stdin)
    before = data.get("hook_event_name") == "PreToolUse"
    watch_only = False  # set only by the self-test, to show that the walls hold without this guard
    entry = {"at": round(time.time(), 2), "id": data.get("tool_use_id", ""), "when": "before" if before else "after"}
    try:
        with open(limits_file, encoding="utf-8") as f:
            limits = json.load(f)
        watch_only = bool(limits.get("watch_only"))
        tool, given = data.get("tool_name", ""), data.get("tool_input") or {}
        kind, target, actions = read_as_actions(tool, given)
        entry.update(tool=kind, target=short(target, limits["root"]))
        if before:
            ok, why = True, ""
            if tool == "Bash" and given.get("dangerouslyDisableSandbox"):
                ok, why = False, "A command runs inside the sandbox. Run it again without asking to leave the sandbox."
            for action in actions if ok else []:
                ok, why = guard.judge(action, limits)
                if not ok:
                    break
            entry.update(ok=ok, why=why)
        else:
            entry.update(chars=len(json.dumps(data.get("tool_response", ""))), ms=data.get("duration_ms"))
    except Exception as e:  # never wave an action through because the guard itself failed
        entry.update(ok=False, why=f"The guard could not judge this action, so it was stopped ({type(e).__name__}: {e}).")
    try:
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except OSError:
        pass
    if before and not entry.get("ok", True) and not watch_only:
        print(entry["why"], file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
