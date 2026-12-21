"""The brief conversation, with a stand-in planner."""
import unittest

from product_team import briefing
from product_team.engine import Engine
from product_team.harness import load
from product_team.store import BRIEF_TEMPLATE
from tests.helpers import project


def question(text, default):
    return {"question": text, "why": "It decides what is designed.", "if_no_answer": default}


class Conversation(unittest.TestCase):
    def test_the_planner_asks_the_user_answers_and_the_brief_is_written(self):
        p = project()
        harness = load("standin", script={"pm": [
            {"result": {"questions": [question("Which design system does the product use?", "None: the team designs its own look."),
                                      question("Which language do the users read?", "English.")],
                        "brief": "# Brief\n\n## Problem\nPlants die.\n", "ready": False}},
            {"result": {"questions": [], "brief": "# Brief\n\n## Problem\nPlants die.\n\n## Decisions already made\n- Design system: none\n",
                        "ready": True}}]})
        engine = Engine(p, harness)
        state = briefing.fresh()
        answer, error = briefing.turn(state, "A page that tells me which plant to water.", engine.call, p.root, BRIEF_TEMPLATE, {})
        self.assertEqual(error, "")
        self.assertFalse(state["ready"])
        shown = briefing.as_text(answer)
        self.assertIn("1. Which design system does the product use?", shown)
        self.assertIn("If you skip it: None: the team designs its own look.", shown)
        first = harness.calls[0]
        self.assertIn("A page that tells me which plant to water.", first.message)
        self.assertIn("Always settle the design system", first.instructions)
        self.assertEqual(first.tools, [])

        answer, error = briefing.turn(state, "No design system. Portuguese.", engine.call, p.root, BRIEF_TEMPLATE, {})
        self.assertTrue(state["ready"])
        self.assertIn("Design system: none", answer["brief"])
        second = harness.calls[1].message
        self.assertIn("- Which design system does the product use?", second)
        self.assertIn("No design system. Portuguese.", second)
        self.assertEqual(len([e for e in p.events() if e["event"] == "call"]), 2)  # the conversation is recorded like any call

    def test_a_planner_that_cannot_be_reached_says_so(self):
        p = project()
        engine = Engine(p, load("standin", script={"pm": [{"error": "No answer."}]}), sleep=lambda s: None)
        answer, error = briefing.turn(briefing.fresh(), "A page.", engine.call, p.root, BRIEF_TEMPLATE, {})
        self.assertIsNone(answer)
        self.assertEqual(error, "No answer.")


if __name__ == "__main__":
    unittest.main()
