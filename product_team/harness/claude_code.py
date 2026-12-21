"""The adapter for Claude Code: one headless call per `Call`.

Everything that names this harness is in this file: its command line, its tool names,
its sandbox settings, its model names, and how it reports usage and limits.
"""
import json
import os
import pathlib
import re
import subprocess
import sys
import time

from . import Outcome

# Neutral tool names to this harness's tools. "browser" and "device" are served by the tool server.
TOOLS = {"read": ["Read"], "search": ["Glob", "Grep"], "write": ["Write"], "edit": ["Edit"], "shell": ["Bash"],
         "web": ["WebSearch", "WebFetch"], "browser": [], "device": []}
# A role that plans and decides gets the best model at high effort. The user can change any of these.
# The judge of the evals: measured on 2026-12-20, this model raised no false alarm on 20 clean outputs and gave the wanted
# answer on 36 of 36 real ones. The smallest model did the same on the real ones for a fourteenth of the cost, with 0 to 2
# false alarms on the 20 clean outputs from run to run.
DEFAULT_MODELS = {"pm": {"model": "claude-opus-5-5", "effort": "high"}, "judge": {"model": "sonnet", "effort": ""},
                  "default": {"model": "sonnet", "effort": ""}}
LIMIT = re.compile(r"usage limit|rate limit|limit reached|out of (extra )?usage|overloaded|\b429\b|\b529\b", re.I)
PACKAGE_HOME = pathlib.Path(__file__).resolve().parent.parent.parent


class Harness:
    name = "claude-code"

    def __init__(self, command="claude"):
        self.command = command

    def default_models(self):
        return DEFAULT_MODELS

    def _tool_server(self, call, record):
        """Files that start the tool server next to the call, outside the sandbox. Returns (arguments, tool names)."""
        log = record / "side-calls.jsonl"
        config = record / "tool-config.json"
        config.write_text(json.dumps({
            "harness": self.name, "command": self.command, "asker": call.role, "workdir": call.workdir,
            "roles": call.can_ask, "browser": call.browser, "sources": call.sources, "log": str(log),
            "record": str(record)}), encoding="utf-8")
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
        if call.sandbox and "Bash" in tools:
            settings = record / "settings.json"
            settings.write_text(json.dumps({"sandbox": {
                "enabled": True, "failIfUnavailable": True, "allowUnsandboxedCommands": False,
                "network": {"allowedDomains": list(call.network_hosts), "strictAllowlist": True}}}), encoding="utf-8")
            cmd += ["--settings", str(settings)]
        allowed, log = list(tools), None
        if call.can_ask or call.browser or call.sources:
            extra, names, log = self._tool_server(call, record)
            cmd += extra
            allowed += names
        cmd += ["--strict-mcp-config", "--tools", *(tools or [""])]
        if allowed:
            cmd += ["--allowedTools", *allowed]
        # A call ends only when every command it left in the background has ended, so one forgotten
        # command holds the whole run. Measured: a finished call stood 13 minutes; with the switch, none.
        env = dict(os.environ, MCP_TOOL_TIMEOUT="900000", CLAUDE_CODE_DISABLE_BACKGROUND_TASKS="1")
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
        try:
            res = json.loads(r.stdout)
        except json.JSONDecodeError:
            text = (r.stdout + "\n" + r.stderr).strip()
            return Outcome(ok=False, error=text[-600:] or f"The call ended with code {r.returncode} and no output.",
                           error_kind="limit" if LIMIT.search(text) else "harness", seconds=seconds, side_calls=side)
        usage = res.get("modelUsage") or {}
        out = Outcome(
            ok=True, result=res.get("structured_output"), text=res.get("result") or "",
            tokens_in=sum(v.get("inputTokens", 0) for v in usage.values()),
            tokens_out=sum(v.get("outputTokens", 0) for v in usage.values()),
            cache_read=sum(v.get("cacheReadInputTokens", 0) for v in usage.values()),
            cache_write=sum(v.get("cacheCreationInputTokens", 0) for v in usage.values()),
            cost=res.get("total_cost_usd") or 0.0, seconds=seconds, turns=res.get("num_turns") or 0,
            model=", ".join(sorted(usage)) or call.model, side_calls=side)
        if res.get("is_error"):
            out.ok, out.error = False, (out.text or str(res.get("subtype")))[-600:]
            out.error_kind = "limit" if LIMIT.search(out.error) else "harness"
            moment = re.search(r"\|(\d{10})\b", out.error)
            out.retry_at = float(moment.group(1)) if moment else 0
        elif call.schema is not None and not isinstance(out.result, dict):
            out.ok, out.error, out.error_kind = False, "The call returned no result in the agreed structure.", "no_result"
        return out
