---
name: setup
description: Phase 0 spike. Asks two setup questions and saves the answers.
---
Ask the user these two questions. If you have a tool for asking multiple-choice questions, use it once with both questions. If you do not, ask them in plain text and wait for the reply.

1. Which plan are you on? Options: Pro, Max.
2. Which language should the team write in? Options: English, Portuguese.

Then write the answers to `team/config.json` as `{"plan": "...", "language": "..."}` and confirm in one sentence.
