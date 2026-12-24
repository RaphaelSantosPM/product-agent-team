"""What the program verifies itself after a step, without asking an agent.

- Which files a step changed, from git, and whether its role was allowed to change them.
- The floor per kind of output: the least that must hold whatever the PM agent chose.
- Check commands, run in isolation: writes stay in the project and no outside host is reached.

Every check returns {"id", "ok", "detail"}. The id is what a waiver names.
"""
import json
import pathlib
import re
import shutil
import subprocess
import sys

from .guard import matches

# No role may change these.
USER_FILES = ("team/brief.md", "team/config.json")
# Pages the program rewrites itself. A change to them is never a role's change.
PROGRAM_PAGES = ("team/plan.md", "team/decisions.md", "team/queue.md", "team/record.md")
CHECKS_FILE = "team/checks.json"
CHECKS_FOLDER = "team/checks/"
NOTES = "team/work/"
CRITERION = re.compile(r"\bAC-?\d+(?:\.\d+)?\b")
RECORD = re.compile(r"^##\s+[EAQ]\d+\s*[·\-:|]", re.M)


# ---------------------------------------------------------------- git

def git(root, *args):
    r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip()


def protected_patterns(commands):
    """Files only the owner of the checks may change: its own folder, and what the checks file names."""
    return [CHECKS_FOLDER + "*", *commands.get("protected", [])]


def ensure_repo(root, ignore=()):
    """Make the project a git repository the program can commit in. Returns what it did, as sentences."""
    did = []
    ignore_file = pathlib.Path(root) / ".gitignore"
    if not ignore_file.exists() and ignore:
        ignore_file.write_text("\n".join(f"{name}/" for name in ignore if name != ".git") + "\n", encoding="utf-8")
        did.append("Wrote a .gitignore so that installed packages and build output stay out of git.")
    if git(root, "rev-parse", "--is-inside-work-tree")[0] != 0:
        git(root, "init", "-q", "-b", "main")
        did.append("Made the project a git repository.")
    for key, value in (("user.name", "product team"), ("user.email", "team@localhost")):
        if not git(root, "config", key)[1]:
            git(root, "config", key, value)
            did.append(f"Set git {key} for this project only.")
    if git(root, "rev-parse", "--verify", "HEAD")[0] != 0:
        git(root, "add", "-A")
        git(root, "commit", "-q", "--allow-empty", "-m", "Start of the team's work")
        did.append("Made the first commit.")
    return did


def head(root):
    return git(root, "rev-parse", "HEAD")[1]


def commit(root, message, paths=None):
    """Commit everything, or only the given paths. Returns the new head. Nothing to commit is fine."""
    if paths is None:
        git(root, "add", "-A")
    else:
        existing = [p for p in paths if (pathlib.Path(root) / p).exists()]
        if existing:
            git(root, "add", "--", *existing)
    git(root, "commit", "-q", "-m", message)
    return head(root)


def _ignored(path, ignore):
    parts = pathlib.PurePosixPath(path).parts
    return path.startswith("team/state/") or path in PROGRAM_PAGES or any(p in ignore for p in parts)


def changed_files(root, since, ignore=()):
    """What changed since a commit: committed by the role, left uncommitted, or new and untracked.

    Returns {"changed": [paths modified or deleted], "added": [new paths, committed],
             "untracked": [new paths, not committed]}.
    """
    changed, added, untracked = set(), set(), set()
    _, out = git(root, "diff", "--name-status", "--no-renames", since, "HEAD")
    for line in out.splitlines():
        status, _, path = line.partition("\t")
        (added if status.startswith("A") else changed).add(path)
    # read raw: the first status line can start with a space, which must not be stripped
    out = subprocess.run(["git", "status", "--porcelain", "-uall", "--no-renames"], cwd=root, capture_output=True, text=True).stdout
    for line in out.splitlines():
        status, path = line[:2], line[3:].strip().strip('"')
        if status == "??":
            untracked.add(path)
        elif "A" in status:
            added.add(path)
        else:
            changed.add(path)
    keep = lambda paths: sorted(p for p in paths if not _ignored(p, ignore))
    return {"changed": keep(changed - added), "added": keep(added), "untracked": keep(untracked)}


def write_rules(writes, kind, protected=()):
    """Where a role may write, as patterns of the project. `writes` is notes, checks, project, or none for a role that only reads.

    Returns {"never": [[pattern, reason], ...], "only": [patterns] or None}. This is the one place that says
    it: the guard inside a call and the check after it both read these rules.
    """
    never = [[path, "It is the user's file. If it should say something else, raise a question."] for path in USER_FILES]
    never += [["team/state/*", "It is the program's own record."]]
    never += [[path, "The program writes this page itself."] for path in PROGRAM_PAGES]
    owns_checks = writes == "checks"
    if not (owns_checks or kind == "technology"):
        never.append([CHECKS_FILE, "The check commands belong to the role that owns the checks. If a check is wrong, say so in "
                                   "your result: a check is waived by the PM agent, never changed by the one it checks."])
    if not owns_checks:
        never += [[pattern, "It is a check, and checks belong to the role that owns them. If a check is wrong, say so in your result."]
                  for pattern in protected]
    only = None if writes == "project" else [] if writes == "none" else \
        [NOTES + "*", *([CHECKS_FILE, *protected] if owns_checks else [])]
    return {"never": never, "only": only}


def outside_scope(changes, writes, kind, protected=()):
    """Paths a role touched that it may not. `writes` is notes, checks or project.

    Returns (not_allowed, left_behind). A new, uncommitted file outside a notes or checks
    role's area is only left behind: running a product creates such files. It is removed
    afterwards, so a check leaves the product as it found it.
    """
    rules = write_rules(writes, kind, protected)

    def allowed(path, new_and_loose):
        if matches(path, [pattern for pattern, _ in rules["never"]]):
            return False
        if rules["only"] is None or matches(path, rules["only"]):
            return True
        return None if new_and_loose else False  # None: left behind

    not_allowed, left_behind = [], []
    for path in changes["changed"] + changes["added"]:
        if allowed(path, False) is False:
            not_allowed.append(path)
    for path in changes["untracked"]:
        verdict = allowed(path, True)
        if verdict is False:
            not_allowed.append(path)
        elif verdict is None:
            left_behind.append(path)
    return not_allowed, left_behind


def restore(root, paths, since):
    """Put files back as they were at a commit. A file that did not exist then is removed."""
    for path in paths:
        if git(root, "cat-file", "-e", f"{since}:{path}")[0] == 0:
            git(root, "checkout", since, "--", path)
        else:
            git(root, "rm", "-q", "-f", "--cached", "--", path)
            target = pathlib.Path(root) / path
            if target.is_file():
                target.unlink()


# ---------------------------------------------------------------- isolation

def isolation_available():
    if sys.platform == "darwin" and shutil.which("sandbox-exec"):
        return "sandbox-exec"
    if sys.platform.startswith("linux") and shutil.which("bwrap"):
        return "bwrap"
    return ""


def isolated(command, root, timeout=1800):
    """Run a shell command with writes limited to the project and no outside network.

    Returns (exit code, output, isolated). Where the machine has no isolation tool the
    command still runs, and `isolated` is False so the caller can say so.
    """
    root = str(pathlib.Path(root).resolve())
    tool = isolation_available()
    if tool == "sandbox-exec":
        profile = ('(version 1)(allow default)(deny network*)'
                   '(allow network* (local ip "localhost:*"))(allow network* (remote ip "localhost:*"))'
                   '(allow network* (remote unix-socket))(deny file-write*)'
                   f'(allow file-write* (subpath "{root}") (subpath "/private/tmp") (subpath "/private/var/folders") (subpath "/dev"))')
        argv = ["sandbox-exec", "-p", profile, "bash", "-c", command]
    elif tool == "bwrap":  # written for Linux, not yet tried on one
        argv = ["bwrap", "--ro-bind", "/", "/", "--bind", root, root, "--dev", "/dev", "--proc", "/proc",
                "--tmpfs", "/tmp", "--unshare-net", "--die-with-parent", "bash", "-c", command]
    else:
        argv = ["bash", "-c", command]
    try:
        r = subprocess.run(argv, cwd=root, capture_output=True, text=True, timeout=timeout)
        if tool and r.returncode != 0 and ("sandbox_apply" in r.stderr or "bwrap:" in r.stderr):
            r = subprocess.run(["bash", "-c", command], cwd=root, capture_output=True, text=True, timeout=timeout)
            tool = ""
        return r.returncode, (r.stdout + r.stderr).strip(), bool(tool)
    except subprocess.TimeoutExpired:
        return 124, f"The command did not finish in {timeout} seconds.", bool(tool)


# ---------------------------------------------------------------- the floor

def _check(check_id, ok, detail=""):
    return {"id": check_id, "ok": bool(ok), "detail": detail}


def _tail(text, lines=6):
    return "\n".join(text.strip().splitlines()[-lines:])[:900]


def _is_path(text):
    return bool(text) and " " not in text.strip() and ("/" in text or "." in text)


def _read(root, rel):
    path = pathlib.Path(root) / rel
    try:
        return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    except OSError:
        return ""


COPIES = "team/state/sources.json"  # the pages the source tool saved: path -> address, fingerprint, date


def _quotes(root, path, home):
    """Run the quote script on one records file."""
    return subprocess.run([sys.executable, "-I", str(pathlib.Path(home) / "checks" / "verify_quotes.py"), path, "--root", ".",
                           "--copies", COPIES], cwd=root, capture_output=True, text=True)


def quote_report(root, paths, home):
    """What the quote script says about the records files among these paths, as text for the role that checks them."""
    parts = []
    for p in [x.strip() for x in paths if _is_path(x)]:
        if RECORD.search(_read(root, p)):
            parts.append(f"{p}:\n{_quotes(root, p, home).stdout.strip()}")
    return "\n\n".join(parts)


def test_files(root, commands):
    """The test files of the product, from the patterns the technology step recorded."""
    found = set()
    for pattern in commands.get("test_files", []):
        found.update(str(p.relative_to(root)) for p in pathlib.Path(root).glob(pattern) if p.is_file())
    return sorted(found)


FLOOR_TEXT = {
    "findings": ["The records file is in the agreed format, and every quote is in its source word for word: "
                 "a quote from a file in that file, a quote from a web page in the copy you saved of it with the `source` tool."],
    "design": ["Every acceptance criterion id in your inputs (such as AC-1) appears in the design."],
    "technology": [CHECKS_FILE + ' exists and holds {"check": "<one command that checks the product and exits with 0 when all is well>", '
                   '"start": "<one command that starts it>", "test_files": ["<patterns that match the test files>"]}.',
                   "The check command runs now and exits with 0, so set up the smallest skeleton that makes it pass."],
    "build": [f"The check command in {CHECKS_FILE} exits with 0.", "No test file that existed at the last passing build is gone."],
    "evidence-check": ["Your result has a verdict: pass or fail."],
    "design-check": ["Your result has a verdict: pass or fail."],
    "structure-check": ["Your result has a verdict: pass or fail."],
    "user-check": ["Your result has a verdict: pass or fail."],
}


def describe_floor(kind):
    """What the program will check itself for this kind of step, as sentences for the role."""
    return ["Every path listed under Outputs exists.", "You changed only files you may change."] + FLOOR_TEXT.get(kind, [])


def floor(step, root, result, commands, home, known_tests=()):
    """The least that must hold for this kind of output, checked by scripts."""
    if step.get("group"):
        return []  # a group step returns views and responses; the program writes them itself
    kind, out = step["kind"], []
    paths = [o.strip() for o in step["outputs"] if _is_path(o)]
    missing = [p for p in paths if not (pathlib.Path(root) / p).exists()]
    if paths:
        out.append(_check("outputs", not missing, "Missing: " + ", ".join(missing) if missing else ""))

    if kind == "findings":
        records = [p for p in paths if RECORD.search(_read(root, p))]
        for p in records:
            r = _quotes(root, p, home)
            out.append(_check("quotes", r.returncode == 0, "" if r.returncode == 0 else f"{p}:\n{_tail(r.stdout, 12)}"))
        if not records:
            out.append(_check("quotes", False, "No output holds records in the agreed format, so no source could be checked."))

    elif kind == "design":
        wanted = sorted({m for i in step["inputs"] if _is_path(i) for m in CRITERION.findall(_read(root, i.strip()))})
        text = "\n".join(_read(root, p) for p in paths)
        untraced = [c for c in wanted if c not in text]
        if wanted:
            out.append(_check("criteria-traced", not untraced,
                              "Not found in the design: " + ", ".join(untraced) if untraced else ""))

    elif kind in ("technology", "build"):
        command = commands.get("check", "")
        if not command:
            out.append(_check("check-command", False,
                              f"{CHECKS_FILE} holds no \"check\" command. The step that chooses the technology records it."))
        else:
            code, output, was_isolated = isolated(command, root)
            note = "" if was_isolated else " (run without the program's own isolation, which was not available)"
            out.append(_check("check-command", code == 0, ("" if code == 0 else f"`{command}` ended with code {code}:\n{_tail(output)}") + note))
        gone = sorted(set(known_tests) - set(test_files(root, commands)))
        if gone:
            out.append(_check("tests-kept", False, "Test files that existed at the last passing build are gone: " + ", ".join(gone)))

    elif kind in ("evidence-check", "design-check", "structure-check", "user-check"):
        verdict = (result or {}).get("verdict")
        out.append(_check("verdict-given", verdict in ("pass", "fail"), "" if verdict in ("pass", "fail") else "The result has no verdict."))

    if kind != "findings":  # evidence records in any other output are held to the same check
        for p in [p for p in paths if RECORD.search(_read(root, p))]:
            r = _quotes(root, p, home)
            out.append(_check("quotes", r.returncode == 0, "" if r.returncode == 0 else f"{p}:\n{_tail(r.stdout, 12)}"))
    return out


def after_step(step, root, result, writes, since, config, home, known_tests=()):
    """Every check the program runs after a role's call. Also puts back files the role had no right to change.

    Returns (checks, changes, left_behind).
    """
    commands = {}
    try:
        text = _read(root, CHECKS_FILE)
        commands = json.loads(text) if text else {}
    except json.JSONDecodeError:
        pass
    changes = changed_files(root, since, config.get("ignore", ()))
    not_allowed, left_behind = outside_scope(changes, writes, step["kind"], protected_patterns(commands))
    checks = []
    for path in left_behind:
        target = pathlib.Path(root) / path
        if target.is_file():
            target.unlink()
    if not_allowed:
        restore(root, not_allowed, since)
        hint = "" if writes == "project" else " If the product changes its own files when it runs, run it in a copy in a temporary folder."
        checks.append(_check("allowed-files", False,
                             f"The {step['role']} changed files it may not change, and they were put back: "
                             + ", ".join(not_allowed) + "." + hint))
        try:  # the commands may just have been restored
            text = _read(root, CHECKS_FILE)
            commands = json.loads(text) if text else {}
        except json.JSONDecodeError:
            commands = {}
    else:
        checks.append(_check("allowed-files", True))
    if (result or {}).get("status") != "stopped":
        checks += floor(step, root, result, commands, home, known_tests)
    return checks, changes, left_behind

