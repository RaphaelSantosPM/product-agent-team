"""The browser driver, on a small invented page. Needs a browser on this machine."""
import pathlib
import tempfile
import unittest

from product_team import browser

from tests.helpers import MADE

PAGE = """<!doctype html><title>Counter (invented)</title>
<button id="add" onclick="add()">Add one</button> <input placeholder="Your name" oninput="localStorage.name = this.value; show()">
<p id="out"></p>
<script>
function show() { document.getElementById('out').innerText = 'Count: ' + (localStorage.count || 0) + ', name: ' + (localStorage.name || 'none'); }
function add() { localStorage.count = Number(localStorage.count || 0) + 1; show(); }
show();
</script>"""


@unittest.skipUnless(browser.find(), "no browser on this machine")
class Walk(unittest.TestCase):
    def setUp(self):
        self.root = pathlib.Path(tempfile.mkdtemp(prefix="team-test-")).resolve()
        MADE.append(self.root)
        (self.root / "page.html").write_text(PAGE)
        self.pictures = self.root / "team" / "work" / "screens"

    def walk(self, steps, profile=None):
        return "\n".join(browser.walk(browser.find(), self.root, steps, self.pictures, 390, 844, profile))

    def test_click_type_read_and_picture(self):
        out = self.walk([{"do": "open", "target": "page.html"}, {"do": "click", "target": "Add one"}, {"do": "click", "target": "Add one"},
                         {"do": "type", "target": "Your name", "text": "Ana"}, {"do": "read"}, {"do": "picture", "name": "after"},
                         {"do": "click", "target": "Remove"}, {"do": "open", "target": "https://example.com"}])
        self.assertIn('the page title is "Counter (invented)"', out)
        self.assertIn("Count: 2, name: Ana", out)
        self.assertIn("team/work/screens/after.png", out)
        self.assertGreater((self.pictures / "after.png").stat().st_size, 1000)
        self.assertIn('nothing on the page matches "Remove"', out)
        self.assertIn("is not a file of this project or an address on this machine", out)

    def test_saved_data_survives_a_real_close_only_within_a_session(self):
        profile = tempfile.mkdtemp(prefix="team-test-profile-")
        MADE.append(profile)
        self.walk([{"do": "open", "target": "page.html"}, {"do": "click", "target": "Add one"}], profile)
        again = self.walk([{"do": "open", "target": "page.html"}, {"do": "read"}], profile)
        self.assertIn("Count: 1", again)
        self.assertIn("Its saved data is kept", again)
        fresh = self.walk([{"do": "open", "target": "page.html"}, {"do": "read"}])
        self.assertIn("Count: 0", fresh)

    def test_only_this_project_and_this_machine(self):
        self.assertRegex(self.walk([{"do": "open", "target": "page.html"}]).splitlines()[0],
                         r"^The browser is \w+ \d+, the one installed on this machine, run without a window, at 390 by 844 points\.")
        self.assertIsNone(browser.address(self.root, "/etc/hosts"))
        self.assertIsNone(browser.address(self.root, "../outside.html"))
        self.assertIsNone(browser.address(self.root, "http://localhost.example.com/"))
        self.assertEqual(browser.address(self.root, "http://localhost:8000/x"), "http://localhost:8000/x")
        self.assertTrue(browser.address(self.root, "page.html").startswith("file://"))


if __name__ == "__main__":
    unittest.main()
