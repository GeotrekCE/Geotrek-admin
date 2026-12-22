from django.db import migrations


def sectors_to_practice_categories(apps, schema_editor):
    Practice = apps.get_model("outdoor", "Practice")
    Sector = apps.get_model("outdoor", "Sector")
    Category = apps.get_model("common", "PracticeCategory")

    for sector in Sector.objects.all():
        category = Category.objects.filter(name=sector.name).first()
        if category is None:
            category = Category.objects.create(name=sector.name)
        Practice.objects.filter(sector=sector).update(practice_category=category)


def practice_categories_to_sectors(apps, schema_editor):
    Practice = apps.get_model("outdoor", "Practice")
    Sector = apps.get_model("outdoor", "Sector")
    Category = apps.get_model("common", "PracticeCategory")

    for category in Category.objects.all():
        sector = Sector.objects.filter(name=category.name).first()
        if sector is None:
            sector = Sector.objects.create(name=category.name)
        Practice.objects.filter(practice_category=category).update(sector=sector)


class Migration(migrations.Migration):
    dependencies = [
        ("common", "0045_practicecategory"),
        ("outdoor", "0053_practice_practice_category"),
    ]

    operations = [
        migrations.RunPython(
            sectors_to_practice_categories, practice_categories_to_sectors
        ),
    ]
