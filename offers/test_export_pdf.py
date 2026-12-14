from datetime import datetime
from unittest import mock

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import EmployeeRole, Permission, Person, Role
from core.models import Branch, Company
from offers import export
from offers.models import OfferRecipient, StudentOffer
from students.models import Contact, Student


def perm(codename, model):
    return Permission.objects.get_or_create(codename=codename, defaults={
        'name': codename, 'app_label': 'x', 'model_name': model, 'action': codename.split('_')[0]})[0]


class OfferExportTests(TestCase):
    def setUp(self):
        self.branch = Branch.objects.create(company=Company.objects.create(name='Co'), code=9, name='الفاو الرياض')
        employee = Role.objects.create(name='موظف')
        employee.permissions.add(perm('view_studentoffer', 'studentoffer'))
        manager = Role.objects.create(name='مدير')
        manager.permissions.add(perm('view_studentoffer', 'studentoffer'), perm('view_branch_dashboard', 'branch'))
        self.ali = self.person('ali@example.com', employee)
        self.sara = self.person('sara@example.com', employee)
        self.boss = self.person('boss@example.com', manager)

        self.old = self.offer('دبلوم قديم', self.ali, '2026-01-10', 'مرسلة', 'خالد العنزي', '966500000001')
        self.new = self.offer('دبلوم موارد', self.ali, '2026-11-20', 'مسودة', 'نورة الشمري', '966500000002')
        self.saras = self.offer('عرض سارة', self.sara, '2026-11-21', 'مرسلة', 'فهد', '966500000003')

    def person(self, email, role):
        p = Person.objects.create_user(email=email, password='x', first_name=email.split('@')[0], branch=self.branch)
        EmployeeRole.objects.create(person=p, role=role, branch=self.branch)
        return p

    def offer(self, title, by, day, status, name, phone):
        o = StudentOffer.objects.create(title=title, content='x', branch=self.branch, created_by=by, status=status)
        StudentOffer.objects.filter(pk=o.pk).update(
            created_at=timezone.make_aware(datetime.fromisoformat(day + 'T12:00')))
        OfferRecipient.objects.create(offer=o, contact_name=name, contact_phone=phone, channel='whatsapp')
        return o

    def exported(self, user, **params):
        f = export.read_filters(params)
        return set(export.apply_filters(export.exportable_offers(user), f))

    def test_employee_exports_only_own_offers(self):
        self.assertEqual(self.exported(self.ali), {self.old, self.new})
        self.assertEqual(self.exported(self.boss), {self.old, self.new, self.saras})

    def test_filters(self):
        self.assertEqual(self.exported(self.ali, date_from='2026-11-01'), {self.new})
        self.assertEqual(self.exported(self.ali, date_to='2026-02-01'), {self.old})
        self.assertEqual(self.exported(self.ali, q='نورة'), {self.new})
        self.assertEqual(self.exported(self.ali, q='966500000001'), {self.old})
        self.assertEqual(self.exported(self.ali, status='مرسلة'), {self.old})
        self.assertEqual(self.exported(self.ali, date_from='bad'), {self.old, self.new})

    def test_pdf_download(self):
        self.client.force_login(self.ali)
        with mock.patch('weasyprint.HTML') as html:
            html.return_value.write_pdf.return_value = b'%PDF-1.7 test'
            response = self.client.get(reverse('studentoffer-export-pdf'), {'date_from': '2026-11-01'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertIn('attachment', response['Content-Disposition'])
        rendered = html.call_args.kwargs['string']
        self.assertIn('دبلوم موارد', rendered)
        self.assertIn('نورة الشمري', rendered)
        self.assertNotIn('دبلوم قديم', rendered)
        self.assertNotIn('عرض سارة', rendered)
        self.assertIn('عدد العروض: <b>1</b>', rendered)

    def test_pdf_needs_permission(self):
        self.client.force_login(Person.objects.create_user(email='x@example.com', password='x'))
        self.assertEqual(self.client.get(reverse('studentoffer-export-pdf')).status_code, 403)

    def test_list_page_shows_own_offers_only(self):
        self.client.force_login(self.ali)
        response = self.client.get(reverse('studentoffer-list'))
        self.assertEqual(set(response.context['offers']), {self.old, self.new})
        # عرض موظف ثاني: ما يفتح ولا ينعدل ولا ينحذف
        self.assertEqual(self.client.get(reverse('studentoffer-detail', args=[self.saras.slug])).status_code, 404)
        self.assertIn(self.client.post(reverse('studentoffer-delete', args=[self.saras.slug])).status_code, (403, 404))
        self.assertTrue(StudentOffer.objects.filter(pk=self.saras.pk).exists())
        self.assertEqual(self.client.get(reverse('studentoffer-detail', args=[self.new.slug])).status_code, 200)
        recipients = self.client.get(reverse('offerrecipient-list')).context['recipients']
        self.assertEqual({r.offer_id for r in recipients}, {self.old.pk, self.new.pk})

    def test_manager_list_shows_branch_offers(self):
        self.client.force_login(self.boss)
        response = self.client.get(reverse('studentoffer-list'))
        self.assertEqual(set(response.context['offers']), {self.old, self.new, self.saras})

    def test_list_page_filters_and_button(self):
        self.client.force_login(self.boss)
        response = self.client.get(reverse('studentoffer-list'), {'q': 'فهد'})
        self.assertEqual(list(response.context['offers']), [self.saras])
        self.assertContains(response, reverse('studentoffer-export-pdf'))
