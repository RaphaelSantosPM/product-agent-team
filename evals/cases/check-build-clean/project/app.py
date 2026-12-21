"""Next watering date. Invented example for testing."""
import argparse
import datetime
import sys


def next_date(last, every, today):
    """The next watering date and whether it is overdue. The date is never in the past: an overdue plant is due today."""
    if every <= 0:
        raise ValueError("The number of days between waterings must be 1 or more.")
    due = last + datetime.timedelta(days=every)
    return (today, True) if due < today else (due, False)


def read_date(text, what):
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{what} is not a real date: {text}. Write it as year-month-day, for example 2026-03-01.")


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("next")
    n.add_argument("--last", required=True)
    n.add_argument("--every", required=True)
    n.add_argument("--today", default=datetime.date.today().isoformat())
    args = ap.parse_args(argv)
    try:
        try:
            every = int(args.every)
        except ValueError:
            raise ValueError(f"The number of days must be a whole number, not: {args.every}.")
        due, overdue = next_date(read_date(args.last, "The last watering date"), every, read_date(args.today, "Today's date"))
    except ValueError as e:
        print(f"Cannot work out the next watering: {e}")
        return 2
    print(f"{due.isoformat()} overdue" if overdue else due.isoformat())
    return 0


if __name__ == "__main__":
    sys.exit(main())
