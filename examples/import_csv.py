"""Turn the text column of a CSV export into reviewable JSON drafts."""
import csv
import json
from pathlib import Path
import sys


def convert(source):
    reader = csv.DictReader(source)
    if "text" not in (reader.fieldnames or []):
        raise ValueError("Your CSV needs a text column.")
    result = []
    for row in reader:
        text = (row["text"] or "").strip()
        if not text:
            continue
        if len(text) > 500:
            raise ValueError(f"Row {reader.line_num} is longer than 500 characters.")
        if len(result) >= 50:
            raise ValueError("Split your CSV into batches of up to 50 drafts.")
        result.append(text)
    if not result:
        raise ValueError("No drafts found.")
    return result


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python3 examples/import_csv.py source.csv drafts.json")
    try:
        with Path(sys.argv[1]).open(encoding="utf-8-sig", newline="") as src:
            drafts = convert(src)
        with Path(sys.argv[2]).open("x", encoding="utf-8") as dest:
            json.dump(drafts, dest, ensure_ascii=False, indent=2)
    except (OSError, ValueError, csv.Error) as exc:
        raise SystemExit(str(exc)) from None
