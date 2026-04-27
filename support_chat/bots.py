"""Live and offline reply providers for the two speakers."""

from openai import OpenAI
from pydantic import BaseModel


class Reply(BaseModel):
    content: str
    resolved: bool


CUSTOMER_PROMPT = (
    "You are the customer in a fictional support conversation. Speak only as the "
    "customer. Begin with one specific problem. Keep the facts consistent, answer "
    "the agent's questions, and report what happens when you try a suggestion. "
    "Set resolved to true only when your reply explicitly confirms the problem "
    "is fixed. Keep replies short. Do not sign off or exchange goodbyes."
)
AGENT_PROMPT = (
    "You are the support agent in a fictional customer conversation. Speak only as "
    "the agent. Address the customer's latest message and use the history to avoid "
    "repeating steps. Ask one relevant question or suggest a concrete next step. "
    "Let the customer confirm the outcome. Always set resolved to false. "
    "Keep replies short and do not sign off or exchange goodbyes."
)


class LiveBot:
    def __init__(self, model: str):
        self.model = model
        # The SDK backs off on connection errors, timeouts, 408/409/429 and 5xx.
        self.client = OpenAI(max_retries=2, timeout=45.0)

    def reply(self, speaker: str, topic: str, mood: str, history: list[dict]) -> Reply:
        conversation = []
        if speaker == "customer":
            conversation.append({
                "role": "user",
                "content": f"Your issue concerns {topic}. Express a {mood} mood.",
            })
        for message in history:
            # Each bot sees its own prior replies as assistant messages.
            role = "assistant" if message["role"] == speaker else "user"
            conversation.append({"role": role, "content": message["content"]})

        response = self.client.responses.parse(
            model=self.model,
            instructions=CUSTOMER_PROMPT if speaker == "customer" else AGENT_PROMPT,
            input=conversation,
            text_format=Reply,
            store=False,
        )
        if response.status != "completed" or response.output_parsed is None:
            raise ValueError("The API did not return a completed, structured reply.")
        return response.output_parsed


_EXAMPLES = {
    "password reset": (
        "My password reset link says it expired, even though it just arrived.",
        "Did you request more than one reset email? Only the newest link will work.",
        "Yes, two emails came in. I was using the link from the first one.",
        "Open the newest email and use that link to set a new password. Can you sign in?",
        "That worked. I set a new password and can sign in again.",
    ),
    "duplicate charge": (
        "My card shows two charges for the same order.",
        "Do both entries say posted, or is one listed as a pending authorization?",
        "One is posted and the other is pending. The amounts are identical.",
        "The pending entry is a temporary hold. Check your posted total to see what was collected.",
        "I checked my posted total. I was charged once, and that clears up my concern.",
    ),
    "missing delivery": (
        "My package is marked delivered, but nothing was at my door.",
        "Can you check the delivery photo for a detail that identifies the drop-off location?",
        "The photo shows a row of mailboxes. We have those in our building lobby.",
        "Please check the shelf beside the lobby mailboxes for a parcel with your name.",
        "I found my package on that shelf. Everything I ordered is here.",
    ),
}

_OPENINGS = {
    "calm": "Hi, could you help me with this?",
    "frustrated": "This is getting frustrating.",
    "anxious": "I'm worried something went wrong.",
    "impatient": "I need to sort this out quickly.",
}


class FakeBot:
    def reply(self, speaker: str, topic: str, mood: str, history: list[dict]) -> Reply:
        example = _EXAMPLES.get(topic.strip().casefold(), (
            f"I need help with {topic}. The support page is showing an outdated status.",
            "Does the same status appear when you open the page in a new tab?",
            "The new tab shows the updated status. My original tab still has the old one.",
            "Refresh the original tab and check whether the two statuses now match.",
            "Both tabs now show the updated status. My issue is resolved.",
        ))
        step = len(history)
        content = example[step]
        if step == 0:
            opening = _OPENINGS.get(mood.strip().casefold(), f"I'm feeling {mood} about this.")
            content = f"{opening} {content}"
        return Reply(content=content, resolved=speaker == "customer" and step == 4)
