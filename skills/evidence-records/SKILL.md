---
name: evidence-records
description: How to write down what is known so that someone else, or a script, can check it. Use whenever you record a finding, an assumption or an open question, or read records someone else wrote.
disable-model-invocation: true
user-invocable: false
---

# Evidence records

A record is one fact, one reasoned belief, or one open question. Three kinds, and the kind is never a matter of confidence:

- **Evidence:** a source says it. Someone else can go to the source and find the words.
- **Assumption:** you reasoned it. It stays an assumption however sure you are, and also when it is built on real numbers.
- **Question:** only a person can answer it.

A guess never becomes evidence without a check.

## Format

Write records in one Markdown file, one section per record. A script reads this format, so keep the field names.

```markdown
## E1 · evidence
- claim: Reminders tied to a daily routine are kept longer than fixed-time ones.
- source: https://example.org/studies/reminders
- copy: team/work/sources/example-org-studies-reminders-3fa9c1.txt:14
- date: 2026-01-15
- quote: "participants kept routine-linked reminders for a median of eleven weeks"
- confidence: medium
- note: One study, 40 people, one country.

## E2 · evidence
- claim: The user's notes say three of five people forgot a plant last month.
- source: notes/interviews.md:22
- date: 2026-01-15
- quote: "three of the five had forgotten at least one plant in the last month"
- confidence: low

## A1 · assumption
- claim: People want a separate schedule for each plant.
- basis: No source found. Inferred from E1.

## Q1 · question
- question: Do people water all their plants on the same day?
- who can answer: Five people who own more than three plants.
```

## Rules

- **The id** is E, A or Q and a number, unique in the file.
- **The source** is a file of the project with its line, or a page's address. The date is when you read it.
- **A page gets a copy.** Save it with the `source` tool and name the saved file with the line of the quote under `copy`. The script counts only files that tool saved, unchanged. Without a copy the record is "not checked", and nothing may lean on it alone.
- **The quote** is the source's exact words, short, in the source's own language. A paraphrase is never put in quotation marks.
- **The claim says no more than the quote supports.** If the source is about something narrower or different, say so in the note, or make it an assumption.
- **Confidence fits the source:** one person's word, another country, another year or a small sample lowers it.
- **A number** carries its year, its place and what it measured.
- **An assumption names its basis:** the records it rests on, or "no source found".
- **A question names who could answer it** and the cheapest way to ask.
