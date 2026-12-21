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
"""
import argparse
import os
import pathlib
import sys

from . import background, briefing, checks, harness, queues, render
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
    p = add("stop", _stop)
    p.add_argument("--now", action="store_true")
    args = ap.parse_args(argv)
    args.project = str(pathlib.Path(args.project).expanduser())
    args.function(args)


if __name__ == "__main__":
    main()
