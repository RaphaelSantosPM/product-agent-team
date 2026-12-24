# Product Agent Team

A team of agents for product managers. The user briefs it in their usual client, approves a plan, and leaves it to work for hours on a 0-to-1 product task: discovery, design, build, or a mix. The brief decides the kind of work.

**Status:** early. Everything a first-time user needs is built: setup, the brief conversation, the run, the viewer, and approvals. It was made and tried by one person on one Mac, on small invented briefs. It has not been run on Linux or Windows, on a real brief, or by anyone else. `docs/program-tests.md` says what was tested and what was not.

## What you need

- **Claude Code,** installed and signed in. Version 1 of the team runs on it.
- **Python 3.9 or newer, and git.** Nothing else is installed: the program uses only what comes with Python.
- **macOS, Linux, or Windows with WSL2.** A role's shell is isolated with what the system offers. On Linux that needs `bubblewrap` and `socat`; setup says so if they are missing.
- **Chrome,** only for QA to open a web product.

## Install

In a terminal:

```
claude plugin install product-team --marketplace RaphaelSantosPM/product-agent-team
```

Then open a new session in your client; a session that was already open does not see the plugin.

Or, without the plugin: download this repository and use `scripts/product-team <command>` in your project's folder wherever this page says `/product-team:<command>`.

## Use it

Open your project's folder in your client. A new project needs a folder of its own; setup refuses your home or Documents folder and a folder inside another git repository.

| Step | Type | What happens |
| --- | --- | --- |
| 1 | `/product-team:setup` | Checks this machine, makes a `team/` folder in the project, and shows the settings with how to change each. Add `--self-test` to try the limits around a role: two small real calls, about a cent |
| 2 | `/product-team:brief what you want` | A planner asks the few questions that would change the plan. Answer with the same command until it says the brief is ready. The brief is `team/brief.md`; correct what is wrong in it |
| 3 | `/product-team:run` | The PM agent writes the plan and stops. Read `team/plan.md` |
| 4 | `/product-team:approve plan`, then `/product-team:run` | The team works in the background. You can close the client |
| 5 | `/product-team:status` | Where the run is, and how many items wait for you. `team/queue.md` lists them |
| 6 | `/product-team:answer Q1 ...`, `/product-team:approve O1`, `/product-team:deny O1 why` | Clear what waits. The team did not stop for it: it worked under the assumption each question states |
| 7 | `/product-team:view` | One page: cost, tokens and time by role and story, every check, what was stopped, and every prompt and answer |

Also: `/product-team:comment` tells the PM agent something, `/product-team:stop` ends the run after its current step, and `/product-team:feedback` keeps what you found wrong as a candidate for a test of the team.

**Approving an outbox item runs its command on your machine at once,** outside the isolation. The item shows the exact command, what the program can tell about it, and how to undo it. Read it before you approve.

## Settings

They are in `team/config.json`, and `/product-team:setup` shows them in words.

- **Models:** a model and an effort level per role. By default the PM agent, which plans and decides, runs on a strong model at high effort, and the other roles on a middle one. Change any with `/product-team:setup --model pm=<model>:<effort> --model default=<model>`; setup lists the names.
- **Isolation:** on. `--isolation off` lets a role's shell read and write wherever you can.
- **Browser:** on when Chrome is there. `--browser off` has screens reported as not checked.
- **The web, and the sites a role's shell may download from:** settled in the brief conversation (`web`, `network_hosts`).
- **`may_read`:** folders outside the project that roles may read, such as research material. **`hide_also`:** more folders a role's shell must not read. **`pass_env`:** names of environment variables a build needs, since variables that look like secrets are not passed to a role.

## What keeps a role inside the project

- **File tools** read and write only in the project and in temporary folders, and never your brief, the settings, the checks or the program's own files.
- **The shell** writes only in the project, cannot read your own folders (Documents, Desktop, Downloads and the like) or key files, and reaches only the sites you approved.
- **Secrets** in your environment are not passed on.
- **A guard** judges every action before it runs, and stops a push, a publish, a deploy or any other command that leaves the machine. The role is told to put it in the outbox for you.

This guards against accidents and against a web page that tries to instruct a role. It is not a security guarantee. The self-test in setup tries it on your machine.

## What is in this repository

- `product_team/`: the program. It holds the brief conversation, calls the PM agent and the roles, runs the checks, guards every action of a role, keeps what waits for the user, records every call, and writes the viewer's page. Python, standard library only.
- `roles/`: five roles (PM agent, researcher, designer, builder, QA) and four specialists the PM agent can bring in (architect, code reviewer, security, data).
- `skills/`: thirteen written methods a role loads when the work needs one. Five of them you can also call yourself in your client: `problem-framing`, `assumption-map`, `test-design`, `interview-guide` and `option-ranking`.
- `clients/claude-code/skills/`, `.claude-plugin/`, `scripts/`: what makes this a plugin: one file per command, the manifest, and the launcher.
- `schemas/`, `checks/`: the result formats, and a scripted check of evidence quotes.
- `evals/`: small pieces of work with a known answer, a judge and the set that measures it. They say whether a change to a role, a skill or a model made the team better or worse. See `evals/README.md`.
- `tests/`: the tests of the program. None makes a model call.
- `examples/`: an invented brief and a script of stand-in answers, to watch a run without a model.
- `docs/`: the design and the build order (`design.md`), the parts of the program and where each change goes (`program-map.md`), what was tested and what was not (`program-tests.md`, `role-tests.md`), and the tests of the assumptions behind the design (`phase-0-results.md`).
- `spikes/`: the code of those first tests.

## For whoever changes the team

From this repository's folder, the same commands are `python3 -m product_team <command>`.

The tests of the program, which make no model call:

```bash
python3 -m unittest discover -s tests -t . -q
```

A run without a model: in an empty folder, run `setup`, copy `examples/demo-brief.md` over `team/brief.md`, and add `--harness standin --script <path to examples/demo-script.json>` to each `run`.

The evals of the team, which make real calls and say what they cost:

```bash
python3 -m product_team evals run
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
