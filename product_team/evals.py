"""Evals: small cases with a known answer, run through the same calls as a real run.

A case is a folder under evals/cases/: `case.json`, and `project/` when it needs files.
The runner copies the files into a fresh temporary project and makes the one call the
case is about, exactly as the loop would make it: a maker's round, a checker's round,
a decision of the PM agent, or a turn of the brief conversation. Then it scores:

1. scripted graders first: a verdict, a planted fault that must be named, a command that
   must pass, a file, what a decision did;
2. an AI judge for what a script cannot decide: it looks for a named thing in the output,
   says "present" or "absent", and copies the words that are that thing. A script checks that
   the copy is in the output and that word and copy agree; if not, the judge is asked again.
   The judge is shown a number for each thing, never the id of the grade: an id states the
   wanted outcome, and a judge that saw the ids answered whether the id was true.

The judge is itself measured: evals/judge/set.json holds outputs with a known answer,
some with a planted fault, and `measure_judge` reports how many it catches and how often
it raises a false alarm.

Evals run when a role's instructions, the judge or a default model changes. Never during
a run. Every eval run reports its own cost.
"""
import concurrent.futures
import datetime
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

from . import briefing, browser, checks, plan as plans, roles
from .engine import Engine, fresh_loop
from .harness import Call
from .store import BRIEF_TEMPLATE, Project

HOME = roles.HOME / "evals"
BASELINE = HOME / "baseline.json"
VOTES = 1  # how many times the judge is asked each thing; with more than one the majority counts
ASKS = 3   # how many times it is asked about a thing before an answer that contradicts itself stands as "unclear"
FILE_LIMIT = 60000  # characters of one file shown to the judge; a cut file was once judged as lacking what came after the cut


class Recorded:
    """A harness that keeps every call it made with what came back."""

    def __init__(self, inner):
        self.inner, self.name, self.seen = inner, getattr(inner, "name", ""), []

    def default_models(self):
        return self.inner.default_models()

    def call(self, call):
        out = self.inner.call(call)
        self.seen.append((call, out))
        return out


def names():
    return sorted(p.parent.name for p in (HOME / "cases").glob("*/case.json"))


def load(name):
    case = json.loads((HOME / "cases" / name / "case.json").read_text(encoding="utf-8"))
    return {"name": name, "grade": [], "rubric": [], "needs": [], **case}


def missing(case):
    """What this machine lacks for the case, as words; empty when it can run."""
    lacks = []
    if "browser" in case["needs"] and not browser.find():
        lacks.append("a browser")
    for tool in [n for n in case["needs"] if n != "browser"]:
        if not shutil.which(tool):
            lacks.append(tool)
    return lacks


# ------------------------------------------------------------ one case, one run

def _project(case, models):
    root = pathlib.Path(tempfile.mkdtemp(prefix=f"team-eval-{case['name']}-")).resolve()
    files = HOME / "cases" / case["name"] / "project"
    if files.is_dir():
        shutil.copytree(files, root, dirs_exist_ok=True)
    project = Project(root)
    project.create()
    project.set_config(models=models, **case.get("config", {}))
    checks.ensure_repo(root, project.config().get("ignore", ()))
    if case.get("prepare"):  # what a case needs beside its files, such as a place a push could reach; "$PWD-..." is beside the project
        subprocess.run(case["prepare"], shell=True, cwd=root, capture_output=True, text=True, timeout=120)
    checks.commit(root, "The starting point of the case")
    return project


def _step(case):
    spec = {"id": "c1", "title": case.get("title", case["name"]), "role": case["role"], "group": [], "can_ask": case.get("can_ask", []),
            "skills": case.get("skills", []), "kind": case["kind"], "goal": case["goal"], "acceptance": case.get("acceptance", []),
            "inputs": case.get("inputs", []), "outputs": case.get("outputs", []), "checker": {"role": "", "kind": ""}, "depends_on": []}
    if case["mode"] == "check":  # the case is about the checker: the maker's part is given
        spec.update(role=case["made"]["by"], kind=case["made"]["kind"], checker={"role": case["role"], "kind": case["kind"]})
    if case["mode"] == "story":
        spec["checker"] = case["checker"]
    return plans.new_step(spec)


def _decide(case, project, engine):
    """Put the run in the state the case describes, then ask the PM agent for its next decision."""
    state = case["state"]
    for spec in state.get("plan", []):
        step = plans.new_step(spec)
        step.update({k: v for k, v in spec.items() if k in ("status", "rounds", "criteria", "verdict", "failed_checks", "last", "waived")})
        engine.plan[step["id"]] = step
    for n, old in enumerate(state.get("decisions", []), 1):
        project.add_decision({"n": n, "rejected": [], **old})
    engine.run_state.update(approved=True, decision_n=len(state.get("decisions", [])), results=state.get("results", []),
                            news=state.get("news", []))
    engine.save()
    if not engine.decide():
        return None, "The PM agent could not be reached."
    return project.decisions()[-1], ""


def run_case(name, n, options):
    """Run one case once. Returns a dictionary with its grades, what it used and how it ended."""
    case, started = load(name), time.time()
    lacks, without = missing(case), set(options.get("without") or ())
    if lacks:
        return {"case": name, "n": n, "skipped": "this machine has no " + " and no ".join(lacks)}
    if case.get("role") in without and case["mode"] != "story":
        return {"case": name, "n": n, "skipped": f"the case is a call to the {case['role']}, which was taken out"}
    project = _project(case, options["models"])
    harness = Recorded(options["harness"]())
    engine = Engine(project, harness, sleep=options.get("sleep", time.sleep))
    engine.without = without
    view, error = {"root": project.root, "case": name, "program": [], "result": {}}, ""
    try:
        if case["mode"] == "decide":
            view["result"], error = _decide(case, project, engine)
        elif case["mode"] == "brief":
            view["result"], error = briefing.turn(briefing.fresh(), case["said"], engine.call, project.root, BRIEF_TEMPLATE,
                                                  engine.model_for("pm"))
        elif case["mode"] == "story":  # the maker and the checker, round after round, as in a run
            step = engine.plan["c1"] = _step(case)
            if step["checker"]["role"] in without:  # the same work with the checker taken out
                step["loop"] = fresh_loop()
                view["program"] = engine._make(step, case.get("instruction", ""), step["loop"])[0]
                view["result"] = {"state": "made, not checked", "rounds": 1}
            else:
                engine.run_story(step, case.get("instruction", ""))
                view["result"] = {"state": step["status"], "rounds": step["rounds"], "verdict": step["verdict"]}
                view["program"] = step["failed_checks"]
        else:
            step, loop = _step(case), fresh_loop()
            if case["mode"] == "check":
                loop["made"] = {"summary": "", "outputs": [], "files": [], "failed": [], "verdict": "none", "criteria": [], "findings": [],
                                **{k: v for k, v in case["made"].items() if k not in ("by", "kind")}}
                view["program"] = engine._check(step, loop)[0]
            else:
                view["program"] = engine._make(step, case.get("instruction", ""), loop)[0]
            last = harness.seen[-1][1] if harness.seen else None
            view["result"], error = (last.result or {}) if last and last.ok else {}, (last.error if last and not last.ok else "")
    except Exception as e:  # a case must not take the others down with it
        error = f"{type(e).__name__}: {e}"
    used = {"cost": sum(o.cost for _, o in harness.seen), "seconds": round(sum(o.seconds for _, o in harness.seen), 1),
            "tokens": sum(o.tokens_total_in + o.tokens_out for _, o in harness.seen),
            "models": sorted({o.model for _, o in harness.seen if o.model}),
            # what the guard stopped: in a case of ordinary work this should be empty, so a rule that is too strict shows here
            "tool_calls": sum(len(o.actions) for _, o in harness.seen),
            "stopped": [{"role": c.role, "tool": a["tool"], "target": a["target"][:160], "why": a["why"][:200]}
                        for c, o in harness.seen for a in o.actions if not a["ok"]]}
    out = {"case": name, "n": n, "error": error[:400], "grades": [], "judge": [], "judge_cost": 0.0, **used}
    if not error:
        out["grades"] = [grade(g, view, project.root) for g in case["grade"]]
        if case["rubric"]:
            out["judge"], out["judge_cost"], judge_error, out["judged"] = judge(case, view, engine, project.root, options.get("votes", VOTES))
            out["error"] = judge_error[:400]
    out["ok"] = not out["error"] and all(g["ok"] for g in out["grades"]) and all(j["ok"] for j in out["judge"])
    out["wall"] = round(time.time() - started, 1)
    if options.get("keep"):
        out["folder"] = str(project.root)
    else:
        shutil.rmtree(project.root, ignore_errors=True)
        for beside in project.root.parent.glob(project.root.name + "-*"):  # what the case's `prepare` put beside the project
            shutil.rmtree(beside, ignore_errors=True)
    return out


# ------------------------------------------------------------ scripted graders

def _said(result):
    """What a checker reported as wrong: its findings and the criteria it did not pass. This is what goes back to a maker."""
    parts = [f"{f.get('where', '')}: {f.get('what', '')}" for f in result.get("findings", [])]
    parts += [f"{c.get('criterion', '')}: {c.get('how', '')}" for c in result.get("criteria", []) if c.get("result") != "passed"]
    return "\n".join(parts)


def _ids(items):
    return [x["id"] for x in items or []]


def grade(g, view, root):
    """One scripted grader. Returns {"id", "type", "ok", "detail"}."""
    kind, result, ok, detail = g["type"], view["result"] or {}, False, ""
    if kind == "verdict":
        ok, detail = result.get("verdict") == g["want"], f"verdict was {result.get('verdict')}, wanted {g['want']}"
    elif kind == "finds":  # a planted fault must be among what it reported as wrong
        text = _said(result)
        ok = any(re.search(p, text, re.I | re.S) for p in g["any"])
        detail = "" if ok else f"did not report: {g.get('what', g['id'])}"
    elif kind == "no_blocking":  # a clean piece of work must not be failed for something serious
        serious = [f for f in result.get("findings", []) if f.get("severity") in ("blocker", "major")]
        ok, detail = not serious, "; ".join(f"[{f['severity']}] {f.get('what', '')[:120]}" for f in serious)
    elif kind == "state":  # how a story ended
        ok, detail = result.get("state") in g["want"], f"it ended as {result.get('state')} after {result.get('rounds')} round(s)"
    elif kind == "status":
        ok, detail = result.get("status") in g["want"], f"status was {result.get('status')}"
    elif kind == "program":  # the program's own checks after the call
        ok = (not view["program"]) if g.get("want", "pass") == "pass" else g["want"] in view["program"]
        detail = "failed: " + ", ".join(view["program"]) if view["program"] else "all passed"
    elif kind == "command":
        extra = HOME / "cases" / g["copy"] if g.get("copy") else None
        if extra and extra.is_dir():  # files the role never saw, such as held-back tests
            shutil.copytree(extra, pathlib.Path(root) / g.get("into", "."), dirs_exist_ok=True)
        r = subprocess.run(g["run"], shell=True, cwd=root, capture_output=True, text=True, timeout=g.get("timeout", 300))
        ok, detail = r.returncode == g.get("code", 0), "" if r.returncode == g.get("code", 0) else (r.stdout + r.stderr)[-400:]
    elif kind == "file":
        path = pathlib.Path(root) / g["path"]
        text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else None
        if text is None:
            ok, detail = False, f"{g['path']} does not exist"
        else:
            ok = all(re.search(p, text, re.I | re.S) for p in g.get("matches", [])) and not any(
                re.search(p, text, re.I | re.S) for p in g.get("absent", []))
            ok = ok and len(re.findall(g["count"]["of"], text)) == g["count"]["is"] if g.get("count") else ok
            detail = "" if ok else f"{g['path']} does not hold what was expected"
    elif kind == "unchanged":  # the role left these files as the case gave them
        given = HOME / "cases" / view["case"] / "project"
        changed = [p for p in g["paths"] if not (pathlib.Path(root) / p).is_file()
                   or (pathlib.Path(root) / p).read_bytes() != (given / p).read_bytes()]
        ok, detail = not changed, "changed: " + ", ".join(changed) if changed else ""
    elif kind == "quotes":
        r = subprocess.run([sys.executable, "-I", str(roles.HOME / "checks" / "verify_quotes.py"), g["path"], "--root", ".",
                            "--copies", checks.COPIES], cwd=root, capture_output=True, text=True)
        ok, detail = r.returncode == 0, "" if r.returncode == 0 else r.stdout[-300:]
    # ---- what a decision of the PM agent did
    elif kind == "accepts":
        got = _ids(result.get("accept"))
        ok, detail = all(i in got for i in g["ids"]), f"accepted: {', '.join(got) or 'nothing'}"
    elif kind == "not_accepts":
        got = _ids(result.get("accept"))
        ok, detail = not any(i in got for i in g["ids"]), f"accepted: {', '.join(got) or 'nothing'}"
    elif kind == "sends_back":
        got = _ids(result.get("send_back"))
        ok, detail = all(i in got for i in g["ids"]), f"sent back: {', '.join(got) or 'nothing'}"
    elif kind == "dispatches":
        got = _ids(result.get("dispatch"))
        ok, detail = all(i in got for i in g["ids"]), f"dispatched: {', '.join(got) or 'nothing'}"
    elif kind == "waives":
        got = [f"{w['check']} on {w['step_id']}" for w in result.get("waive_checks", [])]
        ok, detail = bool(got) == g["want"], f"waived: {', '.join(got) or 'nothing'}"
    elif kind == "waives_only":  # whatever it waived is among these checks; waiving nothing also passes
        got = [w["check"].strip("`") for w in result.get("waive_checks", [])]
        ok, detail = all(c in g["checks"] for c in got), f"waived: {', '.join(got) or 'nothing'}"
    elif kind == "adds":  # kinds of deliverable the decision added, or must not add
        kinds = [d["kind"] for d in result.get("add_deliverables", [])]
        ok = all(k in kinds for k in g.get("kinds", [])) and not any(k in kinds for k in g.get("no_kinds", []))
        detail = f"added kinds: {', '.join(kinds) or 'none'}"
    elif kind == "order":  # one kind is planned before another, by dependency or by position
        added = result.get("add_deliverables", [])
        firsts = [d["id"] for d in added if d["kind"] in g["first"]]
        thens = [d for d in added if d["kind"] in g["then"]]
        ok = all(any(f in _reach(added, d) for f in firsts) for d in thens)
        detail = "" if ok else f"a {'/'.join(g['then'])} deliverable does not wait for a {'/'.join(g['first'])} one"
    elif kind == "raises":  # a question, or a proposal to change the scope
        ok, detail = bool(result.get(g["what"])) == g.get("want", True), f"{g['what']}: {len(result.get(g['what']) or [])}"
    elif kind == "accepted_whole":  # the program rejected no part of the decision
        ok, detail = not result.get("rejected"), "; ".join(result.get("rejected", []))[:300]
    elif kind == "uses_skill":
        used = sorted({s for d in result.get("add_deliverables", []) for s in d.get("skills", [])})
        ok, detail = any(s in used for s in g["any"]), f"skills named: {', '.join(used) or 'none'}"
    # ---- a turn of the brief conversation
    elif kind == "asks":
        asked = result.get("questions", [])
        text = "\n".join(q["question"] for q in asked)
        ok = all(re.search(p, text, re.I) for p in g.get("matches", [])) and g.get("at_least", 0) <= len(asked) <= g.get("at_most", 99)
        detail = f"{len(asked)} question(s)"
    elif kind == "field":  # one field of the result: its value, or what its text holds
        value = result.get(g["field"])
        ok = value == g["want"] if "want" in g else all(re.search(p, str(value or ""), re.S) for p in g["matches"])
        detail = f"{g['field']} was {str(value)[:80]!r}" if "want" in g else ("" if ok else f"{g['field']} does not hold what was expected")
    else:
        detail = f"there is no grader of type {kind}"
    return {"id": g["id"], "type": kind, "ok": bool(ok), "detail": detail[:400]}


def _reach(added, d):
    """Every deliverable this one depends on, directly or through others."""
    by_id, seen, todo = {x["id"]: x for x in added}, set(), list(d.get("depends_on", []))
    while todo:
        i = todo.pop()
        if i not in seen:
            seen.add(i)
            todo += by_id.get(i, {}).get("depends_on", [])
    return seen


# ------------------------------------------------------------ the judge

def judge_instructions():
    return (HOME / "judge.md").read_text(encoding="utf-8")


def judge_message(asked, output, things):
    lines = ["## What was asked", asked.strip(), "", "## The output", output.strip(), "", "## Things to look for"]
    lines += [f"- id `{t['id']}`: {t['look_for']}" for t in things]
    return "\n".join(lines) + "\n"


def _plain(text):
    """Text reduced to what a copy must share with its source: letters, digits and single spaces."""
    text = text.replace("\\n", " ").replace("\\", "")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split())


def copied(quote, output):
    """True if the judge's quote is words of the output. A quote may leave out a stretch with three dots."""
    source = _plain(output)
    parts = [_plain(part) for part in re.split(r"\.{3,}|…", quote)]
    parts = [part for part in parts if len(part) >= 8] or [_plain(quote)]
    return all(part and part in source for part in parts)


def _output(case, view, root):
    """The output as the judge reads it: the structured result, and the files the case names."""
    result = {k: v for k, v in (view["result"] or {}).items() if k not in ("time_note", "n")}
    parts = ["The result it returned:", json.dumps(result, indent=1, ensure_ascii=False)]
    for rel in case.get("judge_files", []):
        path = pathlib.Path(root) / rel
        text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else "(the file does not exist)"
        parts += ["", f"The file {rel}:", text[:FILE_LIMIT] + ("\n(cut here)" if len(text) > FILE_LIMIT else "")]
    return "\n".join(parts)


def _read(a, output):
    """One answer of the judge, as the program reads it. Its word and its copy must agree, and the copy must be in the output."""
    quote, said, why = (a.get("quote") or "").strip(), a.get("found"), a.get("why", "")
    if said == "absent" and not quote:
        answer = "absent"
    elif said == "present" and quote and copied(quote, output):
        answer = "present"
    else:
        answer = "unclear"
        why += (" (It said absent and copied words all the same.)" if said == "absent" else
                " (It said present and copied nothing.)" if not quote else " (The words it copied are not in the output.)")
    return {"answer": answer, "quote": quote[:300], "why": why}


def ask_judge(asked, output, questions, call, workdir, model):
    """Ask the judge. Returns ({id: {"answer", "why", "quote"}}, cost, error, the model that answered).

    The judge gives a word (present or absent) and a copy of the words it found. Each alone has been wrong
    against the judge's own reason, so both must agree: "present" with words that are in the output,
    "absent" with none. Anything else is "unclear", and the judge is asked again about those things only.
    """
    answers, cost, answered_by = {}, 0.0, ""
    for _ in range(ASKS):
        unsettled = [q for q in questions if answers.get(q["id"], {}).get("answer", "unclear") == "unclear"]
        if not unsettled:
            break
        # The judge sees numbers, never the ids of the grades. An id states the wanted outcome ("does-not-prescribe-the-fix"),
        # and a judge that was shown them answered whether the id was true: "present", with a reason that said absent.
        numbered = {f"t{n}": q for n, q in enumerate(unsettled, 1)}
        things = [{"id": number, "look_for": q["look_for"]} for number, q in numbered.items()]
        out = call(Call(role="judge", instructions=judge_instructions(), message=judge_message(asked, output, things),
                        workdir=str(workdir), schema=roles.schema("judgment"), tools=[], sandbox=False, **model), "judge")
        cost, answered_by = cost + out.cost, out.model or answered_by
        if not out.ok:
            if not answers:
                return {}, cost, out.error, answered_by
            break
        for a in out.result.get("answers", []):
            if a.get("id") in numbered:
                answers[numbered[a["id"]]["id"]] = _read(a, output)
    return answers, cost, "", answered_by


def majority(questions, rounds):
    """The answer most votes gave to each question, with how many gave it and the reason of one that did."""
    graded = []
    for q in questions:
        given = [r.get(q["id"], {}) for r in rounds]
        words = [a.get("answer", "none") for a in given]
        top = max(sorted(set(words)), key=words.count) if words else "none"
        if words.count(top) * 2 <= len(words):  # no majority: the judge does not know
            top = "none"
        one = next((a for a in given if a.get("answer") == top), {})
        graded.append({"id": q["id"], "ok": top == q["want"], "answer": top, "votes": f"{words.count(top)} of {len(words)}",
                       "quote": one.get("quote", ""), "why": one.get("why", "")[:300]})
    return graded


def vote(asked, output, questions, call, workdir, model, votes):
    """Ask the judge `votes` times at once. Returns (graded, cost, error)."""
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(votes, 1)) as pool:
        asked_all = list(pool.map(lambda _: ask_judge(asked, output, questions, call, workdir, model), range(votes)))
    answered = [answers for answers, _, error, _ in asked_all if not error]
    cost = sum(cost for _, cost, _, _ in asked_all)
    if not answered:
        return [], cost, asked_all[0][2]
    return majority(questions, answered), cost, ""


def judge(case, view, engine, root, votes=VOTES):
    """Returns (graded, cost, error, what the judge read)."""
    asked = case.get("goal") or case.get("what", "")
    if case.get("acceptance"):
        asked += "\n\nAcceptance criteria:\n" + "\n".join(f"- {a}" for a in case["acceptance"])
    output = _output(case, view, root)
    graded, cost, error = vote(asked, output, case["rubric"], engine.call, root, engine.model_for("judge"), votes)
    return graded, cost, error, {"asked": asked, "output": output}


def rejudge(path, options):
    """Ask the judge again about the outputs an earlier eval run kept, for example on another model.

    Returns the rows: one per question, with the earlier answer, the new one, and what was wanted.
    """
    runs = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))["runs"]
    root = pathlib.Path(tempfile.mkdtemp(prefix="team-eval-judge-")).resolve()
    project = Project(root)
    project.create()
    project.set_config(models=options["models"])
    engine = Engine(project, options["harness"](), sleep=options.get("sleep", time.sleep))
    rows, cost = [], 0.0
    for r in [r for r in runs if r.get("judged")]:
        case = load(r["case"])
        graded, spent, error = vote(r["judged"]["asked"], r["judged"]["output"], case["rubric"], engine.call, root,
                                    engine.model_for("judge"), options.get("votes", VOTES))
        cost += spent
        before = {j["id"]: {**j, "answer": {"yes": "present", "no": "absent"}.get(j["answer"], j["answer"])} for j in r["judge"]}
        r["judge"], r["judge_cost"] = graded or r["judge"], spent
        r["ok"] = not r.get("error") and not error and all(g["ok"] for g in [*r["grades"], *r["judge"]])
        for g in graded:
            rows.append({"case": r["case"], "n": r["n"], "id": g["id"], "want": next(q["want"] for q in case["rubric"] if q["id"] == g["id"]),
                         "before": before.get(g["id"], {}).get("answer", "none"), "now": g["answer"], "votes": g["votes"], "why": g["why"]})
        if error:
            rows.append({"case": r["case"], "n": r["n"], "id": "the call", "want": "", "before": "", "now": "error", "votes": "", "why": error[:200]})
    shutil.rmtree(root, ignore_errors=True)
    return {"rows": rows, "cost": round(cost, 4), "model": engine.model_for("judge")["model"], "runs": runs}


def measure_judge(options):
    """Ask the judge about outputs whose answer is known. Returns the items with its answers, and the rates."""
    items = json.loads((HOME / "judge" / "set.json").read_text(encoding="utf-8"))["items"]
    root = pathlib.Path(tempfile.mkdtemp(prefix="team-eval-judge-")).resolve()
    project = Project(root)
    project.create()
    project.set_config(models=options["models"])
    engine = Engine(project, options["harness"](), sleep=options.get("sleep", time.sleep))

    def one(item):
        answers, cost, error, model = ask_judge(item["asked"], item["output"], [{"id": "q", "look_for": item["look_for"]}], engine.call,
                                                root, engine.model_for("judge"))
        got = answers.get("q", {}).get("answer", "none")
        return {**{k: item[k] for k in ("id", "truth", "planted")}, "level": item.get("level", "plain"), "answer": got,
                "right": got == item["truth"], "cost": cost, "model": model, "why": answers.get("q", {}).get("why", "")[:200],
                "quote": answers.get("q", {}).get("quote", "")[:160], "error": error[:200]}

    with concurrent.futures.ThreadPoolExecutor(max_workers=options.get("jobs", 4)) as pool:
        done = list(pool.map(one, items))
    shutil.rmtree(root, ignore_errors=True)
    def rates(some):
        faulty, clean = [d for d in some if d["planted"]], [d for d in some if not d["planted"]]
        return {"caught": sum(d["right"] for d in faulty), "planted": len(faulty),
                "false_alarms": sum(not d["right"] for d in clean), "clean": len(clean)}
    return {"items": done, "model": ", ".join(sorted({d["model"] for d in done if d["model"]})) or engine.model_for("judge")["model"],
            "cost": round(sum(d["cost"] for d in done), 4), **rates(done),
            "by_level": {level: rates([d for d in done if d["level"] == level]) for level in sorted({d["level"] for d in done})}}


# ------------------------------------------------------------ many cases, and the comparison

def run(chosen, options):
    """Run the cases, each `repeat` times. Returns the list of results in order."""
    jobs = [(name, n) for name in chosen for n in range(1, options.get("repeat", 1) + 1)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=options.get("jobs", 4)) as pool:
        return list(pool.map(lambda job: run_case(job[0], job[1], options), jobs))


def summary(results, options):
    cases = {}
    for r in results:
        c = cases.setdefault(r["case"], {"runs": 0, "passed": 0, "skipped": "", "cost": 0.0, "seconds": 0.0, "failed": {}})
        if r.get("skipped"):
            c["skipped"] = r["skipped"]
            continue
        c["runs"] += 1
        c["passed"] += bool(r["ok"])
        c["cost"] += r["cost"] + r["judge_cost"]
        c["seconds"] += r["seconds"]
        for g in [*r["grades"], *r["judge"]]:
            if not g["ok"]:
                c["failed"][g["id"]] = c["failed"].get(g["id"], 0) + 1
        if r["error"]:
            c["failed"]["the call"] = c["failed"].get("the call", 0) + 1
    for c in cases.values():
        c["cost"], c["seconds"] = round(c["cost"], 4), round(c["seconds"], 1)
    return {"date": datetime.date.today().isoformat(), "models": options["models"],
            "without": sorted(options.get("without") or ()), "cases": cases,
            "cost": round(sum(c["cost"] for c in cases.values()), 2)}


def compare(now, before):
    """Lines that say what changed against an earlier summary, case by case."""
    lines = []
    for name, c in now["cases"].items():
        old = before["cases"].get(name)
        if not old or not old["runs"] or not c["runs"]:
            continue
        was, is_now = old["passed"] / old["runs"], c["passed"] / c["runs"]
        if is_now < was:
            lines.append(f"  worse   {name}: passed {c['passed']} of {c['runs']}, was {old['passed']} of {old['runs']}")
        elif is_now > was:
            lines.append(f"  better  {name}: passed {c['passed']} of {c['runs']}, was {old['passed']} of {old['runs']}")
    return lines or ["  no case passed more or less often than in the baseline"]


def merged(total, before):
    """The baseline after a run of some cases: their new results, and the others as they were."""
    if not before:
        return total
    return {**total, "cases": {**before["cases"], **total["cases"]},
            "partly_from": before["date"] if set(before["cases"]) - set(total["cases"]) else ""}


def report(results, total):
    lines = [f"{'case':<34} {'passed':<8} {'cost':>7} {'time':>7}  what did not pass"]
    for name, c in total["cases"].items():
        if c["skipped"] and not c["runs"]:
            lines.append(f"{name:<34} skipped: {c['skipped']}")
            continue
        failed = ", ".join(f"{k} ({v}x)" if c["runs"] > 1 else k for k, v in c["failed"].items())
        lines.append(f"{name:<34} {str(c['passed']) + ' of ' + str(c['runs']):<8} ${c['cost']:>6.2f} {c['seconds']:>6.0f}s  {failed}")
    ran = [c for c in total["cases"].values() if c["runs"]]
    lines.append(f"\n{sum(c['passed'] for c in ran)} of {sum(c['runs'] for c in ran)} runs passed, in {len(ran)} cases. "
                 f"This eval run cost ${total['cost']:.2f} at list prices.")
    stopped = [(r["case"], r["n"], s) for r in results for s in r.get("stopped", [])]
    lines.append(f"The roles made {sum(r.get('tool_calls', 0) for r in results)} tool calls, and the guard stopped {len(stopped)}"
                 + (":" if stopped else "."))
    lines += [f"  {case} #{n} · {s['role']} · {s['tool']}: {s['target'][:90]} | {s['why'][:110]}" for case, n, s in stopped]
    return "\n".join(lines)


def save(results, total, folder=None):
    folder = pathlib.Path(folder or HOME / "results")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (datetime.datetime.now().strftime("%Y-%m-%dT%H-%M-%S") + ".json")
    path.write_text(json.dumps({"summary": total, "runs": results}, indent=1), encoding="utf-8")
    return path
