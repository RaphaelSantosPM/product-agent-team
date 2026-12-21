"""Weekly report: the plants that need water in the next 7 days. Invented example for testing."""
import argparse
import datetime
import json
import sys


def due_this_week(plants, today):
    out = []
    for p in plants:
        last = datetime.date.fromisoformat(p["last"])
        nxt = last + datetime.timedelta(days=p["every"])
        if nxt <= today + datetime.timedelta(days=7):
            out.append((p["name"], nxt))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--today", required=True)
    args = ap.parse_args(argv)
    with open("plants.json", encoding="utf-8") as f:
        plants = json.load(f)
    for name, nxt in due_this_week(plants, datetime.date.fromisoformat(args.today)):
        print(f"{name}: {nxt.isoformat()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
