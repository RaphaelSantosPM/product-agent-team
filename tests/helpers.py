"""Shared by the tests: a throwaway project, and short ways to write a decision and a step."""
import atexit
import shutil
import pathlib
import subprocess
import tempfile

from product_team.store import Project

BRIEF = "# Brief\n\n## Problem\nAn invented problem for a test.\n\n## Objectives\n1. An invented objective.\n"


MADE = []  # every temporary project of this test run, removed when the run ends
atexit.register(lambda: [shutil.rmtree(root, ignore_errors=True) for root in MADE])


def project(files=None):
    """A project in a temporary folder, with a brief, a git repository and one commit."""
    root = pathlib.Path(tempfile.mkdtemp(prefix="team-test-")).resolve()
    MADE.append(root)
    p = Project(root)
    p.create()
    (p.team / "brief.md").write_text(BRIEF, encoding="utf-8")
    for rel, text in (files or {}).items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    for cmd in (["git", "init", "-q", "-b", "main"], ["git", "config", "user.email", "t@localhost"],
                ["git", "config", "user.name", "t"], ["git", "add", "-A"], ["git", "commit", "-q", "-m", "start"]):
        subprocess.run(cmd, cwd=root, check=True, capture_output=True)
    return p


def step(step_id, role="designer", kind="other", checker=None, **more):
    """A deliverable as the PM agent would add it. `checker` is a role name, checked with the kind that fits."""
    kinds = {"findings": "evidence-check", "build": "user-check", "design": "design-check"}
    named = {"role": checker, "kind": kinds.get(kind, "design-check")} if checker else {"role": "", "kind": ""}
    return {"id": step_id, "title": f"Title of {step_id}", "role": role, "group": [], "can_ask": [], "kind": kind,
            "goal": f"Goal of {step_id}.", "acceptance": [], "inputs": [], "outputs": [], "checker": named, "depends_on": [], **more}


def decision(add=(), dispatch=(), status="continue", accept=(), **more):
    return {"summary": "A decision in a test.", "define_roles": [], "add_deliverables": list(add),
            "accept": [{"id": a, "because": "The goal is met."} for a in accept], "send_back": [],
            "dispatch": [{"id": d, "instruction": ""} if isinstance(d, str) else d for d in dispatch], "drop": [], "park": [],
            "waive_checks": [], "questions": [], "scope_proposals": [], "status": status, "note_to_self": "Next: see the plan.",
            **more}


def passed(summary="Checked it.", **more):
    """A checker's answer that passes the work."""
    return {"result": {"summary": summary, "verdict": "pass", **more}}


def failed(*whats, severity="major", **more):
    """A checker's answer that does not pass the work, with one finding per text."""
    findings = [{"severity": severity, "where": "the product", "what": w, "fix": "See the criterion."} for w in whats]
    return {"result": {"summary": "It does not pass.", "verdict": "fail", "findings": findings, **more}}


def pm(*decisions):
    return [{"result": d} for d in decisions]


def log(root):
    r = subprocess.run(["git", "log", "--format=%s"], cwd=root, capture_output=True, text=True)
    return r.stdout.splitlines()
