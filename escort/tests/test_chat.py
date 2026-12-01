from datetime import timedelta
from unittest.mock import patch

from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from escort.models import Block, CompanionProfile, Conversation, Message
from escort.services.chat import is_suspicious

from .factories import EscortTestCase, client_for, make_companion, make_member


def url(name: str, *args) -> str:
    return reverse(f"escort:{name}", args=args)


class ChatTests(EscortTestCase):
    def setUp(self):
        super().setUp()
        self.me = make_member()
        self.client = client_for(self.me)
        self.sofia = make_companion()
        self.sofia_client = client_for(self.sofia.member)

    def start(self, companion=None, client=None) -> int:
        res = (client or self.client).post(url("conversations"), {"companion_id": (companion or self.sofia).pk})
        self.assertEqual(res.status_code, 201, res.data)
        return res.data["id"]

    def send(self, cid: int, text: str, client=None):
        return (client or self.client).post(url("conversation-messages", cid), {"text": text})

    def test_start_is_get_or_create_and_shows_companion(self):
        cid = self.start()
        self.assertEqual(self.start(), cid)
        other = self.client.get(url("conversation-detail", cid)).data["other"]
        self.assertEqual(other["id"], self.sofia.pk)
        self.assertEqual(other["member_id"], self.sofia.member_id)
        self.assertTrue(other["is_companion"])
        self.assertEqual(other["avatar"], "https://example.com/a.jpg")

    def test_cannot_chat_with_own_or_non_public_profile(self):
        self.assertEqual(self.sofia_client.post(url("conversations"), {"companion_id": self.sofia.pk}).status_code, 400)
        pending = make_companion(email="p@example.com", name="P", status=CompanionProfile.Status.PENDING)
        self.assertEqual(self.client.post(url("conversations"), {"companion_id": pending.pk}).status_code, 404)

    def test_companion_sees_thread_only_after_first_message(self):
        cid = self.start()
        self.assertEqual(self.sofia_client.get(url("conversations")).data["count"], 0)
        self.assertEqual(self.send(cid, "Hi Sofia!").status_code, 201)
        rows = self.sofia_client.get(url("conversations")).data["results"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["other"]["name"], "Daniel")
        self.assertFalse(rows[0]["other"]["is_companion"])
        self.assertEqual(rows[0]["unread_count"], 1)
        self.assertFalse(rows[0]["last_message"]["from_me"])

    def test_outsider_gets_404(self):
        cid = self.start()
        outsider = client_for(make_member(email="out@example.com"))
        self.assertEqual(outsider.get(url("conversation-detail", cid)).status_code, 404)
        self.assertEqual(outsider.get(url("conversation-messages", cid)).status_code, 404)
        self.assertEqual(outsider.post(url("conversation-messages", cid), {"text": "hey"}).status_code, 404)
        self.assertEqual(outsider.post(url("conversation-read", cid)).status_code, 404)

    def test_unread_counts_total_and_mark_read(self):
        cid = self.start()
        self.send(cid, "One")
        self.send(cid, "Two")
        self.assertEqual(self.sofia_client.get(url("conversations-unread")).data["total"], 2)
        self.assertEqual(self.client.get(url("conversations-unread")).data["total"], 0)
        self.assertEqual(self.sofia_client.post(url("conversation-read", cid)).data["updated"], 2)
        self.assertEqual(self.sofia_client.get(url("conversations-unread")).data["total"], 0)
        msgs = self.client.get(url("conversation-messages", cid)).data["results"]
        self.assertTrue(all(m["read_at"] for m in msgs))

    def test_read_receipts_off_hides_read_at(self):
        cid = self.start()
        self.send(cid, "Hello")
        self.sofia.member.settings.read_receipts = False
        self.sofia.member.settings.save()
        self.sofia_client.post(url("conversation-read", cid))
        mine = self.client.get(url("conversation-messages", cid)).data["results"][0]
        self.assertTrue(mine["from_me"])
        self.assertIsNone(mine["read_at"])
        self.assertIsNotNone(Message.objects.get().read_at)

    def test_paging_before_and_after(self):
        cid = self.start()
        for i in range(5):
            self.send(cid, f"m{i}")
        page = self.client.get(url("conversation-messages", cid), {"limit": 2}).data
        self.assertEqual([m["text"] for m in page["results"]], ["m3", "m4"])
        self.assertTrue(page["has_more"])
        older = self.client.get(url("conversation-messages", cid), {"limit": 2, "before": page["results"][0]["id"]}).data
        self.assertEqual([m["text"] for m in older["results"]], ["m1", "m2"])
        oldest = self.client.get(url("conversation-messages", cid), {"limit": 2, "before": older["results"][0]["id"]}).data
        self.assertEqual([m["text"] for m in oldest["results"]], ["m0"])
        self.assertFalse(oldest["has_more"])
        newer = self.client.get(url("conversation-messages", cid), {"after": older["results"][1]["id"]}).data
        self.assertEqual([m["text"] for m in newer["results"]], ["m3", "m4"])
        self.assertEqual(self.client.get(url("conversation-messages", cid), {"after": page["results"][1]["id"]}).data["results"], [])

    def test_text_is_trimmed_and_validated(self):
        cid = self.start()
        self.assertEqual(self.send(cid, "   ").status_code, 400)
        self.assertEqual(self.send(cid, "x" * 1001).status_code, 400)
        res = self.send(cid, "  hello  ")
        self.assertEqual(res.data["text"], "hello")

    def test_safety_flag(self):
        cid = self.start()
        self.send(cid, "Call me on +1 (555) 019-2834")
        self.send(cid, "just cashapp me the deposit")
        self.send(cid, "See you Friday at 8!")
        flags = list(Message.objects.order_by("id").values_list("is_flagged", flat=True))
        self.assertEqual(flags, [True, True, False])
        for text in ["email me at a.b@mail.com", "pay with a gift card", "send me money", "USDT only", "Western Union"]:
            self.assertTrue(is_suspicious(text), text)
        for text in ["Dinner at 7?", "I loved the museum", "It was 2 years ago"]:
            self.assertFalse(is_suspicious(text), text)

    def test_ordering_newest_activity_first(self):
        emma = make_companion(email="emma@example.com", name="Emma")
        first = self.start()
        second = self.start(emma)
        self.send(first, "hi")
        Conversation.objects.filter(pk=first).update(last_message_at=timezone.now() - timedelta(hours=1))
        self.send(second, "hello")
        ids = [row["id"] for row in self.client.get(url("conversations")).data["results"]]
        self.assertEqual(ids, [second, first])

    def test_inbox_has_no_n_plus_one(self):
        cid = self.start()
        self.send(cid, "hi")

        def count() -> int:
            with CaptureQueriesContext(connection) as ctx:
                self.assertEqual(self.client.get(url("conversations")).status_code, 200)
            return len(ctx.captured_queries)

        baseline = count()
        for i in range(4):
            other = make_companion(email=f"c{i}@example.com", name=f"C{i}")
            self.send(self.start(other), "hey")
        self.assertEqual(count(), baseline)

    def test_blocked_cannot_start_or_send(self):
        cid = self.start()
        Block.objects.create(blocker=self.sofia.member, blocked=self.me)
        self.assertEqual(self.send(cid, "still there?").status_code, 403)
        self.assertEqual(self.client.post(url("conversations"), {"companion_id": self.sofia.pk}).status_code, 403)
        Block.objects.all().delete()
        Block.objects.create(blocker=self.me, blocked=self.sofia.member)
        self.assertEqual(self.send(cid, "hi", client=self.sofia_client).status_code, 403)

    def test_suspended_companion_cannot_receive(self):
        cid = self.start()
        self.sofia.status = CompanionProfile.Status.SUSPENDED
        self.sofia.save()
        self.assertEqual(self.send(cid, "hello?").status_code, 403)

    def test_message_throttle_applies_to_post(self):
        from escort.auth import MessageThrottle
        from escort.views.chat import MessageListView

        view = MessageListView()
        view.request = type("R", (), {"method": "POST"})()
        self.assertTrue(any(isinstance(t, MessageThrottle) for t in view.get_throttles()))

    @override_settings(
        PUSHER_APP_ID="12345",
        PUSHER_KEY="public-key",
        PUSHER_SECRET="private-secret",
        PUSHER_CLUSTER="eu",
    )
    def test_pusher_realtime_config_auth_and_events(self):
        cid = self.start()
        outsider = client_for(make_member(email="outsider2@example.com"))

        cfg = self.client.get(url("conversations-realtime"))
        self.assertEqual(cfg.status_code, 200)
        self.assertTrue(cfg.data["enabled"])
        self.assertEqual(cfg.data["key"], "public-key")
        self.assertEqual(cfg.data["cluster"], "eu")
        self.assertEqual(cfg.data["member_channel"], f"private-escort-member-{self.me.pk}")

        # Member & participant conversation channel auth succeeds; outsider or other member fails 403
        self.assertEqual(
            self.client.post(
                url("conversations-realtime-auth"),
                {"socket_id": "123.456", "channel_name": f"private-escort-member-{self.me.pk}"},
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                url("conversations-realtime-auth"),
                {"socket_id": "123.456", "channel_name": f"private-escort-conv-{cid}"},
            ).status_code,
            200,
        )
        self.assertEqual(
            outsider.post(
                url("conversations-realtime-auth"),
                {"socket_id": "123.456", "channel_name": f"private-escort-conv-{cid}"},
            ).status_code,
            403,
        )
        self.assertEqual(
            outsider.post(
                url("conversations-realtime-auth"),
                {"socket_id": "123.456", "channel_name": f"private-escort-member-{self.me.pk}"},
            ).status_code,
            403,
        )

        # Sending, typing, and reading broadcast Pusher events (respecting read_receipts=False)
        events = []

        def record_event(channels, event, payload):
            events.append((channels, event, payload))
            return True

        with patch("escort.realtime._publish_pusher_event", side_effect=record_event):
            self.assertEqual(
                self.client.post(url("conversation-typing", cid), {"is_typing": True}).status_code,
                200,
            )
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(self.send(cid, "Hey there!").status_code, 201)
            self.assertEqual(self.sofia_client.post(url("conversation-read", cid)).status_code, 200)

            self.sofia.member.settings.read_receipts = False
            self.sofia.member.settings.save()
            with self.captureOnCommitCallbacks(execute=True):
                self.send(cid, "Hidden read?")
            self.sofia_client.post(url("conversation-read", cid))

        event_names = [e[1] for e in events]
        self.assertEqual(
            event_names,
            ["escort.typing", "escort.message", "escort.read", "escort.message"],
        )
