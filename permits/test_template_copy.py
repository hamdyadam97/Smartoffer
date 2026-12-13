from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
import tempfile

from accounts.models import Person
from core.models import Branch, Company
from permits.models import PermitTemplate


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class TemplateCopyTests(TestCase):
    def setUp(self):
        company = Company.objects.create(name='Co')
        self.a = Branch.objects.create(company=company, code=1, name='الأهلي عرعر')
        self.b = Branch.objects.create(company=company, code=3, name='الأهلي سكاكا')
        self.c = Branch.objects.create(company=company, code=7, name='الأهلي القريات')
        self.source = PermitTemplate.objects.create(
            branch=self.a, institute_name='معهد الأهلي عرعر', city='عرعر', registration_officer='أحمد',
            header_content='<h1>رأس</h1>', body_content='<p>محتوى</p>', custom_css='p{}', font_family='amiri',
            orientation='landscape', background_image=SimpleUploadedFile('bg.png', b'png', 'image/png'))
        self.existing = PermitTemplate.objects.create(branch=self.c, institute_name='معهد القريات', city='القريات',
                                                      body_content='قديم')
        self.admin = Person.objects.create_user(email='admin@example.com', password='x', is_superuser=True)
        self.url = reverse('permittemplate-copy', args=[self.source.pk])

    def test_copy_design_keeps_branch_identity(self):
        self.client.force_login(self.admin)
        response = self.client.get(self.url)
        self.assertContains(response, 'الأهلي سكاكا')
        self.assertContains(response, 'عنده قالب وراح يتغير')
        self.assertNotContains(response, f'value="{self.a.pk}"')  # الفرع نفسه مش في القايمة

        response = self.client.post(self.url, {'branches': [self.b.pk, self.c.pk]}, follow=True)
        self.assertContains(response, '1 فرع جديد')
        new = PermitTemplate.objects.get(branch=self.b)
        self.assertEqual((new.header_content, new.body_content, new.custom_css, new.font_family, new.orientation),
                         ('<h1>رأس</h1>', '<p>محتوى</p>', 'p{}', 'amiri', 'landscape'))
        self.assertEqual(new.background_image.name, self.source.background_image.name)
        self.assertEqual((new.institute_name, new.city), ('', ''))

        self.existing.refresh_from_db()
        self.assertEqual(self.existing.body_content, '<p>محتوى</p>')
        self.assertEqual((self.existing.institute_name, self.existing.city), ('معهد القريات', 'القريات'))
        self.source.refresh_from_db()
        self.assertEqual(self.source.institute_name, 'معهد الأهلي عرعر')

    def test_copy_identity_option(self):
        self.client.force_login(self.admin)
        self.client.post(self.url, {'branches': [self.b.pk], 'copy_identity': 'on'})
        new = PermitTemplate.objects.get(branch=self.b)
        self.assertEqual((new.institute_name, new.city, new.registration_officer), ('معهد الأهلي عرعر', 'عرعر', 'أحمد'))

    def test_no_branch_selected(self):
        self.client.force_login(self.admin)
        self.assertContains(self.client.post(self.url, {}), 'اختر فرع واحد على الأقل')
        self.assertFalse(PermitTemplate.objects.filter(branch=self.b).exists())

    def test_executive_only(self):
        employee = Person.objects.create_user(email='e@example.com', password='x', branch=self.a)
        self.client.force_login(employee)
        self.assertEqual(self.client.post(self.url, {'branches': [self.b.pk]}).status_code, 403)
        self.assertFalse(PermitTemplate.objects.filter(branch=self.b).exists())

    def test_list_has_copy_button(self):
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse('permittemplate-list')), self.url)
