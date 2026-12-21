import unittest

from tests.helpers import project


class Store(unittest.TestCase):
    def test_state_round_trip_and_logs(self):
        p = project()
        self.assertTrue(p.exists())
        self.assertEqual(p.load("plan", {}), {})
        p.save("plan", {"S1": {"id": "S1"}})
        self.assertEqual(p.load("plan", {}), {"S1": {"id": "S1"}})
        p.add_decision({"summary": "one"})
        p.add_decision({"summary": "two"})
        self.assertEqual([d["summary"] for d in p.decisions()], ["one", "two"])
        p.event("call", cost_usd=0.1)
        self.assertEqual(p.events()[0]["event"], "call")
        self.assertTrue(p.call_folder(3, "S1-designer").name.startswith("0003-"))

    def test_state_stays_out_of_git_and_settings_have_defaults(self):
        p = project()
        self.assertEqual((p.team / ".gitignore").read_text(), "state/\n")
        self.assertTrue(p.config()["sandbox"])
        (p.team / "config.json").write_text('{"sandbox": false}')
        self.assertFalse(p.config()["sandbox"])
        self.assertIn("ignore", p.config())

    def test_stop_request(self):
        p = project()
        self.assertFalse(p.stop_requested())
        p.request_stop()
        self.assertTrue(p.stop_requested())
        p.request_stop(False)
        self.assertFalse(p.stop_requested())


if __name__ == "__main__":
    unittest.main()
