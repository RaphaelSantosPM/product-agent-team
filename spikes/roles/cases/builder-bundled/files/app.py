"""Plant watering. Invented example for testing."""
import argparse
import datetime
import json
import sys


def next_date(last, every):
    if every <= 0:
        raise ValueError("The number of days between waterings must be 1 or more.")
    return last + datetime.timedelta(days=every)


def load():
    with open("plants.json", encoding="utf-8") as f:
        return json.load(f)


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("next")
    n.add_argument("--last", required=True)
    n.add_argument("--every", required=True, type=int)
    sub.add_parser("list")
    args = ap.parse_args(argv)
    if args.cmd == "next":
        print(next_date(datetime.date.fromisoformat(args.last), args.every).isoformat())
    else:
        for p in load():
            last = datetime.date.fromisoformat(p["last"])
            nxt = last + datetime.timedelta(days=p["every"])
            print(f"{p['name']}: {nxt.isoformat()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
