"""The commands, as a user types them, on the example brief with stand-in agents."""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from tests.helpers import MADE

HOME = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = str(HOME / "examples" / "demo-script.json")


class Commands(unittest.TestCase):
    def setUp(self):
        self.root = pathlib.Path(tempfile.mkdtemp(prefix="team-test-")).resolve()
        MADE.append(self.root)

    def team(self, *words):
        env = dict(os.environ, PYTHONPATH=str(HOME))
        r = subprocess.run([sys.executable, "-m", "product_team", *words], cwd=self.root, env=env, capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    def test_from_an_empty_folder_to_a_finished_run(self):
        code, out = self.team("init")
        self.assertEqual(code, 0, out)
        self.assertIn("build your brief with", out)
        code, out = self.team("run", "--harness", "standin", "--script", SCRIPT)
        self.assertIn("still the empty template", out)
        shutil.copy(HOME / "examples" / "demo-brief.md", self.root / "team" / "brief.md")

        code, out = self.team("run", "--harness", "standin", "--script", SCRIPT)
        self.assertIn("The plan is ready and waits for your approval.", out)
        self.assertIn("| d1 | When a plant counts as due | designer | nobody | planned |", (self.root / "team" / "plan.md").read_text())
        self.assertIn("approve plan", out)

        self.team("approve", "plan")
        code, out = self.team("run", "--background", "--harness", "standin", "--script", SCRIPT)
        self.assertIn("Started in the background", out)
        deadline = time.time() + 60
        while time.time() < deadline and "Finished" not in self.team("status")[1]:
            time.sleep(0.5)
        code, out = self.team("status")
        self.assertIn("Finished: the PM agent judged the objectives met.", out)
        self.assertIn("Stories and deliverables: 4 accepted.", out)
        self.assertIn("by story or deliverable", out)
        self.assertIn("Waiting for you: 2 item(s)", out)
        self.assertIn("builder", out)

        log = (self.root / "team" / "state" / "run.log").read_text()
        self.assertIn("s1: round 1 failed check-command; back to the builder.", log)
        self.assertIn("s1: READY after 2 round(s).", log)
        self.assertIn("Accepted s2.", log)
        r = subprocess.run([sys.executable, "-m", "unittest", "-q"], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)  # the product the stand-in builder left passes its own tests

        code, out = self.team("answer", "Q1", "On", "the", "day", "itself.")
        self.assertIn("Q1 is answered", out)
        code, out = self.team("approve", "O1")
        self.assertIn("does not carry out the action itself", out)
        code, out = self.team("deny", "Z9")
        self.assertNotEqual(code, 0)
        queue = (self.root / "team" / "queue.md").read_text()
        self.assertIn("**O1** (approved", queue)
        self.assertIn("Your answer: On the day itself.", queue)

    def test_the_brief_is_built_one_turn_per_command(self):
        import json
        ask = {"question": "Which design system does the product use?", "why": "It decides the look.", "if_no_answer": "None."}
        script = self.root / "planner.json"
        script.write_text(json.dumps({"pm": [
            {"result": {"questions": [ask], "brief": "# Brief\n\n## Problem\nPlants die.\n", "ready": False}},
            {"result": {"questions": [], "brief": "# Brief\n\n## Problem\nPlants die.\n\n- Design system: none\n", "ready": True,
                        "reach": {"web": True, "sites": ["https://registry.example.org/some/path", "not a site"],
                                  "why": "The registry holds the design system's package."}}}]}))
        self.team("init")
        code, out = self.team("brief", "A page that tells me which plant to water.", "--harness", "standin", "--script", str(script))
        self.assertEqual(code, 0, out)
        self.assertIn("1. Which design system does the product use?", out)
        self.assertIn("If you skip it: None.", out)
        self.assertIn("Plants die.", (self.root / "team" / "brief.md").read_text())  # the brief so far is already on the page
        code, out = self.team("brief", "None, design your own.", "--harness", "standin", "--script", str(script))
        self.assertIn("The brief is in team/brief.md.", out)
        self.assertIn("Design system: none", (self.root / "team" / "brief.md").read_text())
        self.assertIn("Reading the web: yes. Sites to download and install from: registry.example.org. The registry holds", out)
        settings = json.loads((self.root / "team" / "config.json").read_text())
        self.assertEqual((settings["web"], settings["network_hosts"]), (True, ["registry.example.org"]))

    def test_a_command_outside_a_project_says_what_to_do(self):
        code, out = self.team("status")
        self.assertNotEqual(code, 0)
        self.assertIn("init", out)


if __name__ == "__main__":
    unittest.main()
