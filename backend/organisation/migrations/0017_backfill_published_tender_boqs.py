from django.db import migrations


def backfill_published_boqs(apps, schema_editor):
    from organisation.boq import backfill_published_tender_boqs

    backfill_published_tender_boqs(using=schema_editor.connection.alias)


class Migration(migrations.Migration):

    dependencies = [
        ("organisation", "0016_financialbid_original_workbook"),
    ]

    operations = [
        migrations.RunPython(backfill_published_boqs, migrations.RunPython.noop),
    ]
