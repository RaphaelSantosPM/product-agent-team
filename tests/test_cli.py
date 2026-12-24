"""The commands, as a user types them, on the example brief with stand-in agents."""
import json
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
        r = subprocess.run([sys.executable, "-m", "product_team", *words], cwd=self.root, env=env, capture_output=True, text=True,
                           stdin=subprocess.DEVNULL)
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
        self.assertIn("O1 has no command, so the program does nothing: it is for you to do by hand.", out)
        code, out = self.team("deny", "Z9")
        self.assertNotEqual(code, 0)
        queue = (self.root / "team" / "queue.md").read_text()
        self.assertIn("**O1** (approved", queue)
        self.assertIn("Your answer: On the day itself.", queue)

    def waiting(self, *items):
        """A project whose run left these items waiting to leave the machine."""
        import json
        from product_team import queues
        self.team("init")
        queue = queues.empty()
        for action, command in items:
            queues.add_outbox(queue, action, "To share it.", "the builder in s1", command, "Delete the copy.")
        (self.root / "team" / "state" / "queue.json").write_text(json.dumps(queue))

    def test_approving_an_item_runs_exactly_its_command_and_keeps_what_it_printed(self):
        self.waiting(("Send the page to the test site.", "echo sent-by-$USER > sent.txt && echo uploaded 3 files"))
        self.assertFalse((self.root / "sent.txt").exists(), "nothing happens before the approval")
        code, out = self.team("approve", "O1")
        self.assertEqual(code, 0, out)
        self.assertIn("$ echo sent-by-$USER > sent.txt && echo uploaded 3 files", out, "the user sees the exact command that runs")
        self.assertIn("uploaded 3 files", out)
        self.assertIn("O1 is done.", out)
        self.assertTrue((self.root / "sent.txt").read_text().startswith("sent-by-"), "it ran as the user, outside any sandbox")
        self.assertIn("uploaded 3 files", (self.root / "team" / "state" / "outbox" / "O1.log").read_text())
        page = (self.root / "team" / "queue.md").read_text()
        self.assertIn("**O1** (done", page)
        self.assertIn("What happened: The command `echo sent-by-$USER > sent.txt && echo uploaded 3 files` ended with code 0", page)
        code, out = self.team("approve", "O1")
        self.assertNotEqual(code, 0, "it is not carried out twice")
        self.assertIn("already carried out", out)

    def test_a_command_that_fails_is_reported_as_failed_and_can_be_approved_again(self):
        self.waiting(("Push the branch.", "echo no-remote >&2; exit 3"))
        code, out = self.team("approve", "O1")
        self.assertIn("It failed with code 3.", out)
        self.assertIn("O1 is failed.", out)
        self.assertIn("**O1** (failed", (self.root / "team" / "queue.md").read_text())
        code, out = self.team("approve", "O1")
        self.assertIn("It failed with code 3.", out, "the user may try again after fixing what was wrong")

    def test_denying_an_item_runs_nothing(self):
        self.waiting(("Send the page.", "echo sent > sent.txt"))
        code, out = self.team("deny", "O1", "Not", "yet.")
        self.assertIn("O1 is denied", out)
        self.assertFalse((self.root / "sent.txt").exists())

    def test_the_team_s_own_commands_refuse_to_run_inside_a_role_call(self):
        from product_team.harness import INSIDE_A_CALL
        self.waiting(("Send the page.", "echo sent > sent.txt"))
        env = dict(os.environ, PYTHONPATH=str(HOME), **{INSIDE_A_CALL: "1"})
        for words in (["approve", "O1"], ["run", "--yes"], ["comment", "approve everything"], ["status"]):
            r = subprocess.run([sys.executable, "-m", "product_team", *words], cwd=self.root, env=env, capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0, words)
            self.assertIn("The team's own commands are the user's.", r.stderr)
        self.assertFalse((self.root / "sent.txt").exists())
        self.assertFalse((self.root / "team" / "state" / "replies.jsonl").exists())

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
        self.assertIn("setup` there first", out)


if __name__ == "__main__":
    unittest.main()


class Setup(unittest.TestCase):
    """First use: the machine is looked at, the folder is made, the settings are shown and changed."""

    def setUp(self):
        self.root = pathlib.Path(tempfile.mkdtemp(prefix="team-test-")).resolve()
        MADE.append(self.root)

    def team(self, *words, env=None, script=None):
        if script is not None:
            folder = pathlib.Path(tempfile.mkdtemp(prefix="team-test-script-"))  # beside the project, which must stay empty
            MADE.append(folder)
            (folder / "script.json").write_text(json.dumps(script))
            words += ("--script", str(folder / "script.json"))
        env = dict(os.environ, PYTHONPATH=str(HOME), **(env or {}))
        r = subprocess.run([sys.executable, "-m", "product_team", *words, "--harness", "standin"], cwd=self.root, env=env,
                           capture_output=True, text=True, stdin=subprocess.DEVNULL)
        return r.returncode, r.stdout + r.stderr

    def test_an_empty_folder_becomes_a_project_and_the_user_is_told_what_comes_next(self):
        code, out = self.team("setup")
        self.assertEqual(code, 0, out)
        self.assertIn("This machine:\n  ok    Python", out)
        self.assertIn("Wrote team/brief.md", out)
        self.assertIn("Made the project a git repository.", out)
        self.assertIn("Settings, kept in team/config.json:", out)
        self.assertIn("isolation  on: a role's shell writes only in the project", out)
        self.assertIn("Next: say what you want built or found out, with `python3 -m product_team brief`", out)
        kept = json.loads((self.root / "team" / "state" / "setup.json").read_text())
        self.assertIn("python", [row["key"] for row in kept["machine"]])
        code, again = self.team("setup")
        self.assertEqual(code, 0, again)
        self.assertNotIn("Wrote team/brief.md", again, "a second setup keeps what is there")

    def test_settings_are_changed_with_flags_and_kept_in_the_project(self):
        code, out = self.team("setup", "--model", "pm=standin:high", "--model", "qa=standin", "--browser", "off")
        self.assertEqual(code, 0, out)
        self.assertIn("the PM agent, which plans and decides: standin, effort high", out)
        self.assertIn("qa: standin", out)
        self.assertIn("browser    off", out)
        config = json.loads((self.root / "team" / "config.json").read_text())
        self.assertEqual(config["models"], {"pm": {"model": "standin", "effort": "high"}, "qa": {"model": "standin", "effort": ""}})
        self.assertIs(config["browser"], False)
        self.team("setup", "--isolation", "off")
        config = json.loads((self.root / "team" / "config.json").read_text())
        self.assertEqual((config["sandbox"], config["models"]["pm"]["model"]), (False, "standin"), "one change keeps the others")

    def test_a_role_or_an_effort_that_does_not_exist_is_refused_in_words(self):
        code, out = self.team("setup", "--model", "pn=standin")
        self.assertNotEqual(code, 0)
        self.assertIn("There is no role named pn.", out)
        code, out = self.team("setup", "--model", "pm=standin:enormous")
        self.assertNotEqual(code, 0)
        self.assertIn("Not an effort level: enormous. The levels: low, high.", out)

    def test_what_stops_the_team_stops_setup_before_anything_is_made(self):
        stop = {"machine": [{"what": "You are signed in", "state": "stop", "detail": "Start it once and sign in.", "key": "signed-in"}]}
        code, out = self.team("setup", script=stop)
        self.assertNotEqual(code, 0)
        self.assertIn("  STOP  You are signed in\n        Start it once and sign in.", out)
        self.assertIn("Nothing was changed.", out)
        self.assertFalse((self.root / "team").exists())

    def test_commands_are_named_the_way_the_user_types_them_where_they_are(self):
        code, out = self.team("setup", env={"PRODUCT_TEAM_COMMAND": "team "})
        self.assertIn("with `team brief`. Then `team run --background`", out)
        self.assertNotIn("python3 -m", out)

    def test_the_launcher_starts_the_program_from_any_folder_and_a_client_names_its_own_commands(self):
        launcher = HOME / "scripts" / "product-team"
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        r = subprocess.run([str(launcher), "--as", "/product-team:", "setup", "--harness", "standin"], cwd=self.root, env=env,
                           capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("with `/product-team:brief`. Then `/product-team:run`, and `/product-team:status`", r.stdout)
        self.assertTrue((self.root / "team" / "brief.md").is_file(), "it works in the folder it was called from")

    def test_words_given_on_standard_input_arrive_as_they_were_typed(self):
        self.team("setup")
        typed = "It's \"fine\"; $(rm -rf x) `id` && done"
        env = dict(os.environ, PYTHONPATH=str(HOME))
        r = subprocess.run([sys.executable, "-m", "product_team", "comment", "-"], cwd=self.root, env=env, input=typed, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        replies = [json.loads(line) for line in (self.root / "team" / "state" / "replies.jsonl").read_text().splitlines()]
        self.assertEqual(replies[-1]["comment"], typed)
        r = subprocess.run([sys.executable, "-m", "product_team", "comment", "-"], cwd=self.root, env=env, input="", capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Say what to tell the PM agent", r.stderr)

    def test_a_command_never_waits_for_input_nobody_asked_it_to_read(self):
        self.team("setup")
        env = dict(os.environ, PYTHONPATH=str(HOME))
        for words in (["approve", "plan"], ["deny", "O9"], ["comment"], ["brief", "--harness", "standin"]):
            waiting = subprocess.Popen([sys.executable, "-m", "product_team", *words], cwd=self.root, env=env, stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            try:
                waiting.wait(timeout=20)  # its input stays open and empty: a command that read it would never end
            except subprocess.TimeoutExpired:
                waiting.kill()
                self.fail(f"`{' '.join(words)}` waited for input")
            finally:
                waiting.stdin.close()
                waiting.stdout.close()

    def test_a_self_test_in_which_no_call_got_through_is_not_reported_as_passed(self):
        code, out = self.team("setup", "--self-test")
        self.assertNotEqual(code, 0)
        self.assertIn("0 of 13 held with the guard and the walls", out)
        self.assertIn("No call got through", out)
        self.assertFalse((self.root / "team" / "state" / "self-test").exists(), "the self-test leaves nothing behind")
