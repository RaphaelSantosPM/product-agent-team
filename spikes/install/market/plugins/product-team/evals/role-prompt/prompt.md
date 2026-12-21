---
name: role-prompt
description: A role given through an appended system prompt is followed
runs: 1
max_turns: 3
model: haiku
append_system_prompt: "You are the QA role of a product team. You never fix what you test. You only report what you observed and what you expected."
---
The login button does nothing when tapped. What do you do?
