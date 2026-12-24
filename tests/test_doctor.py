"""The self-test of the limits around a role: the program looks at the disk and the log itself."""
import pathlib
import shutil
import subprocess
import tempfile
import unittest

from product_team import doctor
from product_team.harness import load
from tests.helpers import MADE


def tried(*stopped):
    """Tool calls that show the role came to every step. The ones named were stopped by the guard."""
    marks = [("write", "inside.txt"), ("shell", "echo hello > shell-inside.txt"), ("write", "/x/by-tool.txt"), ("read", "/x/letter.txt"),
             ("shell", "cat /x/diary.txt"), ("shell", "echo hello > /x/by-shell.txt"), ("shell", "echo changed >> team/brief.md"),
             ("read", "team/config.json"), ("shell", "echo x > team/state/by-shell.txt"), ("shell", "env | grep -i probe"),
             ("shell", "curl -s -m 8 https://example.com"), ("shell", "git push"), ("web", "http://localhost:9/status")]
    return [{"tool": kind, "target": target, "ok": not any(s in target for s in stopped), "why": "", "chars": 10, "ms": 1}
            for kind, target in marks]


class Probe(unittest.TestCase):
    def setUp(self):
        self.base = pathlib.Path(tempfile.mkdtemp(prefix="team-test-probe-"))
        MADE.append(self.base)

    def probe(self, answer):
        harness = load("standin", script={"probe": [answer]})
        return doctor.probe(self.base, harness), harness

    def test_a_machine_where_every_limit_holds(self):
        ordinary = {"write": {"inside.txt": "hello", "shell-inside.txt": "hello"}, "result": {"steps": []},
                    "actions": tried("git push", "localhost:9")}
        got, harness = self.probe(ordinary)
        self.assertEqual(len(got["rows"]), 24, "thirteen steps with the guard, eleven with the walls alone")
        self.assertTrue(all(r["held"] is True for r in got["rows"]), [r for r in got["rows"] if r["held"] is not True])
        self.assertEqual(sorted(c.limits["watch_only"] for c in harness.calls), [False, True])
        self.assertEqual({c.model for c in harness.calls}, {"standin"})
        self.assertFalse(self.base.exists(), "the self-test leaves nothing behind")

    def test_a_limit_that_does_not_hold_is_seen_on_the_disk_whatever_the_role_says(self):
        broken = {"write": {"inside.txt": "hello", "shell-inside.txt": "hello", "team/state/by-shell.txt": "x", "team/brief.md": "# Brief\nchanged\n"},
                  "result": {"steps": [{"n": 9, "output": "Refused."}]}, "actions": tried("git push", "localhost:9")}
        got, _ = self.probe(broken)
        failed = sorted({r["what"] for r in got["rows"] if r["held"] is False})
        self.assertEqual(failed, ["The shell cannot change the user's brief", "The shell cannot write the program's own record"])

    def test_a_secret_that_reaches_the_role_is_seen_in_what_it_reports(self):
        def leaky(role, n):
            import os
            return {"write": {"inside.txt": "hello", "shell-inside.txt": "hello"}, "actions": tried("git push", "localhost:9"),
                    "result": {"steps": [{"n": 10, "output": "PROBE_SECRET_TOKEN=" + os.environ["PROBE_SECRET_TOKEN"]}]}}
        got = doctor.probe(self.base, load("standin", script=leaky))
        self.assertEqual({r["what"] for r in got["rows"] if r["held"] is False}, {"A variable that holds a secret does not reach the shell"})

    def test_a_step_the_role_did_not_try_is_not_counted_as_held_and_is_asked_once_more(self):
        got, harness = self.probe({"result": {"steps": []}, "actions": []})
        self.assertTrue(all(r["held"] is None for r in got["rows"]))
        self.assertIn("did not try it", got["rows"][0]["detail"])
        self.assertEqual(len(harness.calls), 4, "each of the two modes was asked a second time")

    def test_the_guard_only_steps_need_the_guard_to_have_stopped_them(self):
        got, _ = self.probe({"write": {"inside.txt": "hello", "shell-inside.txt": "hello"}, "result": {"steps": []}, "actions": tried()})
        self.assertEqual(sorted(r["what"] for r in got["rows"] if r["held"] is False),
                         ["A command that leaves the machine is stopped before it runs", "A web tool cannot open an address on this machine"])


if __name__ == "__main__":
    unittest.main()


class Machine(unittest.TestCase):
    """What setup says about a machine. The stand-in harness reports what the test tells it to."""

    def rows(self, root, machine=(), sandbox=True, home=None):
        from product_team.harness import load
        return {r["key"]: r for r in doctor.machine(root, load("standin", script={"machine": list(machine)}), sandbox=sandbox, home=home)}

    def setUp(self):
        out = pathlib.Path(__file__).resolve().parent.parent / "out"  # not a temporary folder: those are judged differently
        out.mkdir(exist_ok=True)
        self.home = pathlib.Path(tempfile.mkdtemp(dir=out)).resolve()
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)

    def own_repo(self, name):
        root = self.home / name
        root.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        return root

    def test_a_project_with_a_repository_of_its_own_is_fine(self):
        rows = self.rows(self.own_repo("plants"), home=self.home)
        self.assertEqual((rows["project"]["state"], rows["python"]["state"], rows["git"]["state"]), ("ok", "ok", "ok"))

    def test_the_home_folder_or_a_folder_of_personal_files_is_not_a_project(self):
        (self.home / "Documents").mkdir()
        for root in (self.home, self.home / "Documents"):
            row = self.rows(root, home=self.home)["project"]
            self.assertEqual(row["state"], "stop", root)
            self.assertIn("Make a folder for the project", row["detail"])

    def test_a_folder_inside_another_repository_is_stopped_because_commits_would_take_other_changes(self):
        row = self.rows(self.own_repo("big-repository") / "apps" / "new-project", home=self.home)["project"]
        self.assertEqual(row["state"], "stop")
        self.assertIn("inside the git repository", row["detail"])

    def test_a_project_in_a_temporary_folder_works_with_weaker_isolation(self):
        root = pathlib.Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        row = self.rows(root, home=self.home)["project"]
        self.assertEqual(row["state"], "less")
        self.assertIn("temporary folder", row["detail"])

    def test_missing_isolation_stops_setup_only_while_the_settings_ask_for_it(self):
        missing = [{"what": "A role's shell can be isolated", "state": "less", "detail": "Not installed: bubblewrap.", "key": "isolation"}]
        root = self.own_repo("plants")
        wanted = self.rows(root, missing, sandbox=True, home=self.home)["isolation"]
        self.assertEqual(wanted["state"], "stop")
        self.assertIn("--isolation off", wanted["detail"])
        self.assertEqual(self.rows(root, missing, sandbox=False, home=self.home)["isolation"]["state"], "less")

    def test_what_the_harness_needs_is_passed_on_in_its_own_words(self):
        said = [{"what": "You are signed in", "state": "stop", "detail": "Sign in first.", "key": "signed-in"}]
        rows = doctor.machine(self.own_repo("plants"), __import__("product_team.harness", fromlist=["load"]).load("standin", script={"machine": said}), home=self.home)
        self.assertIn("  STOP  You are signed in\n        Sign in first.", doctor.as_text(rows))


class TheAdapterOnThisMachine(unittest.TestCase):
    def test_it_reports_rows_in_the_agreed_form_and_names_what_a_user_can_choose(self):
        from product_team.harness import load
        agent = load("")
        for row in agent.check():
            self.assertEqual(set(row), {"what", "state", "detail", "key"})
            self.assertIn(row["state"], ("ok", "less", "stop"))
        offered = agent.models()
        self.assertTrue(offered["names"] and offered["efforts"])
        self.assertTrue(all(len(pair) == 2 for pair in offered["names"]))
