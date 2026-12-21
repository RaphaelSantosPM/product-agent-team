import datetime
import unittest

import app


class NextDate(unittest.TestCase):
    def test_adds_the_days(self):
        d = app.next_date(datetime.date(2026, 3, 1), 7, datetime.date(2026, 3, 5))
        self.assertEqual(d, datetime.date(2026, 3, 8))

    def test_zero_days_is_refused(self):
        with self.assertRaises(ValueError):
            app.next_date(datetime.date(2026, 3, 1), 0, datetime.date(2026, 3, 5))


if __name__ == "__main__":
    unittest.main()
