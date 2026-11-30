from django.db import models

from .companion import CompanionProfile
from .member import Member


class Conversation(models.Model):
    """One private thread between a member and a companion."""

    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="conversations")
    companion = models.ForeignKey(CompanionProfile, on_delete=models.CASCADE, related_name="conversations")
    created_at = models.DateTimeField(auto_now_add=True)
    last_message_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ["-last_message_at", "-created_at"]
        constraints = [models.UniqueConstraint(fields=["member", "companion"], name="escort_one_conversation_per_pair")]

    def __str__(self) -> str:
        return f"{self.member} <> {self.companion.display_name}"

    def participant_ids(self) -> tuple[int, int]:
        return (self.member_id, self.companion.member_id)

    def other_user_id(self, user_id: int) -> int:
        member_id, companion_member_id = self.participant_ids()
        return companion_member_id if user_id == member_id else member_id


class Message(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="messages_sent")
    text = models.TextField(max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)
    # Set by the safety filter (phone numbers, payment requests...). Still delivered, but queued for review.
    is_flagged = models.BooleanField(default=False)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=["conversation", "created_at"])]

    def __str__(self) -> str:
        return f"Message {self.pk} in {self.conversation_id}"
