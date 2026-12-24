---
name: user-check
description: How to test a built result the way a person who uses it would meet it. Use when you check a build you did not write.
disable-model-invocation: true
user-invocable: false
---

# Checking a build as a user

Tests of the code prove what the code returns. They do not prove what a person meets. This check does.

## The environment

Use what the person uses: a browser at their screen size for a web product, a simulator or a device for a phone app, a terminal for a command. The project's how-to-check file says how to open it. If that environment is missing on this machine, the result is "not checked", with the steps for a person, and a question for the user.

## Steps

1. **Start from a clean copy,** with nothing done by hand first. Run the one command that checks the product, then the one command that starts it. If either needs a step nobody wrote down, that is a finding.
2. **Confirm the checks are intact, and that they test.** The same tests as last time ran, none was removed or skipped, and all pass. Each acceptance criterion you were given has a test that could fail: not an assertion that is always true, and not one where the rule under test is replaced by a stand-in. A criterion with no real test is a major finding.
3. **Walk each acceptance criterion as the person would.** Use the product through the surface they use: the screen, the command, the message they receive. For each criterion: what you did, what you expected from the product definition and the design, and what happened.
4. **Walk what should not happen.** The empty state, a wrong entry, a refused permission, a lost connection, the second time as well as the first.
5. **Compare what you met with the design:** the words, the order, each state.
6. **Walk each task for usability,** with the usability-walk skill: a product can meet every criterion and still leave a person stuck.
7. **Stop what you started.**

## What counts as checked

- For anything the person's device or program decides (what is stored, remembered, allowed, shown after a restart), the proof is the walk, not a call to the code behind it.
- If you could not walk something (no simulator, no device, no browser), write "not checked", with the exact steps a person must do by hand. It is never a pass.
- A test that passes sometimes is a failure until explained.

## What you report

- Each criterion: passed, failed or not checked, with the command or the steps and the last lines of what you saw.
- Each failure: the steps to see it, expected against actual, and the test that would catch it, or that none exists yet.
- Three lists: what a script checked, what you checked by hand, and what nobody checked.
