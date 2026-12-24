---
name: test-design
description: "How to design a test of a belief so that its result cannot be argued away afterwards. Use when the team or the user will test an assumption: desk research, a technical trial, a mock shown to people, a pilot."
disable-model-invocation: true
---

# Designing a test

A test whose success is defined after the data came in always succeeds. Write down what you expect and what would count, then look.

## Before the test

1. **The belief,** as one sentence that could be false: "We believe [who] will [do what] because [why]."
2. **The signal.** What you will see if it is true, and what you will see if it is false, each specific enough that two people would agree which one happened. A number with its threshold where one fits: "four of five find the button without help", not "people find it easy".
3. **The decision each result leads to.** If neither result changes what the team does, do not run the test.
4. **The cheapest method that can produce the signal.** Reading a source is cheaper than a trial, a trial is cheaper than a mock shown to people, a mock is cheaper than a build.
5. **Who or what is tested,** how many, and how they are found. Say who is left out.
6. **What could make the result misleading:** asking friends, leading questions, a mock that hides the hard part, a sample of one.

## Kinds of test, and who runs them

- **Desk research and a technical trial:** the team runs them.
- **Anything with real people:** the team prepares it completely, with the material and the script. The user runs it. The team never reports such a test as run.

## After the test

- **Record what happened as evidence,** each record with its source: who, when, the exact words or the number.
- **Compare with the signal you wrote.** Supported, refuted or inconclusive. You do not move the threshold.
- **Inconclusive is a result.** Say what a better test would be.
- **One test changes confidence, not truth.** Say how far the result carries: these people, this place, this version.

## What you hand over

The plan before the test, on one page. After it: the records, the comparison with the signal, and the decision.
