from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def create_default_payment_configuration(apps, schema_editor):
    configuration_model = apps.get_model('admin_panel', 'TenderPaymentConfiguration')
    configuration_model.objects.using(schema_editor.connection.alias).get_or_create(
        pk=1,
        defaults={
            'base_charge': '999.00',
            'enabled_methods': ['upi', 'neft', 'cheque', 'bank_transfer', 'other'],
            'bank_name': 'State Bank of India (SBI)',
            'bank_branch': 'Govind Puram, Ghaziabad',
            'bank_account_number': '43883521789',
            'bank_ifsc': 'SBIN0011469',
            'bank_micr': '110002462',
        },
    )


class Migration(migrations.Migration):

    dependencies = [
        ('admin_panel', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='TenderPaymentConfiguration',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('base_charge', models.DecimalField(decimal_places=2, default=999, max_digits=18)),
                ('enabled_methods', models.JSONField(default=list)),
                ('upi_id', models.CharField(blank=True, max_length=100)),
                ('upi_qr_storage_path', models.CharField(blank=True, max_length=500)),
                ('bank_name', models.CharField(default='State Bank of India (SBI)', max_length=150)),
                ('bank_branch', models.CharField(default='Govind Puram, Ghaziabad', max_length=200)),
                ('bank_account_number', models.CharField(default='43883521789', max_length=40)),
                ('bank_ifsc', models.CharField(default='SBIN0011469', max_length=20)),
                ('bank_micr', models.CharField(default='110002462', max_length=20)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('updated_by', models.ForeignKey(
                    blank=True,
                    null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name='updated_tender_payment_configurations',
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
        ),
        migrations.RunPython(create_default_payment_configuration, migrations.RunPython.noop),
    ]
