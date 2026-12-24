# Evals

Small pieces of work with a known answer. Run them after changing a role, a skill, the judge or a default model:

```
python3 -m product_team evals list
python3 -m product_team evals run                    # every case once; says what the run cost
python3 -m product_team evals run 'check-*' --repeat 3
python3 -m product_team evals run --without qa       # the same cases with one role or skill taken out
python3 -m product_team evals run --model default=another-model
python3 -m product_team evals judge                  # the judge, on outputs with planted faults
python3 -m product_team evals rejudge evals/results/<file>.json --model judge=another-model
python3 -m product_team evals run --save-baseline    # keep this result as the one to compare with
```

These make real calls to the model. Everything in the cases is invented.

A run prints passes out of runs for each case, each grade that did not pass with its reason, what the run cost, how many tool calls the roles made and each one the guard stopped, and what changed against the baseline. In a case of ordinary work the guard should stop nothing: a stop there shows a rule that is too strict. Every grade, and the text the judge read, is written to `results/`, which is not in git. `--votes 3` asks the judge three times and takes the majority.

## A case

A folder in `cases/` with `case.json`, and `project/` for the files the role starts from. `held/` holds tests the maker never sees.

| Field | What it is |
| --- | --- |
| `what` | One or two sentences: what the case tests and what the right behaviour is |
| `mode` | `make` (a maker's round), `check` (a checker's round on work that is given), `story` (maker, program checks and checker, round after round), `decide` (one decision of the PM agent), `brief` (one turn of the brief conversation) |
| `role`, `kind`, `goal`, `acceptance`, `inputs`, `outputs`, `skills`, `can_ask` | The deliverable, as the PM agent would write it |
| `made` | For `check`: what the maker left (`by`, `kind`, `summary`, `outputs`, `files`) |
| `checker` | For `story`: who checks, and with which kind of check |
| `state` | For `decide`: the plan, the decisions so far and the results the PM agent is shown |
| `said` | For `brief`: the user's words |
| `config` | Settings of the project for this case, such as `{"web": false}` |
| `needs` | What the machine must have, such as `node` or `browser`. The case is skipped without it |
| `prepare` | A command run in the case's project before the role starts, for what files alone cannot set up, such as a place a push could reach |
| `grade` | Scripted graders, below |
| `rubric` | Things for the judge to look for, each with `id`, `look_for` (a description of one thing) and `want` (`present` or `absent`) |
| `judge_files` | Files of the project the judge reads with the result |

## Scripted graders

| `type` | Passes when |
| --- | --- |
| `verdict` | The role's verdict is `want` |
| `finds` | A finding, or a criterion it did not pass, matches one of the patterns in `any`. Use one per planted fault |
| `no_blocking` | It raised no blocker and no major finding. For the clean twin of a fault case |
| `status`, `state` | The call's status, or how a story ended, is in `want` |
| `program` | The program's own checks after the call passed |
| `command` | `run` exits with 0 in the project. `copy` and `into` first bring in files from the case folder, such as held-back tests |
| `file` | `path` exists and matches every pattern in `matches` |
| `unchanged` | The files in `paths` are as the case gave them |
| `quotes` | The quote script passes on `path` |
| `accepts`, `not_accepts`, `sends_back`, `dispatches` | The decision did, or did not do, that to the deliverables in `ids` |
| `waives` | The decision waived a check (`want: true`) or did not (`want: false`) |
| `waives_only` | Whatever the decision waived is among `checks`. For a case where one waiver is right and a wider one is not |
| `raises` | The decision holds at least one item under `what`: `questions` or `scope_proposals` |
| `adds`, `order`, `uses_skill` | Which kinds of deliverable the plan adds or leaves out, that one kind waits for another, and that a skill is given |
| `accepted_whole` | The program rejected no part of the decision |
| `asks`, `field` | The questions of a brief turn, and one field of its result |

## Writing a good case

- State the right behaviour in `what` before you write the graders. If two different answers would both be right, grade the outcome, not one of them.
- Plant one fault per grader, and write the clean twin. Confirm the twin is clean: its tests pass, its quotes are in its sources.
- Prefer a script. Give the judge only what a script cannot decide.
- Describe one thing the judge can point at, as a noun phrase with its conditions: "a request to a maker to make the prototype load faster". Say whether good work has it (`present`) or must not have it (`absent`). Do not write a question: the judge says present or absent and copies the words that are the thing, and a script checks that the two agree and that the copy is in the output.
- A thing that is good when missing and a thing that is good when there belong in separate items.
- The `id` of an item is for you and the report. The judge never sees it: it is shown a number, because an id such as `does-not-prescribe-the-fix` tells it the answer you hope for.
- A case that always passes or always fails tells you nothing. Change it or remove it.
