"""The project's team folder: its layout, the state files, the event log, and a record of every call.

This is the only part that knows where things are on disk. Every write of state is
whole-file and atomic, so a crash leaves the last complete state.
"""
import datetime
import json
import os
import pathlib
import tempfile

BRIEF_TEMPLATE = """# Brief

Write this page as objectives from your own view. The team chooses how.

## Problem
Who has the problem, and what it costs them today.

## Users
Who uses the product, on what device and screen, and in which language.

## Objectives
1. What must be true for those people when the work is done.

## Scope
What is in. What is out.

## Decisions already made
What the team must treat as fixed. Leave empty if none.
- Design system: none (the team designs its own look)

## What the team may reach while it works
- Reading the web (research, documents of a design system or a library): yes
- Sites to download and install from: none
This is not what the finished product may load. That goes under decisions already made.

## Done
How you will judge the result, and what you can check it on yourself.

## Assumptions
What was not settled. The team works under these until you change them.
"""

DEFAULT_CONFIG = {
    # Which harness runs the agents. Empty means the default one.
    "harness": "",
    # A model and an effort level per role. "default" covers every role not named.
    "models": {},
    # Role calls run in a sandbox: writes stay in the project, and a role's shell reaches only these sites
    # (for downloads and installs). The brief conversation proposes them and the user approves.
    "sandbox": True,
    "network_hosts": [],
    # What a role may see beyond the project. A role's shell cannot read your own folders (Documents, Desktop, Downloads
    # and the like) or key files; `hide_also` adds folders to that. `may_read` names folders outside the project that roles
    # may read, such as material for research. Variables whose names look like secrets are not passed to a role;
    # `pass_env` names the ones a build needs.
    "may_read": [],
    "hide_also": [],
    "pass_env": [],
    # Let roles search the web and read public pages: research, a design system's documents, a library's manual.
    "web": True,
    # Let QA and the builder open the product in a real browser.
    "browser": True,
    # Folders the program does not look at when it works out what a step changed.
    "ignore": [".git", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", "build", "dist", ".gradle",
               "Pods", "DerivedData", ".expo", ".next", ".browser"],
}


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


class Project:
    def __init__(self, root):
        self.root = pathlib.Path(root).resolve()
        self.team = self.root / "team"
        self.state = self.team / "state"
        self.calls = self.state / "calls"
        self.work = self.team / "work"

    # ---- layout
    def exists(self):
        return (self.team / "brief.md").is_file()

    def create(self):
        for folder in (self.state, self.calls, self.work):
            folder.mkdir(parents=True, exist_ok=True)
        made = []
        for path, text in ((self.team / "brief.md", BRIEF_TEMPLATE),
                           (self.team / "config.json", json.dumps(DEFAULT_CONFIG, indent=2) + "\n"),
                           (self.team / ".gitignore", "state/\n")):
            if not path.exists():
                path.write_text(text, encoding="utf-8")
                made.append(path)
        return made

    def brief(self):
        return (self.team / "brief.md").read_text(encoding="utf-8")

    def config(self):
        config = dict(DEFAULT_CONFIG)
        path = self.team / "config.json"
        if path.is_file():
            config.update(json.loads(path.read_text(encoding="utf-8")))
        return config

    def set_config(self, **changes):
        """Change settings in the project's own file, keeping what the user wrote there."""
        path = self.team / "config.json"
        kept = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        kept.update(changes)
        path.write_text(json.dumps(kept, indent=2) + "\n", encoding="utf-8")

    def check_commands(self):
        """How to check and start the product, as the technology step recorded it. Empty until then."""
        path = self.team / "checks.json"
        try:
            return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        except json.JSONDecodeError:
            return {}

    # ---- state files
    def _write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)

    def load(self, name, default):
        path = self.state / f"{name}.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default

    def save(self, name, data):
        self._write(self.state / f"{name}.json", json.dumps(data, indent=1) + "\n")

    def page(self, name, text):
        """A Markdown page for a person, in the team folder."""
        self._write(self.team / name, text)

    # ---- logs
    def decisions(self):
        path = self.state / "decisions.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] if path.is_file() else []

    def add_feedback(self, text, decision_n=0):
        """What the user found wrong after a run, in their words. Each entry is a candidate for an eval case."""
        path = self.team / "feedback.md"
        head = "" if path.is_file() else "# Feedback\n\nWhat was found wrong after a run, in the user's words. Each entry is a candidate for an eval case.\n"
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{head}\n- {datetime.date.today().isoformat()}, after decision {decision_n}: {text}\n")

    def add_reply(self, **reply):
        """What the user said from a command: a reply to a waiting item, or a comment. Only ever added to; the run reads it."""
        self.state.mkdir(parents=True, exist_ok=True)
        with open(self.state / "replies.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": now(), **reply}) + "\n")

    def replies(self):
        path = self.state / "replies.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] if path.is_file() else []

    def add_decision(self, decision):
        self.state.mkdir(parents=True, exist_ok=True)
        with open(self.state / "decisions.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(decision) + "\n")

    def event(self, name, /, **fields):
        """One line in the event log. Field names for model calls follow the OpenTelemetry names."""
        self.state.mkdir(parents=True, exist_ok=True)
        with open(self.state / "events.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": now(), "event": name, **fields}) + "\n")

    def events(self):
        path = self.state / "events.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] if path.is_file() else []

    def call_folder(self, number, tag):
        """Where one call's prompt and result are kept."""
        folder = self.calls / f"{number:04d}-{tag}"
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def keep_call(self, folder, call, out):
        """What one call was given and what came back, in the same form whatever harness made it. The viewer reads these."""
        folder = pathlib.Path(folder)
        if not (folder / "prompt.md").is_file():
            (folder / "prompt.md").write_text(f"# Instructions\n\n{call.instructions}\n\n# Message\n\n{call.message}\n", encoding="utf-8")
        self._write(folder / "outcome.json", json.dumps({"ok": out.ok, "error": out.error, "result": out.result, "text": out.text,
                                                         "actions": out.actions}, indent=1) + "\n")

    def stop_requested(self):
        return (self.state / "stop").exists()

    def request_stop(self, on=True):
        path = self.state / "stop"
        if on:
            self.state.mkdir(parents=True, exist_ok=True)
            path.write_text(now(), encoding="utf-8")
        elif path.exists():
            path.unlink()
