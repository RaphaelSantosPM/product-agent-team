import unittest

from product_team import plan as plans
from tests.helpers import decision, step

ROLES = set(plans.CORE_ROLES) | {"architect"}


def make(*specs):
    plan = {}
    plans.apply(decision(specs), plan, ROLES)
    return plan


class Adding(unittest.TestCase):
    def test_adds_and_dispatches(self):
        plan = {}
        out = plans.apply(decision([step("S1"), step("S2", depends_on=["S1"])], ["S1"]), plan, ROLES)
        self.assertEqual(out["errors"], [])
        self.assertEqual([s["id"] for s, _ in out["to_run"]], ["S1"])
        self.assertEqual(plan["S2"]["status"], "planned")

    def test_rejects_unknown_role_duplicate_id_and_unmet_dependency(self):
        plan = make(step("S1"), step("S2", depends_on=["S1"]))
        out = plans.apply(decision([step("S1"), step("S3", role="wizard")], ["S2"]), plan, ROLES)
        text = " ".join(out["errors"])
        self.assertIn("S1 already exists", text)
        self.assertIn("wizard", text)
        self.assertIn("S2 depends on S1", text)
        self.assertNotIn("S3", plan)

    def test_a_story_may_follow_its_dependency_in_the_same_decision_but_not_precede_it(self):
        steps = [step("S1"), step("S2", depends_on=["S1"])]
        plan = {}
        out = plans.apply(decision(steps, ["S1", "S2"]), plan, ROLES)
        self.assertEqual((out["errors"], [s["id"] for s, _ in out["to_run"]]), ([], ["S1", "S2"]))
        plan = {}
        out = plans.apply(decision(steps, ["S2", "S1"]), plan, ROLES)
        self.assertIn("neither passed its checks nor been dispatched before it", out["errors"][0])

    def test_a_specialist_must_be_defined_before_it_is_used(self):
        spec = {"name": "payments", "summary": "Knows how card payments fail.", "knows": "Sessions.", "access": "advise"}
        out = plans.apply(decision([step("S1", role="payments")], ["S1"], define_roles=[spec]), {}, ROLES)
        self.assertEqual((out["errors"], out["defined"]), ([], [spec]))

    def test_findings_and_a_build_get_a_checker_even_when_none_is_named(self):
        plan = make(step("F1", "researcher", "findings"), step("B1", "builder", "build"), step("D1", "designer", "design"),
                    step("D2", "designer", "design", checker="qa"), step("G1", "designer", "views", group=["builder"]))
        self.assertEqual(plan["F1"]["checker"], {"role": "qa", "kind": "evidence-check"})
        self.assertEqual(plan["B1"]["checker"], {"role": "qa", "kind": "user-check"})
        self.assertIsNone(plan["D1"]["checker"])
        self.assertEqual(plan["D2"]["checker"]["role"], "qa")
        self.assertIsNone(plan["G1"]["checker"])

    def test_nobody_checks_their_own_work(self):
        out = plans.apply(decision([step("B1", "qa", "build")]), {}, ROLES)
        self.assertIn("would check its own work", out["errors"][0])


class Accepting(unittest.TestCase):
    def test_only_what_passed_its_checks_can_be_accepted(self):
        plan = make(step("S1"))
        out = plans.apply(decision(accept=["S1"], status="objectives_met"), plan, ROLES)
        self.assertIn("accept: S1 is planned", out["errors"][0])
        plan["S1"]["status"] = "ready"
        out = plans.apply(decision(accept=["S1"], status="objectives_met"), plan, ROLES)
        self.assertEqual(out["errors"], [])
        self.assertEqual((plan["S1"]["status"], plan["S1"]["accepted_because"]), ("done", "The goal is met."))

    def test_the_work_is_not_done_while_something_waits_for_acceptance(self):
        plan = make(step("S1"), step("S2"))
        plan["S1"]["status"], plan["S2"]["status"] = "ready", "stuck"
        out = plans.apply(decision(status="objectives_met"), plan, ROLES)
        self.assertIn("these are open: S1, S2", out["errors"][0])
        self.assertEqual(len(plans.open_work(plan)), 2)

    def test_sending_back_says_what_of_the_goal_is_not_met_and_starts_the_work_again(self):
        plan = make(step("S1"))
        plan["S1"]["status"] = "ready"
        empty = plans.apply(decision(send_back=[{"id": "S1", "unmet": " "}]), plan, ROLES)
        self.assertIn("say what of the goal", empty["errors"][0])
        out = plans.apply(decision(send_back=[{"id": "S1", "unmet": "A person cannot see which plant is due."}]), plan, ROLES)
        self.assertEqual(out["errors"], [])
        self.assertEqual([s["id"] for s, _ in out["to_run"]], ["S1"])
        self.assertEqual((plan["S1"]["status"], plan["S1"]["sent_back"]), ("planned", "A person cannot see which plant is due."))

    def test_what_is_ready_is_accepted_not_dispatched_and_a_dependent_may_start_on_it(self):
        plan = make(step("S1"), step("S2", depends_on=["S1"]))
        plan["S1"]["status"] = "ready"
        out = plans.apply(decision(dispatch=["S1", "S2"]), plan, ROLES)
        self.assertIn("S1 passed its checks. Accept it", out["errors"][0])
        self.assertEqual([s["id"] for s, _ in out["to_run"]], ["S2"])


class Waiving(unittest.TestCase):
    def test_a_waiver_must_name_a_check_the_program_lists(self):
        plan = make(step("B1", "builder", "build"))
        plan["B1"].update(status="stuck", failed_checks=["check-command"])
        bad = plans.apply(decision(waive_checks=[{"step_id": "B1", "check": "the slow test", "reason": "r"}]), plan, ROLES)
        self.assertIn("Its ids are: check-command, checker", " ".join(bad["errors"]))
        self.assertEqual(plan["B1"]["status"], "stuck")
        good = plans.apply(decision(waive_checks=[{"step_id": "B1", "check": "check-command", "reason": "r"}]), plan, ROLES)
        self.assertEqual((good["errors"], len(good["waivers"])), ([], 1))
        self.assertEqual([s["id"] for s in good["to_check"]], ["B1"], "its checker has not seen it, so it is not ready yet")

    def test_the_checker_can_be_waived_with_a_reason_and_then_nobody_checks(self):
        plan = make(step("B1", "builder", "build"))
        self.assertTrue(plans.checked(plan["B1"]))
        out = plans.apply(decision(dispatch=["B1"], waive_checks=[{"step_id": "B1", "check": "checker", "reason": "A throwaway."}]),
                          plan, ROLES)
        self.assertEqual((out["errors"], len(out["waivers"])), ([], 1))
        self.assertFalse(plans.checked(plan["B1"]))

    def test_waiving_a_check_of_the_program_does_not_skip_the_checker(self):
        plan = make(step("B1", "builder", "build"))
        plan["B1"].update(status="stuck", failed_checks=["check-command"])  # stuck before its checker ever saw it
        out = plans.apply(decision(dispatch=["B1"], waive_checks=[{"step_id": "B1", "check": "check-command", "reason": "Speed is out of scope."}]),
                          plan, ROLES)
        self.assertEqual(out["errors"], [], "dispatching it in the same decision is not a mistake")
        self.assertEqual((plan["B1"]["status"], plan["B1"]["to_check"]), ("planned", True))
        self.assertEqual([s["id"] for s, _ in out["to_run"]], ["B1"])
        self.assertEqual(out["cleared"], [])

    def test_it_goes_on_to_its_checker_also_when_the_decision_does_not_dispatch_it(self):
        plan = make(step("B1", "builder", "build"))
        plan["B1"].update(status="stuck", failed_checks=["check-command"])
        out = plans.apply(decision(waive_checks=[{"step_id": "B1", "check": "check-command", "reason": "r"}]), plan, ROLES)
        self.assertEqual((out["errors"], [s["id"] for s, _ in out["to_run"]]), ([], ["B1"]))

    def test_with_no_checker_left_a_waiver_of_the_last_failed_check_makes_it_ready(self):
        plan = make(step("D1", "designer", "other"))
        plan["D1"].update(status="stuck", failed_checks=["outputs"])
        out = plans.apply(decision(status="all_waiting", waive_checks=[{"step_id": "D1", "check": "outputs", "reason": "r"}]), plan, ROLES)
        self.assertEqual((plan["D1"]["status"], [s["id"] for s in out["cleared"]], out["to_run"]), ("ready", ["D1"], []))

    def test_a_failing_verdict_holds_until_it_is_waived(self):
        plan = make(step("B1", "builder", "build"))
        plan["B1"].update(status="stuck", verdict="fail")
        self.assertEqual(plans.waivable(plan["B1"]), ["checker", "verdict"])
        out = plans.apply(decision(waive_checks=[{"step_id": "B1", "check": "verdict", "reason": "Outside the brief."}],
                                   accept=["B1"], status="objectives_met"), plan, ROLES)
        self.assertEqual(out["errors"], [])
        self.assertEqual(plan["B1"]["status"], "done")


class Rest(unittest.TestCase):
    def test_continue_with_nothing_dispatched_is_rejected(self):
        self.assertIn("nothing valid was dispatched", plans.apply(decision(), {}, ROLES)["errors"][0])

    def test_drop_and_park(self):
        plan = make(step("S1"), step("S2"))
        out = plans.apply(decision(status="objectives_met", drop=[{"id": "S1", "reason": "r"}], park=[{"id": "S2", "reason": "r"}]),
                          plan, ROLES)
        self.assertEqual(out["errors"], [])
        self.assertEqual((plan["S1"]["status"], plan["S2"]["status"]), ("dropped", "parked"))


if __name__ == "__main__":
    unittest.main()
