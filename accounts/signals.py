"""الموظف العام (دوره على كل الفروع) ياخذ أي فرع جديد يتضاف تلقائياً."""
from django.db.models import Count
from django.db.models.signals import post_save
from django.dispatch import receiver

from core.models import Branch

from .models import EmployeeRole


@receiver(post_save, sender=Branch, dispatch_uid='accounts_all_branch_roles_on_new_branch')
def give_new_branch_to_all_branch_roles(sender, instance, created, raw=False, **kwargs):
    if not created or raw:
        return
    others = Branch.objects.exclude(pk=instance.pk).count()
    if not others:
        return
    full = (EmployeeRole.objects.exclude(branch=instance).values('person_id', 'role_id')
            .annotate(n=Count('branch', distinct=True)).filter(n__gte=others))
    EmployeeRole.objects.bulk_create(
        [EmployeeRole(person_id=row['person_id'], role_id=row['role_id'], branch=instance) for row in full],
        ignore_conflicts=True)
