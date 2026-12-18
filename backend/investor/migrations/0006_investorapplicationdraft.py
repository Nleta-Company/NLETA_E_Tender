import django.conf
import django.utils.timezone
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('investor', '0005_investortenderregistration_fee_amount_and_more'),
    ]

    operations = [
        migrations.CreateModel(
            name='InvestorApplicationDraft',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('data', models.JSONField(blank=True, default=dict)),
                ('created_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('investor', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='application_drafts',
                    to=django.conf.settings.AUTH_USER_MODEL,
                )),
                ('tender', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='investor_application_drafts',
                    to='organisation.tender',
                )),
            ],
        ),
        migrations.CreateModel(
            name='InvestorApplicationDraftDocument',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('title', models.CharField(max_length=200)),
                ('category', models.CharField(max_length=100)),
                ('original_filename', models.CharField(blank=True, max_length=255)),
                ('file', models.FileField(upload_to='investor/application-drafts/')),
                ('uploaded_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('draft', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='documents',
                    to='investor.investorapplicationdraft',
                )),
            ],
        ),
        migrations.AddConstraint(
            model_name='investorapplicationdraft',
            constraint=models.UniqueConstraint(
                fields=('investor', 'tender'),
                name='unique_investor_tender_application_draft',
            ),
        ),
        migrations.AddConstraint(
            model_name='investorapplicationdraftdocument',
            constraint=models.UniqueConstraint(
                fields=('draft', 'category'),
                name='unique_application_draft_document_category',
            ),
        ),
    ]
