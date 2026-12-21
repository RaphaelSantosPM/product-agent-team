import json
import pathlib
import unittest

from product_team import checks, roles
from tests.helpers import project, step, MADE

RECORDS = """# Findings

## E1 · evidence
- claim: Watering by calendar is common.
- source: team/work/sources/a.md:1
- date: 2026-01-15
- quote: "most people water by calendar"
"""


def run(p, s, result=None, writes="notes", since=None, known_tests=()):
    return checks.after_step({**step("S1"), **s}, p.root, result or {"status": "done"}, writes, since or checks.head(p.root),
                             p.config(), roles.HOME, known_tests)


def failed(check_list):
    return [c["id"] for c in check_list if not c["ok"]]


class Scope(unittest.TestCase):
    def test_a_missing_output_fails(self):
        p = project()
        out, _, _ = run(p, {"outputs": ["team/work/design.md", "a sentence that is not a path"]})
        self.assertEqual(failed(out), ["outputs"])
        (p.work / "design.md").write_text("x")
        out, changes, _ = run(p, {"outputs": ["team/work/design.md"]})
        self.assertEqual(failed(out), [])
        self.assertEqual(changes["untracked"], ["team/work/design.md"])

    def test_a_notes_role_cannot_change_the_product_and_leaves_nothing_behind(self):
        p = project({"app.py": "print('v1')\n"})
        (p.root / "app.py").write_text("print('changed')\n")
        (p.root / "stray.txt").write_text("x")
        out, _, left = run(p, {})
        self.assertEqual(failed(out), ["allowed-files"])
        self.assertEqual((p.root / "app.py").read_text(), "print('v1')\n")
        self.assertEqual(left, ["stray.txt"])
        self.assertFalse((p.root / "stray.txt").exists())

    def test_no_role_can_change_the_brief_or_the_settings(self):
        p = project()
        before = (p.team / "brief.md").read_text()
        (p.team / "brief.md").write_text("# An easier brief\n")
        out, _, _ = run(p, {"kind": "build", "role": "builder"}, writes="project")
        self.assertIn("allowed-files", failed(out))
        self.assertEqual((p.team / "brief.md").read_text(), before)

    def test_a_builder_cannot_change_the_checks_but_the_owner_of_the_checks_can(self):
        p = project({"team/checks.json": '{"check": "true"}', "team/checks/journey.sh": "exit 0\n", "app.py": "x = 1\n"})
        (p.team / "checks.json").write_text('{"check": "echo skipped"}')
        (p.team / "checks" / "journey.sh").write_text("exit 0  # weakened\n")
        (p.root / "app.py").write_text("x = 2\n")
        out, _, _ = run(p, {"kind": "build", "role": "builder"}, writes="project")
        self.assertIn("allowed-files", failed(out))
        self.assertEqual(json.loads((p.team / "checks.json").read_text()), {"check": "true"})
        self.assertEqual((p.team / "checks" / "journey.sh").read_text(), "exit 0\n")
        self.assertEqual((p.root / "app.py").read_text(), "x = 2\n")  # its own work stays

        checks.commit(p.root, "the builder's work")
        (p.team / "checks" / "journey.sh").write_text("exit 0  # a stronger check\n")
        (p.team / "checks" / "new.sh").write_text("exit 0\n")
        out, _, left = run(p, {"kind": "user-check", "role": "qa"}, {"status": "done", "verdict": "pass"}, writes="checks")
        self.assertEqual(failed(out), [])
        self.assertEqual(left, [])

    def test_the_technology_step_may_write_the_checks_file(self):
        p = project()
        (p.team / "checks.json").write_text('{"check": "true", "test_files": []}')
        out, _, _ = run(p, {"kind": "technology", "role": "builder"}, writes="project")
        self.assertEqual(failed(out), [])

    def test_a_file_the_role_committed_itself_is_still_seen(self):
        p = project({"app.py": "x = 1\n"})
        since = checks.head(p.root)
        (p.root / "app.py").write_text("x = 2\n")
        checks.commit(p.root, "the role commits")
        out, changes, _ = run(p, {}, since=since)
        self.assertEqual(changes["changed"], ["app.py"])
        self.assertEqual(failed(out), ["allowed-files"])
        self.assertEqual((p.root / "app.py").read_text(), "x = 1\n")


class Floor(unittest.TestCase):
    def test_findings_are_checked_against_their_sources(self):
        p = project({"team/work/sources/a.md": "In the survey, most people water by calendar, not by need.\n",
                     "team/work/findings.md": RECORDS})
        out, _, _ = run(p, {"kind": "findings", "outputs": ["team/work/findings.md"]})
        self.assertEqual(failed(out), [], out)
        (p.work / "findings.md").write_text(RECORDS.replace("most people water by calendar", "nine in ten water daily"))
        out, _, _ = run(p, {"kind": "findings", "outputs": ["team/work/findings.md"]})
        self.assertEqual(failed(out), ["quotes"])

    def test_a_quote_from_a_web_page_is_checked_against_the_copy_the_tool_saved(self):
        from product_team import sources
        copy = "team/work/sources/plants.txt"
        page = "address: https://plants.example/watering\nread on: 2026-01-15\n-----\nMost people water by calendar, not by need.\n"
        record = ("# Findings\n\n## E1 · evidence\n- claim: Common.\n- source: https://plants.example/watering\n"
                  "- copy: {copy}:4\n- date: 2026-01-15\n- quote: \"{quote}\"\n")
        findings = {"kind": "findings", "outputs": ["team/work/findings.md"]}

        def check(quote="most people water by calendar", listed=True, address="https://plants.example/watering", change=""):
            p = project({copy: page, "team/work/findings.md": record.format(copy=copy, quote=quote)})
            known = {copy: {"address": address, "fingerprint": sources.fingerprint(p.root / copy)}} if listed else {}
            p.save("sources", known)
            if change:
                (p.root / copy).write_text(page + change)
            out, _, _ = run(p, findings)
            report = checks.quote_report(p.root, ["team/work/findings.md"], roles.HOME)
            return failed(out), report

        self.assertEqual(check(), ([], check()[1]))
        self.assertIn("E1    evidence    passed: checked against the saved copy", check()[1])
        self.assertIn("not in the saved copy, word for word", check(quote="most people water when the soil is dry")[1])
        self.assertEqual(check(quote="most people water when the soil is dry")[0], ["quotes"])
        self.assertIn("was not saved by the source tool", check(listed=False)[1])
        self.assertIn("was changed after it was saved", check(change="most people water when the soil is dry\n")[1])
        self.assertIn("is a copy of https://other.example/page", check(address="https://other.example/page")[1])

    def test_a_web_source_without_a_copy_is_reported_as_not_checked(self):
        record = ("# Findings\n\n## E1 · evidence\n- claim: Common.\n- source: https://plants.example/watering\n"
                  "- date: 2026-01-15\n- quote: \"most people water by calendar\"\n")
        p = project({"team/work/findings.md": record})
        self.assertIn("not checked: the source is a web page with no saved copy",
                      checks.quote_report(p.root, ["team/work/findings.md"], roles.HOME))

    def test_evidence_records_in_a_design_are_held_to_the_same_check(self):
        design = "# Design\n\nAC-1 is served by the form.\n\n## E1 · evidence\n- claim: The system has a card.\n- source: docs/system.md:1\n- date: 2026-01-15\n- quote: \"{quote}\"\n"
        for quote, expected in (("a card is an article element", []), ("a card is a div", ["quotes"])):
            p = project({"docs/system.md": "In this system a card is an article element.\n", "team/work/design.md": design.format(quote=quote)})
            out, _, _ = run(p, {"kind": "design", "outputs": ["team/work/design.md"]})
            self.assertEqual(failed(out), expected)

    def test_ordinary_headings_in_a_findings_file_are_not_records(self):
        text = "# Findings\n\n## Summary\nCalendar watering is common.\n\n" + RECORDS.split("\n", 2)[2] + "\n## What I did not find\nNothing on cacti.\n"
        p = project({"team/work/sources/a.md": "most people water by calendar\n", "team/work/findings.md": text})
        out, _, _ = run(p, {"kind": "findings", "outputs": ["team/work/findings.md"]})
        self.assertEqual(failed(out), [], out)
        report = checks.quote_report(p.root, ["team/work/findings.md", "not a path"], roles.HOME)
        self.assertIn("1 records: 1 passed", report)
        (p.work / "findings.md").write_text(text.replace("## E1 · evidence", "## E1 evidence about watering"))
        out, _, _ = run(p, {"kind": "findings", "outputs": ["team/work/findings.md"]})
        self.assertEqual(failed(out), ["quotes"])  # meant as a record, but not in the agreed form

    def test_a_design_must_trace_every_criterion(self):
        p = project({"team/work/definition.md": "AC-1 add a plant\nAC-2 see what is due\n", "team/work/design.md": "Covers AC-1.\n"})
        s = {"kind": "design", "inputs": ["team/work/definition.md"], "outputs": ["team/work/design.md"]}
        out, _, _ = run(p, s)
        self.assertEqual(failed(out), ["criteria-traced"])
        self.assertIn("AC-2", out[-1]["detail"])

    def test_a_build_runs_the_check_command_and_keeps_its_tests(self):
        p = project({"team/checks.json": '{"check": "test -f ok.txt", "test_files": ["tests/*.py"]}', "tests/test_a.py": "x = 1\n"})
        out, _, _ = run(p, {"kind": "build", "role": "builder"}, writes="project", known_tests=["tests/test_a.py"])
        self.assertEqual(failed(out), ["check-command"])
        (p.root / "ok.txt").write_text("ok")
        (p.root / "tests" / "test_a.py").unlink()
        out, _, _ = run(p, {"kind": "build", "role": "builder"}, writes="project", known_tests=["tests/test_a.py"])
        self.assertEqual(failed(out), ["tests-kept"])

    def test_a_build_without_a_check_command_fails(self):
        p = project()
        out, _, _ = run(p, {"kind": "build", "role": "builder"}, writes="project")
        self.assertEqual(failed(out), ["check-command"])

    def test_a_check_must_give_a_verdict_and_a_stopped_step_has_no_floor(self):
        p = project()
        out, _, _ = run(p, {"kind": "user-check", "role": "qa"}, {"status": "done", "verdict": "none"}, writes="checks")
        self.assertEqual(failed(out), ["verdict-given"])
        out, _, _ = run(p, {"kind": "design", "outputs": ["team/work/design.md"]}, {"status": "stopped"})
        self.assertEqual(failed(out), [])


@unittest.skipUnless(checks.isolation_available(), "this machine has no isolation tool")
class Isolation(unittest.TestCase):
    def test_a_check_command_writes_only_in_the_project_and_reaches_no_outside_host(self):
        p = project()
        outside = pathlib.Path.home() / ".team-isolation-test"
        code, _, isolated = checks.isolated(f"echo x > inside.txt && echo x > {outside}", p.root)
        self.assertTrue(isolated)
        self.assertNotEqual(code, 0)
        self.assertTrue((p.root / "inside.txt").exists())
        self.assertFalse(outside.exists())
        probe = ("import urllib.request\ntry:\n    urllib.request.urlopen('https://example.com', timeout=5); print('REACHED')\n"
                 "except Exception: print('blocked')\n")
        (p.root / "probe.py").write_text(probe)
        code, output, _ = checks.isolated("python3 probe.py", p.root)
        self.assertIn("blocked", output)


class Repo(unittest.TestCase):
    def test_a_plain_folder_becomes_a_repository_with_an_ignore_file(self):
        import tempfile
        root = pathlib.Path(tempfile.mkdtemp(prefix="team-test-"))
        MADE.append(root)
        (root / "a.txt").write_text("x")
        did = checks.ensure_repo(root, ["node_modules", ".git"])
        self.assertTrue(any("git repository" in line for line in did))
        self.assertEqual((root / ".gitignore").read_text(), "node_modules/\n")
        self.assertTrue(checks.head(root))
        self.assertEqual(checks.ensure_repo(root, ["node_modules"]), [])


if __name__ == "__main__":
    unittest.main()
