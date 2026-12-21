"""The commands. This is the only part that reads arguments and prints.

  init                     make the team folder in a project: a brief to fill in, and the settings
  brief [words]            build the brief in a conversation: say what you want, then answer the planner's questions
  run                      work: plan, then carry out, until done or until everything left waits for you
  status                   where the run is, what waits for you, and what it has used
  approve plan | ID        approve the plan, or an item that waits for you
  deny ID [words]          refuse an item
  answer ID words          answer a question
  comment words            tell the PM agent something
  stop [--now]             stop after the current step, or at once
  feedback words           after a run: say what you found wrong; it is kept as a candidate for an eval case

For whoever changes the team itself (a role, a skill, the judge or a default model):
  evals list               the eval cases: small pieces of work with a known answer
  evals run [names]        run them, score them, and compare with the baseline; says what the run cost
  evals judge              measure the judge on outputs with planted faults
  evals rejudge FILE       ask the judge again about the outputs an earlier eval run kept, for example on another model
"""
import argparse
import os
import pathlib
import sys

import fnmatch
import json

from . import background, briefing, checks, evals, harness, queues, render
from .engine import Engine, fresh_run
from .store import BRIEF_TEMPLATE, Project


def _project(args):
    project = Project(args.project)
    if not project.exists():
        sys.exit(f"There is no team folder in {project.root}. Run `python3 -m product_team init` there first.")
    return project


def _init(args):
    project = Project(args.project)
    project.root.mkdir(parents=True, exist_ok=True)
    made = project.create()
    for line in checks.ensure_repo(project.root, project.config().get("ignore", ())):
        print(line)
    for path in made:
        print(f"Wrote {path.relative_to(project.root)}")
    print("\nNext: build your brief with `python3 -m product_team brief`, or write it yourself in team/brief.md.\n"
          "Then `python3 -m product_team run`.")
    if not checks.isolation_available():
        print("Note: this machine has no tool to isolate check commands, so they will run without isolation.")


def _brief(args):
    """One turn of the brief conversation per command, or the whole conversation when typed in a terminal."""
    project = _project(args)
    name = args.harness or project.config()["harness"]
    engine = Engine(project, harness.load(name, **({"script_file": args.script} if name == "standin" and args.script else {})))
    state = {**briefing.fresh(), **project.load("brief", {})}
    said, sitting = " ".join(args.words).strip(), sys.stdin.isatty()
    if not said and not sitting:
        said = sys.stdin.read().strip()
    if not state["draft"] and not said:
        existing = project.brief()
        if "Who has the problem, and what it costs them today." not in existing:
            said = existing  # a brief written by hand is the starting point
        elif sitting:
            print("Say what you want the team to do, in your own words. End with an empty line.")
            said = "\n".join(iter(input, ""))
        if not said:
            sys.exit("Say what you want the team to do: python3 -m product_team brief \"...\"")
    while True:
        answer, error = briefing.turn(state, said, engine.call, project.root, BRIEF_TEMPLATE, engine.model_for("pm"))
        if error:
            sys.exit(f"The planner could not be reached: {error[:300]}")
        project.save("brief", state)
        project.save("run", engine.run_state)  # the calls of the conversation are numbered with the rest
        project.page("brief.md", answer["brief"].strip() + "\n")
        reach = state.get("reach") or {}
        sites = sorted({h for h in map(briefing.host, reach.get("sites") or []) if h})
        project.set_config(web=bool(reach.get("web", True)), network_hosts=sites)  # kept after every turn: the user may start from here
        reached = "What the team may reach while it works, saved in team/config.json: " + briefing.reach_text({**reach, "sites": sites})
        if state["ready"]:
            print("The brief is in team/brief.md. Read it, change what is wrong, then run `python3 -m product_team run`.")
            print(reached)
            return
        print(briefing.as_text(answer))
        print("\n" + reached)
        if not sitting:
            print("\nAnswer in your own words with `python3 -m product_team brief \"your answers\"`."
                  "\nThe brief so far is in team/brief.md. To go on with the assumptions above, run `python3 -m product_team run`.")
            return
        print("\nYour answers, in your own words. End with an empty line. An empty answer keeps the assumptions.")
        said = "\n".join(iter(input, ""))


def _run(args):
    project = _project(args)
    if "Who has the problem, and what it costs them today." in project.brief():
        sys.exit("team/brief.md is still the empty template. Write your brief there first.")
    pid = background.running(project.state)
    if pid and pid != os.getpid():  # the background run finds its own id there
        sys.exit(f"A run is already working on this project (process {pid}). See `status`, or `stop` it first.")
    if args.background:
        passed = ["--project", str(project.root)] + (["--yes"] if args.yes else []) + \
                 (["--harness", args.harness] if args.harness else []) + (["--script", args.script] if args.script else [])
        pid = background.start(project.root, project.state, passed)
        print(f"Started in the background (process {pid}). You can close this window.\n"
              "See how it goes with `python3 -m product_team status`. Its log is team/state/run.log.")
        return
    name = args.harness or project.config()["harness"]
    options = {"script_file": args.script} if name == "standin" and args.script else {}
    engine = Engine(project, harness.load(name, **options), say=lambda text: print(text, flush=True))
    status = engine.run(auto_approve=args.yes, max_decisions=args.decisions)
    print()
    _print_status(project)
    if status == "plan_ready":
        print("\nRead the plan in team/plan.md. Then `python3 -m product_team approve plan` and `run` again,"
              "\nor `comment \"what to change\"` and `run` again for a new plan.")


def _print_status(project):
    run = {**fresh_run(), **project.load("run", {})}
    pid = background.running(project.state)
    if pid and run["status"] == "running":
        print(f"A run is working in the background (process {pid}).")
    elif run["status"] == "running":
        run["status"], run["note"] = "paused", "The last run ended without saying why. Run again to continue from the last saved step."
    queue = project.load("queue", queues.empty())
    print(render.status_text(run, project.load("plan", {}), queue, project.events(), queues.count_waiting(queue)))


def _status(args):
    _print_status(_project(args))


def _reply(args, state):
    project = _project(args)
    words = " ".join(args.words).strip()
    if args.id.lower() == "plan" and state == "approved":
        run = {**fresh_run(), **project.load("run", {})}
        run["approved"] = True
        project.save("run", run)
        print("The plan is approved. Run `python3 -m product_team run` to start the work.")
        return
    queue = project.load("queue", queues.empty())
    item = queues.reply(queue, args.id, state, words)
    if not item:
        sys.exit(f"There is no item {args.id}. See team/queue.md for the ids.")
    project.save("queue", queue)
    project.page("queue.md", render.queue_page(queue))
    print(f"{item['id']} is {state}. The PM agent is told at its next decision."
          + ("" if background.running(project.state) else " Run `python3 -m product_team run` to continue."))
    if state == "approved" and item["id"].startswith("O"):
        print("Note: this version records the approval. It does not carry out the action itself.")


def _comment(args):
    project = _project(args)
    queue = project.load("queue", queues.empty())
    queues.add_comment(queue, " ".join(args.words).strip())
    project.save("queue", queue)
    run = {**fresh_run(), **project.load("run", {})}
    if not run["approved"] and run["pending"]:
        run["pending"] = []  # the plan was not approved: the PM agent plans again with the comment
        project.save("run", run)
    print("Noted. The PM agent reads it at its next decision.")


def _feedback(args):
    project = _project(args)
    run = {**fresh_run(), **project.load("run", {})}
    project.add_feedback(" ".join(args.words).strip(), run["decision_n"])
    print("Kept in team/feedback.md. Each entry is a candidate for an eval case: a piece of work the team should not get wrong again.")


def _models(pairs):
    """`role=model` or `role=model:effort`, as typed, into the settings the program uses."""
    chosen = {}
    for pair in pairs or []:
        role, _, model = pair.partition("=")
        name, _, effort = model.partition(":")
        if not role or not name:
            sys.exit(f"Write a model as role=model or role=model:effort, not: {pair}")
        chosen[role] = {"model": name, "effort": effort}
    return chosen


def _evals(args):
    """Cases with a known answer, run through the same calls as a real run. For whoever changes the team."""
    names = evals.names()
    if args.what == "list":
        for name in names:
            case = evals.load(name)
            print(f"{name}\n    {case.get('what', '')}")
        print(f"\n{len(names)} cases. Run them with `python3 -m product_team evals run`, or some with `evals run 'check-*'`.")
        return
    script = {"script_file": args.script} if args.harness == "standin" and args.script else {}
    options = {"harness": lambda: harness.load(args.harness, **script), "models": _models(args.model), "jobs": args.jobs,
               "repeat": args.repeat, "without": args.without or [], "keep": args.keep, "votes": args.votes}
    if args.what == "rejudge":
        if len(args.names) != 1:
            sys.exit("Name one results file: python3 -m product_team evals rejudge evals/results/<file>.json")
        again = evals.rejudge(args.names[0], options)
        changed = [r for r in again["rows"] if r["now"] != r["before"]]
        for r in changed:
            print(f"  {r['case']} #{r['n']} · {r['id']}: was {r['before']}, now {r['now']} ({r['votes']}), wanted {r['want']}. {r['why']}"[:300])
        right = sum(r["now"] == r["want"] for r in again["rows"])
        print(f"\nJudge on {again['model'] or 'the default model'}: {len(again['rows'])} answers, {len(changed)} differ from the earlier run, "
              f"{right} are the answer the case wants. Cost ${again['cost']:.2f} at list prices.")
        if args.save_baseline:  # the same outputs, judged again: their cases in the baseline follow the new answers
            total = evals.summary(again["runs"], options)
            before = json.loads(evals.BASELINE.read_text(encoding="utf-8")) if evals.BASELINE.is_file() else None
            evals.BASELINE.write_text(json.dumps(evals.merged(total, before), indent=1) + "\n", encoding="utf-8")
            print(f"Saved as the baseline for these {len(total['cases'])} case(s): evals/baseline.json.")
        return
    if args.what == "judge":
        measured = evals.measure_judge(options)
        for item in measured["items"]:
            mark = "right" if item["right"] else ("MISSED the planted fault" if item["planted"] else "FALSE ALARM")
            print(f"  {item['id']:<36} {item['answer']:<8} {mark}" + (f"  ({item['error'] or item['why']})"[:200] if not item["right"] else ""))
        print(f"\nJudge on {measured['model'] or 'the default model'}: caught {measured['caught']} of {measured['planted']} planted faults, "
              f"{measured['false_alarms']} false alarm(s) on {measured['clean']} clean outputs. Cost ${measured['cost']:.2f} at list prices.")
        for level, r in measured["by_level"].items():
            print(f"  {level}: caught {r['caught']} of {r['planted']}, {r['false_alarms']} false alarm(s) on {r['clean']}")
        return
    chosen = [n for n in names if not args.names or any(fnmatch.fnmatch(n, pattern) for pattern in args.names)]
    if not chosen:
        sys.exit(f"No case matches {' '.join(args.names)}. See `python3 -m product_team evals list`.")
    print(f"Running {len(chosen)} case(s), {args.repeat} time(s) each, {args.jobs} at once"
          + (f", without {', '.join(options['without'])}" if options["without"] else "") + ". This makes real calls.")
    results = evals.run(chosen, options)
    total = evals.summary(results, options)
    print(evals.report(results, total))
    for r in results:
        for g in [*r.get("grades", []), *r.get("judge", [])]:
            if not g["ok"]:
                votes = f" (judge: {g['answer']}, {g['votes']} votes)" if g.get("votes") else ""
                print(f"  {r['case']} #{r['n']} · {g['id']}{votes}: {g.get('detail') or g.get('why') or ''}"[:300])
        if r.get("error"):
            print(f"  {r['case']} #{r['n']} · the call: {r['error']}"[:260])
        if r.get("folder"):
            print(f"  {r['case']} #{r['n']} kept in {r['folder']}")
    saved = evals.save(results, total)
    print(f"\nEvery grade is in {saved.relative_to(evals.HOME.parent) if saved.is_relative_to(evals.HOME.parent) else saved}.")
    if evals.BASELINE.is_file() and not args.save_baseline:
        before = json.loads(evals.BASELINE.read_text(encoding="utf-8"))
        print(f"\nAgainst the baseline of {before['date']}" + (f" (which ran with nothing taken out)" if options["without"] else "") + ":")
        print("\n".join(evals.compare(total, before)))
    if args.save_baseline:
        before = json.loads(evals.BASELINE.read_text(encoding="utf-8")) if evals.BASELINE.is_file() else None
        kept = evals.merged(total, before)
        evals.BASELINE.write_text(json.dumps(kept, indent=1) + "\n", encoding="utf-8")
        others = len(kept["cases"]) - len(total["cases"])
        print("Saved as the baseline: evals/baseline.json." + (f" The {others} case(s) not run now keep their earlier result." if others else ""))


def _stop(args):
    project = _project(args)
    if args.now:
        print("The run was ended." if background.stop_now(project.state) else "No run is working in the background.")
        return
    project.request_stop()
    print("The run will stop after the step it is on. `run` continues from there.")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 -m product_team", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", default=".", help="the project folder (default: this folder)")
    sub = ap.add_subparsers(dest="command", required=True)

    def add(name, function, **defaults):
        p = sub.add_parser(name)
        p.add_argument("--project", default=argparse.SUPPRESS)
        p.set_defaults(function=function, **defaults)
        return p

    add("init", _init)
    p = add("brief", _brief)
    p.add_argument("words", nargs="*")
    p.add_argument("--harness", default="", help=argparse.SUPPRESS)
    p.add_argument("--script", default="", help=argparse.SUPPRESS)
    p = add("run", _run)
    p.add_argument("--background", action="store_true", help="keep working after this window closes")
    p.add_argument("--yes", action="store_true", help="approve the plan without stopping to show it")
    p.add_argument("--harness", default="", help=argparse.SUPPRESS)
    p.add_argument("--script", default="", help=argparse.SUPPRESS)
    p.add_argument("--decisions", type=int, default=None, help=argparse.SUPPRESS)
    add("status", _status)
    for name, state in (("approve", "approved"), ("deny", "denied"), ("answer", "answered")):
        p = add(name, lambda a, s=state: _reply(a, s))
        p.add_argument("id")
        p.add_argument("words", nargs="*")
    p = add("comment", _comment)
    p.add_argument("words", nargs="+")
    p = add("feedback", _feedback)
    p.add_argument("words", nargs="+")
    p = add("evals", _evals)
    p.add_argument("what", choices=["list", "run", "judge", "rejudge"])
    p.add_argument("names", nargs="*", help="case names or patterns such as 'check-*'; none means all")
    p.add_argument("--repeat", type=int, default=1, help="how many times each case runs; one run shows little")
    p.add_argument("--jobs", type=int, default=4, help="how many cases run at once")
    p.add_argument("--without", action="append", help="a role or a skill to take out, to measure what it adds")
    p.add_argument("--model", action="append", help="role=model or role=model:effort, for this eval run only")
    p.add_argument("--keep", action="store_true", help="keep each case's folder, to look at what a role did")
    p.add_argument("--votes", type=int, default=evals.VOTES, help="how many times the judge is asked each question; the majority counts")
    p.add_argument("--save-baseline", action="store_true", help="keep this result as the one later runs are compared with")
    p.add_argument("--harness", default="", help=argparse.SUPPRESS)
    p.add_argument("--script", default="", help=argparse.SUPPRESS)
    p = add("stop", _stop)
    p.add_argument("--now", action="store_true")
    args = ap.parse_args(argv)
    args.project = str(pathlib.Path(args.project).expanduser())
    args.function(args)


if __name__ == "__main__":
    main()
