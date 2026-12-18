from django.db import migrations
from django.utils import timezone


def publish_previously_approved_tenders(apps, schema_editor):
    Tender = apps.get_model('organisation', 'Tender')
    database = schema_editor.connection.alias
    now = timezone.now()
    tenders = Tender.objects.using(database).filter(
        status='payment_approved',
        payment__status='approved',
    ).prefetch_related('status_history')
    for tender in tenders.iterator(chunk_size=500):
        latest_history = tender.status_history.order_by('-created_at', '-pk').first()
        if latest_history and latest_history.from_status == 'awaiting_publication_approval':
            continue
        Tender.objects.using(database).filter(pk=tender.pk).update(
            status='published',
            publication_date=now,
        )


class Migration(migrations.Migration):

    dependencies = [
        ('organisation', '0005_payment_method_and_approved_charge'),
    ]

    operations = [
        migrations.RunPython(publish_previously_approved_tenders, migrations.RunPython.noop),
    ]
