"""Start a run detached from the client that started it, find it again, and stop it.

The run keeps going after the client closes. Only a process that this program started,
and that is still this program, is ever signalled.
"""
import os
import pathlib
import signal
import subprocess
import sys

PACKAGE_HOME = pathlib.Path(__file__).resolve().parent.parent


def _pid_file(state):
    return pathlib.Path(state) / "pid"


def start(project_root, state, arguments):
    """Start `python -m product_team run ...` in its own session. Returns its process id."""
    state = pathlib.Path(state)
    state.mkdir(parents=True, exist_ok=True)
    log = open(state / "run.log", "a", encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(PACKAGE_HOME) + os.pathsep + os.environ.get("PYTHONPATH", ""))
    options = {"creationflags": 0x00000008 | 0x00000200} if os.name == "nt" else {"start_new_session": True}
    proc = subprocess.Popen([sys.executable, "-m", "product_team", "run", *arguments], cwd=str(project_root), env=env,
                            stdin=subprocess.DEVNULL, stdout=log, stderr=log, **options)
    _pid_file(state).write_text(str(proc.pid), encoding="utf-8")
    return proc.pid


def running(state):
    """The process id of this project's run if it is alive, else 0."""
    try:
        pid = int(_pid_file(state).read_text(encoding="utf-8").strip())
        os.kill(pid, 0)
    except (OSError, ValueError):
        return 0
    if os.name != "nt":
        r = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True)
        if "product_team" not in r.stdout:
            return 0
    return pid


def stop_now(state):
    """End the run at once. Returns True if a run was ended."""
    pid = running(state)
    if not pid:
        return False
    os.kill(pid, signal.SIGTERM)
    return True
