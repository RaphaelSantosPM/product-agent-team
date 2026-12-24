"""The Markdown pages a person reads: the plan, the decisions, what is waiting, and the status.

Pure text. No files, no calls.
"""

STATE_WORDS = {"new": "Not started", "running": "Working", "plan_ready": "The plan is ready and waits for your approval",
               "objectives_met": "Finished: the PM agent judged the objectives met",
               "all_waiting": "Paused: everything left is waiting for you",
               "blocked": "Stopped: the program could not go on by itself", "paused": "Stopped at your request"}


def _state(step):
    word = {"planned": "planned", "running": "in progress", "ready": "passed its checks, waits for the PM agent", "done": "accepted",
            "stuck": "stuck", "stopped": "stopped early", "parked": "set aside", "dropped": "dropped"}[step["status"]]
    if step["status"] == "planned" and step.get("sent_back"):
        word = "sent back by the PM agent"
    return word + (f", {step['rounds']} round(s)" if step.get("rounds") else "")


def plan_page(plan):
    lines = ["# Plan", "", "The stories and deliverables, written by the PM agent and changed as the work goes. "
             "The program rewrites this page; edits here are lost.", ""]
    if not plan:
        return "\n".join(lines + ["Nothing yet.", ""])
    lines += ["| Id | Story or deliverable | Made by | Checked by | State | Goal |", "| --- | --- | --- | --- | --- | --- |"]
    for s in plan.values():
        made = s["role"] + (" with " + ", ".join(s["group"]) if s.get("group") else "")
        checker = s["checker"]["role"] if s.get("checker") and "checker" not in s["waived"] else "nobody"
        clean = lambda text: text.replace("|", "/").replace("\n", " ")
        lines.append(f"| {s['id']} | {clean(s.get('title') or s['kind'])} | {made} | {checker} | {_state(s)} | {clean(s['goal'])[:220]} |")
    lines += ["", "## Acceptance criteria", ""]
    for s in plan.values():
        if s["acceptance"] and s["status"] != "dropped":
            lines += [f"**{s['id']}** {s.get('title', '')}", *[f"- {a}" for a in s["acceptance"]], ""]
    return "\n".join(lines) + "\n"


def decisions_page(decisions):
    lines = ["# Decisions of the PM agent", "", "Oldest first. Each says what was decided and why.", ""]
    for i, d in enumerate(decisions, 1):
        lines += [f"## Decision {i}", "", d.get("summary", ""), ""]
        for r in d.get("define_roles", []):
            lines.append(f"- Defined a specialist, {r['name']}: {r['summary']}")
        for s in d.get("add_deliverables", []):
            who = s["role"] + (" with " + ", ".join(s["group"]) if s.get("group") else "")
            lines.append(f"- Added {s['id']} \"{s.get('title', '')}\" ({who}, {s['kind']}): {s['goal']}")
        for x in d.get("accept", []):
            lines.append(f"- Accepted {x['id']}: {x.get('because', '')}")
        for x in d.get("send_back", []):
            lines.append(f"- Did not accept {x['id']}. Not met: {x.get('unmet', '')}")
        for x in d.get("drop", []):
            lines.append(f"- Dropped {x['id']}: {x.get('reason', '')}")
        for x in d.get("park", []):
            lines.append(f"- Set aside {x['id']}: {x.get('reason', '')}")
        for x in d.get("dispatch", []):
            lines.append(f"- Started {x['id']}" + (f": {x['instruction']}" if x.get("instruction") else ""))
        for w in d.get("waive_checks", []):
            lines.append(f"- Waived `{w['check']}` on {w['step_id']}: {w['reason']}")
        for e in d.get("rejected", []):
            lines.append(f"- The program rejected: {e}")
        lines.append("")
    return "\n".join(lines)


def queue_page(queue):
    lines = ["# Waiting for you", "",
             "The team keeps working while these wait. Reply with the `answer`, `approve` or `deny` command and the item's id.", ""]
    q = queue["questions"]
    lines += ["## Questions", ""]
    for item in q:
        reply = f" Your answer: {item['answer']}" if item["state"] == "answered" else ""
        lines.append(f"- **{item['id']}** ({item['state']}, from {item['from']}): {item['question']} "
                     f"The team works under this assumption: {item['working_assumption']}{reply}")
    lines += [] if q else ["None."]
    lines += ["", "## Waivers", "", "Checks the PM agent judged should not apply. Each is already in effect; deny one to tell the PM agent."]
    for item in queue["waivers"]:
        lines.append(f"- **{item['id']}** ({item['state']}): `{item['check']}` on {item['step_id']}. Reason: {item['reason']}")
    lines += [] if queue["waivers"] else ["None."]
    lines += ["", "## Changes to the scope", ""]
    for item in queue["scope_proposals"]:
        lines.append(f"- **{item['id']}** ({item['state']}): {item['proposal']} Reason: {item['reason']}")
    lines += [] if queue["scope_proposals"] else ["None."]
    lines += ["", "## Waiting to leave the machine", "", "Nothing here happens until you approve it. Approving an item that has a "
              "command runs exactly that command on your machine, as you, outside the sandbox. Read the command first; the "
              "description beside it was written by an agent."]
    for item in queue["outbox"]:
        lines += ["", f"- **{item['id']}** ({item['state']}, from {item['from']}): {item['action']} Why: {item['why']}"]
        if item.get("command"):
            lines.append(f"  - Command: `{item['command']}`")
            lines += [f"  - What the program can tell about it: {' '.join(item.get('about') or [])}"] if item.get("about") else []
            lines.append(f"  - To undo it: {item.get('undo') or 'not said'}")
        else:
            lines.append("  - It has no command: it is for you to do by hand. When it is done, say so with `answer`.")
        if item["state"] in ("done", "failed"):
            lines.append(f"  - What happened: {item['answer']}")
    lines += [] if queue["outbox"] else ["None."]
    if queue["comments"]:
        lines += ["", "## What you told the team", ""] + [f"- {c['text']}" for c in queue["comments"]]
    return "\n".join(lines) + "\n"


def usage(events):
    """Tokens, cost and time by role, from the event log."""  # one line per call
    by = {}
    for e in events:
        if e.get("event") != "call":
            continue
        row = by.setdefault(e.get("gen_ai.agent.name", "?"), {"calls": 0, "tokens_in": 0, "tokens_out": 0, "cost": 0.0, "seconds": 0.0})
        row["calls"] += 1
        row["tokens_in"] += e.get("gen_ai.usage.input_tokens", 0)
        row["tokens_out"] += e.get("gen_ai.usage.output_tokens", 0)
        row["cost"] += e.get("cost_usd", 0.0)
        row["seconds"] += e.get("duration_s", 0.0)
    return by


def status_text(run, plan, queue, events, waiting_count):
    lines = [STATE_WORDS.get(run["status"], run["status"]) + ".", ""]
    if run.get("note"):
        lines += [run["note"], ""]
    counts = {}
    for s in plan.values():
        counts[s["status"]] = counts.get(s["status"], 0) + 1
    order = ("done", "ready", "running", "planned", "stuck", "stopped", "parked", "dropped")
    words = {"done": "accepted", "ready": "passed and waiting for acceptance", "running": "in progress", "planned": "planned",
             "stuck": "stuck", "stopped": "stopped early", "parked": "set aside", "dropped": "dropped"}
    lines.append(f"Decisions: {run['decision_n']}. Stories and deliverables: "
                 + (", ".join(f"{counts[k]} {words[k]}" for k in order if counts.get(k)) or "none") + ".")
    lines.append(f"Waiting for you: {waiting_count} item(s). See team/queue.md.")
    by = usage(events)
    if by:
        lines += ["", "Use so far, by role:"]
        for role, r in sorted(by.items(), key=lambda kv: -kv[1]["cost"]):
            lines.append(f"  {role:<12} {r['calls']:>3} calls  {r['tokens_in']:>9,} in  {r['tokens_out']:>7,} out  "
                         f"${r['cost']:.2f}  {r['seconds'] / 60:.1f} min")
        lines.append(f"  {'total':<12} {sum(r['calls'] for r in by.values()):>3} calls  "
                     f"{sum(r['tokens_in'] for r in by.values()):>9,} in  {sum(r['tokens_out'] for r in by.values()):>7,} out  "
                     f"${sum(r['cost'] for r in by.values()):.2f}  {sum(r['seconds'] for r in by.values()) / 60:.1f} min")
    rows = by_deliverable(events)
    if rows:
        lines += ["", "Use so far, by story or deliverable (rounds, tokens, cost, time, files and folders it changed):"]
        for step_id, r in rows.items():
            title = (plan.get(step_id) or {}).get("title", "")[:34]
            lines.append(f"  {step_id:<5} {title:<34} {r['rounds']:>2} rounds  {r['tokens']:>9,} tokens  ${r['cost']:.2f}  "
                         f"{r['seconds'] / 60:>4.1f} min  {r['files']:>3} files in {r['folders']} folders")
    return "\n".join(lines)


def by_deliverable(events):
    """What each story or deliverable used, from the event log: rounds, tokens, cost, time, and how much it touched."""
    rows = {}
    for e in events:
        if e.get("event") != "step":
            continue
        row = rows.setdefault(e["step_id"], {"rounds": 0, "tokens": 0, "cost": 0.0, "seconds": 0.0, "files": 0, "folders": 0, "status": ""})
        row["rounds"] += e.get("rounds", 0)
        row["tokens"] += e.get("tokens", 0)
        row["cost"] += e.get("cost_usd", 0.0)
        row["seconds"] += e.get("duration_s", 0.0)
        row["files"], row["folders"], row["status"] = e.get("files_changed", 0), e.get("folders_changed", 0), e.get("status", "")
    return rows


def record_page(run, plan, queue):
    """The record of the run: what was made, how it was checked, what was decided on the user's behalf and what waits.

    It is written from what the program recorded, so the final report can be written from it
    without anyone re-reading the work.
    """
    clean = lambda text: " ".join(str(text).split())
    lines = ["# Record of the run", "", "The program writes this page from what it recorded: every story and deliverable, how it "
             "was checked, what nobody could check, the choices roles made, and what waits for the user. The final report is "
             "written from it. Edits here are lost.", ""]
    counts = {}
    for s in plan.values():
        counts[s["status"]] = counts.get(s["status"], 0) + 1
    words = {"done": "accepted", "ready": "passed, not yet accepted", "running": "in progress", "planned": "planned", "stuck": "stuck",
             "stopped": "stopped early", "parked": "set aside", "dropped": "dropped"}
    lines += ["## Where the work stands", "", ", ".join(f"{n} {words[k]}" for k, n in counts.items()) or "Nothing planned yet.", ""]
    lines += ["## Stories and deliverables", ""]
    for s in plan.values():
        kept = s.get("kept") or {}
        checker = kept.get("checked_by") or ((s.get("checker") or {}).get("role") if "checker" not in s["waived"] else "")
        lines += [f"### {s['id']} · {s.get('title') or s['kind']}", "",
                  f"- Made by the {s['role']}" + (f" with {', '.join(s['group'])}" if s.get("group") else "")
                  + (f", checked by the {checker}" if checker else ", checked by nobody") + f". State: {words[s['status']]}"
                  + (f", after {s['rounds']} round(s)." if s.get("rounds") else "."),
                  f"- Goal: {clean(s['goal'])}"]
        if s.get("accepted_because"):
            lines.append(f"- Accepted by the PM agent because: {clean(s['accepted_because'])}")
        if s.get("sent_back"):
            lines.append(f"- Sent back once by the PM agent. Not met then: {clean(s['sent_back'])}")
        if s["status"] in ("stuck", "stopped", "parked", "dropped") and s.get("last"):
            lines.append(f"- How it ended: {clean(s['last'].get('state', ''))}")
        if kept.get("summary"):
            lines.append(f"- What the maker reported: {clean(kept['summary'])}")
        for c in s.get("criteria") or []:
            lines.append(f"- Criterion {c['result']}: {clean(c['criterion'])} How: {clean(c['how'])}")
        for n in kept.get("not_checked", []):
            lines.append(f"- Not checked: {clean(n)}")
        for d in kept.get("choices", []):
            lines.append(f"- Choice made by a role: {clean(d.get('decision', ''))} Why: {clean(d.get('why', ''))}")
        for f in kept.get("open_points", []):
            lines.append(f"- Point left open [{f['severity']}], {clean(f['where'])}: {clean(f['what'])}")
        for pt in kept.get("plan_points", []):
            lines.append(f"- Plan point raised: {clean(pt.get('point', ''))} Why: {clean(pt.get('why', ''))}")
        for w in s["waived"]:
            lines.append(f"- Waived: `{w}`. The reason is under Waivers.")
        if kept.get("tokens"):
            lines.append(f"- Used: {kept['tokens']:,} tokens, ${kept['cost']:.2f}, {kept['seconds'] / 60:.1f} minutes; "
                         f"changed {kept['files']} files in {kept['folders']} folders.")
        lines.append("")
    sections = (("Waivers", "waivers", lambda w: f"`{w['check']}` on {w['step_id']}: {clean(w['reason'])}"),
                ("Questions, and the assumption the team worked under", "questions",
                 lambda q: f"{clean(q['question'])} Assumption: {clean(q['working_assumption'])}"
                           + (f" The user answered: {clean(q['answer'])}" if q.get("answer") else "")),
                ("Changes to the scope that were proposed", "scope_proposals",
                 lambda x: f"{clean(x['proposal'])} Why: {clean(x.get('reason', ''))}"),
                ("Waiting to leave the machine, and what left it", "outbox",
                 lambda o: f"{clean(o['action'])} Why: {clean(o.get('why', ''))}"
                           + (f" Command: `{clean(o['command'])}`." if o.get("command") else "")
                           + (f" What happened: {clean(o['answer'])}" if o["state"] in ("done", "failed") else "")))
    for title, key, text in sections:
        lines += [f"## {title}", ""]
        lines += [f"- **{i['id']}** ({i['state']}" + (f", from {i['from']}" if i.get("from") else "") + f"): {text(i)}"
                  for i in queue.get(key, [])] or ["None."]
        lines.append("")
    spent = [s["kept"] for s in plan.values() if (s.get("kept") or {}).get("tokens")]
    if spent:
        lines += ["## What the stories and deliverables used", "",
                  f"{sum(k['tokens'] for k in spent):,} tokens, ${sum(k['cost'] for k in spent):.2f}, "
                  f"{sum(k['seconds'] for k in spent) / 60:.0f} minutes of calls. The PM agent's own decisions come on top; "
                  "`status` shows the whole.", ""]
    return "\n".join(lines)
