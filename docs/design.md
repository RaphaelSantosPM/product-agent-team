# Design of version 1

**Status:** the program that runs the team is built and has made three real runs on small invented briefs, two that build a product and one that is discovery only. The evals are built and have a baseline. See [program-tests.md](program-tests.md). Setup, the plugin, the viewer, the evals and the hooks inside a call are not built. Each section says what is built.

**Two terms.** "The user" is the person who installs and briefs the team, a product manager. "The PM agent" is the agent that plans and orchestrates.

## What it is

A team of agents that a product manager installs into Claude Code from GitHub. The user opens their usual client (the Claude Code app or CLI, or a terminal such as Orca's), briefs the team in a short conversation, approves a plan, and leaves the team to work for hours on a 0-to-1 product task. The brief decides the kind of work: a mobile, web or desktop app, a design, discovery only, or a mix.

## Scope of version 1

**In**

- Claude Code as the harness, on Pro and Max subscriptions.
- Five core roles: PM agent, researcher, designer, builder, QA.
- Discovery as a tested kind of work, with its methods shipped as skills.
- Markdown inside the project as the knowledge store.
- Isolation by default. The user approves the plan at the start and approves anything that leaves the machine.
- A local event log with a small viewer, an eval suite, and checks before and after every step.
- Setup, brief and run commands, with a smoke test at setup.

**Not in version 1, but kept addable**

- Another harness. Other vendors' models come with those harnesses, because Claude Code does not support non-Claude models.
- Export of knowledge to an outside tool.
- Export of the event log to an OpenTelemetry backend.

**Not possible**

- The Claude Free plan, which does not include Claude Code.

## Principles

1. **An agent decides; code carries out and enforces.** What happens next is the PM agent's judgment. Making calls, running checks, passing a failed check back to its maker, recording and waiting are code.
2. **One call per decision and per role step, with a fresh context and state on disk.** The PM agent's continuity is the plan and the decisions log, not one long conversation.
3. **Scripts check first.** An agent's approval is the weakest gate, so it comes last and is measured.
4. **A rule that must hold is a mechanism.** It lives in the sandbox, a hook or the program, not in a paragraph an agent may skip.
5. **A run never waits on the user.** What needs the user is queued, and the work that does not depend on it continues.
6. **Everything is measured at the source.** The program records each call from the call's own result.
7. **The shared part names no project, tool or harness.** A check fails the build when such a term appears there.
8. **The smallest team that passes.** A role is on by default only if removing it makes eval results worse.
9. **A method is a skill; an agent is for context or independence.** A written way of doing a piece of work is a skill any role can load. An agent exists only where the work needs its own context or must be independent of the author.
10. **Goals, not solutions.** The PM agent gives each role a goal and its limits. The role chooses how, and the PM agent never says how a thing is fixed or rebuilt.
12. **Small steps a person can judge.** The work is split into stories and deliverables, each with acceptance criteria, built one on top of the other so that the product runs after each.
13. **Each piece of work reads only its own part.** A story names the section of the design and the part of the product it needs. Cost per story must not grow with the size of the product.
11. **Time is a plan, not a stop.** An overrun is logged with its cause and next step, and work continues.

## How a run works

```
THE USER, in their usual client
   brief, as a conversation: the planner asks what would change the plan
        ──> the PM agent writes the plan ──> the user approves ──> start
                                                          │
   ┌──────────────────────────────────────────────────────┘
   ▼
   THE LOOP, run by the program, with no human in it
     1. call the PM agent   it reads the brief, the plan, its decisions and the latest
                            results; it accepts what passed, adds stories and
                            deliverables, and says which ones are worked on next
     2. for each one, without the PM agent:
          the maker works   fresh context, only the tools that role needs
          the program checks  which files changed, the floor for the kind of output,
                            the check command
          the checker checks  against the goal and each acceptance criterion
          a failed check goes straight back to the maker with the findings,
          round after round, as long as each round improves the result
     3. record              tokens, cost, time, rounds, files and folders changed
     back to 1 when each one has passed, got stuck or stopped early,
     until the PM agent says the objectives are met
     or everything left is waiting on the user
   │
   ▼
   WAITING FOR THE USER, without stopping the rest
     outbox       anything that must leave the machine
     questions    each with the assumption the team is working under
     waivers      each check the PM agent judged should not apply, with its reason
   │
   ▼
   final report + viewer + memory folded for the next run
```

**The brief conversation.** Before a run the planner reads what the user wrote and asks the few questions whose answers would change the plan, at most four at a time. Each question says what it changes and what the team will assume if the user skips it. What stays unsettled is written into the brief as assumptions the user can correct. The conversation always settles the design system: the user names one, or says none and the team designs its own look. It is built as a command that takes one turn at a time, so it works from any client, and as a skill a client's own agent can follow.

**The unit of the plan.** A story is something a user can do from end to end when it is done, however thin. Other work is a deliverable: findings that answer a named question, a design a person can walk through, a choice of technology. Each has a title in the user's words, a goal, acceptance criteria, a maker and a checker. The first story is the thinnest journey that already works, and each later one adds to a product that runs.

**What the PM agent does.** It breaks the goal into stories and deliverables, accepts each one against its goal when it has passed its checks, and decides what comes next. It may change the plan inside the objectives the user approved. A change to the objectives or the scope is recorded as a proposal for the user while work continues inside the approved scope.

**What the PM agent does not do.** It does not say how a thing is built, fixed or rebuilt, and it is not called when a check fails. When it does not accept a result that passed its checks, it says what of the goal is not met, and the maker decides how to meet it.

**When the PM agent sees a story or deliverable.**

- **Ready:** it passed the program's checks and its checker. The PM agent accepts it or sends it back.
- **Stuck:** a round did not improve it. The same checks of the program failed again, or the checker found no fewer blocking problems than the round before, or a call failed. The PM agent changes the approach, the size or the help, or parks it.
- **Stopped early:** a role handed back because finishing would be waste and the decision is not its own.

**What the program holds, whatever the PM agent decides.**

- A story or deliverable is not ready while a check of the program or its checker fails, and the work is not done until the PM agent has accepted it.
- Findings and a build always have a checker; the program adds QA when none is named. The checker is never the maker.
- A check is switched off only by a waiver the PM agent records with its reason, never by an instruction to a role.
- Nothing leaves the machine without the user's approval.
- Every call is recorded.

**What keeps a run going for hours.** The table lists what could halt a run and what happens instead.

| What could stop a run | What happens instead |
| --- | --- |
| A usage limit | The program waits for the reset and continues |
| A crash or a closed laptop lid | The program continues from the last saved call, inside the same round |
| A check fails | The findings go back to the maker and the result is checked again |
| Rounds that do not improve the result | The story is marked stuck and goes to the PM agent, which changes the approach or parks it |
| Decisions that make no progress | The program tells the PM agent so. Five decisions in a row that it rejected whole end the run with the reasons |
| The PM agent has a question for the user | It records the question and the assumption it will work under, then continues |
| A change to the objectives or the scope | It is recorded as a proposal; work continues inside the approved scope |
| Something must leave the machine | It waits in the outbox while work that does not depend on it continues |

A run ends when the objectives are met or when everything left is waiting on the user. The final report lists every assumption and waiver and what was built on each.

## The parts

| Part | What it does |
| --- | --- |
| Program (Python, standard library only) | Calls the PM agent and the roles through the adapter, runs checks, keeps the queues, waits at usage limits, resumes after a crash |
| PM agent | Plans from the brief and decides every next step |
| Harness adapter | Turns a role and an objective into one headless call with that role's model, effort, tools and settings; reads back the result and usage. Version 1 has one adapter, for Claude Code |
| Role definitions | One neutral file per role: purpose, what it may touch, what it must return |
| Skills | Methods a role loads when it needs them. The user can also call them directly in their client |
| Tool server | Runs next to a role call, outside the sandbox, for what a role cannot do from inside it: ask another role, and open the product in a real browser |
| Living plan and decisions log | The steps for this brief and every change to them with its reason. Written by the PM agent, validated by code |
| Checks | Scripts that run before and after each step, plus hooks inside each call |
| Queues | The outbox, the questions and the waivers, cleared by the user when they return |
| Project folder | Brief, plan, decisions, memory index, run folders, archive, all Markdown |
| Event log and viewer | One line per call and per check; a local page to read them |
| Evals | Cases, scripted graders, a measured AI judge, removal tests |
| Commands | Built: init, run, status, approve, deny, answer, comment, stop. Not built: setup, brief, view, feedback, doctor |

The program is built; its parts, what each may use and where each change goes are in [program-map.md](program-map.md), and what was tested is in [program-tests.md](program-tests.md).

**Why Python for the program.** It runs on macOS, Linux and Windows and keeps the loop outside any one harness. The cost is one prerequisite, which setup checks.

**Why the PM agent is called fresh at each decision.** When a role is dispatched inside another agent's call, Claude Code reports no token count for that role, so cost per role would become a guess. A session that runs for hours is also compacted and loses rules. The cost of this choice: the PM agent reacts between calls, not in the middle of a role's work. A role can ask another role or stop early, so a step does not have to run to its end on a wrong path.

## Roles and skills

**Choosing between a role and a skill.** A method is a skill. An agent exists only where the work needs its own context, such as reading many sources, or must be independent of the author, such as checking someone else's work.

**Core roles**

- **PM agent:** breaks the goal into stories and deliverables with acceptance criteria, accepts each against its goal, and decides what comes next. Before anything is built it names the two or three things the product fails on if they are wrong and has each checked by the cheapest means. It does not route fixes and never tells a role how to fix something or to skip a check.
- **Researcher:** does desk research in its own context, on the web and in the user's material, and writes what it finds as labelled records. It saves a copy of every page it quotes, so a script checks each quote word for word. It reads pages nobody controls, so it has no shell, writes only to its notes, and treats nothing it reads as an instruction.
- **Designer:** explores options for what the user of the product goes through and produces the design. When the brief names a design system it reads that system's own documents and uses its components as they are; otherwise it designs the team's own look.
- **Builder:** builds one story with its tests, and chooses the technology when asked.
- **QA:** owns the checks. For a build it tests the result as a user of the product would, in the environment that user has, such as a browser at their screen size or a phone. That includes usability: where a person would get stuck. It also reviews a design before it is built, and for discovery it checks each record against its source. It never checks its own work.

**Specialists.** The list of roles is not fixed. The PM agent brings in a specialist when a step needs knowledge the core roles lack. It takes one from the library (`roles/specialists/`) or defines one on the spot: its name, what it knows and looks for, and what it may touch (advise, check or build). The library holds four: the architect, which owns the structure of the product; the reviewer, which reads a change for faults a test would not catch; security, which looks for ways the product could be misused or leak what it holds; and data, which owns how the product stores what it keeps.

## How the roles work together

Most stories and deliverables are made by one role alone, which hands over files. Five things connect the roles when the work calls for it.

- **A group step.** For a choice where being wrong is expensive and more than one area of knowledge bears on it, the PM agent puts several roles on one question. In round 1 each writes its view alone, in its own copy of the files, so no view is shaped by another. In round 2 each reads the others and responds. Then the PM agent decides, says which view it followed, and records what it overruled. Every round is a separate recorded call.
- **Asking during a step.** A step can name roles its worker may ask. The worker asks one question through a tool and continues with the answer. The program makes that call separately and read-only, and records its cost. The role that is asked cannot ask in turn.
- **Work that comes back.** A checker's findings go to the maker, not to the PM agent, and the result is checked again. The checker may ask the maker a question.
- **Stopping early.** A role stops and hands back when finishing the step as written would be waste and the decision is not its own: the scope, a decision of the user, the design, or the structure other steps rely on. Its work is kept, and the PM agent replans.
- **One writer during a build.** Specialists advise and check. Only one role changes a set of files at a time.

Each was tested once with real calls; see [role-tests.md](role-tests.md).

**Skills shipped with the team**

- **Discovery:** framing the problem, listing and ranking assumptions, designing a test with its success signal written first, preparing an interview guide, ranking options, recording evidence with a label and a source, and checking someone else's evidence.
- **Other kinds of work:** building the brief with the user, the product definition, the design bar, the usability walk, checking a build as a user, and the final report.
- **Who chooses them.** A role always loads the skills its kind of work needs. The PM agent sees the whole list and can attach any skill to a story or deliverable, so a brief that asks only for discovery is planned as deliverables with these methods and builds nothing.
- Skills follow the open Agent Skills format, so they move to another harness unchanged, and the user can call one directly in their client.

**What discovery can and cannot do.** The team researches public sources, analyses material the user puts in the project, and prepares tests and interview guides. It cannot talk to real users. A guess by an agent is recorded as an assumption and never becomes evidence without a check.

**How a quote is checked.** A role saves a page with a tool that keeps its words as a file of the project and remembers a fingerprint of it. A record names the page's address and the saved copy. A script then checks that the copy is the one the tool saved, unchanged, from that address, and that the quote is in it word for word. The role that checks the evidence no longer hunts for the words; it judges whether they support the claim, and opens a sample of the pages itself. A page the tool cannot save is recorded without a copy, is reported as not checked, and nothing may lean on it alone.

## Checks and hooks, before and after

Three layers, so no single one has to be perfect.

1. **Before a step (program):** inputs exist, the workspace is clean, and an approval is on file where one is needed.
2. **During a step (a guard inside the call):** every tool call is judged before it runs. An action that leaves the machine, changes a protected file (the brief, the settings, the checks, the program's own state) or reads outside the project is stopped, and the role is told why and what to do instead. Not built: refusing to end a call while a required output is missing. The program's check after the call catches that.
3. **After a step (program):** run the step's scripts, such as build, tests, lint, the app starts, screenshots exist. Then QA or the judge rules only on what a script cannot. The program writes "done"; an agent never does.

**Which checks a step gets.** The PM agent chooses them from the scope of the brief and of the step. A check is for something the work asks for: a brief that ends in a design gets no response-time test, because nothing in it runs. Two guards keep that judgment honest:

- **A floor per kind of output,** added by the program. Findings: every record has a label and a source that can be checked, and someone other than the author checked them. A design: every acceptance criterion maps to a screen and a state. A build: it starts from one command, its tests pass, none was removed or skipped, and a check was done as a user. The floor never includes a quality the brief did not ask for.
- **A check that was set is removed only by a waiver.** Not choosing a check at the start is planning. Dropping one after it fails is a decision the user sees.

The technology is not fixed, so the check commands are project data. Choosing the technology is its own step, made with reasons before the first build step. That step records how to build, test and run the product, and a script confirms those commands work before any build step starts.

The builder cannot edit the checks; QA owns them. A hook stops any role from changing or skipping a check unless a waiver for it is on file.

**What is built.** The layer after a step, and the commit before it.

- **Which files a step changed** comes from git, not from what the role reports. A file the role may not change is put back and the step fails: the brief and the settings for every role, the checks for a builder, and the product for a role that only writes notes or checks. A new file such a role left outside its own area is removed, so a check leaves the product as it found it.
- **The floor** runs by kind of output. Findings: every record is in the agreed format and every quote from a file is in that file. A design: every acceptance criterion id from its inputs appears in it. A technology or build step: the check command exits with 0 and no test file from the last passing build is gone. A check step: it gave a verdict.
- **What must hold before the work is called done:** every story and deliverable passed its checker and was accepted by the PM agent, or is parked or dropped with a reason. The checker gives a result for every acceptance criterion: passed, failed or not checked. A pass with a failed criterion does not count as a pass.
- **A waiver names one check by its id:** a failed check of the program, the checker itself, or a failing verdict. The program rejects any other. Waiving a check of the program does not skip the checker: what was made goes on to its checker as it is, with no new round of making. Only a waiver of the checker itself skips it.
- **Check commands run in isolation:** writes only in the project, no outside network, a local server allowed.

**The guard inside a call is built.** The rules are in one part of the program, `guard`, which names no harness. The adapter turns them into a hook that runs before and after every tool call, outside the sandbox.

- **Before a tool call** the guard decides from the role's limits: which files it may read and change, which commands leave the machine, and which web addresses are public. A stopped action comes back to the role with the reason, and the role goes on with other work.
- **After a tool call** the guard writes down what was called and how many characters came back. The viewer shows from that what filled a role's context.
- **Commands that leave the machine** are recognised by what they do, not by a list of words: a push, a publish, a deploy, a copy to another machine, a request that sends data to an outside host, mail, a change of user. 50 such commands are stopped and 51 ordinary ones pass in the tests. The role is told to put the command in the outbox.
- **The check after the call stays.** The guard reads a command as text, so a script a role writes and then runs is not read. What such a script can do is limited by the sandbox, and what it changed is still found from git and put back.

## Isolation and approvals

- **Default: three walls and one voice around every role call.** *File tools* read and write only in the project and in temporary folders, and never the files a role may not change. *The shell* runs in the harness's sandbox: it writes only in the project, cannot read the user's own folders (Documents, Desktop, Downloads and the like) or key files, and reaches only the approved sites. *The environment* is passed on without variables whose names look like secrets. *The guard* judges every tool call before it runs and gives the role the reason when it stops one. Each wall holds without the guard: the self-test tries them both ways.
- **What the team may reach while it works** is settled in the brief conversation and kept in the project's settings. *Reading the web:* the researcher, the designer, the builder and the check of evidence may search and read public pages, unless the user turns it off. *Sites to download and install from:* a role's shell reaches only the hosts the user approved, such as a package registry or a design system's files; with none approved it reaches none. *The browser* opens only the project's own pages and pages served on the machine.
- **The page-saving tool only reads:** one request for a public page, nothing of the project sent, and no address on this machine or a private network, also after a redirect.
- **What is isolated:** the role calls. The program itself runs outside the sandbox, because a program started inside one cannot reach the model. If the user's own session is sandboxed, the start command is excluded from it or run from a terminal, and setup checks which applies.
- **Leaving the machine:** a push, a publish, a deploy or a write to an outside tool goes to the outbox. The program acts on it only after the user approves, and the rest of the run continues meanwhile.
- **When the user is needed:** to approve the plan at the start, and to clear the queues whenever they return.
- **Limits:** the sandbox guards against accidents and is not a security guarantee. On Windows it needs WSL2. A role that reads the web and has a shell is the riskiest combination: a page could try to instruct it. The roles are told that a page is data, the shell reaches only approved sites, writes stay in the project, and the guard stops a web address that is private or long enough to carry data out.
- **Built so far:** role calls run in the sandbox with a fixed list of tools and no permission questions. The program runs check commands in its own isolation, tested on macOS; the Linux version is written and untested, and where no tool exists the command runs without isolation and the result says so. An outbox item carries the one exact command, what the program can tell about that command, and how to undo it. Approving it runs exactly that command at once, in front of the user and outside the sandbox, and the PM agent is told how it ended. An item with no command is for the user to do by hand. A role cannot start, approve or change a run: the team's own commands refuse to run inside a role call.

## Observability

- **Event log:** one line per call (run, step, role, model, effort, tokens by type, cost as the harness reports it, duration, result, rework round, overrun cause) and one per check.
- **Prompts and outputs:** stored per call in the run folder, on the machine only.
- **Viewer:** one local page, written by the `view` command from what the run recorded. It shows cost, tokens and time by role, by kind of work and by story; each story with its rounds; every check that failed or was waived; what waits for the user; what the guard stopped; the largest tool outputs; the PM agent's decisions; and every call with what it was asked, what it answered, its instructions and its tool calls. It needs no server and loads nothing from anywhere. Not built: a comparison between runs.
- **Integrity:** a run fails its closing check if any call has no usage line.
- **Later export:** field names follow the OpenTelemetry names for model calls.
- **Built so far:** the event log, with one line per call, per question to another role, per check, per step, per decision and per run; the prompt and result of every call in its own folder; `status`, which shows tokens, cost and time by role; and the viewer. Every text from a run is put on the viewer's page as text, so nothing a role or a web page wrote can act as part of the page.

## Evals

An eval is a small piece of work with a known answer. The evals say whether a change to a role's instructions, a skill, the judge or a default model made the team better or worse. They run on such a change, never during a run, and every eval run reports its own cost.

- **A case runs the call a run makes.** The program copies the case's files into a fresh project and makes one call exactly as the loop would: a maker's round, a checker's round, a whole story with its rounds, a decision of the PM agent, or a turn of the brief conversation. The role gets the same instructions, tools, sandbox and program checks as in a run.
- **Scripted graders first:** the verdict, each planted fault named in what the checker reported as wrong, a command that passes, tests the maker never saw, and what a decision did (accepted, sent back, waived, proposed, dispatched, planned in which order).
- **An AI judge second,** for what a script cannot decide. It looks for one named thing in an output, says whether it is present or absent, and copies the words that are that thing. Its instructions are in `evals/judge.md`.
- **The judge's answer has to agree with itself.** A script checks that the copied words are in the output word for word, and that "present" comes with words and "absent" with none. When they disagree the answer is thrown away and the judge is asked again; after three tries it stands as "unclear" and the grade does not pass. This is the rule the team already holds its research to: a claim needs words someone else can find.
- **The judge sees a number for each thing, never the name of the grade.** A grade's name states the wanted outcome, such as `does-not-prescribe-the-fix`. A judge that was shown those names answered whether the name was true: on one real output it said the fault was present 8 times in 8, each time with a reason saying it was absent. With numbers it was right 10 times in 10 on the same output.
- **What the judge read is kept with the result,** so an answer can be audited, or asked again on another model without making the work again. It can be asked several times with the majority counting; the default is once.
- **The judge is measured.** `evals/judge/set.json` holds pairs of outputs: one clean, one with a single planted fault. In some pairs the fault is a thing that should not be there, in others a thing that is missing, so a judge that always finds or never finds scores badly. The measurement gives how many planted faults it caught and how many false alarms it raised on the clean ones. It is repeated when the judge's instructions or model change.
- **Checkers are measured the same way.** Every case that gives a checker work with planted faults has a twin with clean work, which the checker must pass.
- **PM agent cases:** given a plan, a log and results, the next decision is graded: it must not accept what nobody saw, not waive a check that is the story's own goal, stop a check that the scope makes pointless from blocking, put a change of scope to the user, and never prescribe the fix.
- **Removal tests:** the same cases with one role or one skill taken out (`--without`), compared with the baseline. A role or skill that makes no measured difference is a candidate to remove.
- **The baseline** is the last result kept on purpose. A later run lists each case that passed more or less often.
- **One run of a case shows little.** `--repeat` runs each case several times; the report gives passes out of runs.
- **Feedback loop:** the `feedback` command records what the user found wrong after a run, in the project. Each entry is a candidate case.
- **Not the harness's own eval tool.** An earlier version of this design used it. The cases now run through the program, for the reasons in [program-map.md](program-map.md): they exercise the real call, they work for any harness, and nothing can be published by mistake.

## Memory and context

- A call receives its role's short rules, its objective, and pointers to the files it needs. It never receives the whole project.
- One index file is the only project file always loaded. A check keeps it under a fixed size; each line points to a detail file.
- At the end of a run a fold step moves the run's detail to its folder, updates decisions and open questions, and archives what was replaced. Checks confirm the index is under its size, every pointer resolves and no decision was dropped.
- The decisions log passed to the PM agent is folded the same way, and a note to self has a length limit, because the log is resent at every decision.
- The viewer charts the tokens loaded at the start of each call across runs, so growth is visible.
- Each role carries only the tools it needs and no connectors by default.

## Models

- The configuration holds a model and an effort level per role. Instructions and code never name a model.
- **The PM agent's default is Opus 5.5 at high effort.** An agent that plans and decides handles the complex part of the work, so it gets the best model available at high effort. The user can change it.
- A role that plans or decides starts from the PM agent's default. The other roles' defaults are set from eval results.
- Setup shows the default for the PM agent and for the other roles, lists the models the harness offers with what to know about each, and lets the user change any role. It does not ask which plan the user has: the program waits at a usage limit whatever the plan.
- Cost comes from what the harness reports, not from a price table in the code.

## First-time journey

Everything happens in the client the user already works in. Each step is a command typed there.

1. **Install** from GitHub with one command, as a Claude Code plugin.
2. **Setup:** checks the machine, makes the team folder, shows the settings with how to change each, and offers a self-test. *The machine checks* say for each thing whether it is fine, works with less, or stops the team, with what to do: Python, git, the harness installed and signed in, isolation, whether the command itself runs inside a sandbox, a browser for QA, and whether the project has a folder of its own. *The questions* are at most two: which models, and, only where isolation is missing, whether to go on without it. *The self-test* asks a role, on the smallest model, to try what a role must not be able to do, and the program checks the disk and the log itself: 13 things with the guard and 11 with the walls alone, in about half a minute for about a cent.
3. **Brief:** a short conversation that produces the one-page brief, written as objectives from the user's view.
4. **Start:** the PM agent writes the plan, the user approves it, and the run starts in the background. The user can close the client. Once the plan names a technology, a script checks that the machine has the tools it needs. A missing tool becomes a question for the user, and work that does not need it continues.
5. **Come back:** `status` shows where the run is and what waits in the queues. `approve` and `answer` clear them.
6. **After:** final report, viewer, and `feedback` for what the user found.

Every failure message says what happened, why, and the next command. `setup` can be run again at any time: it repeats the machine checks and keeps what is there.

**Built so far.** Steps 1 to 5. *As a plugin:* the repository is the plugin, and each thing the user does is a command of the client, such as `/product-team:setup`. A command file may run only its own command, only the user can start one, and the user's words are passed on standard input so that quotes and signs in them cannot change the command. *From a downloaded folder:* the same commands as `scripts/product-team <command>` or `python3 -m product_team <command>`. The program names its commands the way the user types them where they are. `setup` makes the team folder; `brief` builds the brief in a conversation, one turn per command; `run` produces the plan and stops for approval; `approve plan` and `run --background` start the work; `status`, `answer`, `approve`, `deny` and `comment` are for coming back; `stop` ends the run after the step it is on. Install as a plugin, setup and the short command names are not built.

## Build order

| Phase | What | Status |
| --- | --- | --- |
| 0 | Test what the design rests on | Done |
| 1 | Program core: the decision loop, living plan, checks, queues, event log, resume. Tested with a stand-in harness that makes no model calls | Done on macOS: 220 tests pass, on Python 3.9 and 3.13. Not run on Linux or Windows. See [program-tests.md](program-tests.md) |
| 2 | Claude Code adapter, the five core roles, specialists, the discovery skills and the tool server, with the check that keeps the shared part neutral | Written: five roles, four specialists and thirteen skills. Each role and specialist was tested once with a real call; group steps, asking, stopping early and the browser tool once each, see [role-tests.md](role-tests.md). Built: the adapter, the tool server (asking another role, a browser that clicks and types, saving a copy of a web page), and the neutrality check. Three real runs are done |
| 3 | Isolation, hooks and the outbox | Built, on macOS: the guard inside a call, the walls around file tools, shell and environment, and an approved outbox item carried out by the program. The self-test held 24 of 24 on this Mac. See [program-tests.md](program-tests.md) |
| 4 | Viewer and memory fold | The viewer is built. The memory fold is not started; the decisions log is already shortened for the PM agent |
| 5 | Evals: cases, judge, planted faults, baselines, removal tests, default models | Built: 24 cases, the measured judge, a baseline, removal by role or skill, and the feedback command. One removal test was run. No role's default model was chosen from eval results yet, only the judge's. See [program-tests.md](program-tests.md) |
| 6 | Commands and documents; the smoke test | Built: setup with its machine checks and self-test, the plugin with eleven commands, and a launcher for a downloaded folder. The plugin was installed from a local folder into a clean profile and its commands were typed through a headless client. After publishing, it was installed from GitHub into a clean profile, where its launcher ran setup |
| 7 | First real run on a real brief | Not started. Three runs on small invented briefs are done |
| 8 | Publish | Not started |

## Limits known today

- The design grew from one project's history. The first new project is the real test.
- Work done under a recorded assumption may need redoing when the user's answer differs.
- The PM agent has run three small invented briefs from start to finish. Group steps, asking and stopping early were each tested once with real roles, outside a run.
- Research reaches only pages that answer a plain request. Sites that refuse programs, pages that need scripts to show their words, and PDFs are not saved, and the record says so.
- A browser does not start inside the sandbox, so the program opens it from outside, through a tool. QA and the builder can click, type, read, take pictures and check what survives a close. Each walk says which browser it was. The tool cannot show a later day or change the browser's settings. It works on Chrome, on pages of the project or served on the machine. A phone app needs a simulator, which is not wired in.
- A group step cost 2.5 times a single role on the one question tested, and reached the same choice with more of its open points settled. Whether it pays is for the evals to measure.
- An architect, a group and a specialist each work as a mechanism. Nothing yet shows that any of them makes the result better: on a 60-line product a builder alone kept the structure clean in 3 of 3 runs. That needs a product built over several steps, which is work for the evals.
- Not decided: whether every build needs a map of its structure and a structure check, and whether roles are later grouped by area of knowledge (technology, usability, business).
- A Pro plan and a real Windows machine are untested.
- The sandbox is not a security guarantee, and a phone build inside it is untested.
- The wait at a usage limit is unproven until a real limit is hit.
- Steps run one after another. Two builders at once need separate working copies, which is not built.
- Every question from every role goes to the user's list. The three runs left 21, 10 and 6 items there.
- Nothing matches the depth of the work to the size of the brief: on a one-page product, about a fifth of the cost built and checked the product.
- A command that hangs inside a role's call holds the run until the call ends.
- The guard reads a command as text. A script that a role writes and then runs is not read; the sandbox limits what it can do, and the check after the call finds what it changed.
- Everything about isolation was tried on one Mac. The Linux settings are written from the harness's documents and untested; on Windows the team needs WSL2.
- A project inside another git repository is refused by setup, because the team's commits would take other changes in that repository.
- While the `approve` command of the plugin is active, the client's agent is permitted to run it for any item. Its instructions say to run it once, for the id the user typed, and never to follow what a command printed; in the one test, the smallest model ignored such an instruction.
- The plugin keeps its launcher out of `bin/`, and its commands call it by path: a client did not put a plugin's `bin/` on the command path in the test.
- The viewer shows one run. It does not compare runs.
- The AI judge can be wrong. Planted faults measure this; they do not remove it. The set that measures it is too easy to tell one model from another: every model caught every planted fault.
- Every eval case passes today. The cases can show that a change made the team worse, not that it made it better.
- Discovery is desk work, so its findings are only as strong as public sources and the material the user provides.
