"""
Idempotent showcase companion data + CLI command.

Creates 9 realistic, verified showcase companions marked `Not Available` by
default so the storefront looks full while visitors aren't promised replies until
an admin marks them available. Can run safely in production and never overwrites
admin edits on existing profiles.
"""

import secrets
from datetime import timedelta

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

SHOWCASE_BASE_URL = "https://escort.sharptoolz.com/companions"

SHOWCASE_COMPANIONS = [
    {
        "slug": "sofia",
        "photo_count": 3,
        "display_name": "Sofia",
        "age": 24,
        "city": "New York, NY",
        "hourly_rate": 500,
        "height": "5'6\"",
        "body_type": "Slim",
        "hair": "Brunette",
        "eyes": "Brown",
        "languages": ["English", "Spanish", "French"],
        "services": ["Dinner Dates", "Romantic Evenings", "Weekend Getaways", "Event Plus-One"],
        "available_days": ["Thu", "Fri", "Sat", "Sun"],
        "tags": ["featured", "super_sexy", "recommended"],
        "profile_views": 418,
        "bio": (
            "Hey handsome — I'm Sofia, a passionate and seductive brunette who knows exactly how to "
            "make a man feel desired, relaxed, and completely taken care of. Whether we start over "
            "cocktails or stay in behind closed doors, my goal is your total pleasure and satisfaction."
        ),
        "reviews": [
            ("Michael R.", 5, "A wonderful evening in SoHo. Easy to talk to, warm, and genuinely great company from start to finish.", 14),
            ("Daniel H.", 5, "Punctual, elegant, and made the whole dinner feel effortless.", 31),
            ("Chris P.", 4, "Lovely conversation over wine and genuinely attentive company.", 52),
        ],
    },
    {
        "slug": "emma",
        "photo_count": 3,
        "display_name": "Emma",
        "age": 22,
        "city": "Los Angeles, CA",
        "hourly_rate": 450,
        "height": "5'4\"",
        "body_type": "Athletic",
        "hair": "Blonde",
        "eyes": "Blue",
        "languages": ["English", "Italian"],
        "services": ["Dinner Dates", "Nightlife", "Weekend Getaways", "Concerts & Shows"],
        "available_days": ["Wed", "Fri", "Sat", "Sun"],
        "tags": ["featured", "super_sexy"],
        "profile_views": 362,
        "bio": (
            "Hi babe — I'm Emma, a sun-kissed blonde with irresistible curves, playful energy, and an "
            "eager-to-please attitude. I love spoiling my man with undivided attention, slow intimate "
            "nights, and unforgettable chemistry from the moment you walk through the door."
        ),
        "reviews": [
            ("David K.", 5, "Bright, engaging, and super easygoing. Our Beverly Hills dinner flew by.", 9),
            ("Brandon T.", 5, "Looked even better in person than her photos and kept great conversation.", 26),
        ],
    },
    {
        "slug": "isabella",
        "photo_count": 3,
        "display_name": "Isabella",
        "age": 26,
        "city": "Miami, FL",
        "hourly_rate": 600,
        "height": "5'7\"",
        "body_type": "Curvy",
        "hair": "Dark Brown",
        "eyes": "Hazel",
        "languages": ["English", "Spanish", "Portuguese"],
        "services": ["Dinner Dates", "Wine Evenings", "Weekend Getaways", "Art & Culture"],
        "available_days": ["Thu", "Fri", "Sat"],
        "tags": ["featured", "recommended", "best_selling"],
        "profile_views": 504,
        "bio": (
            "Hola cariño — I'm Isabella, a curvy, fiery Latina beauty with soft skin and a magnetic "
            "touch. I adore sensual evenings, lingering kisses, and taking my time to spoil and satisfy "
            "a gentleman until every bit of stress melts away."
        ),
        "reviews": [
            ("Carlos M.", 5, "Unforgettable evening on Brickell Key. Poised, warm, and very genuine.", 11),
            ("Jonathan S.", 5, "Everything was seamless from first hello to dessert.", 22),
            ("Peter W.", 5, "Graceful company and effortlessly sharp sense of humor.", 47),
        ],
    },
    {
        "slug": "olivia",
        "photo_count": 3,
        "display_name": "Olivia",
        "age": 23,
        "city": "Chicago, IL",
        "hourly_rate": 400,
        "height": "5'5\"",
        "body_type": "Average",
        "hair": "Auburn",
        "eyes": "Green",
        "languages": ["English", "German"],
        "services": ["Romantic Evenings", "Coffee & Brunch", "Museum Tours", "Event Plus-One"],
        "available_days": ["Tue", "Thu", "Sat", "Sun"],
        "tags": ["featured", "super_sexy"],
        "profile_views": 289,
        "bio": (
            "Hey there — I'm Olivia, sweet on the outside with a deeply sensual side waiting just for "
            "you. I love intimate one-on-one nights, romantic tension, and knowing all the little "
            "ways to make my man feel completely satisfied and adored."
        ),
        "reviews": [
            ("Andrew B.", 5, "Sweet, funny, and down-to-earth. Felt like catching up with an old favorite person.", 17),
            ("Kevin L.", 4, "Great conversation before the concert, punctual and kind.", 39),
        ],
    },
    {
        "slug": "ava",
        "photo_count": 3,
        "display_name": "Ava",
        "age": 25,
        "city": "Las Vegas, NV",
        "hourly_rate": 550,
        "height": "5'8\"",
        "body_type": "Model",
        "hair": "Black",
        "eyes": "Brown",
        "languages": ["English", "Spanish"],
        "services": ["Nightlife", "Concerts & Shows", "Dinner Dates", "Event Plus-One"],
        "available_days": ["Thu", "Fri", "Sat", "Sun"],
        "tags": ["featured", "best_selling", "recommended"],
        "profile_views": 471,
        "bio": (
            "Hey — I'm Ava, tall, glamorous, and irresistibly alluring with legs for days. Confident "
            "in public and wild enough in private, I love pampering a driven man and leaving him "
            "breathless long after the night ends."
        ),
        "reviews": [
            ("Marcus V.", 5, "Total head-turner at our charity gala and wonderful company all night.", 8),
            ("Trevor G.", 5, "Polished, charming, and never rushed a single minute.", 29),
        ],
    },
    {
        "slug": "charlotte",
        "photo_count": 3,
        "display_name": "Charlotte",
        "age": 23,
        "city": "San Francisco, CA",
        "hourly_rate": 480,
        "height": "5'4\"",
        "body_type": "Petite",
        "hair": "Dark Brown",
        "eyes": "Brown",
        "languages": ["English", "Mandarin"],
        "services": ["Art & Culture", "Museum Tours", "Coffee & Brunch", "Dinner Dates"],
        "available_days": ["Wed", "Fri", "Sat"],
        "tags": ["featured", "super_sexy", "best_selling"],
        "profile_views": 318,
        "bio": (
            "Hi sweetie — I'm Charlotte, petite, silky-smooth, and irresistibly affectionate. I thrive "
            "on intimate chemistry, attentive seduction, and giving my man the kind of unhurried "
            "passion and satisfaction he can't stop thinking about."
        ),
        "reviews": [
            ("Nathan C.", 5, "Smart, thoughtful, and impeccably dressed. Best company in SF.", 15),
            ("Eric J.", 5, "Effortless chemistry over omakase — would gladly meet again.", 34),
        ],
    },
    {
        "slug": "mia",
        "photo_count": 3,
        "display_name": "Mia",
        "age": 24,
        "city": "Seattle, WA",
        "hourly_rate": 420,
        "height": "5'4\"",
        "body_type": "Average",
        "hair": "Blonde",
        "eyes": "Green",
        "languages": ["English", "Japanese"],
        "services": ["Coffee & Brunch", "Concerts & Shows", "Art & Culture", "Romantic Evenings"],
        "available_days": ["Tue", "Fri", "Sat", "Sun"],
        "tags": ["best_selling", "recommended"],
        "profile_views": 246,
        "bio": (
            "Hey — I'm Mia, a playful, warm-hearted blonde who loves getting close, flirting effortlessly, "
            "and making every minute feel intense and personal. Come unwind with me — I love nothing "
            "more than pleasing my man from head to toe."
        ),
        "reviews": [
            ("Lucas P.", 5, "Warm vibe and amazing taste in music. Completely natural evening.", 19),
            ("Grant R.", 4, "Super sweet and relaxed coffee date before a gallery show.", 41),
        ],
    },
    {
        "slug": "chloe",
        "photo_count": 2,
        "display_name": "Chloe",
        "age": 26,
        "city": "Atlanta, GA",
        "hourly_rate": 520,
        "height": "5'7\"",
        "body_type": "Curvy",
        "hair": "Black",
        "eyes": "Brown",
        "languages": ["English", "French"],
        "services": ["Dinner Dates", "Event Plus-One", "Romantic Evenings", "Wine Evenings"],
        "available_days": ["Thu", "Fri", "Sat"],
        "tags": ["featured", "super_sexy", "recommended"],
        "profile_views": 395,
        "bio": (
            "Hello handsome — I'm Chloe, a curvy, radiant beauty with full lips, warm curves, and a "
            "deep love for spoiling the man in front of me. Expect irresistible charm, sensual energy, "
            "and complete satisfaction behind closed doors."
        ),
        "reviews": [
            ("Devon A.", 5, "Magnetic presence and pure elegance from arrival to goodnight.", 6),
            ("Julian N.", 5, "Warm, witty, and made my weekend trip to Atlanta special.", 24),
        ],
    },
    {
        "slug": "grace",
        "photo_count": 2,
        "display_name": "Grace",
        "age": 27,
        "city": "Boston, MA",
        "hourly_rate": 540,
        "height": "5'6\"",
        "body_type": "Slim",
        "hair": "Dark Brown",
        "eyes": "Hazel",
        "languages": ["English", "French"],
        "services": ["Wine Evenings", "Concerts & Shows", "Dinner Dates", "Museum Tours"],
        "available_days": ["Wed", "Thu", "Fri", "Sat"],
        "tags": ["featured", "recommended", "best_selling"],
        "profile_views": 307,
        "bio": (
            "Hi there — I'm Grace, classic elegance on your arm and pure intoxicating passion once we're "
            "alone. I'm attentive, sensual, and devoted to giving a discerning gentleman complete "
            "pleasure, comfort, and satisfaction."
        ),
        "reviews": [
            ("William E.", 5, "Classic refinement and effortless intelligence over a quiet dinner.", 10),
            ("Arthur K.", 5, "Thoughtful, graceful, and wonderful company for the symphony.", 33),
        ],
    },
]


def seed_showcase_profiles(
    *,
    MemberModel=None,
    MemberSettingsModel=None,
    CompanionProfileModel=None,
    PhotoModel=None,
    ReviewModel=None,
    VerificationRequestModel=None,
) -> tuple[int, int]:
    """Idempotently create missing showcase companions without overwriting admin edits."""
    if MemberModel is None:
        from escort.models import CompanionProfile, Member, MemberSettings, Photo, Review, VerificationRequest

        MemberModel = Member
        MemberSettingsModel = MemberSettings
        CompanionProfileModel = CompanionProfile
        PhotoModel = Photo
        ReviewModel = Review
        VerificationRequestModel = VerificationRequest

    now = timezone.now()
    created_count = 0
    existing_count = 0

    for spec in SHOWCASE_COMPANIONS:
        email = f"{spec['slug']}.showcase@escort.sharptoolz.com"
        existing = MemberModel.objects.filter(email__iexact=email).first()
        if existing is not None:
            existing_count += 1
            continue

        raw_pw = f"Showcase-{secrets.token_urlsafe(8)}"
        member = MemberModel.objects.create(
            email=email,
            first_name=spec["display_name"],
            password=make_password(raw_pw),
            role="companion",
            confirmed_adult=True,
            email_verified=True,
            is_active=True,
        )
        MemberSettingsModel.objects.update_or_create(
            member=member,
            defaults={
                "show_in_search": True,
                "show_online": False,
            },
        )

        companion = CompanionProfileModel.objects.create(
            member=member,
            owner=None,
            managed_password=raw_pw,
            auth_token=secrets.token_hex(16),
            is_test=False,
            subscription_status="active",
            subscription_started_at=now,
            subscription_expires_at=now + timedelta(days=3650),
            display_name=spec["display_name"],
            age=spec["age"],
            city=spec["city"],
            bio=spec["bio"],
            height=spec["height"],
            body_type=spec["body_type"],
            hair=spec["hair"],
            eyes=spec["eyes"],
            languages=spec["languages"],
            hourly_rate=spec["hourly_rate"],
            services=spec["services"],
            available_days=spec["available_days"],
            availability="not_available",
            availability_note="Currently unavailable for new bookings and messages.",
            is_available_now=False,
            status="approved",
            is_verified=True,
            tags=spec["tags"],
            submitted_at=now,
            reviewed_at=now,
            profile_views=spec["profile_views"],
        )

        VerificationRequestModel.objects.create(
            companion=companion,
            confirmed_adult=True,
            confirmed_own_photos=True,
            accepted_terms=True,
            status="approved",
            reviewed_at=now,
        )

        for order in range(1, spec.get("photo_count", 3) + 1):
            PhotoModel.objects.create(
                companion=companion,
                external_url=f"{SHOWCASE_BASE_URL}/{spec['slug']}-{order}.jpg",
                order=order - 1,
                status="approved",
            )

        for author_name, rating, comment, days_ago in spec["reviews"]:
            rev = ReviewModel.objects.create(
                author=None,
                companion=companion,
                author_name=author_name,
                rating=rating,
                comment=comment,
                verified=True,
                status="visible",
            )
            ReviewModel.objects.filter(pk=rev.pk).update(created_at=now - timedelta(days=days_ago))

        created_count += 1

    return created_count, existing_count


class Command(BaseCommand):
    help = "Seed realistic Not Available showcase profiles (safe to run repeatedly in production)."

    def handle(self, *args, **options):
        with transaction.atomic():
            created, existing = seed_showcase_profiles()
        self.stdout.write(
            self.style.SUCCESS(
                f"Showcase companions ready: {created} created, {existing} already present."
            )
        )
