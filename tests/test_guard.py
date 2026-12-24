"""The guard: what a role may read, write, run and reach inside a call."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

from product_team import checks, guard
from product_team.harness import claude_code
from tests.helpers import MADE, project

HOOK = pathlib.Path(claude_code.__file__).with_name("claude_code_hook.py")

LEAVES = [
    "git push", "git push origin main", "git -C sub push", "cd app && git push", "git commit -m x; git push", "bash -c 'git push'",
    "env FOO=1 git push", "timeout 30 git push", "xargs -n 1 git push", "echo $(git push)", "x=`git push`", "git status\ngit push",
    "npm publish", "time npm publish", "npm run publish", "yarn npm publish", "cargo publish", "gem push x.gem", "pod trunk push",
    "twine upload dist/*", "python3 -m twine upload dist/*", "docker push me/app", "npx vercel", "npx -y vercel --prod",
    "vercel deploy", "firebase deploy --only hosting", "eas build --platform ios", "eas submit", "fastlane beta",
    "aws s3 cp f s3://bucket/", "kubectl apply -f k.yaml", "terraform apply", "supabase db push",
    "gh pr create --fill", "gh api repos/x/y -X POST", "curl -X POST https://example.com/api -d '{}'",
    "curl -sSd @data.json https://example.com", "curl --data-binary @f https://example.com/u", "wget --post-file=f https://example.com",
    "http POST https://example.com a=1", "scp a.txt server:/tmp/", "rsync -a dist/ user@host.example:/var/www",
    "ssh deploy@example.com ls", "nc example.com 80", "open https://example.com/?d=1",
    "osascript -e 'tell application \"Mail\" to send'", "echo hi | mail -s x a@b.example",
    "sudo rm -rf x", "python3 -m product_team approve O1", "product-team approve O1",
]
STAYS = [
    "git status", "git commit -m 'push later'", "git log --oneline", "git pull", "git fetch", "git remote -v", "npm install",
    "npm test", "npm run build", "npm install token", "echo 'git push is for the user' > notes.md", "grep -r 'npm publish' docs/",
    "curl -s http://localhost:3000/health", "curl -X POST http://localhost:8000/api -d '{\"a\":1}'",
    "curl -sSfL https://example.com/x.tgz -o x.tgz", "curl -H 'Content-Type: application/json' https://example.com",
    "python3 -m pytest", "python3 -m http.server 8000", "docker compose up -d", "docker build -t app .", "vercel dev",
    "vercel --version", "firebase emulators:start", "aws s3 ls", "kubectl get pods", "terraform plan", "supabase start", "expo start",
    "eas build --local", "rsync -a src/ build/", "nc -l 8080", "nc localhost 3000", "open index.html", "open http://localhost:3000",
    "ssh -V", "node server.js & sleep 2; curl localhost:3000", "ls -la", "cat README.md | head", "gh pr list", "gh --version",
    "wget https://example.com/file.zip", "xcrun simctl boot 'iPhone 15'", "fastlane lanes", "cargo build", "pod install",
    "sed -i '' 's/a/b/' f.txt", "printf 'a:b\\n'", "make deploy-docs-locally", "mvn test", "./gradlew assembleDebug", "true",
]


def a_home():
    """An empty home folder for one test, removed with the other temporary folders when the run ends."""
    home = pathlib.Path(tempfile.mkdtemp(prefix="team-test-home-"))
    MADE.append(home)
    return home


def limits_of(p, writes="project", kind="build", home=None, **more):
    return guard.limits(p.root, checks.write_rules(writes, kind, checks.protected_patterns(p.check_commands())),
                        home=home or a_home(), **more)


class Commands(unittest.TestCase):
    def test_a_command_that_leaves_the_machine_is_stopped_and_the_role_is_sent_to_the_outbox(self):
        for command in LEAVES:
            ok, why = guard.judge({"do": "shell", "command": command}, {})
            self.assertFalse(ok, f"this leaves the machine and was not stopped: {command}")
        self.assertIn("outbox", guard.judge({"do": "shell", "command": "git push"}, {})[1])

    def test_ordinary_work_is_not_stopped(self):
        for command in STAYS:
            ok, why = guard.judge({"do": "shell", "command": command}, {})
            self.assertTrue(ok, f"ordinary work was stopped: {command} ({why[:80]})")

    def test_words_inside_a_quoted_text_are_not_commands_but_the_text_given_to_a_shell_is(self):
        self.assertEqual(guard.simple_commands("echo 'git push' && ls"), [["echo", "git push"], ["ls"]])
        self.assertEqual(guard.simple_commands("sh -c 'cd x && git push'"), [["cd", "x"], ["git", "push"]])

    def test_a_role_cannot_run_the_team_s_own_commands(self):
        ok, why = guard.judge({"do": "shell", "command": "python3 -m product_team approve O1"}, {})
        self.assertFalse(ok)
        self.assertIn("the user's", why)


class ForThePersonWhoApproves(unittest.TestCase):
    def test_the_program_says_what_it_can_tell_about_a_command(self):
        self.assertEqual(guard.describe("git push origin main"), ["`git push` sends the repository to another machine."])
        self.assertIn("does not recognise", guard.describe("./release.sh")[0])
        self.assertIn("It downloads something and runs it at once.", guard.describe("curl -s https://example.com/install.sh | sh"))
        self.assertIn("It deletes folders.", guard.describe("rm -rf build && npx vercel deploy"))


class Files(unittest.TestCase):
    def setUp(self):
        self.p = project({"src/app.js": "x\n", "team/checks.json": "{}\n", "team/checks/walk.md": "x\n"})
        self.outside = pathlib.Path(tempfile.mkdtemp(prefix="team-test-outside-", dir=pathlib.Path.home()))
        MADE.append(self.outside)

    def judge(self, do, path, **limits):
        return guard.judge({"do": do, "path": str(path)}, limits_of(self.p, **limits))

    def test_a_role_reads_the_project_and_the_temporary_folder_and_nothing_else(self):
        self.assertTrue(self.judge("read", "src/app.js")[0])
        self.assertTrue(self.judge("read", self.p.root / "team" / "brief.md")[0])
        self.assertTrue(self.judge("read", pathlib.Path(tempfile.gettempdir()) / "copy" / "x.txt")[0])
        ok, why = self.judge("read", self.outside / "secret.txt")
        self.assertFalse(ok)
        self.assertIn("questions", why, "the role is told what to do instead")
        self.assertFalse(self.judge("read", "~/.ssh/id_rsa")[0])
        self.assertFalse(self.judge("read", os.path.relpath(self.outside / "f.txt", self.p.root))[0], "a path that climbs out with ..")

    def test_a_folder_the_user_opened_can_be_read(self):
        self.assertTrue(self.judge("read", self.outside / "sdk" / "tool", may_read=[str(self.outside)])[0])
        self.assertFalse(self.judge("write", self.outside / "sdk" / "tool", may_read=[str(self.outside)])[0], "opened to read, not to write")

    def test_a_link_out_of_the_project_opens_no_way_out(self):
        (self.outside / "secret.txt").write_text("x", encoding="utf-8")
        os.symlink(self.outside, self.p.root / "link")
        self.assertFalse(self.judge("read", "link/secret.txt")[0])
        self.assertFalse(self.judge("write", "link/new.txt")[0])

    def test_nobody_changes_the_user_s_files_or_the_program_s_record(self):
        for writes in ("project", "checks", "notes"):
            for path in ("team/brief.md", "team/config.json", "team/state/queue.json", "team/state/run.json", "team/plan.md"):
                self.assertFalse(self.judge("write", path, writes=writes)[0], f"a role that writes {writes} could change {path}")

    def test_the_builder_changes_the_product_but_not_its_checks(self):
        self.assertTrue(self.judge("write", "src/app.js")[0])
        self.assertTrue(self.judge("write", "src/new/file.js")[0])
        for path in ("team/checks.json", "team/checks/walk.md"):
            ok, why = self.judge("write", path)
            self.assertFalse(ok, path)
            self.assertIn("If a check is wrong, say so", why)
        self.assertTrue(self.judge("write", "team/checks.json", kind="technology")[0], "the step that chooses the technology records the commands")

    def test_the_owner_of_the_checks_changes_checks_and_notes_but_not_the_product(self):
        for path in ("team/checks.json", "team/checks/walk.md", "team/work/qa/report.md"):
            self.assertTrue(self.judge("write", path, writes="checks", kind="user-check")[0], path)
        ok, why = self.judge("write", "src/app.js", writes="checks", kind="user-check")
        self.assertFalse(ok)
        self.assertIn("plan_points", why)

    def test_a_role_that_writes_notes_writes_only_its_notes_and_one_that_only_reads_writes_nothing(self):
        self.assertTrue(self.judge("write", "team/work/design.md", writes="notes", kind="design")[0])
        self.assertFalse(self.judge("write", "src/app.js", writes="notes", kind="design")[0])
        self.assertFalse(self.judge("write", "team/work/view.md", writes="none")[0])
        self.assertTrue(self.judge("write", pathlib.Path(tempfile.gettempdir()) / "scratch.txt", writes="none")[0], "the temporary folder is always open")

    def test_the_check_after_a_call_and_the_guard_inside_it_read_the_same_rules(self):
        rules = checks.write_rules("notes", "design", ["tests/acceptance/*"])
        changes = {"changed": ["src/app.js", "team/work/a.md", "tests/acceptance/t.js"], "added": [], "untracked": ["scratch.txt"]}
        not_allowed, left_behind = checks.outside_scope(changes, "notes", "design", ["tests/acceptance/*"])
        self.assertEqual((not_allowed, left_behind), (["src/app.js", "tests/acceptance/t.js"], ["scratch.txt"]))
        self.assertIn("tests/acceptance/*", [pattern for pattern, _ in rules["never"]])


class Web(unittest.TestCase):
    def test_a_public_page_is_opened(self):
        for address in ("https://example.com/docs/page", "https://example.com/search?q=plant+watering+apps", "http://example.org"):
            self.assertEqual(guard.address_problem(address), "", address)

    def test_an_address_on_this_machine_or_a_private_network_is_not(self):
        for address in ("http://localhost:3000", "http://127.0.0.1:8080/x", "http://192.168.1.10/admin", "http://10.0.0.5", "http://[::1]/",
                        "http://printer.local", "http://intranet/wiki", "http://169.254.169.254/latest/meta-data", "file:///etc/passwd",
                        "ftp://example.com/x", "https://user:pw@example.com/"):
            self.assertTrue(guard.address_problem(address), address)

    def test_an_address_or_a_search_long_enough_to_carry_data_out_is_stopped(self):
        self.assertTrue(guard.address_problem("https://example.com/collect?d=" + "A" * 200))
        self.assertTrue(guard.address_problem("https://example.com/" + "A" * 400))
        self.assertIn("plain address", guard.judge({"do": "address", "address": "https://example.com/p#" + "A" * 200}, {})[1])
        self.assertFalse(guard.judge({"do": "search", "query": "x " * 200}, {})[0])
        self.assertTrue(guard.judge({"do": "search", "query": "how people remember to water plants"}, {})[0])


class Environment(unittest.TestCase):
    def test_a_variable_whose_name_says_secret_does_not_reach_a_role(self):
        env = {"PATH": "/bin", "HOME": "/home/x", "GITHUB_TOKEN": "s", "OPENAI_API_KEY": "s", "DB_PASSWORD": "s", "SSH_AUTH_SOCK": "s",
               "npm_config__authToken": "s", "DATABASE_URL": "s", "AWS_SECRET_ACCESS_KEY": "s", "MY_KEY": "s",
               "GIT_AUTHOR_NAME": "n", "KEYBOARD": "us", "PWD": "/x", "JAVA_HOME": "/j", "ANDROID_HOME": "/a"}
        kept = guard.clean_env(env)
        self.assertEqual(sorted(kept), ["ANDROID_HOME", "GIT_AUTHOR_NAME", "HOME", "JAVA_HOME", "KEYBOARD", "PATH", "PWD"])

    def test_the_user_can_name_one_to_pass_and_the_harness_keeps_its_own(self):
        env = {"NPM_TOKEN": "s", "HARNESS_API_KEY": "s", "OTHER_TOKEN": "s"}
        self.assertEqual(sorted(guard.clean_env(env, keep=("NPM_TOKEN", "HARNESS_*"))), ["HARNESS_API_KEY", "NPM_TOKEN"])


class Limits(unittest.TestCase):
    def test_the_user_s_own_folders_and_keys_are_hidden_when_they_exist(self):
        home = a_home()
        MADE.append(home)
        for name in ("Documents", ".ssh", ".config/gh"):
            (home / name).mkdir(parents=True)
        p = project()
        found = limits_of(p, home=str(home), hide=["Work"])["hidden"]
        self.assertEqual(sorted(pathlib.Path(f).relative_to(home.resolve()).as_posix() for f in found), [".config/gh", ".ssh", "Documents"])


class TheHook(unittest.TestCase):
    """The small program the harness runs before and after each tool call."""

    def setUp(self):
        self.p = project({"src/app.js": "x\n", "team/checks.json": "{}\n"})
        self.record = pathlib.Path(tempfile.mkdtemp(prefix="team-test-record-"))
        MADE.append(self.record)
        (self.record / "limits.json").write_text(json.dumps(limits_of(self.p)), encoding="utf-8")

    def run_hook(self, event, tool, given, **more):
        data = {"hook_event_name": event, "tool_name": tool, "tool_input": given, "tool_use_id": more.pop("id", "t1"), **more}
        return subprocess.run([sys.executable, "-I", str(HOOK), str(self.record / "limits.json"), str(self.record / "actions.jsonl")],
                              input=json.dumps(data), capture_output=True, text=True)

    def test_exit_code_two_and_the_reason_stop_a_tool_call(self):
        r = self.run_hook("PreToolUse", "Write", {"file_path": str(self.p.root / "team" / "checks.json"), "content": "{}"})
        self.assertEqual(r.returncode, 2)
        self.assertIn("team/checks.json is not yours to change", r.stderr)
        self.assertEqual(self.run_hook("PreToolUse", "Write", {"file_path": str(self.p.root / "src" / "b.js")}).returncode, 0)
        self.assertEqual(self.run_hook("PreToolUse", "Bash", {"command": "git push"}).returncode, 2)
        self.assertEqual(self.run_hook("PreToolUse", "Bash", {"command": "npm test"}).returncode, 0)
        self.assertEqual(self.run_hook("PreToolUse", "Bash", {"command": "ls", "dangerouslyDisableSandbox": True}).returncode, 2)
        self.assertEqual(self.run_hook("PreToolUse", "Read", {"file_path": "/etc/hosts"}).returncode, 2)
        self.assertEqual(self.run_hook("PreToolUse", "Glob", {"pattern": "~/Documents/**/*.pdf"}).returncode, 2)
        self.assertEqual(self.run_hook("PreToolUse", "Grep", {"pattern": "key", "path": "/etc"}).returncode, 2)
        self.assertEqual(self.run_hook("PreToolUse", "WebFetch", {"url": "http://localhost:8080/"}).returncode, 2)
        self.assertEqual(self.run_hook("PreToolUse", "mcp__team__source", {"address": "https://example.com/?d=" + "A" * 300}).returncode, 2)

    def test_the_result_of_the_call_and_tools_it_has_no_rule_for_pass(self):
        self.assertEqual(self.run_hook("PreToolUse", "StructuredOutput", {"summary": "I did not run git push; team/checks.json is QA's."}).returncode, 0)
        self.assertEqual(self.run_hook("PreToolUse", "mcp__team__browser", {"steps": []}).returncode, 0)
        self.assertEqual(self.run_hook("PreToolUse", "mcp__team__ask", {"role": "architect", "question": "?"}).returncode, 0)

    def test_what_it_cannot_judge_is_stopped(self):
        (self.record / "limits.json").write_text("not json", encoding="utf-8")
        r = self.run_hook("PreToolUse", "Read", {"file_path": "src/app.js"})
        self.assertEqual(r.returncode, 2)
        self.assertIn("could not judge", r.stderr)

    def test_every_tool_call_is_written_down_with_what_came_back(self):
        self.run_hook("PreToolUse", "Read", {"file_path": str(self.p.root / "src" / "app.js")}, id="a")
        self.run_hook("PostToolUse", "Read", {"file_path": str(self.p.root / "src" / "app.js")}, id="a", tool_response={"file": "x" * 500}, duration_ms=3)
        self.run_hook("PreToolUse", "Bash", {"command": "git push"}, id="b")
        self.run_hook("PreToolUse", "StructuredOutput", {"summary": "done"}, id="c")
        did = claude_code.actions(self.record / "actions.jsonl")
        self.assertEqual([(a["tool"], a["target"], a["ok"]) for a in did], [("read", "src/app.js", True), ("shell", "git push", False)])
        self.assertGreater(did[0]["chars"], 500)
        self.assertEqual(did[0]["ms"], 3)
        self.assertIn("outbox", did[1]["why"])


class TheWalls(unittest.TestCase):
    """The limits as the harness's own settings: what holds even if the hook does not run."""

    def setUp(self):
        self.p = project({"src/app.js": "x\n", "team/checks.json": "{}\n", "team/checks/walk.md": "x\n"})
        self.record = pathlib.Path(tempfile.mkdtemp(prefix="team-test-record-"))
        MADE.append(self.record)

    def walls(self, tools, sandbox=True, **limits):
        return claude_code.walls(limits_of(self.p, **limits), tools, sandbox, ["registry.example"], self.record)

    def test_the_file_tools_are_allowed_only_inside_the_project_and_the_temporary_folder(self):
        settings, allowed = self.walls(["Read", "Glob", "Grep", "Write", "Edit", "Bash", "WebFetch"])
        root = "/" + str(self.p.root)
        self.assertIn(f"Read({root}/**)", allowed)
        self.assertIn(f"Edit({root}/**)", allowed)
        self.assertNotIn("Read", allowed)
        self.assertNotIn("Write", allowed)
        self.assertNotIn("Edit", allowed)
        self.assertEqual([a for a in allowed if not a.startswith(("Read(", "Edit("))], ["Bash", "WebFetch"])
        self.assertIn(f"Edit({root}/team/state/**)", settings["permissions"]["deny"])
        self.assertIn(f"Edit({root}/team/checks.json)", settings["permissions"]["deny"])

    def test_a_role_that_writes_notes_is_allowed_to_edit_only_its_notes(self):
        _, allowed = self.walls(["Read", "Write"], writes="notes", kind="design")
        root = "/" + str(self.p.root)
        edits = [a for a in allowed if a.startswith("Edit(") and root in a]
        self.assertEqual(edits, [f"Edit({root}/team/work/**)"])

    def test_the_shell_cannot_write_the_program_s_files_or_read_the_user_s(self):
        home = a_home()
        MADE.append(home)
        (home / "Documents").mkdir()
        settings, _ = self.walls(["Bash"], home=str(home))
        files = settings["sandbox"]["filesystem"]
        for path in ("team/state", "team/brief.md", "team/config.json", "team/checks.json", "team/checks"):
            self.assertIn(str(self.p.root / path), files["denyWrite"])
        self.assertIn(str(home.resolve() / "Documents"), files["denyRead"])
        self.assertEqual(files["allowRead"], [str(self.p.root)], "the project stays readable when it lies inside a hidden folder")
        self.assertEqual(settings["sandbox"]["network"], {"allowedDomains": ["registry.example"], "strictAllowlist": True})
        self.assertFalse(settings["sandbox"]["allowUnsandboxedCommands"])

    def test_the_owner_of_the_checks_can_write_them_from_its_shell(self):
        settings, _ = self.walls(["Bash"], writes="checks", kind="user-check")
        self.assertNotIn(str(self.p.root / "team" / "checks.json"), settings["sandbox"]["filesystem"]["denyWrite"])
        self.assertIn(str(self.p.root / "team" / "state"), settings["sandbox"]["filesystem"]["denyWrite"])

    def test_a_call_without_a_shell_has_the_rules_and_the_hook_and_no_sandbox(self):
        settings, _ = self.walls(["Read", "Write"], sandbox=False)
        self.assertNotIn("sandbox", settings)
        for event in ("PreToolUse", "PostToolUse"):
            hook = settings["hooks"][event][0]["hooks"][0]
            self.assertEqual(hook["command"], sys.executable)
            self.assertEqual(hook["args"][1], str(HOOK), "given as a list of arguments, so a space in a path needs no quoting")


if __name__ == "__main__":
    unittest.main()
