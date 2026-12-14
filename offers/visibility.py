"""مين يشوف أي عرض:
- مدير النظام: كل العروض.
- المدير (صلاحية «متابعة كل بيانات الفرع» على الفرع): كل عروض الفرع.
- الموظف العادي: العروض اللي سواها هو بس.
وفي كل الحالات لازم يكون عنده الصلاحية المطلوبة على فرع العرض."""
from django.db.models import Q

from accounts.mixins import filter_by_branch

MANAGER_PERM = 'view_branch_dashboard'


def visible_offers(user, qs=None, perm='view_studentoffer', prefix=''):
    """prefix: '' للعروض نفسها، و'offer__' للمستلمين والملاحظات."""
    if qs is None:
        from .models import StudentOffer
        qs = StudentOffer.objects.all()
    qs = filter_by_branch(qs, user, f'{prefix}branch', perm=perm)
    if user.is_executive():
        return qs
    managed = [b.pk for b in user.get_branches_for_perm(MANAGER_PERM)]
    return qs.filter(Q(**{f'{prefix}branch_id__in': managed}) | Q(**{f'{prefix}created_by': user}))


class OwnOffersMixin:
    """الموظف العادي يفتح عروضه بس (غيرها يطلع 404)، والمدير يفتح عروض فرعه."""
    offer_prefix = ''

    def get_queryset(self):
        return visible_offers(self.request.user, super().get_queryset(), perm=self.required_perm,
                              prefix=self.offer_prefix)
