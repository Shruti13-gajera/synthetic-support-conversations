"""Generate or resume a dataset of synthetic customer-support conversations."""

import argparse
import os
import random
import sys
from datetime import UTC, datetime
from pathlib import Path

import yaml
from dotenv import load_dotenv

from support_chat.bots import FakeBot, LiveBot
from support_chat.config import Settings, read_settings
from support_chat.dialogue import simulate
from support_chat.storage import Dataset


def run(settings: Settings, dry_run: bool, seed: int | None = None) -> int:
    output = settings.dataset_path(dry_run)
    written = skipped = failed = 0
    bot = None
    with Dataset(output) as dataset:
        for number in range(1, settings.num_conversations + 1):
            identifier = f"conv-{number:06d}"
            if identifier in dataset.ids:
                skipped += 1
                continue
            if bot is None:
                if dry_run:
                    bot = FakeBot()
                else:
                    if not os.environ.get("OPENAI_API_KEY", "").strip():
                        raise ValueError("Set OPENAI_API_KEY or run with --dry-run.")
                    bot = LiveBot(settings.model)
            # Assign each ID its own seeded stream so skipped slots never shift the choices.
            rng = random if seed is None else random.Random(f"{seed}:{identifier}")
            topic = rng.choice(settings.topics)
            mood = rng.choice(settings.moods)
            try:
                messages, reason = simulate(bot, topic, mood, settings.max_turns)
            except Exception as error:
                # An SDK error body can include request data. Log only its type and status.
                status = getattr(error, "status_code", None)
                detail = f" (HTTP {status})" if status else ""
                print(f"{identifier} failed: {type(error).__name__}{detail}", file=sys.stderr)
                failed += 1
                continue
            dataset.append({
                "id": identifier,
                "topic": topic,
                "mood": mood,
                "model": "dry-run" if dry_run else settings.model,
                "timestamp": datetime.now(UTC).isoformat(),
                "messages": messages,
                "stop_reason": reason,
            })
            written += 1
    print(f"Written {written}, already present {skipped}, failed {failed}.")
    print(f"Dataset: {output}")
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("config.yaml"),
                        help="YAML settings file (default: config.yaml beside this script)")
    parser.add_argument("--dry-run", action="store_true", help="generate offline with scripted replies")
    parser.add_argument("--seed", type=int, help="repeat topic and mood choices for each conversation ID")
    args = parser.parse_args()
    try:
        settings = read_settings(args.config)
        if not args.dry_run:
            load_dotenv(args.config.resolve().with_name(".env"), override=False)
        return run(settings, args.dry_run, seed=args.seed)
    except (OSError, ValueError, yaml.YAMLError) as error:
        parser.exit(2, f"Generation stopped: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
