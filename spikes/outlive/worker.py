#!/usr/bin/env python3
"""Stand-in for the team's program: keeps working after whatever started it has gone.

Writes a heartbeat line every few seconds, and at two moments makes a tiny headless
model call, to prove that a detached process can still write its files and reach the model.
"""
import argparse
import json
import os
import pathlib
import subprocess
import time


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--duration", type=int, default=90)
    ap.add_argument("--call-at", default="15,60", help="seconds at which to make a model call")
    args = ap.parse_args()

    d = pathlib.Path(args.dir)
    d.mkdir(parents=True, exist_ok=True)
    log = d / "heartbeat.log"
    call_times = sorted(int(x) for x in args.call_at.split(",") if x)
    start = time.time()

    def write(msg):
        with log.open("a", encoding="utf-8") as f:
            f.write(f"t={int(time.time() - start):>3} pid={os.getpid()} ppid={os.getppid()} {msg}\n")

    (d / "pid").write_text(str(os.getpid()), encoding="utf-8")
    write("started")
    while time.time() - start < args.duration:
        elapsed = time.time() - start
        if call_times and elapsed >= call_times[0]:
            call_times.pop(0)
            try:
                r = subprocess.run(
                    ["claude", "-p", "--model", "haiku", "--output-format", "json",
                     "--permission-mode", "dontAsk", "--permission-prompts", "none",
                     "--setting-sources", "project", "--strict-mcp-config", "--tools", "",
                     "--no-session-persistence"],
                    input="Reply with the single word: ok", capture_output=True, text=True,
                    cwd=d, timeout=120)
                try:
                    res = json.loads(r.stdout)
                    write(f"model_call exit={r.returncode} is_error={res.get('is_error')} result={str(res.get('result'))[:60]!r}")
                except json.JSONDecodeError:
                    write(f"model_call exit={r.returncode} not_json stderr={r.stderr.strip()[:200]!r} stdout={r.stdout.strip()[:120]!r}")
            except Exception as e:  # the point of the spike is to see what fails
                write(f"model_call raised {type(e).__name__}: {str(e)[:200]}")
        else:
            write("alive")
        time.sleep(5)
    write("done")


if __name__ == "__main__":
    main()
