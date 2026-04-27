import json
import os
import unittest
from unittest.mock import Mock, patch

import httpx
from openai import OpenAI

from support_chat.bots import FakeBot, LiveBot, Reply
from support_chat.dialogue import simulate


class DialogueTests(unittest.TestCase):
    def test_fake_scenarios_end_on_confirmation(self):
        for topic in ("password reset", "duplicate charge", "missing delivery", "invoice link"):
            with self.subTest(topic=topic):
                messages, reason = simulate(FakeBot(), topic, "frustrated", 10)
                self.assertEqual(reason, "resolved")
                self.assertEqual([m["role"] for m in messages],
                                 ["customer", "agent", "customer", "agent", "customer"])
                self.assertIn("frustrating", messages[0]["content"])
                self.assertTrue(all(m["content"].strip() for m in messages))

    def test_max_turns_counts_individual_messages(self):
        messages, reason = simulate(FakeBot(), "password reset", "calm", 2)
        self.assertEqual((len(messages), reason), (2, "max_turns"))

    def test_only_customer_can_confirm_after_an_agent_reply(self):
        bot = Mock()
        bot.reply.side_effect = [
            Reply(content="My order is missing.", resolved=True),
            Reply(content="Have you checked the mailroom?", resolved=True),
            Reply(content="I just found it there!", resolved=True),
        ]
        messages, reason = simulate(bot, "missing delivery", "calm", 8)
        self.assertEqual((len(messages), reason), (3, "resolved"))
        self.assertEqual(messages[-1]["content"], "I just found it there!")

    def test_blank_reply_is_an_error(self):
        bot = Mock()
        bot.reply.return_value = Reply(content="  ", resolved=False)
        with self.assertRaisesRegex(ValueError, "empty reply"):
            simulate(bot, "password reset", "calm", 5)

    def test_standalone_farewell_stops_before_a_second_goodbye(self):
        for closing in ("Goodbye!", "Thanks, goodbye.", "Bye for now."):
            with self.subTest(closing=closing):
                bot = Mock()
                bot.reply.side_effect = [
                    Reply(content="My link expired.", resolved=False),
                    Reply(content="Try the newest email.", resolved=False),
                    Reply(content="Thanks, but that didn't work.", resolved=False),
                    Reply(content=closing, resolved=False),
                ]
                messages, reason = simulate(bot, "password reset", "calm", 8)
                self.assertEqual((len(messages), reason), (4, "farewell"))
                self.assertEqual(messages[-1]["content"], closing)

    def test_live_provider_retries_and_passes_each_reply_to_its_partner(self):
        # Exercise the SDK's real serializer, retry logic, and parser entirely offline.
        requests = []
        replies = iter([
            ("My order is missing.", False),
            ("Did you check the mailroom?", False),
            ("I found my package there.", True),
        ])

        def respond(request):
            requests.append(json.loads(request.content))
            if len(requests) == 1:
                return httpx.Response(429, headers={"retry-after-ms": "1"},
                                      json={"error": {"message": "Try again shortly."}})
            content, resolved = next(replies)
            output = {"type": "output_text", "annotations": [],
                      "text": json.dumps({"content": content, "resolved": resolved})}
            return httpx.Response(200, json={
                "object": "response", "id": "resp_test", "created_at": 1,
                "status": "completed", "model": "offline-model",
                "output": [{"id": "msg_test", "type": "message", "status": "completed",
                            "role": "assistant", "content": [output]}],
            })

        with httpx.Client(transport=httpx.MockTransport(respond)) as transport:
            def local_client(**kwargs):
                return OpenAI(http_client=transport, **kwargs)

            with patch.dict(os.environ, {"OPENAI_API_KEY": "offline-test-value"}), \
                 patch("support_chat.bots.OpenAI", side_effect=local_client):
                messages, reason = simulate(LiveBot("offline-model"), "delivery", "calm", 8)

        self.assertEqual(reason, "resolved")
        self.assertEqual(len(requests), 4)
        self.assertEqual(requests[0], requests[1])
        customer_open, agent, customer_next = requests[1:]
        self.assertNotEqual(customer_open["instructions"], agent["instructions"])
        self.assertEqual(customer_open["instructions"], customer_next["instructions"])
        self.assertEqual(agent["input"], [{"role": "user", "content": messages[0]["content"]}])
        self.assertEqual(customer_next["input"][-2:], [
            {"role": "assistant", "content": messages[0]["content"]},
            {"role": "user", "content": messages[1]["content"]},
        ])
