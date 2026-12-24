---
name: product-definition
description: How to turn a brief into a short product definition with testable acceptance criteria and a way to measure each goal. Use before anything is designed or built, and when a brief changes an existing product.
disable-model-invocation: true
user-invocable: false
---

# Product definition

One to two pages that say what will be built, for whom, and how anyone will know it worked. Everything designed, built and checked afterwards traces to it.

## Before you write

- **Place each thing the brief asks for on the person's journey.** Which stage it touches, what the person is trying to do there, what happens before and after.
- **Name the need in one line:** the behaviour it must enable or the risk it must cover.
- **Take the smallest solution that meets the need** with what already exists. Take a larger one only when you can name what the smallest fails to do. A solution the brief names is one option; a line the user marked as a decision stays as it is.
- **Add what the journey needs and no document mentions:** a setup step, a default, a first-time state. Label each as an assumption, with the cheapest way to test it with a real person.
- **Ask whether one person could use it for some weeks with no help.** Anything that fails that test is a must.

## Its parts

1. **Problem and goals.**
2. **Who it is for.**
3. **The journeys it touches.**
4. **One table, one row per thing the brief asks for:** the need; the smallest solution that meets it; what was chosen, and why if it is larger; what is left for later.
5. **Stories, in the order to build them, each with its acceptance criteria.** A story is something a person can do from end to end when it is done, however thin. The first is the thinnest journey that already works, and each later one adds to a product that runs. Under each story, its criteria, numbered across the whole document (AC-1, AC-2, and so on). Each can be checked by a test, and two people would agree on the result. Each traces to the user's words, to a recorded decision, or to an assumption labelled as one. A story with more than about five criteria is two stories.
6. **What is out.**
7. **How we measure,** one row per goal:

| Column | What it holds |
| --- | --- |
| Measure | Its name |
| Definition | Exactly what counts and what does not |
| Recorded by | What the product records for it |
| Starting point | The value today, or how and when it will be known |
| Target | Marked as a proposal until the user sets it |
| Must not get worse | What to watch alongside it |
| Read by | Who reads it, and when |

## Rules

- **A measure the product cannot record does not count.** The build must record what this section needs.
- **Where the user named a measure, keep theirs** and make it measurable.
- **A belief about what people do, want or pay for is never proven by the team.** Say which criteria rest on such beliefs.
- **Every number and every statement about people or the market points to a record.** If it cannot, it is an assumption and is written as one.
- **On a change to something that exists,** number new criteria after the existing ones, and state that what worked before must still work.
- **Each story can be read alone.** Its section holds everything a builder and a checker need for it, so that neither has to read the rest.
- **Choosing differently from a solution the brief names is a choice the user must see.** Record it as a decision and list it first in the final report.
