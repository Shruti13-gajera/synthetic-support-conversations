"""Regenerate docs/examples.js with `python scripts/build_preview.py` (offline)."""

import json
import sys
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Make the project's modules available when running this script directly.
sys.path.insert(0, str(ROOT))

from support_chat.bots import FakeBot
from support_chat.config import read_settings
from support_chat.dialogue import simulate


def render_examples(config: Path) -> str:
    settings = read_settings(config)
    bot = FakeBot()
    conversations = []
    pairs = product(settings.topics, settings.moods)
    for number, (topic, mood) in enumerate(pairs, start=1):
        messages, reason = simulate(bot, topic, mood, settings.max_turns)
        conversations.append({
            "id": f"conv-{number:06d}",
            "topic": topic,
            "mood": mood,
            "model": "dry-run",
            "stop_reason": reason,
            "messages": messages,
        })
    data = {"conversations": conversations, "max_turns": settings.max_turns}
    return "window.PREVIEW_DATA = " + json.dumps(data, indent=2, ensure_ascii=True) + ";\n"


if __name__ == "__main__":
    output = ROOT / "docs" / "examples.js"
    output.parent.mkdir(exist_ok=True)
    output.write_text(render_examples(ROOT / "config.yaml"), encoding="utf-8", newline="\n")
    print(f"Wrote {output.relative_to(ROOT)} using the offline simulator.")
