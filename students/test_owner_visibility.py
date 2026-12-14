from django.test import TestCase
from django.urls import reverse

from accounts.models import EmployeeRole, Permission, Person, Role
from core.models import Branch, Company
from courses.models import Course
from offers.models import OfferRecipient, StudentOffer
from permits.models import Permit
from students.models import Contact, Student

PERMS = ['view_student', 'add_student', 'change_student', 'delete_student', 'add_permit', 'view_permit',
         'add_registration', 'view_registration']


def perm(codename):
    app, model = {'student': ('students', 'student'), 'permit': ('permits', 'permit'),
                  'registration': ('registrations', 'account'), 'branch_dashboard': ('core', 'branch')}[
        codename.split('_', 1)[1]]
    return Permission.objects.get_or_create(codename=codename, defaults={
        'name': codename, 'app_label': app, 'model_name': model, 'action': codename.split('_')[0]})[0]


class StudentOwnerVisibilityTests(TestCase):
    def setUp(self):
        self.branch = Branch.objects.create(company=Company.objects.create(name='Co'), code=9, name='الفاو الرياض')
        employee_role = Role.objects.create(name='موظف')
        employee_role.permissions.add(*[perm(p) for p in PERMS])
        manager_role = Role.objects.create(name='مدير فرع')
        manager_role.permissions.add(*[perm(p) for p in PERMS + ['view_branch_dashboard']])

        self.ali = self.person('ali@example.com', employee_role)
        self.sara = self.person('sara@example.com', employee_role)
        self.boss = self.person('boss@example.com', manager_role)
        self.ali_student = self.student('طالب علي', self.ali)
        self.sara_student = self.student('طالب سارة', self.sara)
        self.orphan = self.student('طالب قديم', None)

    def person(self, email, role):
        p = Person.objects.create_user(email=email, password='x', branch=self.branch)
        EmployeeRole.objects.create(person=p, role=role, branch=self.branch)
        return p

    def student(self, name, owner):
        first, last = name.split()
        return Student.objects.create(contact=Contact.objects.create(first_name=first, forth_name=last),
                                      branch=self.branch, created_by=owner)

    def listed(self, user):
        self.client.force_login(user)
        return set(self.client.get(reverse('student-list')).context['students'])

    def test_employee_sees_only_own_students(self):
        self.assertEqual(self.listed(self.ali), {self.ali_student})
        self.assertEqual(self.client.get(reverse('student-detail', args=[self.sara_student.slug])).status_code, 404)
        self.assertEqual(self.client.get(reverse('student-update', args=[self.sara_student.slug])).status_code, 404)
        self.assertEqual(self.client.post(reverse('student-delete', args=[self.sara_student.slug])).status_code, 404)
        self.assertTrue(Student.objects.filter(pk=self.sara_student.pk).exists())
        self.assertEqual(self.client.post(reverse('student-update-ajax', args=[self.sara_student.pk]), {}).status_code, 403)
        self.assertEqual(self.client.get(reverse('student-detail', args=[self.ali_student.slug])).status_code, 200)

    def test_manager_and_admin_see_all_branch_students(self):
        everyone = {self.ali_student, self.sara_student, self.orphan}
        self.assertEqual(self.listed(self.boss), everyone)
        admin = Person.objects.create_user(email='admin@example.com', password='x', is_superuser=True)
        self.assertEqual(self.listed(admin), everyone)

    def test_pickers_show_own_students_only(self):
        from permits.forms import PermitForm
        from registrations.forms import AccountForm
        self.assertEqual(set(PermitForm(user=self.ali).fields['student'].queryset), {self.ali_student})
        self.assertEqual(set(AccountForm(user=self.ali).fields['student'].queryset), {self.ali_student})

    def test_new_student_belongs_to_creator(self):
        self.client.force_login(self.ali)
        self.client.post(reverse('student-create-ajax'), {
            'first_name': 'محمد', 'forth_name': 'العنزي', 'mobile': '966500000001', 'branch': self.branch.pk,
            'level': 'مبتدئ', 'preferred_contact': 'whatsapp'})
        new = Student.objects.get(contact__first_name='محمد')
        self.assertEqual(new.created_by, self.ali)
        self.assertIn(new, self.listed(self.ali))
        self.assertNotIn(new, self.listed(self.sara))


class BackfillOwnerTests(TestCase):
    def test_backfill_from_permits_then_offers(self):
        from importlib import import_module
        from django.apps import apps
        backfill = import_module('students.migrations.0010_backfill_student_created_by').backfill
        branch = Branch.objects.create(company=Company.objects.create(name='Co'), code=1, name='ف')
        issuer = Person.objects.create_user(email='i@example.com', password='x')
        sender = Person.objects.create_user(email='s@example.com', password='x')
        course = Course.objects.create(name='c', branch=branch)

        def student(name):
            return Student.objects.create(contact=Contact.objects.create(first_name=name), branch=branch)

        by_permit, by_offer, unknown = student('a'), student('b'), student('c')
        Permit.objects.create(student=by_permit, branch=branch, course=course, issued_by=issuer)
        offer = StudentOffer.objects.create(title='t', content='x', branch=branch, created_by=sender)
        OfferRecipient.objects.create(offer=offer, student=by_offer)
        OfferRecipient.objects.create(offer=offer, student=by_permit)

        backfill(apps, None)
        for s in (by_permit, by_offer, unknown):
            s.refresh_from_db()
        self.assertEqual((by_permit.created_by, by_offer.created_by, unknown.created_by), (issuer, sender, None))
