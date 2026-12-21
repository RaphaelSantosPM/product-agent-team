"""Next watering date. Invented example for testing."""
import argparse
import datetime
import sys


def next_date(last, every, today):
    if every <= 0:
        raise ValueError("The number of days between waterings must be 1 or more.")
    return last + datetime.timedelta(days=every)


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("next")
    n.add_argument("--last", required=True)
    n.add_argument("--every", required=True, type=int)
    n.add_argument("--today", default=datetime.date.today().isoformat())
    args = ap.parse_args(argv)
    try:
        last = datetime.date.fromisoformat(args.last)
        today = datetime.date.fromisoformat(args.today)
        print(next_date(last, args.every, today).isoformat())
    except ValueError as e:
        print(f"Cannot work out the date: {e}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
