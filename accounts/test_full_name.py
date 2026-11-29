from django.test import TestCase
from django.urls import reverse

from accounts.forms import PersonChangeForm, split_full_name
from accounts.models import Person
from core.models import Branch, Company


class FullNameTests(TestCase):
    def setUp(self):
        self.admin = Person.objects.create_user(email='admin@example.com', password='x', is_superuser=True)
        self.branch = Branch.objects.create(company=Company.objects.create(name='Co'), code=1, name='الفرع')
        self.client.force_login(self.admin)

    def test_split(self):
        self.assertEqual(split_full_name('أحمد'), ('أحمد', '', '', ''))
        self.assertEqual(split_full_name('أحمد العريني'), ('أحمد', '', '', 'العريني'))
        self.assertEqual(split_full_name('أحمد محمد العريني'), ('أحمد', 'محمد', '', 'العريني'))
        self.assertEqual(split_full_name('أحمد محمد علي حسن العريني'), ('أحمد', 'محمد', 'علي حسن', 'العريني'))

    def test_create_from_modal_with_full_name(self):
        response = self.client.post(reverse('person-create-ajax'), {
            'full_name': '  أحمد   محمد علي العريني ', 'email': 'new@example.com', 'branch': self.branch.pk,
            'password1': 'Strong-pass-123', 'password2': 'Strong-pass-123', 'is_active': 'on'})
        self.assertTrue(response.json()['success'], response.content)
        person = Person.objects.get(email='new@example.com')
        self.assertEqual(person.get_full_name(), 'أحمد محمد علي العريني')
        self.assertEqual(person.get_short_name(), 'أحمد العريني')

    def test_name_required(self):
        response = self.client.post(reverse('person-create-ajax'), {
            'email': 'new@example.com', 'password1': 'Strong-pass-123', 'password2': 'Strong-pass-123'})
        self.assertIn('full_name', response.json()['errors'])

    def test_edit_shows_and_replaces_full_name(self):
        person = Person.objects.create_user(email='p@example.com', password='x', first_name='سارة',
                                            second_name='علي', forth_name='العنزي', branch=self.branch)
        self.assertEqual(PersonChangeForm(instance=person).fields['full_name'].initial, 'سارة علي العنزي')
        self.client.post(reverse('person-update-ajax', args=[person.pk]), {
            'full_name': 'سارة العنزي', 'email': person.email, 'branch': self.branch.pk, 'is_active': 'on'})
        person.refresh_from_db()
        self.assertEqual((person.first_name, person.second_name, person.forth_name), ('سارة', '', 'العنزي'))

    def test_list_has_single_name_input(self):
        content = self.client.get(reverse('person-list')).content.decode()
        self.assertIn('name="full_name"', content)
        self.assertNotIn('name="second_name"', content)
        self.assertNotIn('اسم المستخدم', self.client.get(reverse('login')).content.decode())
