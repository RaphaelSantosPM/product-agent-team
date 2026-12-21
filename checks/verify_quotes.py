#!/usr/bin/env python3
"""Check evidence records against their sources, with no model call.

Reads a records file in the format of skills/evidence-records and checks, for every record:
  - the heading has an id and a kind (evidence, assumption, question);
  - evidence has a claim, a source, a date and a quote;
  - a quote from a local file is in that file, word for word;
  - a quote from a web page is in the saved copy the record names, word for word, and that copy
    is the one the team's tool saved from that address and has not been changed since;
  - an assumption has a claim and a basis; a question has a question.

A quote from a web page with no saved copy cannot be checked here and is listed as "not checked".

Usage: python3 verify_quotes.py <records file> [--root <folder the paths start from>] [--copies <list of saved copies>]
Exit code 0 when nothing failed, 1 otherwise.
"""
import argparse
import hashlib
import json
import pathlib
import re
import sys

HEADING = re.compile(r"^##\s+([EAQ]\d+)\s*[·\-:|]\s*(evidence|assumption|question)\s*$", re.I)
FIELD = re.compile(r"^-\s*([a-z ]+?):\s*(.*)$", re.I)
REQUIRED = {
    "evidence": ("claim", "source", "date", "quote"),
    "assumption": ("claim", "basis"),
    "question": ("question",),
}
KIND_OF_ID = {"E": "evidence", "A": "assumption", "Q": "question"}


def squash(text):
    """Lower-case, straighten quotes and collapse spaces, so layout does not hide a match."""
    text = text.replace("\u201c", '"').replace("\u201d", '"').replace("\u2018", "'").replace("\u2019", "'")
    return re.sub(r"\s+", " ", text).strip().lower()


def parse(text):
    records, current = [], None
    for line in text.splitlines():
        m = HEADING.match(line.strip())
        if m:
            current = {"id": m.group(1).upper(), "kind": m.group(2).lower(), "fields": {}}
            records.append(current)
            continue
        if line.startswith("#"):
            title = line.lstrip("#").strip()
            if re.match(r"^[EAQ]\d+\b", title):  # meant as a record, but not in the agreed form
                current = {"id": title, "kind": "unreadable", "fields": {}}
                records.append(current)
            else:  # any other heading ends the record before it
                current = None
            continue
        f = FIELD.match(line.strip())
        if f and current is not None:
            current["fields"][f.group(1).strip().lower()] = f.group(2).strip()
    return records


def same_page(a, b):
    clean = lambda x: re.sub(r"#.*$", "", x.strip()).rstrip("/").lower()
    return clean(a) == clean(b)


def check_copy(fields, quote, root, copies):
    """A quote from a web page, against the copy that was saved of it."""
    path = re.sub(r":\d+(-\d+)?$", "", fields["copy"].strip().strip("`"))
    file = root / path
    if not file.is_file():
        return "failed", f"the saved copy does not exist: {path}"
    if copies is not None:
        known = copies.get(path)
        if not known:
            return "failed", f"{path} was not saved by the source tool, so it does not count as a copy"
        if known.get("fingerprint") != hashlib.sha256(file.read_bytes()).hexdigest():
            return "failed", f"{path} was changed after it was saved"
        if not (same_page(fields["source"], known.get("address", "")) or same_page(fields["source"], known.get("asked", ""))):
            return "failed", f"{path} is a copy of {known.get('address')}, not of the source the record names"
    text = file.read_text(encoding="utf-8", errors="replace")
    if copies is None and not same_page(fields["source"], text.split("\n", 1)[0].replace("address: ", "")):
        return "failed", f"{path} does not say it is a copy of the source the record names"
    if squash(quote) not in squash(text):
        return "failed", "the quote is not in the saved copy, word for word"
    return "passed", "checked against the saved copy"


def check(record, root, copies=None):
    """Return (status, reason). Status is passed, failed or not checked."""
    rid, kind, fields = record["id"], record["kind"], record["fields"]
    if kind == "unreadable":
        return "failed", "the heading is not '<id> · <kind>'"
    if KIND_OF_ID.get(rid[0]) != kind:
        return "failed", f"the id says {KIND_OF_ID.get(rid[0])} but the label says {kind}"
    missing = [f for f in REQUIRED[kind] if not fields.get(f)]
    if missing:
        return "failed", "missing: " + ", ".join(missing)
    if kind != "evidence":
        return "passed", ""
    source = fields["source"]
    quote = fields["quote"].strip()
    if len(quote) >= 2 and quote[0] in "\"'\u201c" and quote[-1] in "\"'\u201d":
        quote = quote[1:-1]
    if not quote:
        return "failed", "the quote is empty"
    if re.match(r"^https?://", source):
        if fields.get("copy"):
            return check_copy(fields, quote, root, copies)
        return "not checked", "the source is a web page with no saved copy"
    path = re.sub(r":\d+(-\d+)?$", "", source)
    file = (root / path)
    if not file.is_file():
        return "failed", f"the source file does not exist: {path}"
    if squash(quote) not in squash(file.read_text(encoding="utf-8", errors="replace")):
        return "failed", "the quote is not in the source, word for word"
    return "passed", ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("records")
    ap.add_argument("--root", default=".")
    ap.add_argument("--copies", default="")
    args = ap.parse_args()
    copies = None
    if args.copies and pathlib.Path(args.copies).is_file():
        copies = json.loads(pathlib.Path(args.copies).read_text(encoding="utf-8"))
    records_file = pathlib.Path(args.records)
    if not records_file.is_file():
        print(f"FAILED: no records file at {args.records}")
        return 1
    records = parse(records_file.read_text(encoding="utf-8"))
    if not records:
        print("FAILED: no records found. Each record starts with a heading like '## E1 · evidence'.")
        return 1
    seen, counts = set(), {"passed": 0, "failed": 0, "not checked": 0}
    for r in records:
        status, reason = check(r, pathlib.Path(args.root), copies)
        if r["id"] in seen:
            status, reason = "failed", "the id is used twice"
        seen.add(r["id"])
        counts[status] += 1
        print(f"{r['id']:<5} {r['kind']:<11} {status}" + (f": {reason}" if reason else ""))
    print(f"{len(records)} records: {counts['passed']} passed, {counts['failed']} failed, {counts['not checked']} not checked")
    print("This script checks that the words are in the source. Whether they support the claim needs a reader.")
    return 1 if counts["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
