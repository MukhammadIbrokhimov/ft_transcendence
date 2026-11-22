from django.db import migrations


def populate_display_names(apps, schema_editor):
    User = apps.get_model("users", "User")
    db_alias = schema_editor.connection.alias

    for user in User.objects.using(db_alias).filter(
        display_name__isnull=True
    ).iterator():
        user.display_name = f"player_{user.pk}"
        user.save(update_fields=["display_name"])


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0002_core_database_schema"),
    ]

    operations = [
        migrations.RunPython(
            populate_display_names,
            migrations.RunPython.noop,
        ),
    ]