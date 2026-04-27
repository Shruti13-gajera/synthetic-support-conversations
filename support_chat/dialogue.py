"""Alternate speakers until resolution, a farewell, or the turn limit."""

import re

from .bots import FakeBot, LiveBot


_FAREWELL = re.compile(
    r"(?:(?:thanks|thank you)[\s,.!—-]+(?:and\s+)?)?"
    r"(?:goodbye|good-bye|bye(?: for now)?|farewell)[\s.!]*",
    re.IGNORECASE,
)


def simulate(
    bot: LiveBot | FakeBot, topic: str, mood: str, max_turns: int
) -> tuple[list[dict], str]:
    if max_turns < 1:
        raise ValueError("max_turns must be at least one.")

    messages = []
    for turn in range(max_turns):
        speaker = "customer" if turn % 2 == 0 else "agent"
        reply = bot.reply(speaker, topic, mood, messages)
        content = reply.content.strip()
        if not content:
            raise ValueError(f"The {speaker} returned an empty reply.")
        messages.append({"role": speaker, "content": content})
        if _FAREWELL.fullmatch(content):
            return messages, "farewell"
        if speaker == "customer" and turn > 0 and reply.resolved:
            return messages, "resolved"
    return messages, "max_turns"
