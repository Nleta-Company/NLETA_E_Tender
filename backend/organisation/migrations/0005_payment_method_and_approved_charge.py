from django.db import migrations, models


def preserve_approved_charge_amount(apps, schema_editor):
    payment_model = apps.get_model('organisation', 'TenderPayment')
    database = schema_editor.connection.alias
    for payment in payment_model.objects.using(database).filter(
        status='approved',
        approved_charge_amount__isnull=True,
    ).iterator():
        payment_model.objects.using(database).filter(pk=payment.pk).update(
            approved_charge_amount=payment.charge_amount,
        )


class Migration(migrations.Migration):

    dependencies = [
        ('organisation', '0004_tender_reference_and_terms_confirmation'),
    ]

    operations = [
        migrations.AddField(
            model_name='tenderpayment',
            name='approved_charge_amount',
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=18, null=True),
        ),
        migrations.AddField(
            model_name='tenderpayment',
            name='payment_method',
            field=models.CharField(
                blank=True,
                choices=[
                    ('upi', 'UPI'),
                    ('neft', 'NEFT'),
                    ('cheque', 'Cheque'),
                    ('bank_transfer', 'Bank transfer'),
                    ('other', 'Other'),
                ],
                default='',
                max_length=30,
            ),
        ),
        migrations.RunPython(preserve_approved_charge_amount, migrations.RunPython.noop),
    ]
