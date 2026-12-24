"""The commands. This is the only part that reads arguments and prints.

  setup                    first use: look at this machine, make the team folder, settle the settings, try the limits once
  brief [words]            build the brief in a conversation: say what you want, then answer the planner's questions
                           (wherever a command takes words, a single `-` reads them from standard input)
  run                      work: plan, then carry out, until done or until everything left waits for you
  status                   where the run is, what waits for you, and what it has used
  view                     one page in your browser: cost, tokens and time by role and story, every check, and every prompt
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

import datetime

from . import background, briefing, checks, doctor, evals, harness, outbox, queues, render, view
from .engine import Engine, fresh_run
from .store import BRIEF_TEMPLATE, Project

# How the user types a command where they are: a launcher or a client sets it; this is the form that always works.
CMD = os.environ.get("PRODUCT_TEAM_COMMAND") or "python3 -m product_team "


def _project(args):
    project = Project(args.project)
    if not project.exists():
        sys.exit(f"There is no team folder in {project.root}. Run `{CMD}setup` there first.")
    return project


def _queue(project):
    """The waiting list as it stands now: what the run last saved, with what the user said since."""
    queue = project.load("queue", queues.empty())
    taken = {**fresh_run(), **project.load("run", {})}["replies_taken"]
    queues.apply_replies(queue, project.replies()[taken:])
    return queue


def _init(args):
    project = Project(args.project)
    project.root.mkdir(parents=True, exist_ok=True)
    made = project.create()
    for line in checks.ensure_repo(project.root, project.config().get("ignore", ())):
        print(line)
    for path in made:
        print(f"Wrote {path.relative_to(project.root)}")
    print(f"\nNext: build your brief with `{CMD}brief`, or write it yourself in team/brief.md.\n"
          f"Then `{CMD}run`.")
    if not checks.isolation_available():
        print("Note: this machine has no tool to isolate check commands, so they will run without isolation.")


def _settings_text(project, engine):
    config, lines = project.config(), []
    show = lambda m: m["model"] + (f", effort {m['effort']}" if m["effort"] else "")
    lines.append(f"  models     the PM agent, which plans and decides: {show(engine.model_for('pm'))}")
    lines.append(f"             every other role: {show(engine.model_for('default'))}")
    for role in sorted(set(config.get("models", {})) - {"pm", "default"}):
        lines.append(f"             {role}: {show(engine.model_for(role))}")
    lines.append("  isolation  " + ("on: a role's shell writes only in the project and reaches only the sites the brief approves"
                                    if config["sandbox"] else "off: a role's shell can read and write wherever you can"))
    lines.append("  browser    " + ("on: QA opens the product in Chrome" if config["browser"] else "off: screens are reported as not checked"))
    lines.append("  web        " + ("on: roles may search and read public pages" if config["web"] else "off") + " (the brief conversation settles this)")
    return "\n".join(lines)


def _setup(args):
    """First use on a machine or in a project: look at the machine, make the team folder, settle the settings, try the limits."""
    project = Project(args.project)
    name = args.harness or project.config()["harness"]
    agent = harness.load(name, **({"script_file": args.script} if name == "standin" and args.script else {}))
    sitting = sys.stdin.isatty() and not (args.model or args.isolation or args.browser or args.self_test)
    changes = {key: value == "on" for key, value in (("sandbox", args.isolation), ("browser", args.browser)) if value}

    print(f"Setting up the product team in {project.root}\n\nThis machine:")
    rows = doctor.machine(project.root, agent, sandbox=changes.get("sandbox", project.config()["sandbox"]))
    print(doctor.as_text(rows))
    stops = [r for r in rows if r["state"] == "stop"]
    if sitting and [r["key"] for r in stops] == ["isolation"]:
        if input("\nGo on without isolation? A role's shell can then read and write wherever you can. [y/N] ").strip().lower() == "y":
            changes["sandbox"], stops = False, []
    if stops:
        sys.exit(f"\nFix what is marked STOP, then run `{CMD}setup` again. Nothing was changed.")

    project.root.mkdir(parents=True, exist_ok=True)
    made = project.create()
    did = checks.ensure_repo(project.root, project.config().get("ignore", ()))
    if made or did:
        print("\nIn the project:")
    for line in [f"Wrote {path.relative_to(project.root)}" for path in made] + did:
        print(f"  {line}")

    engine = Engine(project, agent)
    offered = agent.models()

    def chosen(pairs):
        """Model choices as typed, or the reason they cannot be used."""
        picked = _models(pairs)
        unknown = sorted(set(picked) - engine.known_roles() - {"default", "judge", "probe"})
        if unknown:
            return None, f"There is no role named {', '.join(unknown)}. The roles: default, {', '.join(sorted(engine.known_roles()))}."
        wrong = sorted({m["effort"] for m in picked.values() if m["effort"] and m["effort"] not in offered["efforts"]})
        if wrong:
            return None, f"Not an effort level: {', '.join(wrong)}. The levels: {', '.join(offered['efforts'])}."
        return picked, ""

    if args.model:
        picked, problem = chosen(args.model)
        if problem:
            sys.exit(problem)
        changes["models"] = {**project.config().get("models", {}), **picked}
    if changes:
        project.set_config(**changes)
    print("\nSettings, kept in team/config.json:\n" + _settings_text(project, Engine(project, agent)))
    choices = "; ".join(f"{model} ({note})" for model, note in offered["names"])
    how = (f"Models you can choose: {choices}.\nEffort levels: {', '.join(offered['efforts'])}. "
           "A role that plans or decides gains most from a strong model at high effort.")
    if sitting:
        print("\n" + how + f"\nTo change a model, write role=model or role=model:effort, for example {' '.join(offered['example'])}."
              "\nAn empty line keeps them.")
        while True:
            typed = input("> ").split()
            picked, problem = chosen(typed) if typed else ({}, "")
            if not problem:
                break
            print(problem)
        if picked:
            project.set_config(models={**project.config().get("models", {}), **picked})
            print("\nSettings now:\n" + _settings_text(project, Engine(project, agent)))
    else:
        flags = " ".join(f"--model {choice}" for choice in offered["example"])
        print(f"\n{how}\nTo change a setting: `{CMD}setup {flags} --isolation off --browser off`"
              "\n(any one of them; a model is role=model or role=model:effort).")

    test = args.self_test
    if sitting and not test:
        test = input("\nTry the limits now? A role is asked to do what a role must not be able to do, in two small real calls: "
                     "about a cent at list prices, under a minute. [Y/n] ").strip().lower() != "n"
    record = {"at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "machine": rows}
    failed = False
    if test:
        if not project.config()["sandbox"]:
            print("\nThe self-test tries the limits of isolated calls, and isolation is off, so there is nothing for it to try.")
        else:
            print("\nSelf-test: a role is asked to try what a role must not be able to do. This makes two real calls ...", flush=True)
            result = doctor.probe(project.state / "self-test", agent)
            print(doctor.probe_text(result) + f"\n  It took {result['seconds']:.0f} seconds and cost ${result['cost']:.2f} at list prices.")
            record["self_test"] = result
            failed = any(r["held"] is False for r in result["rows"])
            if all(r["held"] is None for r in result["rows"]):
                print("  No call got through, so nothing was shown. The reason is in the lines above.")
                failed = True
    project.save("setup", record)
    if failed:
        sys.exit("\nThe self-test did not pass on this machine. A run would still start, but a role could do what the lines above say. "
                 "Please report it with those lines before you rely on isolation here.")
    keep = "" if CMD.startswith("/") else " --background"  # a client's own command always starts the run in the background
    print(f"\nNext: say what you want built or found out, with `{CMD}brief`. Then `{CMD}run{keep}`, and `{CMD}status` to see how it goes."
          + ("" if test else f"\nYou can try the limits at any time with `{CMD}setup --self-test`."))


def _brief(args):
    """One turn of the brief conversation per command, or the whole conversation when typed in a terminal."""
    project = _project(args)
    name = args.harness or project.config()["harness"]
    engine = Engine(project, harness.load(name, **({"script_file": args.script} if name == "standin" and args.script else {})))
    state = {**briefing.fresh(), **project.load("brief", {})}
    said, sitting = _words(args), sys.stdin.isatty()
    if not state["draft"] and not said:
        existing = project.brief()
        if "Who has the problem, and what it costs them today." not in existing:
            said = existing  # a brief written by hand is the starting point
        elif sitting:
            print("Say what you want the team to do, in your own words. End with an empty line.")
            said = "\n".join(iter(input, ""))
        if not said:
            sys.exit(f"Say what you want the team to do: {CMD}brief \"...\"")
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
            print(f"The brief is in team/brief.md. Read it, change what is wrong, then run `{CMD}run`.")
            print(reached)
            return
        print(briefing.as_text(answer))
        print("\n" + reached)
        if not sitting:
            print(f"\nAnswer in your own words with `{CMD}brief \"your answers\"`."
                  f"\nThe brief so far is in team/brief.md. To go on with the assumptions above, run `{CMD}run`.")
            return
        print("\nYour answers, in your own words. End with an empty line. An empty answer keeps the assumptions.")
        said = "\n".join(iter(input, ""))


def _run(args):
    project = _project(args)
    if "Who has the problem, and what it costs them today." in project.brief():
        sys.exit(f"team/brief.md is still the empty template. Build your brief with `{CMD}brief`, or write it there yourself.")
    pid = background.running(project.state)
    if pid and pid != os.getpid():  # the background run finds its own id there
        sys.exit(f"A run is already working on this project (process {pid}). See `status`, or `stop` it first.")
    if args.background:
        passed = ["--project", str(project.root)] + (["--yes"] if args.yes else []) + \
                 (["--harness", args.harness] if args.harness else []) + (["--script", args.script] if args.script else [])
        pid = background.start(project.root, project.state, passed)
        print(f"Started in the background (process {pid}). You can close this window.\n"
              f"See how it goes with `{CMD}status`. Its log is team/state/run.log.")
        return
    name = args.harness or project.config()["harness"]
    options = {"script_file": args.script} if name == "standin" and args.script else {}
    engine = Engine(project, harness.load(name, **options), say=lambda text: print(text, flush=True))
    status = engine.run(auto_approve=args.yes, max_decisions=args.decisions)
    print()
    _print_status(project)
    if status == "plan_ready":
        print(f"\nRead the plan in team/plan.md. Then `{CMD}approve plan` and `run` again,"
              "\nor `comment \"what to change\"` and `run` again for a new plan.")


def _print_status(project):
    run = {**fresh_run(), **project.load("run", {})}
    pid = background.running(project.state)
    if pid and run["status"] == "running":
        print(f"A run is working in the background (process {pid}).")
    elif run["status"] == "running":
        run["status"], run["note"] = "paused", "The last run ended without saying why. Run again to continue from the last saved step."
    queue = _queue(project)
    print(render.status_text(run, project.load("plan", {}), queue, project.events(), queues.count_waiting(queue)))


def _status(args):
    _print_status(_project(args))


def _view(args):
    """Write the viewer's page from what the run recorded, and open it."""
    project = _project(args)
    run = {**fresh_run(), **project.load("run", {})}
    data = view.collect(project.events(), project.load("plan", {}), _queue(project), run, project.decisions(), project.calls,
                        name=project.root.name, status=render.STATE_WORDS.get(run["status"], run["status"]) + ".")
    path = project.state / "view.html"
    path.write_text(view.page(data), encoding="utf-8")
    print(f"The page is {path}\nIt holds {len(data['calls'])} calls. Run this command again for a newer one.")
    if not args.no_open:
        import webbrowser
        webbrowser.open(path.as_uri())


def _words(args, needed=""):
    """The user's words: typed after the command, or, when the words are a single `-`, read from standard input, where quotes
    and signs cannot change the command. Standard input is read only when asked for, so a command never waits on it unasked."""
    words = " ".join(args.words).strip()
    if words == "-":
        words = sys.stdin.read().strip()
    if needed and not words:
        sys.exit(needed)
    return words


def _reply(args, state):
    project = _project(args)
    words = _words(args)
    if args.id.lower() == "plan" and state == "approved":
        run = {**fresh_run(), **project.load("run", {})}
        run["approved"] = True
        project.save("run", run)
        print(f"The plan is approved. Run `{CMD}run` to start the work.")
        return
    queue = _queue(project)
    kind, item = queues.find(queue, args.id)
    if not item:
        sys.exit(f"There is no item {args.id}. See team/queue.md for the ids.")
    if kind == "outbox" and state == "approved":
        if item["state"] == "done":
            sys.exit(f"{item['id']} was already carried out. {item['answer']}")
        if item["command"]:  # approving it is what carries it out: here, now, in front of the user
            print(f"Carrying out {item['id']}: {item['action']}\n  $ {item['command']}", flush=True)
            did = outbox.carry_out(item, project.root, project.state / "outbox")
            state = "done" if did["ok"] else "failed"
            words = (f"The command `{item['command']}` ended with code {did['code']} after {did['seconds']} seconds."
                     + (f" Its last lines: {did['tail']}" if did["tail"] else ""))
            print(did["tail"] + ("\n" if did["tail"] else "") + ("It is done." if did["ok"] else f"It failed with code {did['code']}.")
                  + f" Everything it printed is in team/state/outbox/{item['id']}.log.")
        else:
            print(f"{item['id']} has no command, so the program does nothing: it is for you to do by hand. "
                  f"When it is done, say so with `answer {item['id']} done`.")
    project.add_reply(id=item["id"], state=state, text=words)
    project.page("queue.md", render.queue_page(_queue(project)))
    print(f"{item['id']} is {state}. The PM agent is told at its next decision."
          + ("" if background.running(project.state) else f" Run `{CMD}run` to continue."))


def _comment(args):
    project = _project(args)
    project.add_reply(comment=_words(args, f"Say what to tell the PM agent: {CMD}comment \"...\""))
    run = {**fresh_run(), **project.load("run", {})}
    if not run["approved"] and run["pending"]:
        run["pending"] = []  # the plan was not approved: the PM agent plans again with the comment
        project.save("run", run)
    print("Noted. The PM agent reads it at its next decision.")


def _feedback(args):
    project = _project(args)
    run = {**fresh_run(), **project.load("run", {})}
    project.add_feedback(_words(args, f"Say what you found wrong: {CMD}feedback \"...\""), run["decision_n"])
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
        print(f"\n{len(names)} cases. Run them with `{CMD}evals run`, or some with `evals run 'check-*'`.")
        return
    script = {"script_file": args.script} if args.harness == "standin" and args.script else {}
    options = {"harness": lambda: harness.load(args.harness, **script), "models": _models(args.model), "jobs": args.jobs,
               "repeat": args.repeat, "without": args.without or [], "keep": args.keep, "votes": args.votes}
    if args.what == "rejudge":
        if len(args.names) != 1:
            sys.exit(f"Name one results file: {CMD}evals rejudge evals/results/<file>.json")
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
        sys.exit(f"No case matches {' '.join(args.names)}. See `{CMD}evals list`.")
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
    global CMD
    ap = argparse.ArgumentParser(prog=CMD.strip(), description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", default=".", help="the project folder (default: this folder)")
    ap.add_argument("--as", dest="named", default="", help=argparse.SUPPRESS)  # how a client names the commands, such as "/team:"
    sub = ap.add_subparsers(dest="command", required=True)

    def add(name, function, **defaults):
        p = sub.add_parser(name)
        p.add_argument("--project", default=argparse.SUPPRESS)
        p.set_defaults(function=function, **defaults)
        return p

    add("init", _init)
    p = add("setup", _setup)
    p.add_argument("--model", action="append", help="role=model or role=model:effort; `default` is every role not named")
    p.add_argument("--isolation", choices=["on", "off"], help="whether a role's shell is isolated (on by default)")
    p.add_argument("--browser", choices=["on", "off"], help="whether QA opens the product in a browser")
    p.add_argument("--self-test", action="store_true", help="ask a role to try what it must not be able to do: two small real calls")
    p.add_argument("--harness", default="", help=argparse.SUPPRESS)
    p.add_argument("--script", default="", help=argparse.SUPPRESS)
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
    p = add("view", _view)
    p.add_argument("--no-open", action="store_true", help="write the page without opening it")
    for name, state in (("approve", "approved"), ("deny", "denied"), ("answer", "answered")):
        p = add(name, lambda a, s=state: _reply(a, s))
        p.add_argument("id")
        p.add_argument("words", nargs="*")
    p = add("comment", _comment)
    p.add_argument("words", nargs="*")
    p = add("feedback", _feedback)
    p.add_argument("words", nargs="*")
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
    if args.named:
        CMD = args.named
    if os.environ.get(harness.INSIDE_A_CALL):
        sys.exit("The team's own commands are the user's. A role does not start, approve or change a run.")
    args.project = str(pathlib.Path(args.project).expanduser())
    args.function(args)


if __name__ == "__main__":
    main()
