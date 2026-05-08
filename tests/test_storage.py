import json
import tempfile
import unittest
from pathlib import Path

from support_chat.storage import Dataset


class DatasetTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "chat.jsonl"

    def test_resume_valid_last_line_without_newline(self):
        original = b'{"id":"first"}\r\n{"id":"second"}'
        self.path.write_bytes(original)
        with Dataset(self.path) as dataset:
            self.assertEqual(dataset.ids, {"first", "second"})
            self.assertEqual(self.path.read_bytes(), original)
            with self.assertRaisesRegex(ValueError, "duplicate id"):
                dataset.append({"id": "second"})
            dataset.append({"id": "third", "text": "Café"})
        result = self.path.read_bytes()
        self.assertTrue(result.startswith(original + b"\n"))
        self.assertEqual(json.loads(result.splitlines()[-1]), {"id": "third", "text": "Café"})
        with Dataset(self.path) as dataset:
            self.assertEqual(dataset.ids, {"first", "second", "third"})

    def test_partial_tail_is_backed_up_before_continuing(self):
        original = b'{"id":"first"}\n'
        tail = b'{"id":"sec\xc3'
        self.path.write_bytes(original + tail)
        with Dataset(self.path) as dataset:
            self.assertEqual(dataset.ids, {"first"})
            self.assertEqual(self.path.read_bytes(), original)
            dataset.append({"id": "second"})
        backups = list(self.path.parent.glob("chat.jsonl.*.partial"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), tail)
        ids = [json.loads(row)["id"] for row in self.path.read_bytes().splitlines()]
        self.assertEqual(ids, ["first", "second"])

    def test_complete_invalid_line_blocks_writes_and_preserves_bytes(self):
        original = b'{"id":"first"}\ncorrupt\n{"id":"third"}\n'
        self.path.write_bytes(original)
        with self.assertRaisesRegex(ValueError, r"chat\.jsonl, line 2: invalid JSON"):
            with Dataset(self.path):
                self.fail("dataset with an invalid complete row opened")
        self.assertEqual(self.path.read_bytes(), original)
        self.assertFalse(list(self.path.parent.glob("*.partial")))

    def test_malformed_record_with_complete_json_is_never_truncated(self):
        for final in (b'{}', b'{"id":""}', b'null', b'{"id":3}\n'):
            with self.subTest(final=final):
                original = b'{"id":"first"}\n' + final
                self.path.write_bytes(original)
                with self.assertRaisesRegex(ValueError, r"chat\.jsonl, line 2: expected"):
                    with Dataset(self.path):
                        self.fail("dataset with a missing or invalid ID opened")
                self.assertEqual(self.path.read_bytes(), original)

    def test_other_writer_is_blocked_until_release(self):
        with Dataset(self.path) as writer:
            with self.assertRaisesRegex(ValueError, "another run"):
                with Dataset(self.path):
                    self.fail("two writers acquired the same lock")
            writer.append({"id": "first"})
        with Dataset(self.path) as next_writer:
            self.assertIn("first", next_writer.ids)

    def test_invalid_append_preserves_dataset(self):
        with Dataset(self.path) as dataset:
            for record in ({"id": " "}, {"id": "valid", "value": float("nan")}):
                with self.subTest(record=record), self.assertRaises(ValueError):
                    dataset.append(record)
            self.assertEqual(self.path.read_bytes(), b"")
            self.assertEqual(dataset.ids, set())
