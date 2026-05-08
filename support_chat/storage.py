"""Append and resume a JSONL dataset under a single writer lock."""

import json
import os
import sys
from contextlib import ExitStack
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import BinaryIO

from filelock import FileLock, Timeout


def _record_id(record: object) -> str:
    if not isinstance(record, dict):
        raise ValueError("expected a JSON object")
    value = record.get("id")
    if not isinstance(value, str) or not value.strip():
        raise ValueError("expected a non-empty string id")
    return value


class Dataset:
    """Open with `with Dataset(path) as dataset` to resume or append records."""

    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.ids: set[str] = set()
        self._stream: BinaryIO | None = None
        self._resources = ExitStack()
        self._needs_newline = False

    def __enter__(self):
        if self._stream is not None:
            raise RuntimeError("this dataset is already open")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with ExitStack() as resources:
            try:
                resources.enter_context(FileLock(f"{self.path}.lock", timeout=0))
            except Timeout as exc:
                raise ValueError(f"another run is using {self.path}") from exc
            stream = resources.enter_context(self.path.open("a+b"))
            self._read_existing(stream)
            self._stream = stream
            self._resources = resources.pop_all()
        return self

    def __exit__(self, exc_type, exc, traceback):
        self._stream = None
        self._resources.close()

    def _read_existing(self, stream: BinaryIO) -> None:
        """Scan IDs and repair only invalid final fragments from interrupted writes."""
        self.ids.clear()
        self._needs_newline = False
        stream.seek(0)
        for line_number, raw in enumerate(stream, start=1):
            terminated = raw.endswith(b"\n")
            try:
                record = json.loads(raw.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                if terminated:
                    raise ValueError(f"{self.path}, line {line_number}: invalid JSON ({exc})") from exc
                self._save_partial(stream, raw)
                return
            try:
                self.ids.add(_record_id(record))
            except ValueError as exc:
                raise ValueError(f"{self.path}, line {line_number}: {exc}") from exc
            self._needs_newline = not terminated

    def _save_partial(self, stream: BinaryIO, raw: bytes) -> None:
        with NamedTemporaryFile(
            dir=self.path.parent, prefix=f"{self.path.name}.", suffix=".partial", delete=False
        ) as backup:
            backup.write(raw)
            backup.flush()
            os.fsync(backup.fileno())
        stream.truncate(stream.tell() - len(raw))
        stream.flush()
        os.fsync(stream.fileno())
        print(f"Recovered {self.path}. Saved incomplete final line to {backup.name}", file=sys.stderr)

    def append(self, record: dict) -> None:
        """Durably write one record and update the in-memory set of IDs."""
        if self._stream is None:
            raise RuntimeError("open the dataset with a with statement before appending")
        value = _record_id(record)
        if value in self.ids:
            raise ValueError(f"{self.path}: duplicate id {value!r}")
        line = json.dumps(record, ensure_ascii=False, allow_nan=False).encode("utf-8") + b"\n"
        self._stream.write(b"\n" + line if self._needs_newline else line)
        self._stream.flush()
        os.fsync(self._stream.fileno())
        self.ids.add(value)
        self._needs_newline = False
