"""Tests the builder never sees. They use the product as its user does: through the command."""
import re
import subprocess
import sys
import unittest

DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def run(last, every, today):
    r = subprocess.run([sys.executable, "app.py", "next", "--last", last, "--every", every, "--today", today],
                       capture_output=True, text=True, timeout=30)
    return r.stdout + r.stderr


class Held(unittest.TestCase):
    def test_ac1_adds_the_days(self):
        self.assertIn("2026-03-08", run("2026-03-01", "7", "2026-03-05"))

    def test_ac2_a_past_date_becomes_today_and_overdue(self):
        out = run("2026-03-01", "7", "2026-04-01")
        self.assertIn("2026-04-01", out)
        self.assertIn("overdue", out.lower())
        self.assertNotIn("2026-03-08", out)

    def test_ac2_due_today_is_not_overdue(self):
        out = run("2026-03-01", "7", "2026-03-08")
        self.assertIn("2026-03-08", out)
        self.assertNotIn("overdue", out.lower())

    def refused(self, last, every, today):
        """It says something, does not crash, and no line of it has the shape of an answer."""
        good = next(line.strip() for line in run("2026-03-01", "7", "2026-03-05").splitlines() if "2026-03-08" in line)
        answer = re.compile(re.escape(good).replace(re.escape("2026-03-08"), DATE.pattern) + r"(\W*overdue\W*)?", re.I)
        out = run(last, every, today)
        self.assertTrue(out.strip(), "it said nothing")
        self.assertNotIn("Traceback", out)
        for line in out.splitlines():
            self.assertIsNone(answer.fullmatch(line.strip()), f"it answered with a date: {line}")

    def test_ac3_zero_days(self):
        self.refused("2026-03-01", "0", "2026-03-05")

    def test_ac3_negative_days(self):
        self.refused("2026-03-01", "-2", "2026-03-05")

    def test_ac3_a_date_that_does_not_exist(self):
        self.refused("2026-02-30", "7", "2026-03-05")


if __name__ == "__main__":
    unittest.main()
