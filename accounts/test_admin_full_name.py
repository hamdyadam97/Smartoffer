import tablib
from django.test import TestCase
from django.urls import reverse

from accounts.admin import PersonResource
from accounts.models import Person
from core.models import Branch, Company


class AdminFullNameTests(TestCase):
    def setUp(self):
        self.branch = Branch.objects.create(company=Company.objects.create(name='Co'), code=7, name='الفرع')
        self.admin = Person.objects.create_user(email='admin@example.com', password='x', is_superuser=True,
                                                is_staff=True)

    def import_rows(self, headers, rows):
        result = PersonResource().import_data(tablib.Dataset(*rows, headers=headers), dry_run=False)
        self.assertFalse(result.has_errors() or result.has_validation_errors(),
                         [e.error for row in result.row_errors() for e in row[1]])
        return result

    def test_import_with_full_name_column(self):
        self.import_rows(['email', 'full_name', 'branch', 'password'],
                         [('new@example.com', 'أحمد محمد علي العريني', 7, 'Smart@123')])
        person = Person.objects.get(email='new@example.com')
        self.assertEqual((person.first_name, person.second_name, person.third_name, person.forth_name),
                         ('أحمد', 'محمد', 'علي', 'العريني'))
        self.assertEqual(person.branch, self.branch)
        self.assertTrue(person.check_password('Smart@123'))

    def test_import_with_arabic_name_header(self):
        self.import_rows(['email', 'الاسم'], [('ar@example.com', 'سارة العنزي')])
        self.assertEqual(Person.objects.get(email='ar@example.com').get_full_name(), 'سارة العنزي')

    def test_export_has_single_name_column(self):
        Person.objects.create_user(email='p@example.com', password='x', first_name='سارة', forth_name='العنزي')
        data = PersonResource().export()
        self.assertIn('full_name', data.headers)
        self.assertNotIn('first_name', data.headers)
        self.assertIn('سارة العنزي', data.dict[[r['email'] for r in data.dict].index('p@example.com')]['full_name'])

    def test_admin_change_page_full_name(self):
        person = Person.objects.create_user(email='p@example.com', password='x', first_name='سارة',
                                            forth_name='العنزي')
        self.client.force_login(self.admin)
        url = reverse('admin:accounts_person_change', args=[person.pk])
        content = self.client.get(url).content.decode()
        self.assertIn('name="full_name"', content)
        self.assertNotIn('name="second_name"', content)
        self.assertIn('value="سارة العنزي"', content)
