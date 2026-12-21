#!/usr/bin/env python3
"""Start the stand-in program detached from whatever started it, or report on it.

  python3 launcher.py start  --dir <folder> [--duration 90]
  python3 launcher.py status --dir <folder>

`start` returns at once. The worker runs in its own session, so closing the terminal
or ending the client that started it does not send it a hang-up.
"""
import argparse
import os
import pathlib
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent


def start(args):
    d = pathlib.Path(args.dir).resolve()
    d.mkdir(parents=True, exist_ok=True)
    log = open(d / "worker.out", "ab")
    kwargs = dict(stdin=subprocess.DEVNULL, stdout=log, stderr=log, cwd=d)
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    p = subprocess.Popen(
        [sys.executable, str(HERE / "worker.py"), "--dir", str(d),
         "--duration", str(args.duration), "--call-at", args.call_at],
        **kwargs)
    print(f"started worker pid {p.pid} in {d}")


def status(args):
    d = pathlib.Path(args.dir).resolve()
    log = d / "heartbeat.log"
    if not log.exists():
        print("no heartbeat file: the worker never wrote")
        return
    lines = log.read_text(encoding="utf-8").splitlines()
    age = time.time() - log.stat().st_mtime
    pid = int((d / "pid").read_text()) if (d / "pid").exists() else None
    alive = False
    if pid:
        try:
            os.kill(pid, 0)
            alive = True
        except OSError:
            alive = False
    print(f"lines: {len(lines)} | last write {age:.0f}s ago | pid {pid} alive: {alive}")
    for line in lines:
        if "alive" not in line:
            print("  " + line)
    if lines:
        print("  last: " + lines[-1])


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start")
    s.add_argument("--dir", required=True)
    s.add_argument("--duration", type=int, default=90)
    s.add_argument("--call-at", default="15,60")
    t = sub.add_parser("status")
    t.add_argument("--dir", required=True)
    args = ap.parse_args()
    (start if args.cmd == "start" else status)(args)


if __name__ == "__main__":
    main()
