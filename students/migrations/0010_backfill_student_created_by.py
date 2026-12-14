"""صاحب الطلاب الموجودين: اللي أصدر لهم مشهد، أو اللي المشهد جه من رابطه، أو اللي أرسل لهم أول عرض.
الطالب اللي ما نعرف صاحبه يبقى بدون صاحب: يشوفه المدير ومدير النظام بس."""
from django.db import migrations


def backfill(apps, schema_editor):
    Student = apps.get_model('students', 'Student')
    Permit = apps.get_model('permits', 'Permit')
    OfferRecipient = apps.get_model('offers', 'OfferRecipient')

    owners = {}
    for student_id, issued_by, referral in (Permit.objects.order_by('created_at')
                                            .values_list('student_id', 'issued_by_id', 'referral_employee_id')):
        owner = issued_by or referral
        if owner and student_id not in owners:
            owners[student_id] = owner
    for student_id, creator in (OfferRecipient.objects.filter(student__isnull=False, offer__created_by__isnull=False)
                                .order_by('offer__created_at').values_list('student_id', 'offer__created_by_id')):
        owners.setdefault(student_id, creator)

    for student_id, owner in owners.items():
        Student.objects.filter(pk=student_id, created_by__isnull=True).update(created_by_id=owner)


class Migration(migrations.Migration):
    dependencies = [
        ('students', '0009_student_created_by'),
        ('permits', '0005_referralcode'),
        ('offers', '0013_remove_studentoffer_master'),
    ]

    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
