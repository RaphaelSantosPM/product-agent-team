# Map of the program

The program is the code that runs the team: it calls the PM agent and the roles, runs the checks, keeps the queues and records every call. It decides nothing about the product. This page is what to read before changing it.

Run it with `python3 -m product_team <command>`. It needs Python 3.10 or later and git, and nothing else.

## Parts

Each part is one file in `product_team/`. A part uses only the parts listed in its last column.

| Part | Job | Offers | May use |
| --- | --- | --- | --- |
| `plan` | The living plan: stories and deliverables, their statuses, what a decision may do, who checks what, what a waiver may name | `apply`, `open_work`, `unmet`, `checked` | nothing |
| `queues` | What waits for the user: questions, waivers, scope proposals, the outbox, comments | `add_*`, `reply`, `news_for_pm`, `waiting` | nothing |
| `render` | The Markdown pages a person reads: plan, decisions, queue, the record of the run, status | `plan_page`, `decisions_page`, `queue_page`, `record_page`, `status_text` | nothing |
| `prompts` | The message sent to the PM agent, to a maker, to a checker and to the planner, built from state | `pm_message`, `role_message`, `check_message`, `group_message`, `brief_message` | nothing |
| `store` | The project's `team/` folder: layout, state files, event log, a record of every call | `Project` | nothing |
| `roles` | Role files, skills and specialists, turned into instructions, a neutral tool list and a write scope | `compose`, `core`, `library`, `skills`, `schema` | nothing |
| `checks` | What the program verifies itself: which files a step changed and whether its role may change them, the floor per kind of output, check commands run in isolation, and the git commits | `after_step`, `describe_floor`, `isolated`, `commit` | nothing |
| `harness` | One call to a model through a harness. A folder: `claude_code` is the real one, `standin` gives scripted answers for tests. The only place that names a harness or a model | `Call`, `Outcome`, `load` | nothing |
| `browser` | Drives a real browser as a person would: open, click, type, press, answer a prompt, read, take a picture. Only the project's files and pages on this machine | `walk`, `find` | nothing |
| `toolserver` | What a role cannot do from inside its sandbox: ask another role, use the browser, save a copy of a web page | a tool server process | `harness`, `browser`, `sources` |
| `briefing` | The brief conversation: one turn is one call to the planner | `turn`, `as_text` | `prompts`, `roles`, `harness` |
| `sources` | Saved copies of web pages: read one public page, keep its words as a file, refuse local and private addresses | `save`, `fingerprint` | nothing |
| `background` | Start a run detached from the client, find it again, stop it | `start`, `running`, `stop_now` | nothing |
| `engine` | The loop: one decision, then each dispatched story made, checked and corrected between its maker and its checker, and the record | `run`, `call` | all of the above except `toolserver`, `briefing` and `background` |
| `cli` | The commands. The only part that reads arguments and prints | `main` | `engine`, `store`, `render`, `queues`, `background`, `checks`, `harness`, `briefing` |

Nothing points back: no part uses `engine` or `cli`, and the parts in the first eight rows never use each other. The engine is handed a project and a harness; it does not create them.

## Data

All of it lives in the project, under `team/`. `store` is the only part that knows the layout.

- `brief.md`, `config.json`: the user's. No role may change them. The brief conversation writes `brief.md` before a run, and the access it settled (`web`, `network_hosts`) into `config.json`.
- `checks.json`: how to check and start the product (`check`, `start`, `test_files`, `protected`), written by the step that chooses the technology. After that only QA may change it.
- `checks/`: checks QA adds. A builder cannot change them.
- `work/`: documents the roles write (findings, definitions, designs, maps, reports).
- `work/sources/`: copies of web pages, saved by the source tool. Each starts with the page's address and the day it was read.
- `plan.md`, `decisions.md`, `queue.md`, `record.md`: pages for a person, rewritten by the program after every decision and step. `record.md` is the record of the run, which the final report is written from.
- `work/screens/`: pictures the browser tool saved.
- `state/`: the program's own files, not in git. `plan.json`, `queue.json`, `run.json`, `roles.json`, `sources.json` (the pages the source tool saved, with a fingerprint of each), `decisions.jsonl`, `events.jsonl`, and `calls/` with the prompt and result of every call.

One story or deliverable is called a `step` in the code. It is a dictionary: `id, title, role, group, can_ask, skills, kind, goal, acceptance, inputs, outputs, checker, depends_on`, plus what the program adds: `status, attempts, rounds, verdict, criteria, failed_checks, waived, sent_back, accepted_because, last, kept` (what the record of the run says about it), and `loop`, the saved state of its rounds while it is being worked on.

Its statuses: `planned`, `running`, `ready` (passed its checks, not yet accepted), `done` (accepted), `stuck`, `stopped`, `parked`, `dropped`.

## Where each change goes

- A new rule about what the PM agent may decide, or about who checks what: `plan`.
- When a round counts as no improvement: `engine`, in `run_story`.
- What the planner asks when the brief is built: `skills/brief`, not code.
- A new check the program runs, or a new kind of output with its floor: `checks`.
- A new thing that waits for the user: `queues`, then `render` for its page.
- What the PM agent or a role is told: `prompts`. What a role is: the files in `roles/` and `skills/`, not code.
- Another harness: a new file in `harness/`. Nothing else changes.
- A new tool for roles: `toolserver`, and its name in the adapter.
- A new skill: a folder in `skills/` with a `SKILL.md`. The PM agent sees it at once and can attach it to any work. A new specialist: a file in `roles/specialists/`.
- What the team may reach: the `web` and `network_hosts` settings, written by the brief conversation.
- What the final report can say: `render.record_page`, and the `final-report` skill.
- What a role may write: the `writes` line of its role file (`notes`, `checks` or `project`); the rule itself is in `checks`.
- A new command: `cli`.
- The order of work inside one turn of the loop: `engine`, and only there.

## Structure checks

- Imports point one way: `python3 -m unittest tests.test_structure -q`
- The shared part names no harness: the same test.
- The program needs only the standard library: the same test.
- Each part alone: `python3 -m unittest tests.test_plan -q`, and the same for `queues`, `checks`, `roles`, `store`, `prompts`.
- The loop, with stand-in agents and no model call: `python3 -m unittest tests.test_engine -q`
- All: `python3 -m unittest discover -s tests -t . -q`

## Choices

- **State as JSON, pages as Markdown.** The program needs exact state and a person needs something to read. Keeping only Markdown would mean parsing prose.
- **Git is required.** The program commits after every step. That gives a point to resume from and tells exactly which files a step changed, which is how protected files are enforced and how the size of a change is measured.
- **Steps run one after another.** Roles inside a group step run at the same time, because they write nothing: each returns its view as text and the program writes the files. Two steps at once need separate working copies, which is not built.
- **A step may follow its dependency in the same decision.** If the dependency does not finish, the step is not started and the PM agent decides again.
- **The check belongs to the story.** Each story or deliverable names its checker, and the program adds QA for findings and for a build. An earlier version matched checks to work by kind and order; that is gone.
- **A round must improve the result to earn another.** The same failed checks of the program twice, or a checker that finds no fewer blocking problems than the round before, ends the rounds and hands the story to the PM agent. This is what keeps a fix loop from running forever without putting a number on it.
- **Ready is not done.** A story that passed its checks waits for the PM agent's acceptance. A story that depends on it may start meanwhile.
- **A role's area is enforced after the call, from git.** A file a role may not change is put back and the step fails. A new file a notes or checks role left outside its area is removed, so a check leaves the product as it found it.
- **The program stops a loop that repeats itself.** Five decisions in a row that the program rejected whole end the run with the reasons. This is not a limit on work: a decision that starts a step resets the count.
- **A usage limit is waited out, however long.** Any other failed call is tried three times; then the run stops and says why.
- **Only what the source tool saved counts as a copy of a page.** The program remembers a fingerprint of each saved page, and the quote script fails a copy it does not know or that was changed. A role working inside its call could still rewrite the program's list, because the hooks that would stop it are not built.
- **The page-saving tool refuses this machine and private networks,** also when a public page redirects there, and it only reads.
- **Evidence in any output is held to the quote check,** not only in findings: a design that quotes a design system's documents is checked the same way.
- **A role call cannot leave a command in the background.** The harness holds a call open until every such command has ended, and a finished call stood for 13 minutes that way. The adapter turns the feature off. A role that needs a server starts it from its shell and stops it before it finishes.
- **The outbox records and asks.** Carrying out an approved item is not built.
