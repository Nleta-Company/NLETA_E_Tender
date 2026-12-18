from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("organisation", "0014_financialbid_boq_data_tenderboq_pricing_fields"),
    ]

    operations = [
        migrations.AddField(
            model_name="tenderboq",
            name="generated_workbook",
            field=models.BinaryField(blank=True, default=b""),
        ),
    ]
