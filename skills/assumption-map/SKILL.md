---
name: assumption-map
description: How to list what a plan takes for granted, rank it by risk, and choose the cheapest check for the riskiest. Use before a design or a build is planned, and whenever a new option is proposed.
disable-model-invocation: true
---

# Listing and ranking assumptions

Every plan rests on things nobody has checked. Most are harmless. A few would make the whole product useless if they were wrong, and those are worth checking before anything is built on them.

## List them

Go through the plan and write down what must be true for it to work. Look in five places:

- **Want:** the person has this problem and cares enough to change what they do today.
- **Use:** they can use the solution alone, with what they have, in the situation they are in.
- **Build:** it can be built with the technology and the time available, and it runs where it must run.
- **Reach:** the person can get it and open it: the device, the store, the file, the account.
- **Keep:** it can be run and paid for, and nothing forbids it.

Write each as a sentence that could turn out false. "People forget plants" is not one. "A person with fewer than ten plants forgets at least one a month" is.

## Rank them

For each, answer two questions:

1. **If it is wrong, what is lost?** Everything, a part, or a detail.
2. **How much do we know?** A source says it, we reasoned it, or nobody looked.

The ones where everything is lost and nobody looked come first. Take the top two or three. A long ranked list that nobody acts on is waste.

## Choose the cheapest check

For each of the top ones, name the cheapest thing that could prove it wrong:

- **Something to read:** a source that already answers it. Hours.
- **Something to try:** a small technical trial on the real device or system. Hours.
- **Something to ask:** a question to the user who briefed the team. A line.
- **Something only real people can settle:** a test with them. The team prepares it; the user runs it.

Say what result would change the plan, before the check is run.

## What you hand over

A table: the assumption, what is lost if it is wrong, what is known with its record, the check, and what result changes the plan. Assumptions left unchecked stay on the list, labelled as unchecked.
