"""Summarize a conversation JSONL file without changing the dataset."""

import argparse
import json
from collections import Counter
from pathlib import Path

from clean import inspect_record


def summarize_file(source: Path) -> dict:
    counts = Counter()
    topics = Counter()
    moods = Counter()
    reasons = Counter()

    def label(record, key):
        value = record.get(key)
        return value.strip() if isinstance(value, str) and value.strip() else "unknown"

    with source.open("rb") as stream:
        for line in stream:
            counts["rows_read"] += 1
            if not line.strip():
                counts["empty"] += 1
                continue
            try:
                record = json.loads(line.decode("utf-8-sig"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                counts["malformed"] += 1
                continue
            # Use the cleaner's dialogue validation, including one-message chats.
            status, _ = inspect_record(record, min_messages=1, min_words=1)
            if status != "kept":
                counts[status] += 1
                continue
            counts["conversations"] += 1
            counts["messages"] += len(record["messages"])
            topics[label(record, "topic")] += 1
            moods[label(record, "mood")] += 1
            reasons[label(record, "stop_reason")] += 1

    total = counts["conversations"]
    return {
        "rows_read": counts["rows_read"],
        "conversations": total,
        "empty_rows": counts["empty"],
        "malformed_rows": counts["malformed"],
        "messages": counts["messages"],
        "average_messages": round(counts["messages"] / total, 2) if total else 0.0,
        "resolved": reasons["resolved"],
        "resolution_rate_percent": round(100 * reasons["resolved"] / total, 2) if total else 0.0,
        "stop_reasons": dict(sorted(reasons.items())),
        "topics": dict(sorted(topics.items())),
        "moods": dict(sorted(moods.items())),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="conversation JSONL file")
    parser.add_argument("--json", action="store_true", help="print a machine-readable JSON report")
    args = parser.parse_args()
    try:
        report = summarize_file(args.input)
    except OSError as error:
        parser.exit(1, f"Could not read dataset: {error}\n")

    if args.json:
        print(json.dumps(report, indent=2))
        return
    print(f"Conversations: {report['conversations']} from {report['rows_read']} input rows")
    print(f"Skipped rows: {report['empty_rows']} empty, {report['malformed_rows']} malformed")
    print(f"Messages: {report['messages']} ({report['average_messages']:.2f} per conversation)")
    print(f"Resolved: {report['resolved']} ({report['resolution_rate_percent']:.2f}%)")
    for key in ("stop_reasons", "topics", "moods"):
        print(key.replace("_", " ").capitalize())
        for name, count in report[key].items():
            print(f"  {name}: {count}")
        if not report[key]:
            print("  (none)")


if __name__ == "__main__":
    main()
