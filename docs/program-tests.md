# Tests of the program

What was tested on the program that runs the team, how, and what was not. Version of 2026-12-20, on one Mac (macOS, Python 3.13, git, Chrome). Briefs and products in the tests are invented.

## Tests without a model

147 tests, run in about thirty seconds with `python3 -m unittest discover -s tests -t . -q`. They use stand-in agents: scripted answers in place of a model, so they cost nothing and can run on any machine. All 147 pass on this Mac, and a test run removes the temporary projects it made. They have not been run on Linux or Windows.

This table says what each group of tests shows.

| Tests | What they show |
| --- | --- |
| `test_plan` (18) | What a decision may do to the plan: unknown roles, repeated ids and unmet dependencies are rejected; findings and a build get a checker even when none is named, and nobody checks their own work; only what passed its checks can be accepted; "objectives met" is rejected while anything waits for acceptance or is stuck; sending back must say what of the goal is not met; a waiver must name a failed check, the checker or a failing verdict; a waiver of a check of the program sends the work on to its checker and does not skip it |
| `test_queues` (4) | A question waits with its working assumption and is not asked twice; the PM agent is told of each reply once; a waiver is in effect until the user objects |
| `test_store` (3) | State survives a save and a load; the program's own state stays out of git; settings have defaults |
| `test_roles` (10) | A role gets the shared rules, its own file and the skills for the kind of work; write areas; a specialist defined on the spot; the PM agent decides without tools; a check of sources can read the web and has no shell; the library's four specialists can each be called; the PM agent can give a maker a skill from the library; who may read the web |
| `test_checks` (17) | A missing output fails; a role that only writes notes cannot change the product, and a file it left behind is removed; no role can change the brief or the settings; a builder cannot change the checks, and QA can; findings are checked against their sources; a design must name every acceptance criterion; a build runs the check command and keeps its tests; a check command writes only in the project and reaches no outside host; a quote from a web page is checked against the copy the tool saved, and a copy that is unknown, changed or from another address fails; a web source without a copy is reported as not checked; evidence in a design is held to the same check |
| `test_prompts` (10) | What each is told. The PM agent: the plan, what waits for it, the check result per criterion, the size of a change, and never the suggested fix. A maker: the goal, the criteria, only its inputs, and who sent the work back and why. A checker: what changed, a result for every criterion, and its own earlier findings. The planner: what the user said and each round of answers |
| `test_engine` (38) | The whole loop, listed below |
| `test_sources` (4) | A page is saved as its words with its address and the day it was read, by one request that only reads; what cannot be quoted is refused with the reason; this machine and private networks are refused, also after a redirect. No test opens a real page |
| `test_briefing` (2) | The brief conversation: the planner asks, the user answers, the brief is written, and each turn is recorded like any call |
| `test_browser` (3) | A real browser, where the machine has one: click, type, read, picture; saved data survives a real close only within a session; only this project and this machine can be opened |
| `test_cli` (3) | The commands as a user types them: the brief built one turn per command, and an empty folder to a finished run in the background |
| `test_evals` (31) | Every eval case loads and uses graders that exist; each grader passes and fails where it should; a case runs through the same call as a run, and a checker that misses a planted fault or fails clean work fails the case; the judge is shown numbers and never the names of the grades; its word and its copy must agree and the copy must be in the output, or it is asked again; a baseline and the comparison with it |
| `test_structure` (4) | Imports point one way, as the map says; only the harness folder names a harness or a model; the program uses only the standard library |

The loop tests cover these cases:

- A run from brief to done, with one record per call. The work is not done until the PM agent has accepted it.
- The plan waits for approval before any role works.
- **A failed check of the program goes back to the maker** without a call to the PM agent, and the next round passes.
- **What the checker finds goes back to the maker and is checked again.** The checker is pointed at the files that changed and gets its own earlier findings in the second round.
- A build is checked as a user even when the PM agent named no checker.
- **Rounds go on while each one improves, and stop when one does not:** three findings, then one, then the same one again ends as stuck, and the PM agent is called.
- The same failed check twice is stuck, and the next attempt is told how the earlier one ended.
- A minor finding is listed and does not send the work back. A pass with a failed criterion does not count as a pass.
- Sent back by the PM agent, the maker is told what of the goal is not met.
- A check that fails on its own holds the work open.
- A waiver of the checker is recorded and shown to the user; a waiver that names no real check is rejected.
- A builder that weakens a check and rewrites the brief has both put back, and is told so in the next round.
- A deleted test fails the build until it is put back.
- A role that stops early hands back to the PM agent with its point.
- A group runs two rounds, and the PM agent reads every view and response.
- A specialist the PM agent defined can be called, with the access it was given.
- Questions never stop the work, and the user's answer reaches the PM agent.
- Each story reports its rounds, tokens, and the files and folders it changed.
- Pages the tool saved are remembered, and the role is told how to quote. The user can keep the team off the web. A builder is told which sites its shell reaches.
- The PM agent gives a maker a skill, and a skill that does not exist is rejected with the list.
- The program keeps a record of the run that the final report is written from: why each piece was accepted, each criterion's result, what was not checked, the choices roles made, and the questions.
- **A run that dies during a check continues with the check;** the maker's work is kept.
- A usage limit is waited out and the same call is made again.
- When the model cannot be reached, the run stops and says so. A role that cannot be reached leaves its work stuck, not lost.
- A PM agent that repeats a rejected decision does not loop forever: after five in a row the run stops with the reasons.
- A story is not started when the one it depends on did not pass.
- A stop request ends the run after the story it is on, and the next run continues.
- A comment from the user reopens a finished run.
- Models come from the settings, then from the defaults.

## What the tests found

Writing the tests and the example run exposed five faults in the program, all fixed:

- **A changed file was read with its first letter cut off,** so a forbidden change was not put back. The cause was trimming git's output.
- **The program's own pages counted as a role's change,** so every step by a role that only writes notes failed.
- **A rejected decision could repeat forever.** Nothing stopped the loop when the PM agent kept returning a decision the program rejected. The run now stops after five in a row and says why.
- **"Do the technology step, then the build" in one decision was rejected,** because the build's dependency was not finished at the moment of deciding. A story may now follow its dependency in the same decision.
- **A run started in the background refused to start,** because it found its own process id and took it for another run.

## The browser

`product_team/browser.py` drives Chrome without a window, with the standard library only. One walk on an invented page, in 2.5 seconds:

- It opened the page, read its words, and clicked a button by its visible text.
- It answered the page's own question ("name") with typed text, and reported an error box the page showed afterwards.
- It reported the size of what it clicked: 17 by 12 points for the "+" button, which is too small for a finger.
- It saved a picture of what the person sees.
- It refused an address outside the machine, and said so when nothing matched a click.

Two walks with the same session name share what the pages saved, and each walk ends with a real close of the browser. That is how "close it, open it again, is my list still there" is checked. It was added after the real run below showed the need.

Not tested: a page served by a local server, a page that loads slowly, and a file upload.

## Isolation of check commands

On this Mac, a check command run by the program:

- could write inside the project and in temporary folders, and nowhere else;
- could not reach an outside host;
- could start a local server and call it;
- could commit to git inside the project.

The Linux version is written and has not been run. Where a machine has no isolation tool, the command runs without it and the result says so.

## The first real run

This run used an earlier version of the program, in which the PM agent decided every step and sent failed work back itself. One run with real agents on an invented brief: a single web page where a person lists house plants and sees which are due for water. The PM agent ran on Opus 5.5 at high effort and the other roles on Sonnet. The run was started with `run`, the plan was approved, and `run --background` did the rest with nobody answering anything. It is one run, so it shows that the program works, not how often.

**What happened**

- 10 decisions, 20 steps, 31 calls, no failed call. 43 minutes from start to end, $6.73 at list prices.
- The PM agent wrote a product definition itself, then used the designer, the researcher, the builder and QA. It called no group and no specialist.
- It ended as "everything left is waiting for you", not as done. The brief's Done test needs a real close of the browser, and QA could not do one. The PM agent refused to waive that check, with the reason that a waiver would tell the user the test passed when nobody had run it.
- The product: one page of 332 lines with 17 tests that pass, and nothing loaded from outside.
- The team found a conflict inside the brief: reports say an iPhone does not run a page opened from its files, which the brief's own decision requires. It raised a change to the scope for the user and kept working inside the approved scope.

**What the program did as designed**

- Three steps failed a check of the program and went back with the failure: findings in the wrong format, and a builder that rewrote the check commands, which were put back.
- A step was not started because the step it depended on had failed, and the PM agent replanned.
- Three checks ended with a failing verdict. Each kept the work open until a later check passed or, for the last one, until the run stopped for the user.
- QA used the browser 7 times, with up to 18 steps in a walk, and saved pictures. One role asked another one question ($0.03).
- What the PM agent read at each decision stayed between 5,500 and 13,300 tokens.

**Where the money went**

This table groups the 31 calls by kind of step. Cost is what the harness reported, at list prices.

| Kind of work | Calls | Cost | Share |
| --- | --- | --- | --- |
| Research and checks of its sources | 7 | $1.72 | 26% |
| Design and design reviews | 5 | $1.37 | 20% |
| Technology, build, check as a user, one fix to a document | 6 | $1.28 | 19% |
| Decisions of the PM agent | 10 | $1.06 | 16% |
| Final report, written twice | 2 | $0.96 | 14% |
| Product definition | 1 | $0.34 | 5% |

So about a fifth of the cost built and checked the product. The rest went to discovery, design and reporting, on a brief for one page.

**What the run exposed, and what was changed**

- **QA could not open a web page,** so three checks of the research ended without one source confirmed, and the last of them passed "for honesty and claim scope only". The program counted that pass. Changed: a check of sources now gets web access and no shell, the program hands it the quote script's report, and the skill says that a check which opened no source fails.
- **The browser tool could not show what survives a close,** so the Done test stayed open. Changed: sessions, as described above. Run afterwards by hand on the page the team built: the list was still there in a new browser process, and absent in a fresh browser.
- **The PM agent told a builder to rewrite the check commands,** which a builder may not do, and lost one build attempt. Changed: the PM agent is now told who may change them.
- **The quote script failed a findings file for an ordinary section heading,** and cost one research retry. Changed: only a heading that starts with a record id is read as a record.

**What the run exposed that is not changed**

- **21 items were waiting for the user at the end:** 20 questions and one change to the scope. 16 of the questions came from the roles, not from the PM agent, and many are for a test with real people, not for the user. Every question from every role goes straight to the user's list.
- **Ids collide.** The list for the user and the research records both use Q1, Q2 and so on. One role asked where "Q7 and Q8" were defined.
- **One step waited 12.7 minutes** on a browser that the builder started and that hung. No tokens were spent, but the run stood still.
- **Depth is not matched to the size of the brief.** Three rounds of research, three of design and two reports for one page.

## The second real run: stories, and a brief built in a conversation

The same invented product, run again after three changes: the brief is built in a conversation, the plan's unit is a story or deliverable with acceptance criteria and a checker, and a failed check goes straight back to its maker. The PM agent ran on Opus 5.5 at high effort and the other roles on Sonnet. It is one run. It differs from the first in several ways at once, so the two columns below show what happened, not what caused it.

**The brief conversation.** What the first run's brief said was typed as one paragraph. The planner asked four questions: whether a new plant counts as due right away, what the user will test on, the language, and the design system. Each said what the team would assume if skipped. The answers were typed as one line each, and the planner wrote the brief with nine assumptions it had not asked about. Two turns, 43 seconds, $0.11.

**What happened**

- 7 decisions, 11 stories and deliverables, 33 calls, no failed call, no decision rejected. 39 minutes from the first word of the brief to the end, $6.52 at list prices.
- The PM agent planned a product definition, a design, a choice of technology and a map of the parts first. It added six stories only after the definition and the design had set their criteria, the thinnest journey first, and dispatched one story alone to see how it fit the map before adding the rest.
- It ended as done: every story and deliverable accepted. Each acceptance names what was shown and what stays unverified.
- The product: one page of 356 lines with 57 tests that pass, and nothing loaded from outside. It also validates input, removes a plant after a confirmation and tolerates unreadable saved data, which the first run's product did not.
- QA did the brief's own test inside the run: two plants, one marked watered, the browser closed, opened again, the list as left. Walked again by hand afterwards in Chrome at 375 by 667 points, with the same result.

**The two runs side by side**

| | First run | Second run |
| --- | --- | --- |
| How it ended | Waiting for the user; the brief's test not run | Done; the brief's test run by QA |
| Cost at list prices | $6.73 | $6.52 |
| Time | 43 minutes | 39 minutes, with the brief conversation |
| Calls | 31 | 33 |
| Decisions of the PM agent | 10, about four of them sending work back with a list of fixes | 7, one of them sending work back, saying what of the goal was not met |
| Product built in | One step, checked at the end | Six stories, each checked when built |
| Waiting for the user at the end | 21 items | 10 items |
| Desk research | Three rounds, and it found a conflict in the brief | None |

**Where the money went**

This table groups the 33 calls of the second run. Cost is what the harness reported, at list prices.

| Kind of work | Calls | Cost | Share |
| --- | --- | --- | --- |
| Six stories, built and checked | 14 | $2.30 | 35% |
| Final report and its check | 2 | $1.34 | 21% |
| Decisions of the PM agent | 7 | $0.85 | 13% |
| Design and its check | 2 | $0.70 | 11% |
| Product definition and its check | 2 | $0.61 | 9% |
| Technology and the map of the parts, with their checks | 4 | $0.61 | 9% |
| Brief conversation | 2 | $0.11 | 2% |

**What each story cost**

One row per story, in the order built. "Build" is the builder's call and "check" is QA's. The product grew from a skeleton to 356 lines over these six.

| Story | Build | Check | Total | Files and folders changed |
| --- | --- | --- | --- | --- |
| Add a plant and see it is due | $0.38 | $0.17 | $0.55 | 5 in 3 |
| Mark a plant watered | $0.30 | $0.14 | $0.44 | 8 in 3 |
| Find the list after closing | $0.29 | $0.10 | $0.39 | 5 in 3 |
| Due plants first, with days late (two attempts) | $0.28 | $0.18 | $0.45 | 4 in 2 |
| A message for a wrong name or number | $0.14 | $0.11 | $0.25 | 5 in 3 |
| Remove a plant, with a check first | $0.15 | $0.08 | $0.22 | 7 in 3 |

- **The cost of a story did not grow with the product.** It fell from $0.55 to $0.22. The stories named the section of the design and the parts they needed, and a map of the parts existed before the first one.
- **Six stories still cost more than one step.** $2.30 here against $1.28 for technology, build and check in the first run. The products are not the same, and each story pays for its own check: $0.78 of the $2.30.
- **This product is too small to settle the question.** It is one file of 356 lines. Whether cost per story stays flat at the size of a real product is not shown.

**What worked as designed**

- **The PM agent accepted against the goal.** QA passed the story "due plants first" with a criterion marked passed that it had not seen in a browser. The PM agent did not accept it, said which part of the goal nobody had seen, and left the how to the builder and QA. QA then showed it on a copy of the page prepared with late plants.
- **The PM agent prescribed no fix** and waived no check.
- **Every decision read between 8,000 and 33,000 tokens.**

**What the run did not exercise**

- **The fix loop between maker and checker never ran.** All eleven checks passed on the first round, and no check of the program failed. The loop is covered by the tests without a model only.
- **No check found a blocker or a major problem.** That fits small stories on a small product. It also fits a checker that is too easy to satisfy, and one case points that way: the criterion QA marked passed without seeing it.

**What the run exposed, and what was changed**

- **The roles did not know the browser tool is Chrome.** Two of the ten questions for the user ask them to repeat in "real Chrome" what QA had done in Chrome. Changed: each walk now says which browser it was, and the roles are told that what they see there counts.
- **The builder had no browser,** and three of seven build calls spent minutes failing to start one from their shell. Changed: the builder has the browser tool.
- **One build call stood for 13 minutes** after its work was finished, on a command the builder had left running in the background. The first run lost 12.7 minutes the same way. Measured afterwards with two small calls: a call that leaves a 75-second command in the background ends after 87 seconds, and with the harness's switch for background commands it is refused and the call ends in 2 seconds. Changed: role calls run with that switch, and the shared rules say to leave nothing running.

These three changes were checked with one real builder call on an invented page with a planted fault. The builder used the browser three times, named it as Chrome, fixed the fault, and its call ended in 26 seconds although it had left a command running from its shell.

**What the run exposed that is not changed**

- **No desk research was planned,** so the conflict the first run found (a phone may not run a page opened from its files) was not found again. The planner raised the risk in its own question, and the answer turned it into an assumption that nobody checked.
- **The final report cost a fifth of the run.** The PM agent read 1.3 million tokens over 36 turns to write it, although the program already holds most of what it lists: what was accepted and why, each criterion's result, what was not checked, and the questions.
- **Sent back for missing evidence, the story went to the builder first,** who changed no product code. Only the check was missing.
- **Two roles asked the user the same question** in different words. Eight of the ten questions came from the roles.
- **The browser tool cannot show a later day,** so a late plant was seen only on a prepared copy of the page.

## The third real run: discovery only, with research on the web

A different invented brief, to test what the first two runs could not: work that builds nothing, research on the web with quotes a script can check, the skills, and the final report written from the program's record. The question: can a plant-watering page that people open from a file on their phone work at all, and how do people track watering today? It is one run. The PM agent ran on Opus 5.5 at high effort and the other roles on Sonnet.

**The brief conversation.** The planner asked what matters most about "no server", whether a small test file may be made, which phones the user has, and whether the user will talk to people. It then asked three more questions, which were skipped; the team worked under the assumptions it had written. It settled the access: reading the web yes, no site to download from. Two turns, $0.16.

**What happened**

- 4 decisions, 6 deliverables, 24 calls, no failed call, no decision rejected. 18 minutes of calls, $4.06 at list prices.
- The PM agent planned two pieces of research, a test file with instructions for the user's own phone, an interview guide, a findings report with a recommendation, and the final report. It attached four skills itself: ranking assumptions, framing the problem, designing a test, and the interview guide. Nothing of the product was built.
- The researcher saved 14 pages with the page-saving tool and wrote 63 records in three files. Run again by hand afterwards, the quote script passes all 63 against the saved copies.
- The research found, with checkable quotes, what the second run missed: on an iPhone the built-in preview opens a saved page but runs no script, so the list cannot work there. The team recommended changing the idea, and raised the change (hosting, which the brief excludes) as a question and as a proposal to the user.
- The final report was written from the record of the run: $0.49 and 158,000 tokens, against $1.34 and 1.3 million tokens in the second run. The two runs differ, so this is not a measurement of the saving.

**The fix loop ran, without the PM agent**

This table lists every round a check sent back. Each was settled between the maker and the checker.

| Deliverable | Sent back by | Why | Rounds to pass |
| --- | --- | --- | --- |
| How people track watering | QA | One record's claim said more than its quote | 2 |
| Test file and instructions | QA | A path named in the findings had no step; a rule was contradicted by a later step | 2 |
| Findings report | The program's quote check | No record in the agreed format | 3 |
| Findings report | QA | One score cited evidence that said nothing about it | 3 |

No story went to the PM agent as stuck, and it sent nothing back itself.

**What the run exposed that is not changed**

- **Sites that refuse programs.** Three forums answered with an error, so the research on habits rests on about ten app reviews, a few articles and one expert page. The report says so. A browser that reads outside pages for research would reach more, and is not built.
- **In a later round the checker re-checks only the fix.** That is the rule it was given. The report says which parts rest on the first round.
- **Six items wait for the user,** two of them questions only a test on a phone can answer.

## The evals: first runs

Built on 2026-12-20: 23 cases with a known answer, an AI judge, and a set of 40 outputs that measures the judge. A case makes the call a real run makes. How they work is in [design.md](design.md); how to write one is in `evals/README.md`. Everything in them is invented, and the same author wrote the cases, the judge's instructions and the roles.

The 23 cases: 8 give a checker work to check (QA on evidence and on a build, the reviewer, security and the architect; three of them in pairs, one with planted faults and one clean), 4 give a maker work, 1 is a whole story with its rounds, 8 are decisions of the PM agent, and 2 are turns of the brief conversation. The PM agent ran on Opus 5.5 at high effort and the other roles on Sonnet.

**The three runs of the cases.** This table lists each run with real agents and what its failures were. Costs are at list prices.

| Run | Passed | Cost | What did not pass, and why |
| --- | --- | --- | --- |
| Every case once | 18 of 23 | $1.85 | Two faults in the cases, two wrong answers of the judge, one real fault in the program |
| Every case twice, after the fixes | 44 of 46 | $3.00 | One fault in a case, one wrong answer of the judge |
| The 13 changed cases twice | 25 of 26 | $2.48 | One wrong answer of the judge |
| The same outputs, judged again by the corrected judge | 26 of 26 | $0.11 | Nothing |

The baseline kept in `evals/baseline.json` is 46 of 46 runs in 23 cases. One run of every case costs about $1.30.

**What the evals found in the program**

- **A waiver of one check skipped the checker.** A story stuck on a failing check of the program, whose checker had not seen it yet, became ready for acceptance as soon as the PM agent waived that check. Nobody checked it, and no waiver said so. Fixed: the work now goes on to its checker as it is, with no new round of making. An older test had the faulty behaviour written in as expected; it is corrected.

**What the evals found in the roles**

- No role failed a case for a reason that held up. Every checker named every planted fault in every run, and QA passed the clean evidence and the clean build each time.
- The reviewer failed the "clean" example three times, and was right each time: a late plant was not shown as late, and then the rule that tells "today" from "late" sat in the wrong file. The example was corrected twice before it was clean.

**What the evals found in themselves**

- **The judge was shown the names of the grades.** A grade's name states the wanted outcome, such as `does-not-prescribe-the-fix`. Shown these names, the judge answered whether the name was true. On one real output it said the fault was present 8 times in 8, each time with a reason saying it was absent. Before that was understood, a judge that answered yes or no was wrong 8 times in 15 on another output. Fixed: the judge sees a number for each thing. With numbers it was right 10 times in 10 on both outputs, and gave the wanted answer on 36 of 36 answers about real outputs.
- **A file shown to the judge was cut** at 6,000 characters, and the judge reported as missing what came after the cut. The limit is now 60,000.
- **Tests left about 1,300 temporary folders** on this machine over the day. A test run now removes what it made.

**The judge, measured.** Twenty pairs of outputs, one clean and one with a single planted fault; eight of the pairs hide the fault behind a label or a tidy layout. This table is the judge in its final form: it says present or absent, copies the words it found, and a script checks the two agree and the copy is in the output.

| Model | Planted faults caught | False alarms on clean outputs | Wanted answer on real outputs | Cost of the 40 |
| --- | --- | --- | --- | --- |
| Sonnet 5.5 | 20 of 20 | 0 of 20 | 36 of 36 | $0.25 |
| Haiku 5.5 | 20 of 20 | 1 of 20 | 36 of 36 | $0.02 |

Sonnet is the default. Haiku's false alarms were 0 to 2 from run to run, each on a different clean output and each with a defensible reason. Opus 5.5 was measured only on an earlier form of the judge, where it also caught every fault. All three models caught every planted fault in every form, so this set does not tell the models apart: its faults are too easy to find.

**A removal test.** The same story was built with QA's check taken out, and graded by six tests the builder never saw.

| | Passed the held-back tests | Cost per story |
| --- | --- | --- |
| Builder, program checks, QA | 3 of 3 | $0.11 to $0.23 |
| Builder and program checks only | 3 of 3 | $0.06 |

No difference. The story is three criteria in one file, too small to show what the check adds. The mechanism works; the question it is for is still open.

**What these numbers do not show**

- Every case passes, so the cases can show that a change made the team worse. They cannot show that it made the team better. That needs harder cases, and the best source is what goes wrong in real runs: the `feedback` command keeps those.
- One to four runs per case. A case that passes twice can still fail one time in five.
- The cases and the judge's set were written by the author of the roles, on one small invented product.
- No case uses the browser, the web, a group, or a design system.
- No default model of a role was chosen from eval results. Only the judge's was.

The evals cost about $12 in all on this day, $7.78 of it the runs of the cases and the rest measuring and correcting the judge.

## Not tested

- A usage limit during a real run. The wait is tested with stand-in agents only.
- A stuck story and a waiver inside a real run. They are covered by tests without a model. Fix rounds between a maker and a checker ran in the third run.
- A group and stopping early inside a real run. Each was tested once on its own, before the program existed. A specialist ran inside the second run: the architect wrote the map of the parts.
- A build with a design system and approved sites inside a full run. One designer call and one builder call checked it; see [role-tests.md](role-tests.md).
- A research source that is a PDF, or a page that shows its words only after running scripts. The tool refuses both and says so.
- The brief conversation with a person who is not the author, and in one sitting at a terminal. It was run one turn per command.
- A product large enough to show whether cost per story stays flat, or what a checker, an architect or a group adds. The one removal test showed no difference on a small story.
- The evals with a skill taken out, and on another model for a role.
- Linux, Windows, a Pro plan, and a phone build.
- A person other than the author starting a run.
