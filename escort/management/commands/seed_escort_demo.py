"""
Demo data for the dating site, matching what the frontend showed before the API.

Development only: it refuses to run in production. Safe to run more than once.
Photos point at Unsplash placeholders (free licence, dev use only).
"""

import secrets

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from escort.models import CompanionProfile, Member, Photo, Review, VerificationRequest

UNSPLASH = "https://images.unsplash.com/"
SIZES = {
    "card": "w=800&h=1200&fit=crop&crop=faces",
    "close": "w=900&h=900&fit=crop&crop=faces",
    "full": "w=900",
}
PHOTO_IDS = {
    "Sofia": "photo-1662850886700-4ec19bd30d11",
    "Emma": "photo-1706951413911-a4477e18ccd5",
    "Isabella": "photo-1593351799227-75df2026356b",
    "Olivia": "photo-1607569708758-0270aa4651bd",
    "Ava": "photo-1645736353780-e70a7d508088",
    "Charlotte": "photo-1576003781339-ecb9f17b3e98",
    "Amelia": "photo-1690444963408-9573a17a8058",
    "Mia": "photo-1709810529099-0ce6102692df",
    "Luna": "photo-1668191174012-7d5a78e454a5",
    "Zoe": "photo-1656473040206-53753fbbc767",
    "Lily": "photo-1676856331403-578aab076208",
    "Grace": "photo-1631346543932-ce110c10dbec",
    "Ruby": "photo-1745434159123-5b99b94206ca",
    "Stella": "photo-1694786702218-12124c2c9bcf",
}

A = CompanionProfile.Availability
# id, name, age, city, rate, availability
ROWS = [
    ("1", "Sofia", 24, "New York, NY", 500, A.AVAILABLE_NOW),
    ("2", "Emma", 22, "Los Angeles, CA", 450, A.EVENINGS),
    ("3", "Isabella", 26, "Miami, FL", 600, A.BY_APPOINTMENT),
    ("4", "Olivia", 23, "Chicago, IL", 400, A.AVAILABLE_NOW),
    ("5", "Ava", 25, "Las Vegas, NV", 550, A.EVENINGS),
    ("6", "Charlotte", 21, "San Francisco, CA", 480, A.WEEKENDS),
    ("7", "Amelia", 27, "Boston, MA", 520, A.BY_APPOINTMENT),
    ("8", "Mia", 24, "Seattle, WA", 420, A.AVAILABLE_NOW),
    ("9", "Luna", 23, "Austin, TX", 480, A.EVENINGS),
    ("10", "Zoe", 25, "Denver, CO", 520, A.AVAILABLE_NOW),
    ("11", "Lily", 22, "Portland, OR", 450, A.WEEKENDS),
    ("12", "Grace", 26, "Nashville, TN", 500, A.BY_APPOINTMENT),
    ("13", "Ruby", 24, "Phoenix, AZ", 470, A.EVENINGS),
    ("14", "Stella", 21, "Atlanta, GA", 430, A.AVAILABLE_NOW),
]

DETAILS = {
    "1": dict(bio="Hi there! I'm Sofia, a sophisticated and elegant companion who loves to make every moment special. I enjoy intimate dinners, romantic getaways, and deep conversations. I'm passionate about creating meaningful connections and unforgettable experiences together.", services=["Dinner Dates", "Romantic Evenings", "Weekend Getaways", "Event Plus-One"], languages=["English", "Spanish", "French"], height="5'6\"", body_type="Slim", hair="Brunette", eyes="Brown", note="Available 7 days a week"),
    "2": dict(bio="Hello! I'm Emma, a vibrant and adventurous companion who brings energy and passion to every encounter. I love exploring new places together and creating unforgettable memories. I'm outgoing, fun-loving, and always ready for exciting experiences.", services=["Nightlife", "Weekend Getaways", "Concerts & Shows"], languages=["English", "Italian"], height="5'4\"", body_type="Athletic", hair="Blonde", eyes="Blue", note="Available evenings and weekends"),
    "3": dict(bio="Hi! I'm Isabella, a refined and cultured companion with a passion for luxury experiences. I enjoy romantic dinners, wine tastings, and great conversations. I'm well-educated, multilingual, and love creating unforgettable moments.", services=["Dinner Dates", "Wine Evenings", "Weekend Getaways", "Art & Culture"], languages=["English", "Spanish", "Portuguese", "French"], height="5'7\"", body_type="Curvy", hair="Dark Brown", eyes="Hazel", note="Available by appointment"),
    "4": dict(bio="Hey there! I'm Olivia, a sweet and genuine companion who loves to connect with people on a deeper level. I enjoy cozy conversations, outdoor plans, and making you feel truly valued. I'm down-to-earth, caring, and always authentic.", services=["Romantic Evenings", "Coffee & Brunch", "Museum Tours", "Event Plus-One"], languages=["English", "German"], height="5'5\"", body_type="Average", hair="Red", eyes="Green", note="Available most days"),
    "5": dict(bio="Hello! I'm Ava, a glamorous and exciting companion who knows how to make every moment unforgettable. I love nightlife, shows, and creating magical experiences. I'm confident, stylish, and always ready for adventure.", services=["Nightlife", "Concerts & Shows", "Dinner Dates"], languages=["English", "Spanish"], height="5'8\"", body_type="Model", hair="Black", eyes="Brown", note="Available evenings and late night"),
    "6": dict(bio="Hi! I'm Charlotte, a bright and curious companion who loves engaging conversations and new experiences. I'm passionate about technology, art, and innovation, and always eager to learn and explore.", services=["Art & Culture", "Museum Tours", "Coffee & Brunch", "Event Plus-One"], languages=["English", "Mandarin"], height="5'3\"", body_type="Petite", hair="Brown", eyes="Blue", note="Available weekdays and weekends"),
    "7": dict(bio="Hello! I'm Amelia, a well-read companion who appreciates the finer things in life. I enjoy classical music, literature, and long discussions over good food. I'm refined, cultured, and great company.", services=["Concerts & Shows", "Museum Tours", "Wine Evenings"], languages=["English", "French", "Latin"], height="5'6\"", body_type="Slim", hair="Auburn", eyes="Hazel", note="Available by appointment"),
    "8": dict(bio="Hey! I'm Mia, a creative and artistic companion who loves to inspire and be inspired. I enjoy music, art, nature, and meaningful connections. I'm authentic, creative, and passionate about living life to the fullest.", services=["Art & Culture", "Concerts & Shows", "Coffee & Brunch"], languages=["English", "Japanese"], height="5'4\"", body_type="Average", hair="Blonde", eyes="Green", note="Available most days"),
}
GENERIC = dict(
    services=["Dinner Dates", "Coffee & Brunch", "Concerts & Shows"],
    languages=["English"],
    height="5'5\"",
    body_type="Slim",
    hair="Brunette",
    eyes="Brown",
    note="Usually free evenings",
)

BEST_SELLING = {"9", "10", "11", "12", "13", "14"}
FEATURED = {"1", "2", "3", "4", "5", "6", "7", "8"}
SUPER_SEXY = {"10", "4", "13", "2", "9", "6", "12", "1"}
RECOMMENDED = {"1", "3", "5", "8", "10", "12"}

REVIEWERS = [("Michael R.", "michael"), ("David K.", "david"), ("James L.", "james"), ("Chris P.", "chris")]
REVIEW_TEXT = [
    (5, "A wonderful evening. Easy to talk to, warm and great company from start to finish."),
    (5, "Exactly as described. We had a lovely dinner and the conversation never stopped."),
    (4, "Really nice time together. Punctual, friendly and genuinely interesting to talk to."),
]

DEMO_MEMBER_EMAIL = "member@demo.local"


def photo_url(name: str, size: str) -> str:
    return f"{UNSPLASH}{PHOTO_IDS[name]}?{SIZES[size]}&auto=format&q=80"


class Command(BaseCommand):
    help = "Create demo companions, reviews and a demo member for the dating site (development only)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--demo-password",
            help="Set this password on the demo member (created or existing). Development only.",
        )

    def handle(self, *args, **options):
        if getattr(settings, "IS_PRODUCTION", False):
            raise CommandError("seed_escort_demo is for development only and will not run in production.")
        with transaction.atomic():
            reviewers = [self._reviewer(name, handle) for name, handle in REVIEWERS]
            created = 0
            for row in ROWS:
                created += self._companion(row, reviewers)
            password, is_new = self._demo_member(options.get("demo_password"))
        self.stdout.write(self.style.SUCCESS(f"Companions: {len(ROWS)} ({created} new)."))
        if options.get("demo_password"):
            self.stdout.write(f"Demo member {DEMO_MEMBER_EMAIL}: password set from --demo-password.")
        elif is_new:
            self.stdout.write(f"Demo member: {DEMO_MEMBER_EMAIL} / {password}  (development only)")
        else:
            self.stdout.write(f"Demo member {DEMO_MEMBER_EMAIL} already exists; password unchanged.")

    def _reviewer(self, name: str, handle: str) -> Member:
        member, _ = Member.objects.get_or_create(
            email=f"{handle}@demo.local",
            defaults={"first_name": name.split()[0], "password": make_password(None), "confirmed_adult": True, "email_verified": True},
        )
        return member

    def _demo_member(self, chosen: str | None = None) -> tuple[str, bool]:
        existing = Member.objects.filter(email=DEMO_MEMBER_EMAIL).first()
        if existing is not None:
            if chosen:
                existing.set_password(chosen)
                existing.save(update_fields=["password"])
            return "", False
        password = chosen or f"Demo-{secrets.token_hex(4)}"
        Member.objects.create(
            email=DEMO_MEMBER_EMAIL,
            first_name="Daniel",
            password=make_password(password),
            confirmed_adult=True,
            email_verified=True,
        )
        return password, True

    def _companion(self, row, reviewers) -> int:
        key, name, age, city, rate, availability = row
        info = DETAILS.get(key, {**GENERIC, "bio": f"Hi, I'm {name}. I love good food, live music and conversations that run late. Say hello and let's plan something fun in {city.split(',')[0]}."})
        member, member_created = Member.objects.get_or_create(
            email=f"{name.lower()}@demo.local",
            defaults={
                "first_name": name,
                "password": make_password(None),  # unusable: demo companions can't log in
                "role": Member.Role.COMPANION,
                "confirmed_adult": True,
                "email_verified": True,
            },
        )
        tags = [
            tag
            for tag, ids in (("featured", FEATURED), ("best_selling", BEST_SELLING), ("super_sexy", SUPER_SEXY), ("recommended", RECOMMENDED))
            if key in ids
        ]
        companion, _ = CompanionProfile.objects.update_or_create(
            member=member,
            defaults=dict(
                display_name=name,
                age=age,
                city=city,
                bio=info["bio"],
                hourly_rate=rate,
                services=info["services"],
                languages=info["languages"],
                height=info["height"],
                body_type=info["body_type"],
                hair=info["hair"],
                eyes=info["eyes"],
                availability=availability,
                availability_note=info["note"],
                available_days=["Mon", "Wed", "Fri", "Sat", "Sun"],
                is_available_now=availability == A.AVAILABLE_NOW,
                status=CompanionProfile.Status.APPROVED,
                is_verified=True,
                tags=tags,
            ),
        )
        VerificationRequest.objects.update_or_create(
            companion=companion,
            defaults=dict(status=VerificationRequest.Status.APPROVED, confirmed_adult=True, confirmed_own_photos=True, accepted_terms=True),
        )
        if not companion.photos.exists():
            for order, size in enumerate(("card", "close", "full")):
                Photo.objects.create(companion=companion, external_url=photo_url(name, size), order=order, status=Photo.Status.APPROVED)
        for index, reviewer in enumerate(reviewers[: 2 + int(key) % 3]):
            rating, text = REVIEW_TEXT[(index + int(key)) % len(REVIEW_TEXT)]
            Review.objects.get_or_create(
                author=reviewer,
                companion=companion,
                defaults=dict(author_name=next(n for n, h in REVIEWERS if reviewer.email.startswith(h)), rating=rating, comment=text, verified=True),
            )
        return int(member_created)
