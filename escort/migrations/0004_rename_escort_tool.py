from django.db import migrations


NEW_NAME = "Escort Website"
NEW_DESCRIPTION = (
    "Create and control live escort profiles on EliteCompanions with custom bios, "
    "photos, rates, reviews, visibility controls, and visitor chat."
)


def rename_escort_tool(apps, schema_editor):
    """Rename the SharpToolz Escort tool from 'EliteCompanions Profiles' to 'Escort Website'."""
    Tool = apps.get_model("api", "Tool")
    tool = Tool.objects.filter(slug="escort").first()
    if not tool:
        return
    updated_fields = []
    if tool.name in ("EliteCompanions Profiles", "Companion Profiles"):
        tool.name = NEW_NAME
        updated_fields.append("name")
    if "companion profiles" in (tool.description or "").lower():
        tool.description = NEW_DESCRIPTION
        updated_fields.append("description")
    if updated_fields:
        tool.save(update_fields=updated_fields)


class Migration(migrations.Migration):

    dependencies = [
        ("escort", "0003_seed_escort_tool"),
    ]

    operations = [
        migrations.RunPython(rename_escort_tool, migrations.RunPython.noop),
    ]
