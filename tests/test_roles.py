import unittest

from product_team import roles


class Roles(unittest.TestCase):
    def test_core_roles_and_library(self):
        self.assertEqual(set(roles.core()), {"pm", "researcher", "designer", "builder", "qa"})
        self.assertIn("architect", roles.library())
        self.assertTrue(all(roles.core().values()))

    def test_a_role_gets_the_shared_rules_its_body_and_the_skills_of_the_kind(self):
        qa = roles.compose("qa", "user-check")
        self.assertEqual(qa["skills"], ["user-check", "usability-walk", "design-bar"])
        self.assertIn("# Skill: usability-walk", qa["instructions"])
        self.assertIn(roles.shared_rules()[:80], qa["instructions"])
        self.assertEqual(qa["writes"], "checks")
        self.assertIn("browser", qa["tools"])
        self.assertIn("browser", roles.compose("builder", "build", {})["tools"])  # a builder sees what it built, without starting a browser itself
        self.assertEqual(roles.compose("qa", "other")["skills"], [])

    def test_a_check_of_sources_can_read_the_web_and_has_no_shell(self):
        tools = roles.compose("qa", "evidence-check")["tools"]
        self.assertIn("web", tools)
        self.assertNotIn("shell", tools)
        self.assertIn("shell", roles.compose("qa", "user-check")["tools"])

    def test_write_scopes(self):
        self.assertEqual(roles.compose("builder", "build")["writes"], "project")
        self.assertEqual(roles.compose("designer", "design")["writes"], "notes")
        self.assertEqual(roles.compose("architect", "architecture")["writes"], "notes")

    def test_the_pm_agent_decides_without_tools_and_authors_with_them(self):
        self.assertNotIn("# Skill", roles.decision_instructions())
        authoring = roles.compose("pm", "product-definition")
        self.assertIn("write", authoring["tools"])
        self.assertIn("product-definition", authoring["skills"])

    def test_a_specialist_defined_on_the_spot(self):
        spec = {"name": "payments", "summary": "Knows how card payments fail.", "knows": "Sessions and tokens.", "access": "advise"}
        made = roles.compose("payments", "other", {"payments": spec})
        self.assertIn("Sessions and tokens.", made["instructions"])
        self.assertEqual(made["writes"], "notes")
        self.assertNotIn("shell", made["tools"])
        with self.assertRaises(KeyError):
            roles.compose("wizard", "other")

    def test_schemas_load(self):
        for name in ("decision", "role-result", "view", "response"):
            self.assertEqual(roles.schema(name)["type"], "object")


    def test_the_library_has_specialists_and_each_can_be_called(self):
        self.assertEqual(sorted(roles.library()), ["architect", "data", "reviewer", "security"])
        for name in roles.library():
            made = roles.compose(name, "other")
            self.assertIn("# Your role", made["instructions"])
            self.assertTrue(roles.summary(name))
        self.assertEqual(roles.compose("reviewer", "structure-check")["writes"], "checks")  # it may add a failing case, not fix the product
        self.assertEqual(roles.compose("data", "other")["writes"], "notes")

    def test_the_pm_agent_can_give_a_maker_a_skill_from_the_library(self):
        listed = roles.skills()
        for name in ("problem-framing", "assumption-map", "test-design", "interview-guide", "option-ranking", "final-report", "brief-conversation"):
            self.assertIn(name, listed)
            self.assertTrue(listed[name])
        made = roles.compose("researcher", "findings", {}, ["assumption-map", "no-such-skill", "evidence-records"])
        self.assertEqual(made["skills"], ["evidence-records", "assumption-map"])
        self.assertIn("# Skill: assumption-map", made["instructions"])
        spec = {"name": "payments", "summary": "s", "knows": "k", "access": "advise"}
        self.assertIn("# Skill: option-ranking", roles.compose("payments", "other", {"payments": spec}, ["option-ranking"])["instructions"])
        self.assertEqual(roles.compose("pm", "report")["skills"], ["final-report"])

    def test_who_reads_the_web(self):
        for name, kind in (("researcher", "findings"), ("designer", "design"), ("builder", "build"), ("qa", "evidence-check")):
            self.assertIn("web", roles.compose(name, kind)["tools"], name)
        self.assertNotIn("web", roles.compose("qa", "user-check")["tools"])


if __name__ == "__main__":
    unittest.main()
