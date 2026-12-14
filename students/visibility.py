"""مين يشوف أي طالب:
- مدير النظام: كل الطلاب.
- المدير (صلاحية «متابعة كل بيانات الفرع» على الفرع): كل طلاب الفرع.
- الموظف العادي: الطلاب اللي ضافهم هو بس.
وفي كل الحالات لازم يكون عنده الصلاحية المطلوبة (عرض/تعديل/...) على فرع الطالب."""
from django.db.models import Q

from accounts.mixins import filter_by_branch

MANAGER_PERM = 'view_branch_dashboard'


def visible_students(user, qs, perm='view_student', branch_path='branch'):
    qs = filter_by_branch(qs, user, branch_path, perm=perm)
    if user.is_executive():
        return qs
    prefix = branch_path.rsplit('branch', 1)[0]  # 'branch' -> ''، 'student__branch' -> 'student__'
    managed = [b.pk for b in user.get_branches_for_perm(MANAGER_PERM)]
    return qs.filter(Q(**{f'{branch_path}__in': managed}) | Q(**{f'{prefix}created_by': user}))


def can_see_student(user, student, perm='view_student'):
    from .models import Student
    return visible_students(user, Student.objects.filter(pk=student.pk), perm).exists()
