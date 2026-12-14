"""فلاتر صفحة العروض + تصدير العروض PDF.

الموظف العادي يصدّر عروضه هو بس، والمدير (صلاحية «متابعة كل بيانات الفرع») يصدّر عروض فرعه، ومدير النظام الكل."""
from datetime import date

from django.conf import settings
from django.db.models import Prefetch, Q
from django.template.loader import render_to_string
from django.utils import timezone

from accounts.mixins import filter_by_branch
from .models import OfferRecipient, StudentOffer

MANAGER_PERM = 'view_branch_dashboard'
MAX_ROWS = 3000


def _date(value):
    try:
        return date.fromisoformat(str(value or '').strip())
    except ValueError:
        return None


def read_filters(params):
    return {
        'q': (params.get('q') or '').strip(),
        'date_from': _date(params.get('date_from')),
        'date_to': _date(params.get('date_to')),
        'status': params.get('status') or '',
        'branch': params.get('branch') if str(params.get('branch') or '').isdigit() else '',
    }


def apply_filters(qs, f):
    if f['q']:
        q = f['q']
        matched = qs.filter(
            Q(title__icontains=q) | Q(content__icontains=q) | Q(branch__name__icontains=q)
            | Q(course__name__icontains=q) | Q(recipients__contact_name__icontains=q)
            | Q(recipients__contact_phone__icontains=q)
            | Q(recipients__student__contact__first_name__icontains=q)
            | Q(recipients__student__contact__forth_name__icontains=q)
            | Q(recipients__student__contact__mobile__icontains=q)
        ).values('pk')
        qs = qs.filter(pk__in=matched)  # بدون تكرار العرض لو أكثر من مستلم طابق البحث
    if f['date_from']:
        qs = qs.filter(created_at__date__gte=f['date_from'])
    if f['date_to']:
        qs = qs.filter(created_at__date__lte=f['date_to'])
    if f['status']:
        qs = qs.filter(status=f['status'])
    if f['branch']:
        qs = qs.filter(branch_id=f['branch'])
    return qs


def exportable_offers(user):
    qs = filter_by_branch(StudentOffer.objects.all(), user, 'branch', perm='view_studentoffer')
    if user.is_executive():
        return qs
    managed = [b.pk for b in user.get_branches_for_perm(MANAGER_PERM)]
    return qs.filter(Q(branch_id__in=managed) | Q(created_by=user))


def recipients_text(offer):
    people = []
    for r in offer.recipients.all():
        name = r.student.contact.get_full_name() if r.student_id else (r.contact_name or '-')
        phone = (r.student.contact.mobile if r.student_id else r.contact_phone) or ''
        people.append((name, phone, r.get_status_display()))
    return people


def describe(f, branch_name=''):
    parts = []
    if f['date_from'] or f['date_to']:
        parts.append(f"الفترة: من {f['date_from'] or 'البداية'} إلى {f['date_to'] or 'اليوم'}")
    if f['q']:
        parts.append(f"بحث: {f['q']}")
    if f['status']:
        parts.append(f"الحالة: {f['status']}")
    if branch_name:
        parts.append(f'الفرع: {branch_name}')
    return parts or ['كل العروض']


def build_pdf(user, f):
    from weasyprint import HTML
    from core.models import Branch
    from permits.services import _font_face_css

    offers = (apply_filters(exportable_offers(user), f)
              .select_related('branch__company', 'course', 'created_by')
              .prefetch_related(Prefetch('recipients',
                                         queryset=OfferRecipient.objects.select_related('student__contact')))
              .order_by('-created_at'))
    total = offers.count()
    rows = [(o, recipients_text(o)) for o in offers[:MAX_ROWS]]
    branch_name = Branch.objects.filter(pk=f['branch']).values_list('name', flat=True).first() if f['branch'] else ''
    font_css, font_stack = _font_face_css('cairo')
    html = render_to_string('offers/offers_pdf.html', {
        'rows': rows, 'total': total, 'truncated': total > MAX_ROWS, 'max_rows': MAX_ROWS,
        'recipients_count': sum(len(r) for _, r in rows),
        'filters': describe(f, branch_name), 'user': user, 'now': timezone.localtime(),
        'scope': 'كل العروض' if user.is_executive() else (
            'عروض الفروع اللي تديرها وعروضك' if user.get_branches_for_perm(MANAGER_PERM) else 'عروضك'),
        'font_css': font_css, 'font_stack': font_stack,
    })
    return HTML(string=html, base_url=str(settings.BASE_DIR)).write_pdf()
