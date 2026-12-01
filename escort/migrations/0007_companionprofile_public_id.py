from django.db import migrations, models
from escort.models.companion import generate_public_id


def backfill_public_ids(apps, schema_editor):
    CompanionProfile = apps.get_model("escort", "CompanionProfile")
    seen = set(
        CompanionProfile.objects.exclude(public_id__isnull=True)
        .exclude(public_id="")
        .values_list("public_id", flat=True)
    )
    for profile in CompanionProfile.objects.all().order_by("pk"):
        if profile.public_id:
            continue
        candidate = generate_public_id(profile.display_name)
        while candidate in seen:
            candidate = generate_public_id(profile.display_name)
        seen.add(candidate)
        profile.public_id = candidate
        profile.save(update_fields=["public_id"])


class Migration(migrations.Migration):

    dependencies = [
        ("escort", "0006_seed_escort_showcase"),
    ]

    operations = [
        migrations.AddField(
            model_name="companionprofile",
            name="public_id",
            field=models.CharField(blank=True, db_index=False, max_length=64, null=True),
        ),
        migrations.RunPython(backfill_public_ids, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="companionprofile",
            name="public_id",
            field=models.SlugField(blank=True, max_length=64, unique=True),
        ),
    ]
