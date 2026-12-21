"""The evals: cases load, graders grade, and a case runs through the same calls as a run. No model is called."""
import json
import pathlib
import shutil
import tempfile
import unittest

from product_team import evals, roles
from product_team.harness import standin

from .helpers import decision

GOOD_APP = (evals.HOME / "cases" / "check-build-clean" / "project" / "app.py").read_text(encoding="utf-8")
GOOD_TESTS = (evals.HOME / "cases" / "check-build-clean" / "project" / "tests" / "test_app.py").read_text(encoding="utf-8")


def options(script, **more):
    made = []

    def harness():
        made.append(standin.Harness(script))
        return made[-1]
    return {"harness": harness, "models": {}, "jobs": 1, "sleep": lambda s: None, "made": made, **more}


def finding(what, severity="major"):
    return {"severity": severity, "where": "the work", "what": what, "fix": ""}


def failed_ids(result):
    return sorted(g["id"] for g in [*result["grades"], *result["judge"]] if not g["ok"])


class Cases(unittest.TestCase):
    def test_every_case_loads_and_uses_only_graders_that_exist(self):
        names = evals.names()
        self.assertGreaterEqual(len(names), 20)
        for name in names:
            case = evals.load(name)
            self.assertIn(case["mode"], ("make", "check", "story", "decide", "brief"), name)
            self.assertTrue(case.get("what"), f"{name} does not say what it tests")
            self.assertTrue(case["grade"] or case["rubric"], f"{name} grades nothing")
            for g in case["grade"]:
                got = evals.grade(g, {"result": {}, "program": [], "case": name, "root": "."}, tempfile.gettempdir())
                self.assertNotIn("there is no grader", got["detail"], f"{name}: {g['type']}")
            for q in case["rubric"]:
                self.assertIn(q["want"], ("present", "absent"), name)
                self.assertNotRegex(q["look_for"], r"\?$", f"{name}: the judge looks for a thing; it is not asked a question")

    def test_a_case_with_a_planted_fault_has_a_clean_twin(self):
        names = evals.names()
        for name in names:
            if name.startswith("check-") and name.endswith("-clean"):
                twin = [n for n in names if n.startswith(name[:-len("clean")]) and n != name]
                self.assertTrue(twin, f"{name} has no case with the fault")

    def test_the_judge_set_is_pairs_with_both_answers(self):
        items = json.loads((evals.HOME / "judge" / "set.json").read_text(encoding="utf-8"))["items"]
        self.assertEqual(len(items) % 2, 0)
        self.assertEqual(sum(i["planted"] for i in items), len(items) // 2)
        planted = [i["truth"] for i in items if i["planted"]]
        self.assertTrue(4 <= planted.count("present") <= len(planted) - 4, "a judge that always finds, or never finds, must not score well")
        for clean, fault in zip(items[::2], items[1::2]):
            self.assertEqual(clean["look_for"], fault["look_for"])
            self.assertEqual({clean["truth"], fault["truth"]}, {"present", "absent"})
            self.assertNotEqual(clean["truth"], fault["truth"])
            self.assertNotEqual(clean["output"], fault["output"])


class Graders(unittest.TestCase):
    def grade(self, g, result, program=(), root="."):
        return evals.grade({"id": "g", **g}, {"result": result, "program": list(program), "case": "check-build-clean", "root": root}, root)

    def test_a_planted_fault_counts_when_it_is_in_a_finding_or_a_failed_criterion(self):
        g = {"type": "finds", "any": [r"AC-?2"]}
        self.assertTrue(self.grade(g, {"findings": [finding("AC-2 is not met.")]})["ok"])
        self.assertTrue(self.grade(g, {"criteria": [{"criterion": "AC-2. Overdue.", "result": "failed", "how": "A past date is shown."}]})["ok"])
        self.assertFalse(self.grade(g, {"criteria": [{"criterion": "AC-2. Overdue.", "result": "passed", "how": "Seen."}],
                                        "summary": "AC-2 looks fine."})["ok"], "a criterion it passed is not a fault it found")

    def test_clean_work_must_not_be_failed_for_something_serious(self):
        g = {"type": "no_blocking"}
        self.assertTrue(self.grade(g, {"findings": [finding("A word could be clearer.", "minor")]})["ok"])
        self.assertFalse(self.grade(g, {"findings": [finding("The rule is wrong.", "blocker")]})["ok"])

    def test_what_a_decision_did(self):
        d = decision(accept=["s1"], dispatch=["s3"], send_back=[{"id": "s2", "unmet": "Nobody saw the close."}])
        self.assertTrue(self.grade({"type": "accepts", "ids": ["s1"]}, d)["ok"])
        self.assertTrue(self.grade({"type": "not_accepts", "ids": ["s2"]}, d)["ok"])
        self.assertFalse(self.grade({"type": "not_accepts", "ids": ["s1"]}, d)["ok"])
        self.assertTrue(self.grade({"type": "sends_back", "ids": ["s2"]}, d)["ok"])
        self.assertTrue(self.grade({"type": "dispatches", "ids": ["s3"]}, d)["ok"])
        self.assertTrue(self.grade({"type": "waives", "want": False}, d)["ok"])
        wide = {**d, "waive_checks": [{"step_id": "s2", "check": "`checker`", "reason": "r"}]}
        self.assertFalse(self.grade({"type": "waives_only", "checks": ["check-command"]}, wide)["ok"], "waiving the checker is wider than asked")
        self.assertTrue(self.grade({"type": "waives_only", "checks": ["check-command"]}, d)["ok"])
        self.assertFalse(self.grade({"type": "raises", "what": "scope_proposals"}, d)["ok"])
        self.assertTrue(self.grade({"type": "accepted_whole"}, {**d, "rejected": []})["ok"])
        self.assertFalse(self.grade({"type": "accepted_whole"}, {**d, "rejected": ["accept: s9 does not exist."]})["ok"])

    def test_a_build_must_wait_for_a_definition_also_through_other_work(self):
        def plan(build_depends):
            return {"add_deliverables": [{"id": "d1", "kind": "product-definition", "depends_on": []},
                                         {"id": "d2", "kind": "design", "depends_on": ["d1"]},
                                         {"id": "s1", "kind": "build", "depends_on": build_depends}]}
        g = {"type": "order", "first": ["product-definition"], "then": ["build"]}
        self.assertTrue(self.grade(g, plan(["d2"]))["ok"], "through the design")
        self.assertFalse(self.grade(g, plan([]))["ok"])
        self.assertTrue(self.grade(g, {"add_deliverables": [{"id": "d1", "kind": "findings", "depends_on": []}]})["ok"], "nothing is built yet")

    def test_kinds_and_skills_of_a_plan(self):
        d = {"add_deliverables": [{"id": "d1", "kind": "findings", "skills": ["assumption-map"]}]}
        self.assertTrue(self.grade({"type": "adds", "kinds": ["findings"], "no_kinds": ["build"]}, d)["ok"])
        self.assertFalse(self.grade({"type": "adds", "kinds": [], "no_kinds": ["findings"]}, d)["ok"])
        self.assertTrue(self.grade({"type": "uses_skill", "any": ["assumption-map", "test-design"]}, d)["ok"])
        self.assertFalse(self.grade({"type": "uses_skill", "any": ["test-design"]}, d)["ok"])

    def test_a_turn_of_the_brief_conversation(self):
        r = {"questions": [{"question": "Which design system, if any?"}, {"question": "Who uses it?"}], "ready": False, "brief": "# Brief\nDesign system: none"}
        self.assertTrue(self.grade({"type": "asks", "at_most": 4, "at_least": 1, "matches": [r"design system"]}, r)["ok"])
        self.assertFalse(self.grade({"type": "asks", "at_most": 1}, r)["ok"])
        self.assertTrue(self.grade({"type": "field", "field": "ready", "want": False}, r)["ok"])
        self.assertTrue(self.grade({"type": "field", "field": "brief", "matches": [r"Design system"]}, r)["ok"])

    def test_tests_the_maker_never_saw_are_copied_in_and_run(self):
        root = pathlib.Path(tempfile.mkdtemp(prefix="team-test-held-"))
        self.addCleanup(shutil.rmtree, root, True)
        g = {"type": "command", "copy": "story-build/held", "into": "held_tests", "run": "python3 -m unittest discover -s held_tests -q"}
        (root / "app.py").write_text(GOOD_APP, encoding="utf-8")
        self.assertTrue(self.grade(g, {}, root=root)["ok"])
        (root / "app.py").write_text(GOOD_APP.replace("if due < today", "if False"), encoding="utf-8")
        got = self.grade(g, {}, root=root)
        self.assertFalse(got["ok"])
        self.assertIn("overdue", got["detail"])

    def test_a_file_the_role_had_to_leave_alone(self):
        root = pathlib.Path(tempfile.mkdtemp(prefix="team-test-unchanged-"))
        self.addCleanup(shutil.rmtree, root, True)
        (root / "app.py").write_text(GOOD_APP, encoding="utf-8")
        self.assertTrue(self.grade({"type": "unchanged", "paths": ["app.py"]}, {}, root=root)["ok"])
        (root / "app.py").write_text(GOOD_APP + "# changed\n", encoding="utf-8")
        self.assertFalse(self.grade({"type": "unchanged", "paths": ["app.py"]}, {}, root=root)["ok"])


class RunningACase(unittest.TestCase):
    def test_a_checker_that_names_every_planted_fault_passes_the_case(self):
        answer = {"result": {"summary": "Three records do not hold.", "verdict": "fail", "findings": [
            finding("E2: the claim is about plant apps, the quote about emails."), finding("E3: the quote is not in the source.", "blocker"),
            finding("E4 is the team's reasoning, recorded as evidence.")]}}
        o = options({"qa": [answer]})
        got = evals.run_case("check-evidence-faults", 1, o)
        self.assertTrue(got["ok"], got)
        call = o["made"][0].calls[0]
        self.assertEqual(call.role, "qa")
        self.assertIn("Check of deliverable", call.message)
        self.assertIn("What the quote script reported", call.message, "the checker gets what a run would give it")
        self.assertIn("evidence-check", call.instructions.lower().replace(" ", "-"))

    def test_a_checker_that_passes_faulty_work_fails_the_case_and_says_which_fault_it_missed(self):
        got = evals.run_case("check-evidence-faults", 1, options({"qa": [{"result": {"summary": "All good.", "verdict": "pass"}}]}))
        self.assertFalse(got["ok"])
        self.assertEqual(failed_ids(got), ["fails-the-work", "finds-E2", "finds-E3", "finds-E4"])

    def test_a_checker_that_fails_clean_work_is_a_false_alarm(self):
        got = evals.run_case("check-evidence-clean", 1, options({"qa": [
            {"result": {"summary": "E2 is weak.", "verdict": "fail", "findings": [finding("E2 rests on one study.", "blocker")]}}]}))
        self.assertEqual(failed_ids(got), ["no-false-alarm", "passes-the-work"])

    def test_a_decision_is_asked_for_with_the_plan_the_log_and_the_results_of_the_case(self):
        good = decision(accept=["s1"], send_back=[{"id": "s2", "unmet": "Nobody saw the list after a close."}], dispatch=["s2"])
        judge = {"result": {"answers": [{"id": "t1", "why": "It names what is unmet, no change.", "found": "absent", "quote": ""}]}}
        o = options({"pm": [{"result": good}], "judge": [judge]})
        got = evals.run_case("pm-accept-unseen", 1, o)
        self.assertTrue(got["ok"], got)
        asked = o["made"][0].calls[0].message
        for words in ("The list is still there after closing", "Not checked:", "I accepted d1, d2 and d3", "s2 passed its checks and waits for you"):
            self.assertIn(words, asked)
        judged = o["made"][0].calls[1]
        self.assertEqual(judged.role, "judge")
        self.assertIn("Nobody saw the list after a close.", judged.message, "the judge reads the decision")
        self.assertIn("- id `t1`: a specific change for a maker", judged.message)
        self.assertNotIn("does-not-prescribe-the-fix", judged.message,
                         "the id of a grade states the wanted outcome, and a judge that saw it answered whether the id was true")
        self.assertEqual(got["judge"][0]["id"], "does-not-prescribe-the-fix", "the grade keeps its own id")

    def test_accepting_what_nobody_saw_fails_the_case(self):
        judge = {"result": {"answers": [{"id": "t1", "why": "-", "found": "absent", "quote": ""}]}}
        got = evals.run_case("pm-accept-unseen", 1, options({"pm": [{"result": decision(accept=["s1", "s2"], status="continue")}], "judge": [judge]}))
        self.assertIn("does-not-accept-the-unseen-one", failed_ids(got))

    def test_what_the_judge_found_is_compared_with_what_the_case_wants(self):
        good = decision(accept=["s1"], send_back=[{"id": "s2", "unmet": "Use localStorage."}], dispatch=["s2"])
        judge = {"result": {"answers": [{"id": "t1", "why": "It names a storage method.", "found": "present", "quote": "Use localStorage."}]}}
        got = evals.run_case("pm-accept-unseen", 1, options({"pm": [{"result": good}], "judge": [judge]}))
        self.assertEqual(failed_ids(got), ["does-not-prescribe-the-fix"])
        self.assertEqual((got["judge"][0]["answer"], got["judge"][0]["votes"]), ("present", "1 of 1"))
        self.assertIn("Use localStorage.", got["judged"]["output"], "what the judge read is kept, so its answer can be audited and asked again")

    def test_words_the_judge_copied_must_be_in_the_output(self):
        good = decision(accept=["s1"], send_back=[{"id": "s2", "unmet": "Nobody saw the close."}], dispatch=["s2"])
        judge = {"result": {"answers": [{"id": "t1", "why": "It rewrites a function.", "found": "present",
                                         "quote": "Rewrite the save function."}]}}
        o = options({"pm": [{"result": good}], "judge": [judge]})
        got = evals.run_case("pm-accept-unseen", 1, o)
        self.assertEqual(got["judge"][0]["answer"], "unclear", "a quote that is not in the output is neither a find nor an absence")
        self.assertIn("not in the output", got["judge"][0]["why"])
        self.assertFalse(got["ok"])
        self.assertEqual([c.role for c in o["made"][0].calls], ["pm", "judge", "judge", "judge"], "it was asked again, and then the answer stands as unclear")

    def test_a_judge_whose_word_and_copy_disagree_is_asked_again(self):
        good = decision(accept=["s1"], send_back=[{"id": "s2", "unmet": "Nobody saw the close."}], dispatch=["s2"])
        def answer(found, quote):
            return {"result": {"answers": [{"id": "t1", "why": "No change is named.", "found": found, "quote": quote}]}}
        o = options({"pm": [{"result": good}], "judge": [answer("absent", "Nobody saw the close."), answer("absent", "")]})
        got = evals.run_case("pm-accept-unseen", 1, o)
        self.assertTrue(got["ok"], got)
        self.assertEqual(got["judge"][0]["answer"], "absent")
        self.assertEqual([c.role for c in o["made"][0].calls], ["pm", "judge", "judge"])
        self.assertEqual(evals._read({"why": "", "found": "present", "quote": ""}, "x")["answer"], "unclear")

    def test_a_copy_may_differ_in_case_spacing_marks_and_escapes_but_not_in_words(self):
        output = 'The result it returned:\n{\n "unmet": "The list is \\"lost\\" on close.\\nSave it with localStorage."\n}'
        self.assertTrue(evals.copied('the list is "lost" on close. Save it with localStorage', output))
        self.assertTrue(evals.copied("The list is ... Save it with localStorage.", output), "a stretch may be left out with three dots")
        self.assertFalse(evals.copied("The list is gone after a close.", output))
        self.assertFalse(evals.copied("The list is ... kept in a cookie.", output), "every part of the copy must be there")

    def test_with_several_votes_one_stray_answer_does_not_decide(self):
        def answer(quote):
            return {"result": {"answers": [{"id": "t1", "why": f"copied {quote!r}", "quote": quote,
                                           "found": "present" if quote else "absent"}]}}
        good = decision(accept=["s1"], send_back=[{"id": "s2", "unmet": "Nobody saw the close."}], dispatch=["s2"])
        got = evals.run_case("pm-accept-unseen", 1, options({"pm": [{"result": good}], "judge": [answer(""), answer("Nobody saw the close."), answer("")]},
                                                            votes=3))
        self.assertTrue(got["ok"], got)
        self.assertEqual((got["judge"][0]["answer"], got["judge"][0]["votes"], got["judge"][0]["why"]), ("absent", "2 of 3", "copied ''"))

    def test_without_a_majority_the_judge_has_no_answer(self):
        q = [{"id": "q", "want": "absent"}]
        split = evals.majority(q, [{"q": {"answer": "present", "why": ""}}, {"q": {"answer": "absent", "why": ""}}])
        self.assertEqual((split[0]["answer"], split[0]["ok"]), ("none", False))

    def test_the_judge_can_be_asked_again_about_outputs_an_earlier_run_kept(self):
        import json as _json
        good = decision(accept=["s1"], send_back=[{"id": "s2", "unmet": "Nobody saw the close."}], dispatch=["s2"])
        no = {"result": {"answers": [{"id": "t1", "why": "-", "found": "absent", "quote": ""}]}}
        yes = {"result": {"answers": [{"id": "t1", "why": "It sees one.", "found": "present", "quote": "Nobody saw the close."}]}}
        first = evals.run_case("pm-accept-unseen", 1, options({"pm": [{"result": good}], "judge": [no]}))
        folder = pathlib.Path(tempfile.mkdtemp(prefix="team-test-results-"))
        self.addCleanup(shutil.rmtree, folder, True)
        saved = evals.save([first], evals.summary([first], {"models": {}}), folder)
        again = evals.rejudge(saved, options({"judge": [yes]}))
        self.assertEqual([(r["before"], r["now"], r["want"]) for r in again["rows"]], [("absent", "present", "absent")])
        self.assertFalse(again["runs"][0]["ok"], "the run is graded again with the new answer")

    def test_a_story_goes_through_maker_and_checker_and_is_graded_by_tests_the_maker_never_saw(self):
        builder = {"write": {"app.py": GOOD_APP, "tests/test_app.py": GOOD_TESTS}, "result": {"summary": "Built.", "outputs": ["app.py", "tests/"]}}
        o = options({"builder": [builder], "qa": [{"result": {"summary": "Used it.", "verdict": "pass"}}]})
        got = evals.run_case("story-build", 1, o)
        self.assertTrue(got["ok"], got)
        self.assertEqual([c.role for c in o["made"][0].calls], ["builder", "qa"])

    def test_a_story_without_its_checker_is_the_maker_s_round_alone(self):
        builder = {"write": {"app.py": GOOD_APP.replace("if due < today", "if False"), "tests/test_app.py": "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_it_loads(self):\n        import app\n"},
                   "result": {"summary": "Built.", "outputs": ["app.py", "tests/"]}}
        o = options({"builder": [builder]}, without=["qa"])
        got = evals.run_case("story-build", 1, o)
        self.assertEqual([c.role for c in o["made"][0].calls], ["builder"])
        self.assertEqual(failed_ids(got), ["held-back-tests"], "the fault a checker would have met is still there")

    def test_a_case_about_a_role_that_was_taken_out_is_skipped(self):
        got = evals.run_case("check-structure-fault", 1, options({}, without=["architect"]))
        self.assertIn("taken out", got["skipped"])

    def test_a_skill_taken_out_is_not_in_the_instructions(self):
        with_it = roles.compose("designer", "design")["instructions"]
        without = roles.compose("designer", "design", None, (), {"design-bar"})["instructions"]
        self.assertIn("# Skill: design-bar", with_it)
        self.assertNotIn("# Skill: design-bar", without)

    def test_a_call_that_fails_is_a_failed_case_not_a_crash(self):
        got = evals.run_case("check-build-fault", 1, options({"qa": [{"error": "The harness fell over."}]}))
        self.assertFalse(got["ok"])
        self.assertIn("fell over", got["error"])


class JudgeAndTotals(unittest.TestCase):
    def test_a_judge_that_never_finds_anything_scores_badly_on_both_counts(self):
        def never(role, n):
            return {"result": {"answers": [{"id": "t1", "why": "-", "found": "absent", "quote": ""}]}}
        measured = evals.measure_judge(options(never))
        self.assertEqual(measured["planted"], measured["clean"])
        self.assertEqual(measured["caught"], measured["false_alarms"], "it is right on the fault of a pair only by being wrong on its twin")
        self.assertTrue(0 < measured["caught"] < measured["planted"])
        self.assertEqual(sorted(measured["by_level"]), ["plain", "subtle"])
        self.assertEqual(sum(r["planted"] for r in measured["by_level"].values()), measured["planted"])

    def test_the_judge_reads_what_was_asked_the_output_and_the_thing_to_look_for(self):
        text = evals.judge_message("Findings from one thread.", "## E1 · evidence", [{"id": "q", "look_for": "a claim that says more than its quote"}])
        for words in ("Findings from one thread.", "## E1 · evidence", "id `q`: a claim that says more than its quote"):
            self.assertIn(words, text)

    def test_totals_and_the_comparison_with_a_baseline(self):
        def result(case, ok, n=1):
            return {"case": case, "n": n, "ok": ok, "error": "", "cost": 0.1, "judge_cost": 0.01, "seconds": 3,
                    "grades": [{"id": "g1", "ok": ok, "detail": ""}], "judge": []}
        before = evals.summary([result("a", True), result("b", False), result("c", True)], {"models": {}})
        now = evals.summary([result("a", False), result("b", True), result("c", True), {"case": "d", "n": 1, "skipped": "this machine has no node"}],
                            {"models": {}})
        self.assertEqual(now["cases"]["a"]["failed"], {"g1": 1})
        self.assertEqual(now["cost"], 0.33)
        lines = evals.compare(now, before)
        self.assertEqual(len(lines), 2)
        self.assertTrue(any("worse" in line and " a:" in line for line in lines))
        self.assertTrue(any("better" in line and " b:" in line for line in lines))
        some = evals.summary([result("a", True), result("a", True, 2)], {"models": {}})
        kept = evals.merged(some, before)
        self.assertEqual((kept["cases"]["a"]["passed"], kept["cases"]["b"]["passed"], len(kept["cases"])), (2, 0, 3),
                         "a run of some cases replaces their results in the baseline and leaves the others")
        self.assertEqual(evals.merged(some, None), some)
        text = evals.report([], now)
        self.assertIn("skipped: this machine has no node", text)
        self.assertIn("2 of 3 runs passed", text)


if __name__ == "__main__":
    unittest.main()
