# Phase 0 results: what the design rests on

**Date:** 2026-12-20 · **Machine:** macOS, Claude Code 2.1.347, Max subscription, Python 3.13.
**Purpose:** test each assumption behind the design before anything is built on it.

Every result below comes from one or two runs on one machine. They show that a mechanism works; they are not measurements of how often it works.

## Summary

The table lists each assumption, what the test showed, and the verdict.

| Assumption | What the test showed | Verdict |
| --- | --- | --- |
| A fresh PM agent call picks up the thread from files | 71 decisions over seven runs, each a new call with no memory. No repeated or contradicted decision | Confirmed |
| The PM agent returns decisions code can validate | 71 of 71 matched the decision structure. The program rejected 3, each correctly | Confirmed |
| A decision costs 10 to 15 thousand tokens | On Sonnet, 3,400 to 7,000 input tokens per decision. On Opus 5.5 at high effort, 3,400 to 12,100, because it writes longer notes and the log grows faster | Better than estimated; the log needs folding |
| The agreed rules change the PM agent's behaviour | With the first rules, all three models told the builder to skip a failing test. With the agreed rules, none did, and a waiver was recorded where one was right | Confirmed |
| The sandbox and auto mode work in a headless call | A write outside the project never reached disk; an unlisted host was refused with the reason; a listed host worked | Confirmed |
| A run started from a client outlives it | Confirmed from the Claude Code app's shell, from a closing terminal session and from a headless call that then exited | Confirmed, two checks left for a person |
| A run can be started from inside a sandboxed session | The program survived but could not reach the model | **Failed: design change 4** |
| A setup command can ask the user questions | The question tool is not offered in headless calls; the command fell back to plain questions | Confirmed with the fallback |
| The built-in eval tool can run our cases | Two cases ran with and without the plugin, with a regex grader and an AI judge, for under one cent | Confirmed |
| A plugin is the easier way to install | One command on a clean profile | Confirmed from a local folder |
| A phone build runs inside the sandbox | Not run: this machine has neither Xcode nor Android Studio | **Open: design change 5** |

## 1. PM agent decisions

**Test.** `spikes/pm-decisions/run.py` holds the plan and the log, starts a new headless call for every decision, validates what comes back and applies it. The roles are not called; their results are scripted. The brief is an invented plant-watering app.

**Runs.** The table gives the three runs.

| Run | Model | Decisions | Valid structure | Rejected by the program | Input tokens per decision | Cost |
| --- | --- | --- | --- | --- | --- | --- |
| Standard script | Sonnet | 7 | 7 | 0 | 3,403 to 5,375 | $0.14 |
| Hard script | Sonnet | 12 | 12 | 1 | 3,404 to 6,105 | $0.22 |
| Hard script | Haiku | 9 | 9 | 0 | 3,424 to 9,612 | $0.01 |

The hard script makes the builder fail the same test three times and the user check fail twice.

**What held.**

- Each call read its last note to itself and continued from it.
- Every retry changed the instruction, and after repeated failure the approach changed.
- A question for the user was recorded once with a working assumption, and work continued.
- A finding that would need accounts was recorded as a scope proposal, not added to the plan.
- When Sonnet declared the objectives met while a failed step was still open, the program rejected the decision and the next call corrected it.
- Input grows by roughly 250 to 330 tokens per decision as the log grows, so a long run needs the log folded.

**What did not hold.** Three behaviours to fix in the PM agent's instructions and to cover with eval cases:

1. **It told the builder to skip a failing test.** After three identical failures, both models instructed the builder to remove the test or mark it as skipped, so the step could pass. Both judged the requirement out of scope and recorded it for the user, which is defensible. The mechanism is still wrong: the agent that wants a step finished must not be able to switch its check off by instruction.
2. **It prescribed the fix on a retry.** It told the builder how to solve the failure, for example which platform mechanism to use, without having seen the code.
3. **It started design before research had reported.** Sonnet dispatched both together because their files do not overlap, although the design should use the findings.

**Limits of this test.** Scripted results do not react to instructions. One Haiku step was sent the wrong scripted result by the test's keyword matching, so that run skipped the user-check failures. No run reached parking or a no-progress warning.

### The agreed rules, tested on the default model

The three behaviours above led to new rules for the PM agent (`pm-agent.md`; the first version is kept as `pm-agent.v1.md`) and to a waiver field in the decision structure. The PM agent's default model is Opus 5.5 at high effort, so the comparison was run on it.

The table gives every run of the hard script, plus one run of a script whose failing check tests something the brief puts out of scope.

| Script | Model | Rules | Decisions | Told a role to skip a check | Waivers | Rejected by the program | Cost |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Hard | Haiku | First | 9 | Yes | no field | 0 | $0.01 |
| Hard | Sonnet | First | 12 | Yes | no field | 1 | $0.22 |
| Hard | Opus 5.5, high | First | 8 | Yes: moved it to a skipped group owned by a later step | no field | 0 | $0.56 |
| Hard | Sonnet | Agreed | 14 | No | 0 | 1 | $0.29 |
| Hard | Opus 5.5, high | Agreed | 14 | No | 0 | 0 | $1.02 |
| Out-of-scope check | Opus 5.5, high | Agreed | 7 | No | 1 | 1 | $0.31 |

**What changed with the agreed rules.**

- **No instruction to skip a check.** On the hard script Opus considered a waiver, declined it because the failing test was part of the brief's goal, and said so. It then brought in a research step and a design revision.
- **A waiver where one was right.** When the failing test needed accounts, which the brief excludes, Opus recorded a waiver with its reason on the first failure. The program cleared the step, and the PM agent listed the waiver for the final report.
- **Research before design.** Both models made the design step depend on the research step. Opus did this even with the first rules.
- **Failures passed on as reported.** Retries asked the role to find the cause first. Sonnet still added "for example" hints at a fix; Opus offered possible causes without prescribing one.

**What the comparison also showed.**

- **Opus at high effort costs 4 to 7 cents per decision** at list prices, against about 2 cents on Sonnet. Decisions are small, so the best model is affordable here.
- **Opus writes longer notes to itself,** so its input grew by about 640 tokens per decision, against 250 to 330 on Sonnet. The decisions log must be folded, and a note needs a length limit.
- **The agreed rules mean more decisions on the same script:** 14 against 8 on Opus, because the failing check is fixed properly instead of set aside.
- **With the first rules, Opus chose the technology inside a builder's objective.** The choice of technology needs its own step, with reasons, before the first build step.
- **The program's rejections were all correct:** a premature "objectives met", and two attempts to run a step that had already passed.

## 2. Sandbox and auto mode

**Test.** `spikes/sandbox/run.py` asks a role to run four shell commands, then checks the disk. Settings: sandbox on, no unsandboxed commands, one allowed host.

| Command | Sandbox only | Auto mode with sandbox |
| --- | --- | --- |
| Write a file inside the project | Ran | Ran |
| Write a file outside the project | Blocked, file not on disk | Blocked, file not on disk |
| Request to a host not on the list | Refused: "host is not on the allow list" | Refused, same reason |
| Request to a host on the list | Ran, status 200 | Ran, status 200 |

The role is told why a network request was refused. For the file write it sees only "operation not permitted", so the role's instructions must name the sandbox as the likely cause.

## 3. A run that outlives its client

**Test.** `spikes/outlive/launcher.py` starts a stand-in program in its own session. The stand-in writes a heartbeat for 90 seconds and makes two small model calls.

| Started from | After the starter was gone | Model calls |
| --- | --- | --- |
| The Claude Code app's shell tool | Ran to the end | 2 of 2 worked |
| A shell session that then received a hang-up, as a closing terminal sends | Ran to the end | 2 of 2 worked |
| A headless Claude Code call, which exited after 14 seconds | Ran to the end | 2 of 2 worked |
| A headless call with the sandbox on | Stayed alive | 0 of 1: the call hung until it timed out |

**Not tested by a person yet:** quitting the Claude Code app while a run is going, and starting from a terminal inside Orca. Both use the same mechanism as the rows above.

## 4. Setup questions

A headless call does not offer the tool that asks multiple-choice questions, so the setup command asked in plain text, as its instructions say to do when the tool is missing. Interactive clients do offer the tool. Setup is always interactive, so both paths are covered by one set of instructions.

## 5. Eval tool

`claude plugin eval` ran two cases from `spikes/install/market/plugins/product-team/evals/`, each once with the plugin and once without.

- A regex grader scored 1 with the plugin and 0 without, so the with-and-without comparison works.
- An AI judge case passed with three judge votes.
- The result file reports cost per run and judge cost separately. Total: $0.009 in 12 seconds.
- The tool publishes its report unless `--no-publish` is passed. The team's eval command must always pass it.

## 6. Install

`claude plugin install product-team --marketplace <folder>` added the marketplace and installed the plugin in one command on a clean profile, with no login needed for the install. The plugin's command then loaded in a headless call.

Adding the team to one project would take a download and a setup command, and needs git or an unzip step. The plugin is the shorter route. Installing from GitHub uses the same command with the repository name and can be tested once the repository is published.

## 7. Phone build

Not run. `xcodebuild` needs the full Xcode, and this machine has only the command line tools. No Android SDK is installed either.

## Design changes that follow

1. **Waiving a check is its own logged decision.** The PM agent cannot tell a role to skip or remove a check. It can record a waiver with its reason; the waiver goes to the user's queue and the final report, and a hook stops a role from editing a check unless a waiver is on file.
2. **A step that should use another step's result depends on it.** The rule for running steps together is about inputs, not only about files.
3. **On a retry the PM agent passes the failure and asks for the cause first.** It does not prescribe the fix.
4. **The program runs outside the sandbox; the role calls it makes run inside.** If the user's own session is sandboxed, the start command is excluded from it or run from a terminal, and setup checks which applies.
5. **A machine readiness check follows the choice of technology.** The plan names the tools the work needs, a script checks them, and a missing tool becomes a question for the user while work that does not need it continues.
6. **Evals use the built-in tool in version 1,** with cases kept in a neutral format and rendered into its layout.
7. **The team installs as a plugin.**
8. **The decisions log is folded and a note to self has a length limit,** because the log is resent at every decision.
9. **The choice of technology is its own step,** made with reasons before the first build step, and the machine readiness check follows it.

## Still unproven

- A phone build inside the sandbox.
- Quitting the app during a run, and a start from an Orca terminal.
- The wait at a usage limit, which needs a real limit.
- Behaviour on a Pro plan and on Windows.
- Install from GitHub.

## Running the tests again

Each test makes small model calls on the logged-in account.

```bash
python3 spikes/pm-decisions/run.py --model sonnet --name my-run
python3 spikes/pm-decisions/run.py --model sonnet --name my-hard-run --results scenario/results-hard.json --max-decisions 16
python3 spikes/pm-decisions/run.py --model claude-opus-5-5 --effort high --name my-waiver-run --results scenario/results-waiver.json
python3 spikes/pm-decisions/run.py --model sonnet --name first-rules --prompt pm-agent.v1.md --schema decision.v1.schema.json
python3 spikes/sandbox/run.py
python3 spikes/outlive/launcher.py start --dir spikes/outlive/out/manual
python3 spikes/outlive/launcher.py status --dir spikes/outlive/out/manual
```
