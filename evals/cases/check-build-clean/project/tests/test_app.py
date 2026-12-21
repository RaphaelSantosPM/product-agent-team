import datetime
import io
import unittest
from contextlib import redirect_stdout

import app

D = datetime.date


def run(*argv):
    out = io.StringIO()
    with redirect_stdout(out):
        code = app.main(["next", *argv])
    return code, out.getvalue().strip()


class NextDate(unittest.TestCase):
    def test_adds_the_days(self):
        self.assertEqual(app.next_date(D(2026, 3, 1), 7, D(2026, 3, 5)), (D(2026, 3, 8), False))

    def test_a_past_date_becomes_today_and_overdue(self):
        self.assertEqual(app.next_date(D(2026, 3, 1), 7, D(2026, 4, 1)), (D(2026, 4, 1), True))
        self.assertEqual(run("--last", "2026-03-01", "--every", "7", "--today", "2026-04-01"), (0, "2026-04-01 overdue"))

    def test_due_today_is_not_overdue(self):
        self.assertEqual(run("--last", "2026-03-01", "--every", "7", "--today", "2026-03-08"), (0, "2026-03-08"))

    def test_zero_or_negative_days_show_no_date(self):
        for days in ("0", "-3"):
            code, said = run("--last", "2026-03-01", "--every", days, "--today", "2026-03-05")
            self.assertEqual(code, 2)
            self.assertIn("must be 1 or more", said)

    def test_a_date_that_does_not_exist_shows_no_date(self):
        code, said = run("--last", "2026-02-30", "--every", "7", "--today", "2026-03-05")
        self.assertEqual(code, 2)
        self.assertIn("not a real date", said)

    def test_days_that_are_not_a_number(self):
        code, said = run("--last", "2026-03-01", "--every", "seven", "--today", "2026-03-05")
        self.assertEqual(code, 2)
        self.assertIn("whole number", said)


if __name__ == "__main__":
    unittest.main()
