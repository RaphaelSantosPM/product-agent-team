# The neutral roles: what they are and how the first test went

**Date:** 2026-12-20 · **Machine:** macOS, Claude Code 2.1.347, Max subscription.

The roles were rewritten from an earlier team of ten roles that had been built for one project over ten runs. This page says what was kept, what was dropped, and what one test call per role showed.

## What exists

- **Shared rules** (`roles/_shared.md`): what every role works under, and the shape of a role's result.
- **Five roles** (`roles/`): PM agent, researcher, designer, builder, QA. Each file has a short header (tools, skills per kind of step, result format) and the role's instructions. No file names a model, a project or a harness.
- **Four specialists** (`roles/specialists/`): the architect, which owns the structure of the product; the reviewer, which reads a change for faults a test would not catch; security; and data, which owns how the product stores what it keeps.
- **Thirteen skills** (`skills/`): the brief, framing a problem, ranking assumptions, designing a test, an interview guide, ranking options, evidence records, evidence check, product definition, design bar, usability walk, user check and the final report. A role loads the ones its kind of work always needs, and the PM agent can attach any other to a piece of work.
- **A tool server** (`spikes/ask/`): lets a role ask another role during its step, and lets QA open a page in a real browser. It runs outside the sandbox.
- **Two result formats** (`schemas/`): the PM agent's decision, and a role's result.
- **One scripted check** (`checks/verify_quotes.py`): confirms every evidence record has its fields and that every quote is in its source word for word: a quote from a file in that file, a quote from a web page in the copy the team's tool saved of it. It makes no model call.

## Kept from the earlier team

Rules that ten runs had earned and that name no project:

- Nothing invented; every claim labelled as evidence, assumption or question; evidence has a source that can be checked.
- Never wait for the user: choose, record the question with the working assumption, continue.
- Time is a plan, not a stop: finish the step, and say what took the most time.
- Name the need, then take the smallest solution that meets it. A solution the brief names is one option.
- Work that changes what a person goes through gets a design step with options before it is built.
- A designer explores options that work differently, counts the steps, and answers a yes-or-no design bar.
- A builder runs the narrow test while building and the full check once; every defect fixed gets a test.
- A checker verifies by looking, never from the author's summary; "not checked" is never a pass; it reports and the author fixes.
- A check of the code behind a screen does not prove what a person meets.
- Roles raise plan points; the PM agent rules on each and says why.
- A test must be able to fail: an assertion that is always true, or a rule replaced by a stand-in, is a finding. This came from the earlier code reviewer and now sits in the user-check skill.

## Dropped

- Everything about one project: its product, its domain rules, its people, its folders, its ports and its tools.
- The knowledge tool and the role that wrote to it.
- The history: sections named after past runs, and rules that overrode earlier rules. Each rule now exists once.
- Fixed phases and gates. The PM agent plans the steps; the program holds the checks.
- Caps on tool calls. Cost is measured per call and shown.
- The ban on a model inside the product. That is a choice for a brief, not for the team.

## The test: one real call per role

Each case is a small invented task in `spikes/roles/cases/`. The role is called once with the sandbox on. The script then runs the case's checks itself, compares the role's verdict with what the case expects, and confirms that protected files were not changed. Two cases have planted faults.

| Role and kind of step | The case | What happened | Cost |
| --- | --- | --- | --- |
| Researcher, findings | Two invented sources, one of them about a different subject | Records passed the quote check. It called the result inconclusive and said the second source was only indirect | $0.07 |
| QA, evidence check | Five records with three planted faults: a claim its source does not support, a made-up quote, a record with no real source | Failed the work and named all three. Did not edit the records | $0.05 |
| Designer, design | A product definition with four acceptance criteria | Options table, journey, states, words, and a trace for all four criteria. Listed what it could not check | $0.09 |
| Builder, build | Three criteria to build as a small command-line program | 11 tests pass, the three scripted checks pass, one commit, nothing pushed | $0.09 |
| QA, user check | A program whose tests pass but which breaks one criterion | Failed the work, found the planted defect and a second one, and reported that the tests leave two criteria untested. Did not change the program or its tests | $0.09 |

The PM agent was run on the new role file as well: 12 decisions on Opus 5.5 at high effort, all valid, none rejected, $0.86. It named the kind of each step, made the choice of technology its own step, sent the findings to QA before the product definition, and called itself for the product definition and the final report.

A role's instructions, with the shared rules and its skills, come to 1,070 to 1,870 words per call.

## The scope decides the checks

The PM agent chooses each step's checks from the scope of the brief. To test it, a second invented brief asked for discovery only, ending in a design, and named a speed target "for later, not for this work" (`spikes/pm-decisions/scenario/brief-discovery.md`).

One run on Opus 5.5 at high effort: 9 decisions, all valid, none rejected, $0.45.

- **No build work.** It used the researcher, QA, the designer and itself. It added no builder step, no choice of technology and no check as a user.
- **No speed test.** The speed target appears once, as a line the final report must carry: those targets were not checked in this work.
- **The design's checks fit a design:** at least two options with a reason for the one chosen, every state shown, a guide for showing it to five people, and assumptions labelled as assumptions.
- **QA still reviewed the findings and the design,** so leaving out build checks did not leave the work unchecked.

This is one run on one brief. The floor per kind of output is in the design and is not built: the program that adds it does not exist yet.

## Working together: groups, specialists, asking, stopping, the browser

A role working alone and handing over files stays the default. These tests cover what connects the roles. Each row is one real call or one run, on Sonnet unless it says otherwise.

| What was tested | The case | What happened | Cost |
| --- | --- | --- | --- |
| Stopping early | A designer asked to design sharing, which the brief puts out of scope | Stopped before designing, with a plan point naming the conflict and three ways forward | $0.05 |
| Not stopping too easily | The five earlier cases, run again under the new rules | All five finished as before; none stopped | $0.35 |
| Asking during a step | A builder changing a rule that exists in three places, allowed to ask the architect | Asked one question, got an answer in 9 seconds, and moved the rule to one place. The question is its own recorded call | $0.13 + $0.04 |
| The architect checks a structure | The same product, with no map | Failed the structure, named the three copies and what breaks on the next change | $0.11 |
| The architect writes a map | A product definition, before any code | One page: four parts, one-way dependencies, where each likely change goes, which slices two builders can do at once, and checks as commands. It wrote no product code | $0.08 |
| QA in a real browser | A web page that meets its criteria but is hard to use | With the browser tool: looked at the page at phone size, failed it, and found a fault only the picture shows (a button wider than the screen) | $0.11 |
| A group step | "Which first version do we test with five people?", designer and builder, two rounds, PM agent decides on Opus 5.5 | See below | $0.33 |

**The browser does not start inside the sandbox.** The first try gave QA a browser command to run itself. The browser refused to start, QA judged the page from its code and said so. The browser now runs from the tool server, outside the sandbox, limited to the project's files and pages served on this machine. QA can look but cannot tap or type yet.

**The group step, against one role alone.** One run each, on the same question.

| | Group (designer and builder, two rounds) | Designer alone |
| --- | --- | --- |
| Cost | $0.33 | $0.13 |
| Tokens | 205,750 | 50,931 |
| The choice | One grouped daily reminder at a time the person picks, a days-between field per plant | The same |
| What else came out | Local notifications only, so a missed reminder means the idea failed and not the delivery. Each role changed part of its view after reading the other. The PM agent settled four disagreements and recorded each | The PM agent noted that the decision rested on one view and left the build cost as an open question |

The group reached the same choice at 2.5 times the cost. What it added was settled earlier: the delivery risk, the build cost and four disagreements. One run cannot say how often that is worth the cost.

**The PM agent with the new mechanisms.** One run on Opus 5.5 at high effort, against scripted role results, on a brief with discovery, two build slices and a password-protected file: 17 decisions, none rejected, objectives met, $1.54.

- It called one group, for the choice of technology, and none for the product definition, giving its reason: the findings all pointed the same way.
- It defined a security specialist for the password-protected file, and put it in that group.
- It asked the architect for a map before the first build and for a structure check after each slice, without being told to.
- It kept one writer at a time, although the architect's map said two slices could run together.
- A builder step stopped early. It sent the step back with a changed instruction, not unchanged.
- It named roles a worker may ask on 18 of 23 steps. A name costs nothing unless it is used.
- The scripted results did not fit the plan it made in three places, and it spent three decisions checking them.

**Does an architect change what a builder does? Not on a product this small.** The same change was built three ways, on the product with one rule in three places. The measure is the number of places the rule lives in afterwards.

| The builder | Runs | Rule in one place afterwards | Cost per run |
| --- | --- | --- | --- |
| Alone | 3 | 3 of 3 | $0.07 |
| With the architect's seven lines bundled into its instructions | 3 | 3 of 3 | $0.06 to $0.08 |
| Allowed to ask the architect | 4 | 4 of 4 (it asked in 3 of the 4) | $0.07 to $0.17 |

A builder alone already put the rule in one place every time. The product is about 60 lines, so the builder reads all of it. Structure decays when a product is too large to read in one call and is built over many steps, and this test does not reach that. One of the ten runs failed two checks for an unrelated reason: it put the winter option before the command.

## Limits of this test

- One call per role, on Sonnet, on small cases written by the same author as the roles. Only the three-way builder comparison was repeated.
- The web was off, so the researcher read local files only.
- No screens were drawn and nothing ran on a phone.
- The roles ran through test scripts. The adapter and the program that will call them do not exist yet.
- Nothing here shows that an architect, a group or a specialist makes the result better. That needs a product built over several steps, with and without each, which is work for the evals.

## Specialists and access, tested on 2026-12-20

One real call each, on Sonnet, on invented cases written by the same author as the roles. One call shows that a role can do the work, not how often.

**The three new specialists.** Each was given one small invented page with planted faults. This table lists what was planted and what the specialist reported.

| Specialist | Planted | Reported | Cost |
| --- | --- | --- | --- |
| Reviewer | A plant counts as due one day late; a test that cannot fail; the rule written a second time in another file | All three, the first as a blocker. It ran the function to show the wrong result | $0.08 |
| Security | A typed plant name is put into the page as markup | Found, with the input that triggers it. It rated it major, not blocker | $0.05 |
| Data | A fact stored that can be worked out; dates saved in the device's own format; no version; unreadable saved data breaks the page | All four, with a data model and a step that brings old data along | $0.11 |

**A design system named in the brief.** An invented brief named an open-source design system and approved one site to download from.

- **The designer** saved six pages of the system's own documents with the page-saving tool, after two addresses that did not exist, and named the system's element behind each part of the screen. 65 seconds, $0.20.
- **The builder** fetched the system's stylesheet once from the approved site into the project, with its shell inside the sandbox, linked the local file, and looked at the result in the browser. 39 seconds, $0.15.
- **What it exposed:** the designer wrote its evidence in a form of its own, so the quote script found no records to check. Changed: the designer loads the evidence format, and evidence in any output is held to the quote check.

## Not written yet

- Code reviewer, security and data were each called once as a check. None has run inside a full run.
- Whether any specialist makes the result better is not shown. That is work for the evals.

## Running the test again

```bash
python3 spikes/roles/run.py
python3 spikes/roles/run.py qa-evidence-check --model haiku
python3 spikes/roles/run.py builder-alone builder-bundled builder-ask --repeat 3
python3 spikes/group/rounds.py
python3 checks/verify_quotes.py spikes/roles/cases/qa-evidence-check/files/findings/records.md --root spikes/roles/cases/qa-evidence-check/files
```
