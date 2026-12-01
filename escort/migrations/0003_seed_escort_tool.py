from decimal import Decimal
from django.db import migrations


def seed_escort_tool(apps, schema_editor):
    """
    Safely ensure the EliteCompanions Escort Profiles Tool record exists.
    Never overwrites an existing row so admin edits (price, name, active flag, badge)
    are preserved across future deployments.
    """
    Tool = apps.get_model("api", "Tool")

    if Tool.objects.filter(slug="escort").exists():
        return

    existing_by_name = Tool.objects.filter(name__iexact="EliteCompanions Profiles").first()
    if existing_by_name:
        if not existing_by_name.slug:
            existing_by_name.slug = "escort"
            existing_by_name.save(update_fields=["slug"])
        return

    Tool.objects.create(
        name="EliteCompanions Profiles",
        slug="escort",
        description=(
            "Create and manage live companion profiles on EliteCompanions with custom bios, "
            "photos, rates, reviews, visibility controls, and visitor chat."
        ),
        price=Decimal("15.00"),
        is_active=True,
        is_pinned=True,
        badge="HOT TOOL",
    )


class Migration(migrations.Migration):

    dependencies = [
        ("api", "0065_sitesettings_escort_site_url"),
        ("escort", "0002_remove_review_escort_one_review_per_companion_and_more"),
    ]

    operations = [
        migrations.RunPython(seed_escort_tool, migrations.RunPython.noop),
    ]
