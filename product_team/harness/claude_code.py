"""The adapter for Claude Code: one headless call per `Call`.

Everything that names this harness is in this file: its command line, its tool names,
its sandbox settings, its model names, and how it reports usage and limits.
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time

from . import INSIDE_A_CALL, Outcome
from .. import guard

# Neutral tool names to this harness's tools. "browser" and "device" are served by the tool server.
TOOLS = {"read": ["Read"], "search": ["Glob", "Grep"], "write": ["Write"], "edit": ["Edit"], "shell": ["Bash"],
         "web": ["WebSearch", "WebFetch"], "browser": [], "device": []}
# A role that plans and decides gets the best model at high effort. The user can change any of these.
# The judge of the evals: measured on 2026-12-20, this model raised no false alarm on 20 clean outputs and gave the wanted
# answer on 36 of 36 real ones. The smallest model did the same on the real ones for a fourteenth of the cost, with 0 to 2
# false alarms on the 20 clean outputs from run to run.
# The probe is the self-test of the limits around a role. It tests the machine, not a model, so it runs on the smallest one.
DEFAULT_MODELS = {"pm": {"model": "claude-opus-5-5", "effort": "high"}, "judge": {"model": "sonnet", "effort": ""},
                  "probe": {"model": "haiku", "effort": ""}, "default": {"model": "sonnet", "effort": ""}}
HOOK = pathlib.Path(__file__).resolve().with_name("claude_code_hook.py")
# What this harness reads from the environment itself. These stay whatever they are called; the harness keeps
# its own keys out of a role's shell (see the switch in `call`).
OWN_ENV = ("ANTHROPIC_*", "CLAUDE*")
CLOUD_ENV = {"CLAUDE_CODE_USE_BEDROCK": ("AWS_*",), "CLAUDE_CODE_USE_VERTEX": ("GOOGLE_*", "CLOUD_ML_*", "GCLOUD_*"),
             "CLAUDE_CODE_USE_FOUNDRY": ("AZURE_*",)}
# Where this harness keeps the user's sign-in. A role's shell cannot read it.
OWN_HIDDEN = (".claude/.credentials.json", ".claude.json")
LIMIT = re.compile(r"usage limit|rate limit|limit reached|out of (extra )?usage|overloaded|\b429\b|\b529\b", re.I)
PACKAGE_HOME = pathlib.Path(__file__).resolve().parent.parent.parent


TESTED_ON = (2, 1, 347)  # the version of the agent program the team was last tried with
# The names a user can choose from, most capable first, with what to know about each.
MODELS = (("fable", "the most capable; check what your plan includes for it before you choose it"),
          ("opus", "the default for the PM agent, which plans and decides"),
          ("sonnet", "the default for the roles that make and check"),
          ("haiku", "the smallest and cheapest; the self-test uses it"))
EFFORTS = ("low", "medium", "high", "xhigh", "max")
DOCS = "https://code.claude.com/docs"


def _row(what, state, detail="", key=""):
    return {"what": what, "state": state, "detail": detail, "key": key}


def _rule(path):
    """An absolute path as a permission rule of this harness writes it."""
    return "/" + str(path).replace(os.sep, "/")


def _glob(pattern):
    return pattern[:-1] + "**" if pattern.endswith("/*") else pattern


def walls(limits, tools, sandbox, hosts, record):
    """One call's limits as this harness's settings and permission rules. Returns (settings, allowed tools).

    Three walls and one voice. The file tools reach only the project and the temporary folder, and never the
    files the role may not change (permission rules). The shell writes only in the project, never to those
    files, and cannot read the user's own folders or keys (sandbox). The hook asks the guard before every tool
    call, which gives the role the reason and judges what the walls cannot see.
    """
    root = limits["root"]
    locked = []  # the files this role may not change, as paths that exist now
    for pattern, _ in limits["never"]:
        found = [pathlib.Path(root, pattern[:-2])] if pattern.endswith("/*") else \
            list(pathlib.Path(root).glob(pattern)) if any(c in pattern for c in "*?[") else [pathlib.Path(root, pattern)]
        locked += [str(p) for p in found if p.exists()]
    limits_file = record / "limits.json"
    limits_file.write_text(json.dumps(limits), encoding="utf-8")
    hook = {"matcher": "*", "hooks": [{"type": "command", "command": sys.executable, "timeout": 30,
                                       "args": ["-I", str(HOOK), str(limits_file), str(record / "actions.jsonl")]}]}
    settings = {"permissions": {"deny": [f"Edit({_rule(root)}/{_glob(pattern)})" for pattern, _ in limits["never"]]},
                "hooks": {"PreToolUse": [hook], "PostToolUse": [hook]}}
    if sandbox:
        home = pathlib.Path.home()
        settings["sandbox"] = {
            "enabled": True, "failIfUnavailable": True, "allowUnsandboxedCommands": False,
            "network": {"allowedDomains": list(hosts), "strictAllowlist": True},
            "filesystem": {"denyWrite": locked, "allowRead": [root, *limits["may_read"]],
                           "denyRead": [*limits["hidden"], *[str(home / p) for p in OWN_HIDDEN if (home / p).exists()]]}}
    reads = [f"Read({_rule(p)}/**)" for p in (root, *limits["temp"], *limits["may_read"])]
    writes = [f"Edit({_rule(root)}/**)"] if limits["only"] is None else [f"Edit({_rule(root)}/{_glob(p)})" for p in limits["only"]]
    writes += [f"Edit({_rule(p)}/**)" for p in limits["temp"]]
    allowed = []
    for tool in tools:
        rules = reads if tool in ("Read", "Glob", "Grep") else writes if tool in ("Write", "Edit") else [tool]
        allowed += [r for r in rules if r not in allowed]
    return settings, allowed


def actions(log):
    """What the hook wrote during a call, as one entry per tool call."""
    found, by_id = [], {}
    if log.is_file():
        for line in log.read_text(encoding="utf-8").splitlines():
            e = json.loads(line)
            if e["when"] == "before":
                entry = {"tool": e.get("tool", "other"), "target": e.get("target", ""), "ok": e.get("ok", True), "why": e.get("why", ""),
                         "chars": None, "ms": None}
                found.append(entry)
                by_id[e.get("id")] = entry
            elif e.get("id") in by_id:
                by_id[e["id"]].update(chars=e.get("chars"), ms=e.get("ms"))
    return [a for a in found if a["tool"] != "result"]


class Harness:
    name = "claude-code"

    def __init__(self, command="claude"):
        self.command = command

    def default_models(self):
        return DEFAULT_MODELS

    def models(self):
        """What a user can choose: {"names": [(name, note)], "efforts": [...], "example": choices as the user would type them}."""
        return {"names": list(MODELS), "efforts": list(EFFORTS), "example": ["pm=opus:high", "default=sonnet"]}

    def check(self):
        """What this harness needs on a machine, as rows {"what", "state", "detail", "key"}.

        A state is "ok", "less" (the team works, with less) or "stop" (the team cannot work until it is fixed).
        """
        def run(*args):
            try:
                r = subprocess.run([self.command, *args], capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
                return r.returncode, (r.stdout or r.stderr).strip()
            except (OSError, subprocess.TimeoutExpired) as e:
                return 1, str(e)

        if not shutil.which(self.command):
            return [_row("Claude Code is installed", "stop", f"The `{self.command}` command was not found. Install Claude Code "
                         f"({DOCS}), open a new terminal window, and run setup again.", "harness")]
        code, said = run("--version")
        found = re.search(r"(\d+)\.(\d+)\.(\d+)", said)
        version = tuple(map(int, found.groups())) if found else None
        tested = ".".join(map(str, TESTED_ON))
        if code != 0 or not version:
            rows = [_row("Claude Code is installed", "less", f"It did not say its version. The team was tried with {tested}.", "harness")]
        elif version < TESTED_ON:
            rows = [_row(f"Claude Code {found.group(0)} is installed", "less", f"The team was tried with {tested} and newer. "
                         "If a run fails, update it first: `claude update`.", "harness")]
        else:
            rows = [_row(f"Claude Code {found.group(0)} is installed", "ok", "", "harness")]
        code, said = run("auth", "status")
        try:
            signed = json.loads(said)
        except ValueError:
            signed = None
        if signed is None:
            rows.append(_row("You are signed in to Claude Code", "less", "It could not be read from here. The self-test shows it: "
                             "it makes two small real calls.", "signed-in"))
        elif signed.get("loggedIn"):
            rows.append(_row("You are signed in to Claude Code", "ok", "", "signed-in"))
        else:
            rows.append(_row("You are signed in to Claude Code", "stop", f"Start `{self.command}` once in a terminal and sign in, "
                             "then run setup again.", "signed-in"))
        what = "A role's shell can be isolated"
        if sys.platform == "darwin":
            ok = bool(shutil.which("sandbox-exec"))
            rows.append(_row(what, "ok" if ok else "less", "" if ok else "macOS's own `sandbox-exec` was not found.", "isolation"))
        elif sys.platform.startswith("linux"):
            missing = [tool for tool, command in (("bubblewrap", "bwrap"), ("socat", "socat")) if not shutil.which(command)]
            rows.append(_row(what, "less" if missing else "ok", "" if not missing else
                             f"Not installed: {' and '.join(missing)}. On Debian or Ubuntu: `sudo apt-get install {' '.join(missing)}`. "
                             f"On Fedora: `sudo dnf install {' '.join(missing)}`.", "isolation"))
        else:
            rows.append(_row(what, "less", "Claude Code isolates a shell on macOS, on Linux and inside WSL2, not on Windows itself. "
                             "Run the team inside WSL2 (`wsl --install`).", "isolation"))
        return rows

    def _tool_server(self, call, record):
        """Files that start the tool server next to the call, outside the sandbox. Returns (arguments, tool names)."""
        log = record / "side-calls.jsonl"
        config = record / "tool-config.json"
        config.write_text(json.dumps({
            "harness": self.name, "command": self.command, "asker": call.role, "workdir": call.workdir,
            "roles": call.can_ask, "browser": call.browser, "sources": call.sources, "log": str(log),
            "record": str(record), "limits": call.limits}), encoding="utf-8")
        mcp = record / "tools.json"
        mcp.write_text(json.dumps({"mcpServers": {"team": {
            "command": sys.executable, "args": ["-m", "product_team.toolserver"],
            "env": {"TEAM_TOOL_CONFIG": str(config), "PYTHONPATH": str(PACKAGE_HOME)}}}}), encoding="utf-8")
        names = ((["mcp__team__ask"] if call.can_ask else []) + (["mcp__team__browser"] if call.browser else [])
                 + (["mcp__team__source"] if call.sources else []))
        return ["--mcp-config", str(mcp)], names, log

    def call(self, call):
        record = pathlib.Path(call.record) if call.record else pathlib.Path(call.workdir) / "team" / "state" / "calls" / "unnamed"
        record.mkdir(parents=True, exist_ok=True)
        (record / "prompt.md").write_text(f"# Instructions\n\n{call.instructions}\n\n# Message\n\n{call.message}\n", encoding="utf-8")
        agents = record / "agents.json"
        agents.write_text(json.dumps({call.role: {"description": "A role of the product team.", "prompt": call.instructions}}),
                          encoding="utf-8")
        tools = [t for name in call.tools for t in TOOLS.get(name, [])]
        cmd = [self.command, "-p", "--agents", str(agents), "--agent", call.role, "--output-format", "json",
               "--setting-sources", "project", "--permission-mode", "dontAsk", "--permission-prompts", "none",
               "--no-session-persistence"]
        if call.model:
            cmd += ["--model", call.model]
        if call.effort:
            cmd += ["--effort", call.effort]
        if call.schema is not None:
            cmd += ["--json-schema", json.dumps(call.schema)]
        sandboxed = call.sandbox and "Bash" in tools
        allowed, log, settings = list(tools), None, {}
        if call.limits and tools:
            settings, allowed = walls(call.limits, tools, sandboxed, call.network_hosts, record)
        elif sandboxed:
            settings = {"sandbox": {"enabled": True, "failIfUnavailable": True, "allowUnsandboxedCommands": False,
                                    "network": {"allowedDomains": list(call.network_hosts), "strictAllowlist": True}}}
        if settings:
            (record / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
            cmd += ["--settings", str(record / "settings.json")]
        if call.can_ask or call.browser or call.sources:
            extra, names, log = self._tool_server(call, record)
            cmd += extra
            allowed += names
        cmd += ["--strict-mcp-config", "--tools", *(tools or [""])]
        if allowed:
            cmd += ["--allowedTools", *allowed]
        # A call ends only when every command it left in the background has ended, so one forgotten
        # command holds the whole run. Measured: a finished call stood 13 minutes; with the switch, none.
        # A role's shell gets no variable whose name says it holds a secret: this program drops them, and the switch makes
        # the harness keep its own keys from the shell too. Measured: a planted token was visible before, and not after.
        keep = [*OWN_ENV, *(call.limits or {}).get("pass_env", []), *[n for switch, names in CLOUD_ENV.items()
                                                                     if os.environ.get(switch) for n in names]]
        env = dict(guard.clean_env(os.environ, keep), MCP_TOOL_TIMEOUT="900000", CLAUDE_CODE_DISABLE_BACKGROUND_TASKS="1",
                   CLAUDE_CODE_SUBPROCESS_ENV_SCRUB="1", **{INSIDE_A_CALL: "1"})
        started = time.time()
        try:
            r = subprocess.run(cmd, input=call.message, capture_output=True, text=True, cwd=call.workdir,
                               timeout=call.timeout, env=env)
        except subprocess.TimeoutExpired:
            return Outcome(ok=False, error=f"The call did not finish in {call.timeout} seconds.", error_kind="harness",
                           seconds=time.time() - started)
        except FileNotFoundError:
            return Outcome(ok=False, error=f"The command `{self.command}` was not found. Is Claude Code installed?",
                           error_kind="harness")
        seconds = time.time() - started
        (record / "result.json").write_text(r.stdout or r.stderr, encoding="utf-8")
        side = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log and log.is_file() else []
        did = actions(record / "actions.jsonl")
        try:
            res = json.loads(r.stdout)
        except json.JSONDecodeError:
            text = (r.stdout + "\n" + r.stderr).strip()
            return Outcome(ok=False, error=text[-600:] or f"The call ended with code {r.returncode} and no output.",
                           error_kind="limit" if LIMIT.search(text) else "harness", seconds=seconds, side_calls=side, actions=did)
        usage = res.get("modelUsage") or {}
        out = Outcome(
            ok=True, result=res.get("structured_output"), text=res.get("result") or "",
            tokens_in=sum(v.get("inputTokens", 0) for v in usage.values()),
            tokens_out=sum(v.get("outputTokens", 0) for v in usage.values()),
            cache_read=sum(v.get("cacheReadInputTokens", 0) for v in usage.values()),
            cache_write=sum(v.get("cacheCreationInputTokens", 0) for v in usage.values()),
            cost=res.get("total_cost_usd") or 0.0, seconds=seconds, turns=res.get("num_turns") or 0,
            model=", ".join(sorted(usage)) or call.model, side_calls=side, actions=did)
        if res.get("is_error"):
            out.ok, out.error = False, (out.text or str(res.get("subtype")))[-600:]
            out.error_kind = "limit" if LIMIT.search(out.error) else "harness"
            moment = re.search(r"\|(\d{10})\b", out.error)
            out.retry_at = float(moment.group(1)) if moment else 0
        elif call.schema is not None and not isinstance(out.result, dict):
            out.ok, out.error, out.error_kind = False, "The call returned no result in the agreed structure.", "no_result"
        return out
