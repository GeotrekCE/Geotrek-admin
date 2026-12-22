from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("outdoor", "0054_sectors_to_practice_categories"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="practice",
            name="sector",
        ),
        migrations.DeleteModel(
            name="Sector",
        ),
    ]
