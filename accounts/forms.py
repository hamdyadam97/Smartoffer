from django import forms
from django.contrib.auth.forms import ReadOnlyPasswordHashField
from .models import Person, BranchAccess, Role, EmployeeRole, EmployeePerformance, Permission


NAME_FIELDS = ('first_name', 'second_name', 'third_name', 'forth_name')


def split_full_name(full_name):
    """«أحمد محمد علي العريني» -> (أحمد، محمد، علي، العريني). الأول والأخير دايماً في الأول والرابع."""
    parts = full_name.split()
    if len(parts) <= 1:
        return (parts[0] if parts else '', '', '', '')
    if len(parts) == 2:
        return parts[0], '', '', parts[1]
    if len(parts) == 3:
        return parts[0], parts[1], '', parts[2]
    return parts[0], parts[1], ' '.join(parts[2:-1]), parts[-1]


class FullNameMixin(forms.Form):
    """الموظف ليه خانة اسم واحدة (الاسم بالكامل)، وبتتقسم لوحدها على خانات الاسم في قاعدة البيانات."""
    field_order = ['full_name', 'email']
    full_name = forms.CharField(
        label='الاسم بالكامل', max_length=400,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )

    def _set_full_name_initial(self):
        if self.instance.pk:
            self.fields['full_name'].initial = self.instance.get_full_name()

    def clean_full_name(self):
        name = ' '.join(self.cleaned_data['full_name'].split())
        if not name:
            raise forms.ValidationError('اكتب اسم الموظف.')
        return name

    def _apply_full_name(self, person):
        for field, value in zip(NAME_FIELDS, split_full_name(self.cleaned_data['full_name'])):
            setattr(person, field, value)


class PersonRoleMixin(forms.Form):
    """الدور بيتحدد مع الموظف نفسه: بيتطبق على فرعه الرئيسي، أو على كل الفروع (مدير النظام بس يقدر يختار كده).
    مفيش صفحة منفصلة لأدوار الموظفين."""
    role = forms.ModelChoiceField(
        queryset=Role.objects.order_by('name'),
        required=False,
        label='الدور',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    all_branches = forms.BooleanField(
        required=False,
        label='الدور على كل الفروع (مو الفرع الرئيسي بس)',
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )

    def _limit_role_fields(self, user):
        if user is not None and not user.is_executive():
            del self.fields['all_branches']

    def _set_role_initial(self):
        person = self.instance
        if not person.pk:
            return
        roles = person.employee_roles
        # موظف عام (من غير فرع رئيسي): أي دور عليه
        current = roles.filter(branch_id=person.branch_id).first() if person.branch_id else roles.first()
        if current:
            self.fields['role'].initial = current.role_id
            if 'all_branches' in self.fields:
                self.fields['all_branches'].initial = person.has_role_on_all_branches(current.role)

    def save_role(self, person):
        from core.models import Branch
        role = self.cleaned_data.get('role')
        if not role:
            return
        if not person.branch_id and not self.cleaned_data.get('all_branches'):
            return
        if 'all_branches' in self.fields:
            # مدير النظام: اللي في الفورم هو الدور كله، فبنشيل أي أدوار قديمة على فروع تانية
            person.employee_roles.exclude(role=role).delete()
            if self.cleaned_data.get('all_branches'):
                for branch in Branch.objects.all():
                    EmployeeRole.objects.get_or_create(person=person, role=role, branch=branch)
            else:
                person.employee_roles.exclude(branch_id=person.branch_id).delete()
                EmployeeRole.objects.get_or_create(person=person, role=role, branch_id=person.branch_id)
        else:
            # مدير الفرع بيغير الدور على فرعه بس
            person.employee_roles.filter(branch_id=person.branch_id).exclude(role=role).delete()
            EmployeeRole.objects.get_or_create(person=person, role=role, branch_id=person.branch_id)

    def clean(self):
        cleaned_data = super().clean()
        # الموظف العام (على كل الفروع) ما يحتاج فرع رئيسي
        if cleaned_data.get('role') and not cleaned_data.get('branch') and not cleaned_data.get('all_branches'):
            self.add_error('branch', 'اختر الفرع الرئيسي، أو حدد «على كل الفروع» إذا كان الموظف عام لكل الفروع.')
        return cleaned_data


class PersonCreationForm(FullNameMixin, PersonRoleMixin, forms.ModelForm):
    password1 = forms.CharField(
        label='كلمة المرور',
        widget=forms.PasswordInput(attrs={'class': 'form-control'})
    )
    password2 = forms.CharField(
        label='تأكيد كلمة المرور',
        widget=forms.PasswordInput(attrs={'class': 'form-control'})
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        from core.models import Branch
        if user is not None:
            if user.is_executive():
                self.fields['branch'].queryset = Branch.objects.all().order_by('code', 'name')
            else:
                allowed = user.get_branches_for_perm('add_person')
                allowed_ids = [b.pk for b in allowed]
                self.fields['branch'].queryset = Branch.objects.filter(pk__in=allowed_ids).order_by('code', 'name')
                # مدير النظام بس هو اللي يقدر يعمل مدير نظام
                del self.fields['is_superuser']
        else:
            self.fields['branch'].queryset = Branch.objects.all().order_by('code', 'name')
        self._limit_role_fields(user)

    class Meta:
        model = Person
        fields = [
            'email',
            'mobile', 'phone', 'address', 'photo', 'branch',
            'is_active', 'is_superuser', 'options'
        ]
        widgets = {
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'mobile': forms.TextInput(attrs={'class': 'form-control'}),
            'phone': forms.TextInput(attrs={'class': 'form-control'}),
            'address': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'branch': forms.Select(attrs={'class': 'form-select'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'is_superuser': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'options': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
        }

    def clean_password2(self):
        password1 = self.cleaned_data.get('password1')
        password2 = self.cleaned_data.get('password2')
        if password1 and password2 and password1 != password2:
            raise forms.ValidationError('كلمتا المرور غير متطابقتين')
        return password2

    def save(self, commit=True):
        person = super().save(commit=False)
        self._apply_full_name(person)
        person.set_password(self.cleaned_data['password1'])
        if commit:
            person.save()
            self.save_role(person)
        return person


class PersonChangeForm(FullNameMixin, PersonRoleMixin, forms.ModelForm):
    password1 = forms.CharField(
        label='كلمة المرور',
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
        required=False
    )
    password2 = forms.CharField(
        label='تأكيد كلمة المرور',
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
        required=False
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        from core.models import Branch
        if user is not None:
            if user.is_executive():
                self.fields['branch'].queryset = Branch.objects.all().order_by('code', 'name')
            else:
                allowed = user.get_branches_for_perm('change_person')
                allowed_ids = [b.pk for b in allowed]
                self.fields['branch'].queryset = Branch.objects.filter(pk__in=allowed_ids).order_by('code', 'name')
                # مدير النظام بس هو اللي يقدر يعمل مدير نظام أو يشيلها
                del self.fields['is_superuser']
        else:
            self.fields['branch'].queryset = Branch.objects.all().order_by('code', 'name')
        self._limit_role_fields(user)
        self._set_role_initial()
        self._set_full_name_initial()

    class Meta:
        model = Person
        fields = [
            'email',
            'mobile', 'phone', 'address', 'photo', 'branch',
            'is_active', 'is_superuser', 'options'
        ]
        widgets = {
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'mobile': forms.TextInput(attrs={'class': 'form-control'}),
            'phone': forms.TextInput(attrs={'class': 'form-control'}),
            'address': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'branch': forms.Select(attrs={'class': 'form-select'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'is_superuser': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'options': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
        }

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get('password1')
        password2 = cleaned_data.get('password2')
        if password1 or password2:
            if password1 != password2:
                self.add_error('password2', 'كلمتا المرور غير متطابقتين')
        return cleaned_data

    def save(self, commit=True):
        person = super().save(commit=False)
        self._apply_full_name(person)
        password1 = self.cleaned_data.get('password1')
        if password1:
            person.set_password(password1)
        if commit:
            person.save()
            self.save_role(person)
        return person


class BranchAccessForm(forms.ModelForm):
    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        from core.models import Branch
        if user is not None:
            if user.is_executive():
                self.fields['branch'].queryset = Branch.objects.all().order_by('code', 'name')
                self.fields['person'].queryset = Person.objects.filter(is_active=True).order_by('first_name', 'forth_name')
            else:
                perm = 'add_branchaccess' if not self.instance.pk else 'change_branchaccess'
                allowed = user.get_branches_for_perm(perm)
                allowed_ids = [b.pk for b in allowed]
                self.fields['branch'].queryset = Branch.objects.filter(pk__in=allowed_ids).order_by('code', 'name')
                self.fields['person'].queryset = Person.objects.filter(
                    is_active=True, branch__pk__in=allowed_ids
                ).order_by('first_name', 'forth_name')
        else:
            self.fields['branch'].queryset = Branch.objects.all().order_by('code', 'name')
            self.fields['person'].queryset = Person.objects.filter(is_active=True).order_by('first_name', 'forth_name')

    class Meta:
        model = BranchAccess
        fields = ['person', 'branch']
        widgets = {
            'person': forms.Select(attrs={'class': 'form-select'}),
            'branch': forms.Select(attrs={'class': 'form-select'}),
        }


class RoleForm(forms.ModelForm):
    class Meta:
        model = Role
        fields = ['name', 'description', 'permissions']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'مثال: مدير تنفيذي'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'permissions': forms.CheckboxSelectMultiple(),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['permissions'].queryset = Permission.objects.all().order_by('app_label', 'model_name', 'action')
        self.fields['permissions'].required = False


class EmployeeRoleForm(forms.ModelForm):
    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        from core.models import Branch
        if user is not None:
            if user.is_executive():
                self.fields['branch'].queryset = Branch.objects.all().order_by('code', 'name')
                self.fields['person'].queryset = Person.objects.filter(is_active=True).order_by('first_name', 'forth_name')
                self.fields['role'].queryset = Role.objects.all().order_by('name')
            else:
                perm = 'add_employeerole' if not self.instance.pk else 'change_employeerole'
                allowed = user.get_branches_for_perm(perm)
                allowed_ids = [b.pk for b in allowed]
                self.fields['branch'].queryset = Branch.objects.filter(pk__in=allowed_ids).order_by('code', 'name')
                self.fields['person'].queryset = Person.objects.filter(
                    is_active=True, branch__pk__in=allowed_ids
                ).order_by('first_name', 'forth_name')
                self.fields['role'].queryset = Role.objects.all().order_by('name')
        else:
            self.fields['branch'].queryset = Branch.objects.all().order_by('code', 'name')
            self.fields['person'].queryset = Person.objects.filter(is_active=True).order_by('first_name', 'forth_name')
            self.fields['role'].queryset = Role.objects.all().order_by('name')

    class Meta:
        model = EmployeeRole
        fields = ['person', 'role', 'branch']
        widgets = {
            'person': forms.Select(attrs={'class': 'form-select'}),
            'role': forms.Select(attrs={'class': 'form-select'}),
            'branch': forms.Select(attrs={'class': 'form-select'}),
        }


class EmployeePerformanceForm(forms.ModelForm):
    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        from core.models import Branch
        if user is not None:
            if user.is_executive():
                self.fields['branch'].queryset = Branch.objects.all().order_by('code', 'name')
                self.fields['person'].queryset = Person.objects.filter(is_active=True).order_by('first_name', 'forth_name')
            else:
                perm = 'add_employeeperformance' if not self.instance.pk else 'change_employeeperformance'
                allowed = user.get_branches_for_perm(perm)
                allowed_ids = [b.pk for b in allowed]
                self.fields['branch'].queryset = Branch.objects.filter(pk__in=allowed_ids).order_by('code', 'name')
                self.fields['person'].queryset = Person.objects.filter(
                    is_active=True, branch__pk__in=allowed_ids
                ).order_by('first_name', 'forth_name')
        else:
            self.fields['branch'].queryset = Branch.objects.all().order_by('code', 'name')
            self.fields['person'].queryset = Person.objects.filter(is_active=True).order_by('first_name', 'forth_name')

    class Meta:
        model = EmployeePerformance
        fields = [
            'person', 'branch', 'period_month', 'period_year',
            'offers_sent', 'offers_opened', 'offers_interacted', 'subscriptions'
        ]
        widgets = {
            'person': forms.Select(attrs={'class': 'form-select'}),
            'branch': forms.Select(attrs={'class': 'form-select'}),
            'period_month': forms.NumberInput(attrs={'class': 'form-control'}),
            'period_year': forms.NumberInput(attrs={'class': 'form-control'}),
            'offers_sent': forms.NumberInput(attrs={'class': 'form-control'}),
            'offers_opened': forms.NumberInput(attrs={'class': 'form-control'}),
            'offers_interacted': forms.NumberInput(attrs={'class': 'form-control'}),
            'subscriptions': forms.NumberInput(attrs={'class': 'form-control'}),
        }


class PermissionForm(forms.ModelForm):
    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)

    class Meta:
        model = Permission
        fields = ['codename', 'name', 'app_label', 'model_name', 'action']
        widgets = {
            'codename': forms.TextInput(attrs={'class': 'form-control'}),
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'app_label': forms.TextInput(attrs={'class': 'form-control'}),
            'model_name': forms.TextInput(attrs={'class': 'form-control'}),
            'action': forms.Select(attrs={'class': 'form-select'}),
        }
