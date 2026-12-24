"""The viewer: the numbers it shows come from what the run recorded, and nothing in a run can act as part of the page."""
import json
import re
import unittest

from product_team import queues, view
from product_team.engine import Engine
from product_team.harness import load
from tests.helpers import decision, passed, pm, project, step

HOSTILE = "</script><script>document.title='taken over'</script><img src=x onerror=alert(1)> <!-- "


def a_run():
    """A stand-in run: one story built in two rounds and checked, with tool calls, one stop and one question between roles."""
    p = project({"team/checks.json": json.dumps({"check": "test -f app/ok"})})
    read = {"tool": "read", "target": "app/list.py", "ok": True, "why": "", "chars": 4000, "ms": 2}
    big = {"tool": "shell", "target": "npm test", "ok": True, "why": "", "chars": 90000, "ms": 900}
    push = {"tool": "shell", "target": "git push", "ok": False, "why": "`git push` sends the repository to another machine.", "chars": None, "ms": None}
    asked = {"tool": "ask", "asker": "builder", "asked": "architect", "question": "Where?", "answer": "Here.", "ok": True, "error": "",
             "tokens_in": 1000, "tokens_out": 200, "cost": 0.5, "seconds": 20, "model": "standin"}
    harness = load("standin", script={
        "pm": pm(decision([step("B1", "builder", "build", checker="qa")], ["B1"]), decision(accept=["B1"], status="objectives_met")),
        "builder": [{"result": {"summary": "First try."}, "actions": [read, push]},
                    {"write": {"app/ok": "x\n"}, "result": {"summary": HOSTILE}, "actions": [read, big], "side_calls": [asked]}],
        "qa": [passed()]})
    e = Engine(p, harness, sleep=lambda s: None)
    e.run(auto_approve=True)
    return p, e


def collected(p, e):
    return view.collect(p.events(), p.load("plan", {}), p.load("queue", queues.empty()), e.run_state, p.decisions(), p.calls,
                        name="plants", status="Finished.")


class Numbers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p, cls.e = a_run()
        cls.d = collected(cls.p, cls.e)

    def test_the_totals_are_the_sum_of_the_calls(self):
        t = self.d["totals"]
        self.assertEqual((t["calls"], t["failed"], t["stories"], t["accepted"], t["decisions"]), (5, 0, 1, 1, 2))
        self.assertEqual(t["in"], 500, "five stand-in calls of 100 tokens read")
        self.assertEqual(t["cost"], 0.5, "the question between roles is counted, though it is not a call of the run")
        self.assertEqual((t["checks_failed"], t["stopped"]), (1, 1))

    def test_the_same_run_is_cut_by_role_by_kind_of_work_and_by_story(self):
        self.assertEqual({r["name"]: r["calls"] for r in self.d["by_role"]}, {"pm": 2, "builder": 2, "qa": 1, "architect": 1})
        self.assertEqual({r["name"]: r["calls"] for r in self.d["by_work"]},
                         {"Deciding (PM agent)": 2, "Making": 2, "Checking": 1, "Questions between roles": 1})
        story = self.d["by_story"][0]
        self.assertEqual((story["name"], story["calls"], story["cost"]), ("B1 · Title of B1", 4, 0.5))

    def test_a_story_shows_who_made_and_checked_it_and_how_it_went(self):
        s = self.d["stories"][0]
        self.assertEqual((s["id"], s["maker"], s["checker"], s["status"], s["rounds"], s["verdict"]), ("B1", "builder", "qa", "done", 2, "pass"))

    def test_a_check_that_failed_is_listed_with_what_the_program_saw(self):
        failed = [c for c in self.d["checks"] if not c["ok"]]
        self.assertEqual([(c["step"], c["round"], c["check"]) for c in failed], [("B1", 1, "check-command")])
        self.assertIn("test -f app/ok", failed[0]["detail"])

    def test_what_the_guard_stopped_and_what_filled_the_context_are_shown(self):
        self.assertEqual([(s["role"], s["step"], s["tool"], s["target"]) for s in self.d["stopped"]], [("builder", "B1", "shell", "git push")])
        self.assertEqual([(a["tool"], a["target"], a["chars"]) for a in self.d["largest"]][0], ("shell", "npm test", 90000))
        self.assertEqual({t["name"]: (t["calls"], t["chars"], t["stopped"]) for t in self.d["by_tool"]}, {"shell": (2, 90000, 1), "read": (2, 8000, 0)})

    def test_every_call_keeps_what_it_was_asked_and_what_it_answered(self):
        calls = self.d["calls"]
        self.assertEqual([c["role"] for c in calls], ["pm", "builder", "builder", "qa", "pm"])
        self.assertIn("Goal of B1.", calls[1]["message"])
        self.assertIn("First try.", calls[1]["result"])
        self.assertEqual(calls[1]["told"], calls[2]["told"], "instructions that repeat are kept once")
        self.assertIn("You build one story at a time", self.d["instructions"][calls[1]["told"]])
        self.assertEqual([a["target"] for a in calls[1]["actions"]], ["app/list.py", "git push"])

    def test_a_long_text_is_cut_and_says_where_the_rest_is(self):
        cut = view._cut("x" * (view.TEXT_LIMIT + 5), "0003-b1")
        self.assertEqual(len(cut.split("\n\n[cut here")[0]), view.TEXT_LIMIT)
        self.assertIn("The whole text is in 0003-b1", cut)


class ThePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p, e = a_run()
        cls.d = collected(p, e)
        cls.html = view.page(cls.d)

    def test_the_page_holds_the_data_whole(self):
        packed = re.search(r'<script id="data" type="application/json">(.*?)</script>', self.html, re.S).group(1)
        self.assertEqual(json.loads(packed), json.loads(json.dumps(self.d)))

    def test_a_text_from_a_role_cannot_act_as_part_of_the_page(self):
        self.assertIn(HOSTILE, json.dumps(self.d), "the hostile text is in the data")
        self.assertEqual(self.html.count("</script>"), 2, "only the page's own two blocks are closed")
        self.assertEqual(len(re.findall(r"<script\b", self.html)), 2)
        self.assertNotIn("<img", self.html)
        self.assertNotIn("innerHTML", self.html, "the page writes text, never markup")

    def test_the_page_loads_nothing_from_anywhere(self):
        self.assertIn("default-src 'none'", self.html)
        self.assertIsNone(re.search(r"""(src|href)=["']?https?:""", self.html))


if __name__ == "__main__":
    unittest.main()
