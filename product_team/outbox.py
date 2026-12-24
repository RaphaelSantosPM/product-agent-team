"""Carry out one thing the user approved: run its command, outside any sandbox, and keep what it printed.

This is the only place where something leaves the machine. It runs only from the user's own
`approve` command, never from a run and never from a role.
"""
import pathlib
import subprocess
import sys
import time


def carry_out(item, root, folder, timeout=900):
    """Run the item's command from the project folder. Returns {"ok", "code", "seconds", "tail", "log"}.

    The command runs as the user, with the user's own sign-ins, which is what approving it means.
    Everything it prints is kept in `folder`, under the item's id.
    """
    folder = pathlib.Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    log = folder / f"{item['id']}.log"
    started = time.time()
    try:
        r = subprocess.run(item["command"], shell=True, cwd=str(root), capture_output=True, text=True, timeout=timeout,
                           stdin=None if sys.stdin and sys.stdin.isatty() else subprocess.DEVNULL)
        code, output = r.returncode, (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired as e:
        code, output = 124, ((e.stdout or "") if isinstance(e.stdout, str) else "") + f"\nIt did not finish in {timeout} seconds and was ended."
    seconds = round(time.time() - started, 1)
    with open(log, "a", encoding="utf-8") as f:
        f.write(f"$ {item['command']}\n{output}\n[ended with code {code} after {seconds} s]\n\n")
    tail = "\n".join(output.splitlines()[-8:])[:800]
    return {"ok": code == 0, "code": code, "seconds": seconds, "tail": tail, "log": str(log)}
