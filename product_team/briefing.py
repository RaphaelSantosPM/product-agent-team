"""The brief conversation: the planner reads what the user wrote, asks what would change the plan, and writes the brief.

One turn is one call. The conversation is kept in the project, so a turn can be a new
command each time (from any client) or one sitting in a terminal. How to hold the
conversation is in skills/brief; this part only passes the turns back and forth.
"""
from . import prompts, roles
from .harness import Call

PLANNER = ("You are the planner of a product team of agents, talking with the user before the team starts. "
           "The team will work for hours without them, from the brief you write together now.\n\n")


def fresh():
    return {"draft": "", "exchanges": [], "asked": [], "ready": False}


def turn(state, said, call, workdir, template, model):
    """Take what the user just said, ask the planner, and return its answer: {"questions", "brief", "ready"} or an error text.

    `state` is changed in place. `call` makes one recorded call and returns its outcome.
    """
    said = (said or "").strip()
    if state["asked"]:  # what they said answers the questions of the turn before
        state["exchanges"].append({"asked": state["asked"], "answer": said})
        state["asked"] = []
    elif said:
        state["draft"] = (state["draft"] + "\n\n" + said).strip()
    out = call(Call(role="pm", instructions=PLANNER + roles.skill("brief-conversation"), workdir=str(workdir),
                    message=prompts.brief_message(state["draft"], state["exchanges"], template),
                    schema=roles.schema("brief"), tools=[], sandbox=False, **model),
               f"brief-{len(state['exchanges']) + 1}")
    if not out.ok:
        return None, out.error
    answer = out.result
    state["asked"] = [q["question"] for q in answer.get("questions", [])]
    state["reach"] = answer.get("reach") or {"web": True, "sites": [], "why": ""}
    state["ready"] = bool(answer.get("ready")) or not state["asked"]
    return answer, ""


def reach_text(reach):
    """What the team may reach, as the user reads it before approving."""
    sites = ", ".join(reach.get("sites") or []) or "none"
    return (f"Reading the web: {'yes' if reach.get('web', True) else 'no'}. Sites to download and install from: {sites}."
            + (f" {reach['why']}" if reach.get("why") else ""))


def host(text):
    """A host name out of whatever was written: an address, a name with a path, a name."""
    text = text.strip().lower()
    text = text.split("://", 1)[-1].split("/", 1)[0].split("@")[-1].split(":")[0]
    return text if text and all(part and part.replace("-", "").isalnum() for part in text.split(".")) and "." in text else ""


def as_text(answer):
    """The planner's questions, as the user reads them."""
    lines = []
    for n, q in enumerate(answer.get("questions", []), 1):
        lines += [f"{n}. {q['question']}", f"   Why it matters: {q['why']}", f"   If you skip it: {q['if_no_answer']}"]
    return "\n".join(lines)
