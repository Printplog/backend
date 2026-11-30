"""Writes for favourites, blocks, reports and settings."""

from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError

from escort.models import Block, CompanionProfile, Favourite, Member, MemberSettings, Message, Photo, Report, Review
from escort.selectors.social import public_companions


def add_favourite(member: Member, companion_id: int) -> Favourite:
    companion = get_object_or_404(public_companions(), pk=companion_id)
    favourite, _ = Favourite.objects.get_or_create(member=member, companion=companion)
    return favourite


def remove_favourite(member: Member, companion_id: int) -> None:
    Favourite.objects.filter(member=member, companion_id=companion_id).delete()


def clear_favourites(member: Member) -> int:
    deleted, _ = Favourite.objects.filter(member=member).delete()
    return deleted


def update_settings(member: Member, data: dict) -> MemberSettings:
    settings, _ = MemberSettings.objects.get_or_create(member=member)
    for field, value in data.items():
        setattr(settings, field, value)
    if data:
        settings.save(update_fields=list(data))
    return settings


def block(member: Member, target: Member) -> Block:
    if target.pk == member.pk:
        raise ValidationError({"member_id": "You can't block yourself."})
    try:
        with transaction.atomic():
            blocked, _ = Block.objects.get_or_create(blocker=member, blocked=target)
    except IntegrityError:  # concurrent duplicate
        blocked = Block.objects.get(blocker=member, blocked=target)
    return blocked


def unblock(member: Member, target_id: int) -> None:
    Block.objects.filter(blocker=member, blocked_id=target_id).delete()


def _report_target_owner(reporter: Member, target_type: str, target_id: int) -> int:
    """Validate the target exists (and is visible to the reporter); return the member it belongs to."""
    T = Report.TargetType
    if target_type == T.MEMBER:
        return get_object_or_404(Member, pk=target_id).pk
    if target_type == T.COMPANION:
        return get_object_or_404(CompanionProfile, pk=target_id).member_id
    if target_type == T.MESSAGE:
        message = get_object_or_404(Message.objects.select_related("conversation__companion"), pk=target_id)
        conversation = message.conversation
        if reporter.pk not in (conversation.member_id, conversation.companion.member_id):
            raise ValidationError({"target_id": "You can only report messages from your own chats."})
        return message.sender_id
    if target_type == T.PHOTO:
        return get_object_or_404(Photo.objects.select_related("companion"), pk=target_id).companion.member_id
    if target_type == T.REVIEW:
        return get_object_or_404(Review, pk=target_id).author_id
    raise ValidationError({"target_type": "Unknown target type."})


def create_report(reporter: Member, *, target_type: str, target_id: int, reason: str, details: str) -> Report:
    owner_id = _report_target_owner(reporter, target_type, target_id)
    if owner_id == reporter.pk:
        raise ValidationError({"target_id": "You can't report yourself."})
    return Report.objects.create(
        reporter=reporter, target_type=target_type, target_id=target_id, reason=reason, details=details.strip()
    )


def reported_member(report: Report) -> Member | None:
    """The member a report is about, for moderator actions."""
    T = Report.TargetType
    lookup = {
        T.MEMBER: lambda: Member.objects.filter(pk=report.target_id).first(),
        T.COMPANION: lambda: Member.objects.filter(companion__pk=report.target_id).first(),
        T.MESSAGE: lambda: Member.objects.filter(messages_sent__pk=report.target_id).first(),
        T.PHOTO: lambda: Member.objects.filter(companion__photos__pk=report.target_id).first(),
        T.REVIEW: lambda: Member.objects.filter(reviews_written__pk=report.target_id).first(),
    }
    finder = lookup.get(report.target_type)
    return finder() if finder else None
