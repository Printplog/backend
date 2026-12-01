from django.conf import settings
from django.db import migrations

from escort.management.commands.seed_escort_showcase import seed_showcase_profiles


def seed_showcase(apps, schema_editor):
    if getattr(settings, "TESTING", False):
        return
    seed_showcase_profiles(
        MemberModel=apps.get_model("escort", "Member"),
        MemberSettingsModel=apps.get_model("escort", "MemberSettings"),
        CompanionProfileModel=apps.get_model("escort", "CompanionProfile"),
        PhotoModel=apps.get_model("escort", "Photo"),
        ReviewModel=apps.get_model("escort", "Review"),
        VerificationRequestModel=apps.get_model("escort", "VerificationRequest"),
    )


class Migration(migrations.Migration):

    dependencies = [
        ("escort", "0005_alter_companionprofile_availability"),
    ]

    operations = [
        migrations.RunPython(seed_showcase, migrations.RunPython.noop),
    ]
