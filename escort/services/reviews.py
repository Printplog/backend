from django.db import IntegrityError, transaction
from rest_framework.exceptions import ValidationError

from escort.models import CompanionProfile, Member, Message, Review


def create_review(*, author: Member, companion: CompanionProfile, author_name: str, rating: int, comment: str) -> Review:
    if companion.member_id == author.pk:
        raise ValidationError({"detail": "You can't review your own profile."})
    if Review.objects.filter(author=author, companion=companion).exists():
        raise ValidationError({"detail": f"You have already reviewed {companion.display_name}."})
    # "Verified" means the author really talked to this companion first.
    verified = Message.objects.filter(conversation__companion=companion, conversation__member=author, sender=author).exists()
    try:
        with transaction.atomic():
            return Review.objects.create(
                author=author,
                companion=companion,
                author_name=author_name,
                rating=rating,
                comment=comment,
                verified=verified,
            )
    except IntegrityError as exc:  # two submits racing
        raise ValidationError({"detail": f"You have already reviewed {companion.display_name}."}) from exc
