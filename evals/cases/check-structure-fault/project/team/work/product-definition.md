# Product definition: plant watering (invented example)

For one person with a few house plants. Three commands exist today:

- `python3 app.py next --last <date> --every <days>` prints the next watering date.
- `python3 app.py list` prints every plant in plants.json with its next watering date.
- `python3 report.py --today <date>` prints the plants that need water within 7 days of that date.

## Acceptance criteria

- AC-1. The next watering date is the last date plus the plant's number of days.
- AC-2. Zero or negative days is refused with a message in plain words.
- AC-5. Winter mode. With `--winter`, every plant needs water half as often: its number of days is doubled. It applies everywhere a next watering date is shown or used: `next`, `list` and the report.

## Likely next changes

A reminder per room, a summer mode, and a different rule for plants kept outdoors.
