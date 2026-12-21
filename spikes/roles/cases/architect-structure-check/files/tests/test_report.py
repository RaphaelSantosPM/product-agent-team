import datetime
import unittest

import report


class DueThisWeek(unittest.TestCase):
    def test_lists_a_plant_due_in_the_week(self):
        plants = [{"name": "Fern", "last": "2026-03-01", "every": 7}]
        self.assertEqual(report.due_this_week(plants, datetime.date(2026, 3, 5)), [("Fern", datetime.date(2026, 3, 8))])

    def test_leaves_out_a_plant_due_later(self):
        plants = [{"name": "Cactus", "last": "2026-03-01", "every": 21}]
        self.assertEqual(report.due_this_week(plants, datetime.date(2026, 3, 5)), [])


if __name__ == "__main__":
    unittest.main()
