import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from clean import clean_file


def chat(identifier, opening="Why did my payment fail?"):
    return {
        "id": identifier,
        "topic": "payment",
        "messages": [
            {"role": "customer", "content": opening},
            {"role": "agent", "content": "Please check your billing address."},
            {"role": "customer", "content": "The payment worked this time."},
        ],
    }


class CleanTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.source = Path(directory.name, "raw.jsonl")
        self.target = Path(directory.name, "clean.jsonl")

    def write_rows(self, *rows):
        self.source.write_text(
            "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
        )

    def test_keeps_first_valid_row_per_id_and_transcript(self):
        first = chat("one")
        other = chat("three", "I cannot update my billing address.")
        self.write_rows(
            {"id": "one", "messages": []},
            first,
            chat("two", "  WHY did  MY payment  fail?  "),
            chat("one", other["messages"][0]["content"]),
            other,
        )
        original = self.source.read_bytes()
        counts = clean_file(self.source, self.target)
        cleaned = [json.loads(line) for line in self.target.read_text().splitlines()]
        self.assertEqual(cleaned, [first, other])
        self.assertEqual(counts, {"read": 5, "empty": 1, "duplicate": 2, "kept": 2})
        self.assertEqual(self.source.read_bytes(), original)

    def test_drops_short_blank_and_malformed_rows_then_continues(self):
        too_few = chat("few")
        too_few["messages"].pop()
        too_brief = chat("brief")
        for message in too_brief["messages"]:
            message["content"] = "OK"
        empty = chat("empty", "   ")
        self.write_rows(too_few, too_brief, empty, {"messages": "invalid"})
        with self.source.open("ab") as incoming:
            incoming.write(b"\n{bad json\n\xff\n")
            incoming.write(json.dumps(chat("ok")).encode())
        counts = clean_file(self.source, self.target)
        self.assertEqual(counts, {"read": 8, "short": 2, "empty": 2, "malformed": 3, "kept": 1})
        self.assertEqual(json.loads(self.target.read_text()), chat("ok"))

    def test_thresholds_are_configurable(self):
        row = chat("one")
        row["messages"] = row["messages"][:1]
        self.write_rows(row)
        self.assertEqual(clean_file(self.source, self.target, 1, 5)["kept"], 1)
        with self.assertRaisesRegex(ValueError, "at least 1"):
            clean_file(self.source, self.target, 0, 1)

    def test_rejects_source_and_hard_link_to_source(self):
        self.write_rows(chat("one"))
        os.link(self.source, self.target)
        for target in (self.source, self.target):
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, "different"):
                clean_file(self.source, target)
        self.assertEqual(json.loads(self.source.read_text()), chat("one"))

    def test_failure_preserves_existing_output_and_cleans_up_temp_file(self):
        self.write_rows(chat("one"))
        self.target.write_bytes(b"old output\n")
        with patch("clean.os.replace", side_effect=OSError("busy")):
            with self.assertRaisesRegex(OSError, "busy"):
                clean_file(self.source, self.target)
        self.assertEqual(self.target.read_bytes(), b"old output\n")
        self.assertEqual(set(self.target.parent.iterdir()), {self.source, self.target})


if __name__ == "__main__":
    unittest.main()
