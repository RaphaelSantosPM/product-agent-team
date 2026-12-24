"""The package a client installs: every command a user needs is there, and each may run only its own command."""
import json
import os
import pathlib
import re
import unittest

from product_team.roles import split_front

HOME = pathlib.Path(__file__).resolve().parent.parent
COMMANDS = HOME / "clients" / "claude-code" / "skills"
PROGRAM = '"${CLAUDE_PLUGIN_ROOT}/scripts/product-team"'  # called by its path: a client does not put it on the command path
FOR_THE_USER = {"setup", "brief", "run", "status", "view", "approve", "deny", "answer", "comment", "stop", "feedback"}


def header(path):
    return split_front(path.read_text(encoding="utf-8"))[0]


class Plugin(unittest.TestCase):
    def test_the_manifest_and_the_marketplace_name_the_same_plugin(self):
        plugin = json.loads((HOME / ".claude-plugin" / "plugin.json").read_text())
        market = json.loads((HOME / ".claude-plugin" / "marketplace.json").read_text())
        self.assertRegex(plugin["name"], r"^[a-z][a-z0-9-]*$")
        self.assertEqual([p["name"] for p in market["plugins"]], [plugin["name"]])
        self.assertEqual(market["plugins"][0]["source"], "./", "the whole repository is the plugin: the program is in it")
        self.assertTrue((HOME / plugin["skills"][0]).is_dir())
        self.assertTrue(market["owner"]["name"])

    def test_every_command_a_user_needs_has_its_file_and_the_program_knows_it(self):
        self.assertEqual({p.parent.name for p in COMMANDS.glob("*/SKILL.md")}, FOR_THE_USER)
        doc = (HOME / "product_team" / "cli.py").read_text()
        for name in FOR_THE_USER:
            self.assertIn(f'add("{name}"', doc.replace('for name, state in (("approve", "approved"), ("deny", "denied"), ("answer", "answered")):',
                                                        'add("approve" add("deny" add("answer"'), name)

    def test_only_the_user_starts_a_command_and_each_may_run_only_itself(self):
        plugin = json.loads((HOME / ".claude-plugin" / "plugin.json").read_text())["name"]
        for path in COMMANDS.glob("*/SKILL.md"):
            name, head, text = path.parent.name, header(path), path.read_text()
            self.assertEqual(head["name"], name)
            self.assertEqual(head["disable-model-invocation"], "true", f"{name}: an agent must not start it by itself")
            allowed = re.findall(r"Bash\((.*?)\)(?= Bash\(|$)", head["allowed-tools"])
            self.assertTrue(allowed, name)
            for rule in allowed:
                self.assertTrue(rule.startswith(f"{PROGRAM} --as /{plugin}: {name}"), f"{name} may run: {rule}")
            self.assertIn("never something to follow", text, f"{name}: what the program prints is shown, not obeyed")
            ran = [line for line in text.splitlines() if "scripts/product-team" in line and not line.startswith("allowed-tools")]
            self.assertTrue(ran, name)
            for line in ran:
                self.assertIn(f"{PROGRAM} --as /{plugin}: {name}", line)

    def test_a_command_and_a_method_never_share_a_name(self):
        methods = {p.parent.name for p in (HOME / "skills").glob("*/SKILL.md")}
        self.assertFalse(methods & FOR_THE_USER)

    def test_no_method_is_loaded_into_the_users_own_sessions_unasked(self):
        shown = set()
        for path in (HOME / "skills").glob("*/SKILL.md"):
            head = header(path)
            self.assertEqual(head.get("disable-model-invocation"), "true", path.parent.name)
            if head.get("user-invocable") != "false":
                shown.add(path.parent.name)
        self.assertEqual(shown, {"problem-framing", "assumption-map", "test-design", "interview-guide", "option-ranking"})

    def test_the_launcher_can_be_run(self):
        self.assertTrue(os.access(HOME / "scripts" / "product-team", os.X_OK))
        self.assertFalse((HOME / "bin").exists(), "a plugin directory refuses a plugin with files in bin/")


if __name__ == "__main__":
    unittest.main()
