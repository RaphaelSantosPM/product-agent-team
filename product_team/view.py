"""The viewer: one page that shows where a run went, what it used, and what every call was given and gave back.

`collect` turns what the run recorded into plain numbers and rows, so that they can be tested.
`page` puts them into one file that stands alone: no server, nothing loaded from anywhere, and
every text that came from a role or from a web page is shown as text and never run.
"""
import datetime
import hashlib
import json
import pathlib

TEMPLATE = pathlib.Path(__file__).with_name("view.html")
WORK = {"decision": "Deciding (PM agent)", "brief": "Brief conversation", "make": "Making", "check": "Checking",
        "group": "Group rounds", "ask": "Questions between roles", "other": "Other"}
TEXT_LIMIT = 40000   # characters of one prompt or one result kept in the page; the whole text stays in the call's folder
LARGEST = 15         # how many of the largest tool outputs are listed


def _cut(text, folder):
    text = text or ""
    return text if len(text) <= TEXT_LIMIT else text[:TEXT_LIMIT] + f"\n\n[cut here: {len(text):,} characters in all. The whole text is in {folder}]"


def _row(rows, name):
    return rows.setdefault(name, {"name": name, "calls": 0, "cost": 0.0, "tokens": 0, "seconds": 0.0})


def _count(row, cost, tokens, seconds, calls=1):
    row["calls"] += calls
    row["cost"] += cost or 0.0
    row["tokens"] += tokens or 0
    row["seconds"] += seconds or 0.0


def _ranked(rows):
    return sorted(({**r, "cost": round(r["cost"], 4), "seconds": round(r["seconds"], 1)} for r in rows.values()), key=lambda r: -r["cost"])


def collect(events, plan, queue, run, decisions, calls_folder, name="", status=""):
    """Everything the page shows, as plain data.

    Costs are what the harness reported, at list prices. Tokens in are everything a call read:
    new text, and text read again from the cache.
    """
    calls_folder = pathlib.Path(calls_folder)
    by_role, by_work, by_story, by_tool = {}, {}, {}, {}
    calls, instructions, largest = [], {}, []
    totals = {"cost": 0.0, "in": 0, "fresh": 0, "cached": 0, "out": 0, "seconds": 0.0, "calls": 0, "failed": 0, "waited": 0}
    for e in events:
        if e.get("event") == "call":
            total_in = e.get("gen_ai.usage.input_tokens", 0)
            cached = e.get("gen_ai.usage.cache_read.input_tokens", 0)
            written = e.get("gen_ai.usage.cache_creation.input_tokens", 0)
            out, cost, seconds = e.get("gen_ai.usage.output_tokens", 0), e.get("cost_usd", 0.0), e.get("duration_s", 0.0)
            role, step = e.get("gen_ai.agent.name", "?"), e.get("step_id", "")
            work = "decision" if e.get("decision") else e.get("phase") or ("brief" if "brief" in pathlib.Path(e.get("record", "")).name else "other")
            for rows, key in ((by_role, role), (by_work, WORK.get(work, work)), (by_story, step)):
                if key:
                    _count(_row(rows, key), cost, total_in + out, seconds)
            totals["cost"] += cost
            totals["in"] += total_in
            totals["fresh"] += max(total_in - cached - written, 0)
            totals["cached"] += cached
            totals["out"] += out
            totals["seconds"] += seconds
            totals["calls"] += 1
            totals["failed"] += not e.get("ok", True)
            totals["waited"] += e.get("error_kind") == "limit"
            folder = calls_folder / pathlib.Path(e.get("record", "")).name  # by its name, so a project that was moved still shows
            prompt = (folder / "prompt.md").read_text(encoding="utf-8", errors="replace") if (folder / "prompt.md").is_file() else ""
            told, _, message = prompt.partition("\n\n# Message\n\n")
            told = told.replace("# Instructions\n\n", "", 1)
            key = hashlib.sha1(told.encode("utf-8")).hexdigest()[:10] if told else ""
            if told:
                instructions[key] = _cut(told, folder.name)
            kept = {}
            if (folder / "outcome.json").is_file():
                try:
                    kept = json.loads((folder / "outcome.json").read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    kept = {}
            result = json.dumps(kept["result"], indent=1) if kept.get("result") is not None else kept.get("text", "")
            actions = kept.get("actions") or []
            for a in actions:
                tool = by_tool.setdefault(a["tool"], {"name": a["tool"], "calls": 0, "chars": 0, "stopped": 0})
                tool["calls"] += 1
                tool["chars"] += a.get("chars") or 0
                tool["stopped"] += not a["ok"]
                if a.get("chars"):
                    largest.append({"call": e.get("number"), "role": role, "step": step, "tool": a["tool"], "target": a["target"][:160], "chars": a["chars"]})
            calls.append({
                "n": e.get("number"), "at": e.get("ts", ""), "role": role, "step": step, "round": e.get("round", ""), "work": WORK.get(work, work),
                "model": e.get("gen_ai.response.model") or e.get("gen_ai.request.model", ""), "effort": e.get("effort", ""),
                "ok": e.get("ok", True), "error": e.get("error", ""), "seconds": seconds, "turns": e.get("turns", 0),
                "fresh": max(total_in - cached - written, 0), "cached": cached, "written": written, "out": out, "cost": round(cost, 4),
                "tools": e.get("tools") or {}, "tool_chars": e.get("tool_chars", 0), "stopped": e.get("stopped", 0),
                "told": key, "message": _cut(message, folder.name), "result": _cut(result, folder.name), "folder": folder.name,
                "actions": [{"tool": a["tool"], "target": a["target"][:200], "ok": a["ok"], "why": a.get("why", "")[:300],
                             "chars": a.get("chars"), "ms": a.get("ms")} for a in actions]})
        elif e.get("event") == "side_call" and e.get("tool") == "ask":
            tokens, cost, seconds = (e.get("tokens_in") or 0) + (e.get("tokens_out") or 0), e.get("cost") or 0.0, e.get("seconds") or 0.0
            for rows, key in ((by_role, e.get("asked", "?")), (by_work, WORK["ask"]), (by_story, e.get("step_id", ""))):
                if key:
                    _count(_row(rows, key), cost, tokens, seconds)
            totals["cost"] += cost
            totals["seconds"] += seconds
    finished = {}
    for e in events:
        if e.get("event") == "step":
            row = finished.setdefault(e["step_id"], {"rounds": 0})
            row["rounds"] += e.get("rounds", 0)
            row.update(files=e.get("files_changed", 0), folders=e.get("folders_changed", 0))
    stories = []
    for step_id, s in plan.items():
        used = by_story.get(step_id, {})
        stories.append({
            "id": step_id, "title": s.get("title") or s.get("kind", ""), "kind": s.get("kind", ""), "status": s.get("status", ""),
            "maker": " + ".join([s.get("role", ""), *s.get("group", [])]), "checker": (s.get("checker") or {}).get("role", ""),
            "verdict": s.get("verdict", ""), "rounds": finished.get(step_id, {}).get("rounds", 0), "waived": list(s.get("waived", [])),
            "cost": round(used.get("cost", 0.0), 4), "tokens": used.get("tokens", 0), "seconds": round(used.get("seconds", 0.0), 1),
            "calls": used.get("calls", 0), "files": finished.get(step_id, {}).get("files", 0), "folders": finished.get(step_id, {}).get("folders", 0)})
    titled = {s["id"]: s["title"] for s in stories}
    checks = [{"step": e.get("step_id", ""), "round": e.get("round", ""), "phase": e.get("phase", ""), "check": e.get("check", ""),
               "ok": e.get("ok", False), "waived": e.get("waived", False), "detail": e.get("detail", "")}
              for e in events if e.get("event") == "check"]
    stopped = [{"call": e.get("during"), "role": e.get("role", ""), "step": e.get("step_id", ""), "tool": e.get("tool", ""),
                "target": e.get("target", ""), "why": e.get("why", "")} for e in events if e.get("event") == "stopped"]
    waiting = {kind: [i for i in queue.get(kind, []) if i.get("state") in ("open", "in effect")]
               for kind in ("questions", "waivers", "scope_proposals", "outbox")}
    counts = {}
    for s in stories:
        counts[s["status"]] = counts.get(s["status"], 0) + 1
    return {
        "name": name, "status": status, "note": run.get("note", ""),
        "written": datetime.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M"),
        "first": calls[0]["at"] if calls else "", "last": calls[-1]["at"] if calls else "",
        "totals": {**totals, "cost": round(totals["cost"], 4), "seconds": round(totals["seconds"], 1),
                   "stories": len(stories), "accepted": counts.get("done", 0), "decisions": run.get("decision_n", 0),
                   "waiting": sum(len(v) for v in waiting.values()), "stopped": len(stopped),
                   "checks": len(checks), "checks_failed": sum(not c["ok"] and not c["waived"] for c in checks),
                   "checks_waived": sum(c["waived"] and not c["ok"] for c in checks)},
        "by_role": _ranked(by_role), "by_work": _ranked(by_work),
        "by_story": [{**r, "name": f"{r['name']} · {titled.get(r['name'], '')}".strip(" ·")} for r in _ranked(by_story)],
        "by_tool": sorted(by_tool.values(), key=lambda t: -t["chars"]),
        "largest": sorted(largest, key=lambda a: -a["chars"])[:LARGEST],
        "stories": stories, "checks": checks, "stopped": stopped, "waiting": waiting, "calls": calls, "instructions": instructions,
        "decisions": [{"n": d.get("n"), "summary": d.get("summary", ""), "status": d.get("status", ""), "rejected": d.get("rejected", [])}
                      for d in decisions],
    }


def page(data):
    """The page as one text. The data goes in as data, so nothing in it can act as part of the page."""
    # No "<", ">" or "&" is left as itself, so no text of the run can open or close a tag of the page.
    packed = json.dumps(data).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", packed)
