---
name: final-report
description: How to write the report the user reads when a run ends. Use when the work is accepted and the user needs to know what was done, how it was checked, what was decided in their name and what is left for them.
disable-model-invocation: true
user-invocable: false
---

# The final report

The user was away while the team worked. The report is how they find out what they got, and it is the only thing many of them will read. They must be able to trust it without opening anything else.

## Write it from the run's record

The program keeps a record of the run in `team/record.md`: every story and deliverable with why it was accepted, the result for each acceptance criterion, what no one could check, the choices roles made, the waivers, the questions and what waits for approval. **Work from that file and the brief.** Open a work file only to quote from it. Do not re-read the product or re-run its checks: reporting what you did not see is what the record prevents.

## What the report holds, in this order

1. **The result in three lines:** what the user can do now, whether the brief's own test of "done" was met, and the most important thing they should know.
2. **Each objective of the brief,** with what meets it and how that was shown: seen in the product, shown by a test, or not shown.
3. **What was not checked,** as one list, each line with the reason and what the user would do to check it themselves.
4. **Decisions made in the user's name:** every assumption the team worked under and every choice a role made that the user might have made differently, each with what was built on it.
5. **Waivers:** each check that was set aside, with the reason.
6. **What waits for the user:** questions to answer, changes to the scope, things waiting to leave the machine.
7. **How to try it:** the fewest steps from nothing to seeing it work.
8. **What the run used:** time and cost, and where most of it went.

## Rules

- **Say only what the record says.** If the record marks a criterion "not checked", the report does not call it done.
- **Nothing about real people is proven** by a team that cannot talk to them. Say what a test with them would be.
- **Plain words, short sentences, the user's own terms.** No name of a role's internal step where the user's word for the thing exists.
- **Bad news first where there is some.** A report that hides a gap costs the user more than the gap.
