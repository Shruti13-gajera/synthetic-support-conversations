"""Clean conversation JSONL files, keeping the first usable copy of each chat."""

import argparse
import hashlib
import json
import os
import tempfile
import unicodedata
from collections import Counter
from pathlib import Path


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(text.split())


def inspect_record(record, min_messages, min_words):
    """Return a rejection reason or a hash of the ordered, normalized dialogue."""
    if not isinstance(record, dict):
        return "malformed", None
    messages = record.get("messages")
    if not isinstance(messages, list):
        return "malformed", None
    if not messages:
        return "empty", None

    normalized = []
    word_count = 0
    for message in messages:
        if not isinstance(message, dict):
            return "malformed", None
        role, content = message.get("role"), message.get("content")
        if not isinstance(role, str) or not isinstance(content, str):
            return "malformed", None
        role, content = normalize(role), normalize(content)
        if role not in {"customer", "agent"}:
            return "malformed", None
        if not content:
            return "empty", None
        normalized.append((role, content))
        word_count += len(content.split())

    if len(messages) < min_messages or word_count < min_words:
        return "short", None
    if not isinstance(record.get("id"), str) or not record["id"].strip():
        return "malformed", None
    transcript = json.dumps(normalized, separators=(",", ":")).encode("ascii")
    return "kept", hashlib.sha256(transcript).digest()


def clean_file(source: Path, target: Path, min_messages=3, min_words=8) -> Counter:
    if min_messages < 1 or min_words < 1:
        raise ValueError("minimum messages and words must each be at least 1")
    if source.resolve() == target.resolve() or (target.exists() and source.samefile(target)):
        raise ValueError("choose a different output file to preserve the source")

    counts = Counter()
    seen_ids = set()
    seen_transcripts = set()
    temporary = None
    try:
        with source.open("rb") as incoming:
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="\n", delete=False, dir=target.parent
            ) as outgoing:
                temporary = Path(outgoing.name)
                for raw_line in incoming:
                    counts["read"] += 1
                    if not raw_line.strip():
                        counts["empty"] += 1
                        continue
                    try:
                        record = json.loads(raw_line.decode("utf-8-sig"))
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        counts["malformed"] += 1
                        continue
                    reason, fingerprint = inspect_record(record, min_messages, min_words)
                    if reason == "kept":
                        if record["id"] in seen_ids or fingerprint in seen_transcripts:
                            reason = "duplicate"
                        else:
                            outgoing.write(json.dumps(record, separators=(",", ":")) + "\n")
                            seen_ids.add(record["id"])
                            seen_transcripts.add(fingerprint)
                    counts[reason] += 1
        os.replace(temporary, target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="source JSONL file")
    parser.add_argument("output", type=Path, help="destination for cleaned JSONL")
    parser.add_argument("--min-messages", type=int, default=3, help="minimum messages (default 3)")
    parser.add_argument("--min-words", type=int, default=8, help="minimum words in total (default 8)")
    args = parser.parse_args()
    try:
        counts = clean_file(args.input, args.output, args.min_messages, args.min_words)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Clean failed: {error}\n")
    print(" ".join(f"{key}={counts[key]}" for key in
                   ("read", "kept", "duplicate", "empty", "short", "malformed")))


if __name__ == "__main__":
    main()
