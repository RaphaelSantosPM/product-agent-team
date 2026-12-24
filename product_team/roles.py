"""Role files, skills and specialists, turned into instructions and a neutral list of tools.

The files live beside this package: roles/, roles/specialists/, skills/ and schemas/.
Nothing here names a harness or a model. Tool names are neutral words (read, search,
write, edit, shell, web, browser, device) that a harness adapter maps to its own tools.
"""
import json
import pathlib

HOME = pathlib.Path(__file__).resolve().parent.parent
# What a specialist may touch, for one the PM agent defines on the spot.
ACCESS = {
    "advise": {"tools": ["read", "search", "write", "web"], "writes": "notes",
               "text": "You advise. You read the project and write only your own notes."},
    "check": {"tools": ["read", "search", "write", "edit", "shell", "browser"], "writes": "checks",
              "text": "You check. You may run the product and add checks. You do not change the product."},
    "build": {"tools": ["read", "search", "write", "edit", "shell", "browser", "web"], "writes": "project",
              "text": "You build. You may change the product's files while your step runs."},
}


def split_front(text):
    """Return (header dict, body) for a file that starts with a '---' header."""
    if not text.startswith("---"):
        return {}, text.strip()
    _, head, body = text.split("---", 2)
    data, parent = {}, None
    for line in head.strip().splitlines():
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        key, _, value = line.strip().partition(":")
        value = value.strip()
        if len(value) > 1 and value[0] == value[-1] == '"':
            value = value[1:-1].replace('\\"', '"')
        elif value.startswith("[") and value.endswith("]"):
            value = [v.strip() for v in value[1:-1].split(",") if v.strip()]
        elif value in ("{}", ""):
            value = {} if value == "{}" or indent == 0 else value
        if indent and isinstance(data.get(parent), dict):
            data[parent][key] = value
        else:
            data[key] = value
            parent = key
    return data, body.strip()


def role_path(name):
    for path in (HOME / "roles" / f"{name}.md", HOME / "roles" / "specialists" / f"{name}.md"):
        if path.is_file():
            return path
    return None


def header(name):
    path = role_path(name)
    return split_front(path.read_text(encoding="utf-8"))[0] if path else {}


def core():
    """The core roles, with what each is for."""
    return {p.stem: split_front(p.read_text(encoding="utf-8"))[0].get("summary", "")
            for p in sorted((HOME / "roles").glob("*.md")) if not p.name.startswith("_")}


def library():
    """The specialists that come with the team, with what each is for."""
    return {p.stem: split_front(p.read_text(encoding="utf-8"))[0].get("summary", "")
            for p in sorted((HOME / "roles" / "specialists").glob("*.md"))}


def summary(name, defined=None):
    if defined and name in defined:
        return defined[name]["summary"]
    return header(name).get("summary", "")


def schema(name):
    return json.loads((HOME / "schemas" / f"{name}.schema.json").read_text(encoding="utf-8"))


def shared_rules():
    return (HOME / "roles" / "_shared.md").read_text(encoding="utf-8").strip()


def skill(name):
    return split_front((HOME / "skills" / name / "SKILL.md").read_text(encoding="utf-8"))[1]


def skills():
    """The skills that come with the team, with what each is for."""
    return {p.parent.name: split_front(p.read_text(encoding="utf-8"))[0].get("description", "")
            for p in sorted((HOME / "skills").glob("*/SKILL.md"))}


def decision_instructions():
    """The PM agent's instructions for a decision: no tools, no shared rules for role work."""
    return split_front(role_path("pm").read_text(encoding="utf-8"))[1]


def compose(name, kind, defined=None, extra=(), without=()):
    """Instructions, neutral tools and write scope for one role doing one kind of step.

    Returns {"instructions", "tools", "writes", "skills"}. `defined` holds the specialists the
    PM agent defined in this run, by name. `extra` names skills the PM agent chose for this work,
    loaded on top of the ones the role always uses for this kind. `without` names skills to leave
    out, for an eval that measures what a skill adds.
    """
    chosen = [s for s in extra if (HOME / "skills" / s / "SKILL.md").is_file() and s not in without]
    if defined and name in defined and not role_path(name):
        spec = defined[name]
        access = ACCESS[spec["access"]]
        body = (f"You are the {spec['name']} of this team, a specialist brought in for this work.\n\n{spec['summary']}\n\n"
                f"## What you know and look for\n\n{spec['knows']}\n\n## What you may touch\n\n{access['text']}")
        parts = [shared_rules(), "# Your role\n\n" + body] + [f"# Skill: {s}\n\n{skill(s)}" for s in chosen]
        return {"instructions": "\n\n".join(parts), "tools": list(access["tools"]), "writes": access["writes"], "skills": chosen}
    path = role_path(name)
    if not path:
        raise KeyError(f"There is no role named {name}.")
    head, body = split_front(path.read_text(encoding="utf-8"))
    tools = (head.get("tools_by_kind") or {}).get(kind) or head.get("tools_when_authoring" if name == "pm" else "tools", [])
    writes = head.get("writes") or ACCESS.get(head.get("access", ""), {}).get("writes") or "notes"
    skills = [s for s in (head.get("skills_by_kind") or {}).get(kind, []) if s not in without]
    skills += [s for s in chosen if s not in skills]
    parts = [shared_rules(), "# Your role\n\n" + body] + [f"# Skill: {s}\n\n{skill(s)}" for s in skills]
    return {"instructions": "\n\n".join(parts), "tools": list(tools), "writes": writes, "skills": list(skills)}
