"""A stand-in harness: scripted answers, no model, no cost.

Used by the tests and by a demonstration run. The script says what each role answers,
in order, and what it leaves on disk, so the whole loop can be exercised in seconds.

A script is a dictionary: {"pm": [answer, ...], "builder": [answer, ...], "*": [answer, ...]}.
Each answer is a dictionary:
  result   the structured result to return
  write    {path: text} files the "role" writes in the project before answering
  delete   [path] files it removes
  commit   a message: commit what it wrote, as a real builder would
  error    make the call fail with this text; error_kind says how ("limit", "harness", "no_result")
  actions  the tool calls to report, as the guard would have written them down
A role with no answers left gets the last answer of "*", or a plain "done".
"""
import json
import pathlib
import subprocess

from . import Outcome

DONE = {"result": {"status": "done", "summary": "Done as asked.", "outputs": [], "verdict": "none", "criteria": [], "findings": [],
                   "decisions": [], "questions": [], "plan_points": [], "not_checked": [], "outbox": [], "time_note": ""}}


class Harness:
    name = "standin"

    def __init__(self, script=None, script_file=None):
        if script_file:
            script = json.loads(pathlib.Path(script_file).read_text(encoding="utf-8"))
        self.from_file = bool(script_file)
        self.script = script or {}
        self.position = {}
        self.calls = []  # every Call received, for tests to inspect

    def default_models(self):
        return {"default": {"model": "standin", "effort": ""}}

    def models(self):
        return {"names": [("standin", "scripted answers, no model")], "efforts": ["low", "high"], "example": ["pm=standin:high"]}

    def check(self):
        return [dict(row) for row in self.script.get("machine", [])] if isinstance(self.script, dict) else []

    def _next(self, role, memory=None):
        if callable(self.script):
            return self.script(role, len(self.calls))
        if memory and memory.is_file():  # a script from a file continues where the last run of the project stopped
            self.position = json.loads(memory.read_text(encoding="utf-8"))
        answers = self.script.get(role)
        if answers is None:
            answers = self.script.get("*", [DONE])
            role = "*"
        n = self.position.get(role, 0)
        self.position[role] = n + 1
        if memory:
            memory.parent.mkdir(parents=True, exist_ok=True)
            memory.write_text(json.dumps(self.position), encoding="utf-8")
        return answers[min(n, len(answers) - 1)] if answers else DONE

    def call(self, call):
        self.calls.append(call)
        root = pathlib.Path(call.workdir)
        answer = self._next(call.role, root / "team" / "state" / "standin.json" if self.from_file else None)
        for rel, text in (answer.get("write") or {}).items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        for rel in answer.get("delete") or []:
            path = root / rel
            if path.is_file():
                path.unlink()
        if answer.get("commit"):
            subprocess.run(["git", "add", "-A"], cwd=root, capture_output=True)
            subprocess.run(["git", "commit", "-q", "-m", answer["commit"]], cwd=root, capture_output=True)
        if answer.get("error"):
            return Outcome(ok=False, error=answer["error"], error_kind=answer.get("error_kind", "harness"),
                           retry_at=answer.get("retry_at", 0), model="standin")
        result = answer.get("result")
        if result is not None and call.schema is not None and "verdict" in (call.schema.get("properties") or {}):
            result = {**DONE["result"], **result}  # a role result: fill what the script left out
        return Outcome(ok=True, result=result, text=answer.get("text", ""), tokens_in=100, tokens_out=50,
                       cost=0.0, seconds=0.01, turns=1, model="standin", side_calls=list(answer.get("side_calls") or []),
                       actions=list(answer.get("actions") or []))
