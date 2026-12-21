"""What waits for the user while the team keeps working.

Five lists: questions, scope proposals, waivers, the outbox, and the user's comments.
Pure data. No files, no calls, no printing.

Every item has an id (Q1, P1, W1, O1, C1), a state, and `told_pm`: whether the PM agent
has already been told about the user's reply.
"""

KINDS = {"questions": "Q", "scope_proposals": "P", "waivers": "W", "outbox": "O", "comments": "C"}


def empty():
    return {kind: [] for kind in KINDS}


def _add(queue, kind, item):
    item["id"] = f"{KINDS[kind]}{len(queue[kind]) + 1}"
    queue[kind].append(item)
    return item


def add_question(queue, question, working_assumption, source):
    """A question only the user can answer, with the assumption the team works under meanwhile."""
    for q in queue["questions"]:
        if q["question"].strip().lower() == question.strip().lower():
            return q
    return _add(queue, "questions", {"question": question, "working_assumption": working_assumption, "from": source,
                                     "state": "open", "answer": "", "told_pm": False})


def add_proposal(queue, proposal, reason, source):
    """A change to the objectives or the scope. Work continues inside the approved scope."""
    return _add(queue, "scope_proposals", {"proposal": proposal, "reason": reason, "from": source,
                                           "state": "open", "answer": "", "told_pm": False})


def add_waiver(queue, step_id, check, reason):
    """A check the PM agent judged should not apply. Already in effect; the user sees it and can object."""
    return _add(queue, "waivers", {"step_id": step_id, "check": check, "reason": reason, "from": "pm",
                                   "state": "in effect", "answer": "", "told_pm": False})


def add_outbox(queue, action, why, source):
    """Something that must leave the machine. Nothing happens until the user approves it."""
    return _add(queue, "outbox", {"action": action, "why": why, "from": source,
                                  "state": "open", "answer": "", "told_pm": False})


def add_comment(queue, text):
    """Something the user wants the PM agent to know."""
    return _add(queue, "comments", {"text": text, "from": "user", "state": "said", "answer": "", "told_pm": False})


def find(queue, item_id):
    for kind in KINDS:
        for item in queue[kind]:
            if item["id"].lower() == item_id.lower():
                return kind, item
    return None, None


def reply(queue, item_id, state, text=""):
    """Record the user's reply: 'answered', 'approved' or 'denied'. Returns the item, or None."""
    kind, item = find(queue, item_id)
    if not item:
        return None
    item.update(state=state, answer=text, told_pm=False)
    return item


def news_for_pm(queue):
    """What the user said since the PM agent was last told, as sentences. Marks each as told."""
    lines = []
    for kind in KINDS:
        for item in queue[kind]:
            if item["told_pm"]:
                continue
            if kind == "comments":
                lines.append(f"The user said: {item['text']}")
            elif item["state"] == "answered":
                subject = item.get("question") or item.get("proposal") or item.get("action")
                lines.append(f"The user answered {item['id']} ({subject}): {item['answer']}")
            elif item["state"] in ("approved", "denied"):
                subject = item.get("proposal") or item.get("action") or f"the waiver of {item.get('check')} on {item.get('step_id')}"
                lines.append(f"The user {item['state']} {item['id']} ({subject})" + (f": {item['answer']}" if item["answer"] else "."))
            else:
                continue
            item["told_pm"] = True
    return lines


def has_news(queue):
    """True if the user said or replied something the PM agent has not been told yet."""
    return any(not item["told_pm"] and item["state"] in ("said", "answered", "approved", "denied")
               for kind in KINDS for item in queue[kind])


def waiting(queue):
    """The items still waiting for the user, by kind."""
    return {kind: [i for i in queue[kind] if i["state"] in ("open", "in effect")] for kind in KINDS if kind != "comments"}


def count_waiting(queue):
    return sum(len(v) for v in waiting(queue).values())
