from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Settings:
    model: str
    num_conversations: int
    max_turns: int
    topics: tuple[str, ...]
    moods: tuple[str, ...]
    output_path: Path

    def dataset_path(self, dry_run: bool) -> Path:
        path = self.output_path
        if dry_run:
            return path.with_name(f"{path.stem}.dry-run{path.suffix}")
        return path


def read_settings(path: Path) -> Settings:
    with path.open(encoding="utf-8-sig") as stream:
        values = yaml.safe_load(stream)
    if not isinstance(values, dict):
        raise ValueError("The configuration must be a YAML mapping.")

    def positive_integer(key):
        value = values.get(key)
        if type(value) is not int or value < 1:
            raise ValueError(f"{key} must be a positive integer.")
        return value

    def text(key):
        value = values.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{key} must be a non-empty string.")
        return value.strip()

    def choices(key):
        value = values.get(key)
        if not isinstance(value, list) or not value or any(
            not isinstance(item, str) or not item.strip() for item in value
        ):
            raise ValueError(f"{key} must be a non-empty list of strings.")
        return tuple(item.strip() for item in value)

    output = path.resolve().parent / text("output_path")
    if output.suffix.lower() != ".jsonl":
        raise ValueError("output_path must name a .jsonl file.")
    return Settings(
        model=text("model"),
        num_conversations=positive_integer("num_conversations"),
        max_turns=positive_integer("max_turns"),
        topics=choices("topics"),
        moods=choices("moods"),
        output_path=output,
    )
