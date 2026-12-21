import unittest

from product_team import plan as plans, prompts, queues, render
from tests.helpers import decision, step

MAJOR = {"severity": "major", "where": "Save", "what": "Nothing happens.", "fix": "Store the plant."}


class ForThePmAgent(unittest.TestCase):
    def setUp(self):
        self.plan = {}
        plans.apply(decision([step("S1", "builder", "build", title="Add a plant"), step("S2", "builder", "build", depends_on=["S1"])]),
                    self.plan, plans.CORE_ROLES)
        self.plan["S1"].update(status="ready", rounds=2)

    def message(self, **more):
        args = dict(brief="# Brief\nAn invented brief.", plan=self.plan, decisions=[], results=[], news=[],
                    waiting=queues.waiting(queues.empty()), open_work=plans.open_work(self.plan), rejected=[],
                    specialists={"architect": "Keeps the structure sound."}, defined={}, no_progress=0)
        args.update(more)
        return prompts.pm_message(**args)

    def test_it_sees_the_plan_what_waits_for_it_and_the_library(self):
        text = self.message()
        self.assertIn('S1 "Add a plant" [builder, build; checked by qa] READY, rounds so far: 2', text)
        self.assertIn("S1 passed its checks and waits for you", text)
        self.assertIn("S2 is planned and has not passed", text)
        self.assertIn("architect: Keeps the structure sound.", text)
        self.assertIn("this is your first call", text)
        self.assertIn("A failed check goes straight back to its maker", text)

    def test_a_result_carries_the_check_per_criterion_and_the_size_of_the_change(self):
        check = {"by": "qa", "kind": "user-check", "verdict": "fail", "reports": ["team/work/check.md"],
                 "criteria": [{"criterion": "AC-1", "result": "passed", "how": "Added one."},
                              {"criterion": "AC-2", "result": "failed", "how": "The list is empty after a reload."}]}
        result = {"id": "S1", "title": "Add a plant", "who": "builder, build; checked by qa", "state": "STUCK after 3 round(s): no better.",
                  "seconds": 120, "tokens": 250000, "files": 9, "folders": 5, "summary": "Built it.", "check": check,
                  "failed": [{"id": "check-command", "ok": False, "detail": "2 tests failed"}], "findings": [MAJOR],
                  "plan_points": [{"point": "Split the story.", "why": "Too large."}]}
        text = self.message(results=[result], rejected=["dispatch: there is no deliverable S9."], news=["The user said: hello"])
        for expected in ("(2.0 min, 250k tokens, changed 9 files in 5 folders)", "Check of the program failed, id `check-command`: 2 tests failed",
                         "Checked by the qa (user-check): fail. Criteria: 1 passed, 1 failed, 0 not checked. Its report: team/work/check.md.",
                         "Failed: AC-2. The list is empty after a reload.", "Finding [major] Save: Nothing happens.",
                         "Plan point: Split the story.", "Rejected by the program", "The user said: hello"):
            self.assertIn(expected, text)
        self.assertNotIn("Store the plant.", text)  # how to fix it is not the PM agent's business

    def test_old_decisions_are_shortened_and_only_the_last_note_is_kept(self):
        decisions = [{"summary": f"Decision number {i}. " + "x" * 400, "note_to_self": f"note {i}"} for i in range(1, 11)]
        text = self.message(decisions=decisions)
        self.assertIn("note 10", text)
        self.assertNotIn("note 9", text)
        first = next(line for line in text.splitlines() if line.startswith("1. Decision number 1."))
        self.assertLess(len(first), 210)

    def test_no_progress_is_said_after_three_decisions(self):
        self.assertNotIn("Nothing has passed its checks", self.message(no_progress=2))
        self.assertIn("Nothing has passed its checks in your last 3 decisions", self.message(no_progress=3))


class ForTheRoles(unittest.TestCase):
    def setUp(self):
        self.step = plans.new_step(step("S1", "builder", "build", title="Add a plant", acceptance=["AC-1 a plant can be added"],
                                        inputs=["team/work/design.md, section 2"]))

    def test_a_maker_gets_the_goal_the_criteria_and_only_its_inputs(self):
        text = prompts.role_message(self.step, "", None, ["Every path listed under Outputs exists."], {"architect": "Keeps the structure."},
                                    False, "project")
        for expected in ('Deliverable S1 "Add a plant", kind: build', "## Goal", "AC-1 a plant can be added", "team/work/design.md, section 2",
                         "the qa checks your work", "- architect: Keeps the structure.", "You may change the product\'s files."):
            self.assertIn(expected, text)
        self.assertNotIn("Why this is with you again", text)

    def test_work_that_comes_back_says_who_sent_it_and_why(self):
        from_checker = {"from": "qa", "findings": [MAJOR], "criteria": [], "reports": ["team/work/check.md"], "summary": "It does not pass."}
        text = prompts.role_message(self.step, "", from_checker, [], {}, False, "project", 2)
        for expected in ("round 2", "The qa checked it and did not pass it.", "1. [major] Save: Nothing happens. Suggested: Store the plant.",
                         "Its report: team/work/check.md", "Find the cause before you change anything."):
            self.assertIn(expected, text)
        from_program = {"from": "program", "checks": [{"id": "check-command", "detail": "2 tests failed"}], "summary": ""}
        text = prompts.role_message(self.step, "", from_program, [], {}, False, "project", 3, [MAJOR])
        self.assertIn("id `check-command`: 2 tests failed", text)
        self.assertIn("## Still open from the last check", text)
        text = prompts.role_message(self.step, "", {"from": "pm", "unmet": "A person cannot find the button."}, [], {}, False, "project")
        self.assertIn("The PM agent did not accept it.", text)
        self.assertIn("How to meet it is yours to decide.", text)

    def test_a_checker_is_pointed_at_what_changed_and_asked_for_every_criterion(self):
        made = {"summary": "Built the form.", "outputs": [], "files": ["app/form.js", "tests/form.test.js"]}
        checker = {"role": "qa", "kind": "user-check"}
        first = prompts.check_message(self.step, checker, 1, made, [], ["Your result has a verdict."], {"builder": "Builds."}, True)
        for expected in ('Check of deliverable S1 "Add a plant", made by the builder', "give a result for each one in `criteria`",
                         "- app/form.js", "Check what this deliverable adds or changes", "`browser` tool", "team/checks/"):
            self.assertIn(expected, first)
        second = prompts.check_message(self.step, checker, 2, made, [MAJOR], [], {}, False)
        self.assertIn("Your findings from the round before", second)
        self.assertIn("You need not repeat the rest of your first check.", second)

    def test_a_group_round(self):
        s = {**self.step, "role": "designer", "group": ["builder"]}
        self.assertIn("You do not see the other views", prompts.group_message(s, "builder", 1, None))
        second = prompts.group_message(s, "builder", 2, {"designer": "Option A.", "builder": "Option B."})
        self.assertIn("## View of the designer\nOption A.", second)
        self.assertIn("## View of the builder (yours)", second)

    def test_a_turn_of_the_brief_conversation(self):
        text = prompts.brief_message("A page for my plants.", [{"asked": ["Which design system?"], "answer": "None."},
                                                               {"asked": ["Which language?"], "answer": ""}], "# Brief")
        for expected in ("A page for my plants.", "## Round 1: you asked\n- Which design system?", "None.", "they skipped these"):
            self.assertIn(expected, text)


class Pages(unittest.TestCase):
    def test_pages_and_status(self):
        plan = {}
        plans.apply(decision([step("S1", "builder", "build", title="Add a plant", acceptance=["AC-1 a plant can be added"])]),
                    plan, plans.CORE_ROLES)
        plan["S1"].update(status="ready", rounds=2)
        page = render.plan_page(plan)
        self.assertIn("| S1 | Add a plant | builder | qa | passed its checks, waits for the PM agent, 2 round(s) |", page)
        self.assertIn("- AC-1 a plant can be added", page)
        q = queues.empty()
        queues.add_question(q, "Which language?", "English.", "the designer in S1")
        queues.add_waiver(q, "S1", "checker", "A throwaway.")
        page = render.queue_page(q)
        self.assertIn("**Q1** (open, from the designer in S1): Which language?", page)
        self.assertIn("**W1** (in effect): `checker` on S1", page)
        events = [{"event": "call", "gen_ai.agent.name": "qa", "gen_ai.usage.input_tokens": 1000,
                   "gen_ai.usage.output_tokens": 200, "cost_usd": 0.05, "duration_s": 60},
                  {"event": "step", "step_id": "S1", "rounds": 2, "tokens": 1200, "cost_usd": 0.05, "duration_s": 60,
                   "files_changed": 3, "folders_changed": 2, "status": "ready"}]
        text = render.status_text({"status": "all_waiting", "decision_n": 3, "note": ""}, plan, q, events, 2)
        for expected in ("everything left is waiting for you", "Waiting for you: 2 item(s)", "$0.05",
                         "1 passed and waiting for acceptance", "S1    Add a plant", "2 rounds", "3 files in 2 folders"):
            self.assertIn(expected, text)
        page = render.decisions_page([decision([step("S1")], ["S1"], accept=["S0"], send_back=[{"id": "S2", "unmet": "No list."}])])
        self.assertIn("Accepted S0: The goal is met.", page)
        self.assertIn("Did not accept S2. Not met: No list.", page)


if __name__ == "__main__":
    unittest.main()
