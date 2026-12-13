from django.test import TestCase
from django.urls import reverse

from accounts.models import EmployeeRole, Permission, Person, Role
from core.models import Branch, Company


class GeneralEmployeeTests(TestCase):
    """موظف عام: من غير فرع رئيسي، ودوره على كل الفروع."""

    def setUp(self):
        self.company = Company.objects.create(name='Co')
        self.riyadh = Branch.objects.create(company=self.company, code=9, name='الفاو الرياض')
        self.qassim = Branch.objects.create(company=self.company, code=13, name='الفاو القصيم')
        self.role = Role.objects.create(name='موظف')
        perm = Permission.objects.filter(codename='add_studentoffer').first() or Permission.objects.create(
            codename='add_studentoffer', name='add', app_label='offers', model_name='studentoffer', action='add')
        self.role.permissions.add(perm)
        self.admin = Person.objects.create_user(email='admin@example.com', password='x', is_superuser=True)
        self.client.force_login(self.admin)

    def create(self, **extra):
        data = {'full_name': 'احمد عثمان', 'email': 'a.othman@example.com', 'role': self.role.pk,
                'password1': 'Strong-pass-123', 'password2': 'Strong-pass-123', 'is_active': 'on', **extra}
        return self.client.post(reverse('person-create-ajax'), data)

    def test_all_branches_without_main_branch(self):
        response = self.create(all_branches='on')
        self.assertTrue(response.json()['success'], response.content)
        person = Person.objects.get(email='a.othman@example.com')
        self.assertIsNone(person.branch)
        self.assertEqual(set(person.employee_roles.values_list('branch_id', flat=True)), {self.riyadh.pk, self.qassim.pk})
        self.assertEqual(set(person.get_branches_for_perm('add_studentoffer')), {self.riyadh, self.qassim})
        self.assertTrue(person.has_perm('add_studentoffer', branch=self.riyadh))

    def test_role_without_branch_or_all_branches_is_refused(self):
        response = self.create()
        self.assertIn('branch', response.json()['errors'])
        self.assertFalse(Person.objects.filter(email='a.othman@example.com').exists())

    def test_move_qassim_employee_to_all_branches(self):
        person = Person.objects.create_user(email='p@example.com', password='x', first_name='احمد', branch=self.qassim)
        EmployeeRole.objects.create(person=person, role=self.role, branch=self.qassim)
        response = self.client.post(reverse('person-update-ajax', args=[person.pk]), {
            'full_name': 'احمد عثمان', 'email': person.email, 'branch': '', 'role': self.role.pk,
            'all_branches': 'on', 'is_active': 'on'})
        self.assertTrue(response.json()['success'], response.content)
        person.refresh_from_db()
        self.assertIsNone(person.branch)
        self.assertTrue(person.has_perm('add_studentoffer', branch=self.riyadh))
        # فتح التعديل تاني: الدور و«كل الفروع» متعلمين
        from accounts.forms import PersonChangeForm
        form = PersonChangeForm(instance=person, user=self.admin)
        self.assertEqual((form.fields['role'].initial, form.fields['all_branches'].initial), (self.role.pk, True))
        self.assertContains(self.client.get(reverse('person-list')), 'كل الفروع')

    def test_new_branch_goes_to_general_employees_only(self):
        self.create(all_branches='on')
        general = Person.objects.get(email='a.othman@example.com')
        local = Person.objects.create_user(email='l@example.com', password='x', branch=self.riyadh)
        EmployeeRole.objects.create(person=local, role=self.role, branch=self.riyadh)

        tabuk = Branch.objects.create(company=self.company, code=50, name='تبوك')
        self.assertTrue(general.has_perm('add_studentoffer', branch=tabuk))
        self.assertFalse(local.has_perm('add_studentoffer', branch=tabuk))
