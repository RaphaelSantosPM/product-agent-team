# Product Agent Team

A team of agents for product managers. The user briefs it in their usual client, approves a plan, and leaves it to work for hours on a 0-to-1 product task: discovery, design, build, or a mix. The brief decides the kind of work.

**Status:** early. The program that runs the team is built and tested with stand-in agents, and it has made three real runs on small invented briefs: two that build a product and one that is discovery only. The evals are built and have a baseline. Setup, the plugin install, the viewer and the hooks inside a call are not built, so this is not ready for a first-time user yet.

## What is in this repository

- `product_team/`: the program. It holds the brief conversation, calls the PM agent and the roles, runs the checks, keeps what waits for the user, and records every call. Python, standard library only.
- `roles/`: five roles (PM agent, researcher, designer, builder, QA) and four specialists the PM agent can bring in (architect, code reviewer, security, data).
- `skills/`: thirteen written methods a role loads when the work needs one, from building the brief and framing a problem to the final report. Each is a folder with a `SKILL.md`, so it can also be called directly in a client.
- `schemas/`, `checks/`: the result formats, and a scripted check of evidence quotes.
- `evals/`: small pieces of work with a known answer, a judge and the set that measures it. They say whether a change to a role, a skill or a model made the team better or worse. See `evals/README.md`.
- `tests/`: the tests of the program. None makes a model call.
- `examples/`: an invented brief and a script of stand-in answers, to watch a run without a model.
- `docs/program-map.md`: the parts of the program, what each may use, and where each change goes.
- `docs/program-tests.md`: what was tested and what was not.
- `docs/role-tests.md`: what the roles keep from an earlier team, and the first test of each.
- `docs/design.md`: the design of version 1 and the build order.
- `docs/phase-0-results.md`: the tests of the assumptions behind the design, with their results.
- `spikes/`: the code of those tests. Each one makes small model calls through Claude Code.

## Try it

It needs Python 3.10 or later, git, and for real agents Claude Code signed in. Chrome is needed only for QA to use a web product.

In an empty project folder, with this repository's folder on `PYTHONPATH`:

```bash
python3 -m product_team init
```

Build the brief in a conversation. Say what you want in your own words; the planner asks what would change the plan, and each question says what the team assumes if you skip it:

```bash
python3 -m product_team brief "what you want the team to do"
```

Answer with the same command until it says the brief is ready, or write `team/brief.md` yourself. Read the brief, correct what is wrong, and let the PM agent write the plan:

```bash
python3 -m product_team run
```

Read `team/plan.md`, approve it, and start the work in the background:

```bash
python3 -m product_team approve plan
```

```bash
python3 -m product_team run --background
```

Come back at any time. `team/queue.md` lists what waits for you.

```bash
python3 -m product_team status
```

To watch the loop without a model, skip `brief`, copy `examples/demo-brief.md` over `team/brief.md` and add `--harness standin --script <path to examples/demo-script.json>` to each `run`.

The tests of the program, which make no model call:

```bash
python3 -m unittest discover -s tests -t . -q
```

The evals of the team, which make real calls and say what they cost:

```bash
python3 -m product_team evals list
python3 -m product_team evals run
python3 -m product_team evals judge
```

## How it works

- **The brief is built in a conversation.** A planner asks the few questions that would change the plan. What stays open is written into the brief as assumptions.
- **A PM agent breaks the goal into stories and deliverables,** each with a goal and acceptance criteria, so the team works in small steps that each leave something a person can judge. It accepts each one against its goal and decides what comes next.
- **A maker and a checker settle a failed check between them.** The findings go straight back to the role that made the work, and the result is checked again, as long as each round improves it. The PM agent is called only when a story is ready, stuck or stopped early.
- **A small program carries this out.** It calls the roles, runs its own checks, records every call, and keeps the run going through a usage limit or a crash.
- **A check is switched off only by a waiver the user sees.** An agent judges only what a script cannot.
- **Roles work alone by default.** For an expensive choice the PM agent puts several roles on one question in two written rounds. A role can ask another role while it works, and can stop early when the plan should change.
- **Research can be checked.** A role saves a copy of every web page it quotes, and a script checks each quote against the copy, word for word.
- **The brief settles what the team may reach:** whether it may read the web, and which sites its shell may download and install from, such as a design system's files.
- **Questions and anything that must leave the machine wait in a queue** while the rest of the work continues.
- **The team itself is measured.** Cases with planted faults show whether a checker catches them and whether it leaves good work alone. An AI judge covers what a script cannot: it must copy the words it found, a script checks the copy, and the judge is measured the same way.

Version 1 runs on Claude Code. The shared part names no project, tool or harness, so another harness can be added later.

## Licence

Apache 2.0. The licence file is added before publication.
