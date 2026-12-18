from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("organisation", "0015_tenderboq_generated_workbook"),
    ]

    operations = [
        migrations.AddField(
            model_name="financialbid",
            name="original_workbook_path",
            field=models.CharField(blank=True, max_length=500),
        ),
        migrations.AddField(
            model_name="financialbid",
            name="original_workbook_name",
            field=models.CharField(blank=True, max_length=255),
        ),
    ]
