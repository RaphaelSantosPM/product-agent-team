"""The structure the map promises: imports point one way, and only the harness folder names a harness."""
import ast
import pathlib
import re
import unittest

HOME = pathlib.Path(__file__).resolve().parent.parent
PACKAGE = HOME / "product_team"
# What each part may use, as docs/program-map.md says.
MAY_USE = {
    "plan": set(), "queues": set(), "render": set(), "prompts": set(), "store": set(), "roles": set(), "guard": set(),
    "checks": {"guard"}, "browser": set(), "background": set(), "harness": set(), "__init__": set(),
    "sources": set(), "outbox": set(), "view": set(), "doctor": {"browser", "checks", "guard", "harness"},
    "toolserver": {"harness", "browser", "sources"},
    "briefing": {"prompts", "roles", "harness"},
    "engine": {"plan", "queues", "render", "prompts", "store", "roles", "checks", "guard", "harness"},
    "evals": {"briefing", "browser", "checks", "plan", "roles", "engine", "harness", "store"},
    "cli": {"engine", "store", "render", "queues", "background", "checks", "harness", "briefing", "evals", "outbox", "doctor", "view"},
    "__main__": {"cli"},
}
HARNESS_WORDS = re.compile(r"claude|anthropic|\bopus\b|\bsonnet\b|\bhaiku\b|codex|openai|\bgpt\b|mcp__", re.I)


def uses(path):
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and (node.level or (node.module or "").startswith("product_team")):
            module = (node.module or "").replace("product_team", "").strip(".")
            names = [module.split(".")[0]] if module else [a.name for a in node.names]
            found.update(names)
        elif isinstance(node, ast.Import):
            found.update(a.name.split(".")[1] for a in node.names if a.name.startswith("product_team."))
    return found


class Structure(unittest.TestCase):
    def test_imports_point_one_way(self):
        for path in sorted(PACKAGE.glob("*.py")):
            part = path.stem
            self.assertIn(part, MAY_USE, f"{part} is a new part: add it to the map and to this test.")
            extra = uses(path) - MAY_USE[part] - {part}
            self.assertFalse(extra, f"{part} uses {sorted(extra)}, which the map does not allow.")

    def test_a_harness_adapter_uses_only_the_harness_package_and_the_guard(self):
        for path in sorted((PACKAGE / "harness").glob("*.py")):
            self.assertFalse(uses(path) - {"harness", "claude_code", "standin", "Outcome", "Call", "INSIDE_A_CALL", "guard"}, path.name)

    def test_only_the_harness_folder_names_a_harness(self):
        files = [*PACKAGE.glob("*.py"), *(HOME / "roles").rglob("*.md"), *(HOME / "skills").rglob("*.md"),
                 *(HOME / "schemas").glob("*.json"), *(HOME / "checks").glob("*.py")]
        for path in files:
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                self.assertIsNone(HARNESS_WORDS.search(line), f"{path.relative_to(HOME)}:{number} names a harness or a model: {line.strip()[:80]}")

    def test_the_program_needs_only_the_standard_library(self):
        import sys
        for path in PACKAGE.rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                        [node.module or ""] if isinstance(node, ast.ImportFrom) and not node.level else []
                for name in names:
                    top = name.split(".")[0]
                    known = getattr(sys, "stdlib_module_names", None)
                    if known is None:
                        self.skipTest("this Python cannot list its own standard library")
                    self.assertTrue(top in known or top == "product_team", f"{path.name} imports {name}")


if __name__ == "__main__":
    unittest.main()
