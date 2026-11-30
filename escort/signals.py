from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Member, MemberSettings


@receiver(post_save, sender=Member)
def create_member_settings(sender, instance: Member, created: bool, **kwargs) -> None:
    """Every account gets its settings row, so reads never need get_or_create."""
    if created:
        MemberSettings.objects.get_or_create(member=instance)
