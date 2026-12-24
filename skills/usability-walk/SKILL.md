---
name: usability-walk
description: How to find where a person would get stuck, by walking each task step by step. Use when you review a design before it is built, and when you check a built product as a user.
disable-model-invocation: true
user-invocable: false
---

# Walking a task as the person would

You are an expert checker, not a user. What you conclude about what people do or want is an assumption.

## Steps

1. **Look at it the way the person meets it.** A running product: in the environment they use, at their screen size, not through the code behind it. A design: its screens, or the steps its text describes. Judge from what is on screen first. Open the code only to check one specific thing, such as what a button does.
2. **Walk each task, step by step.** Take the tasks from the product definition. List the steps the person takes, in order, and count them: the first time, and every time after.
3. **At every step, answer four questions** with yes or no, and one line of why for each no:
   1. Is the person trying to do this, or is it a step the product adds?
   2. Will they notice that the right action is available?
   3. Will they connect that action with what they want?
   4. After doing it, will they see that it worked and what comes next?
4. **Note every place** where they would stop, hunt, misread or have to remember something, and every step that needs something they may not have.
5. **Answer the design bar** for each task and screen.
6. **On a later check, compare with the design.** Anything lost, moved or reworded in the build is a finding.

## What you report

- **A walk table,** one row per task: steps the first time, steps every time after, the steps with a "no" and which question.
- **Findings,** the worst first, ten at most. Each says where it is, what the person experiences, which line of the design bar it breaks, and one concrete change. "Could be clearer" is not a finding.
- **Severity is about the task.** Blocker: the person cannot complete it, or would act on a wrong reading. Major: they would hesitate, misread or lose time on every use. Minor: polish.
- **What works,** in two lines, so the fix does not break it.
- **At most two questions only a real person can settle,** each with the cheapest test: what to show, what to ask, what to watch for.
