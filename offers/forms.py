from django import forms
from django.db.models import Q
from .models import StudentOffer, OfferRecipient, OfferNote
from .visibility import visible_offers


def _students(user, qs, perm, branch_ids):
    """طلاب الموظف بس (والمدير طلاب فرعه) في الفروع المسموحة."""
    from students.visibility import visible_students
    return visible_students(user, qs.filter(branch__in=branch_ids), perm='view_student')


class StudentOfferForm(forms.ModelForm):
    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            perm = 'change_studentoffer' if self.instance and self.instance.pk else 'add_studentoffer'
            branch_ids = [b.pk for b in user.get_branches_for_perm(perm)]
            self.fields['branch'].queryset = self.fields['branch'].queryset.filter(pk__in=branch_ids)
            # تخصصات الفروع المسموحة + المتاحة لكل الفروع
            self.fields['course'].queryset = self.fields['course'].queryset.filter(
                Q(branch__in=branch_ids) | Q(branch__isnull=True)
            )
        self.fields['course'].label_from_instance = lambda obj: obj.get_display_name()

    def clean(self):
        cleaned_data = super().clean()
        branch = cleaned_data.get('branch')
        course = cleaned_data.get('course')
        if course and branch and course.branch_id not in (None, branch.pk):
            self.add_error('course', 'هذا التخصص مو تابع للفرع المختار.')
        return cleaned_data

    class Meta:
        model = StudentOffer
        exclude = ['created_by', 'created_at', 'updated_at', 'sent_at', 'manual_course_name', 'manual_course_hours', 'manual_program_hours']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'content': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'branch': forms.Select(attrs={'class': 'form-select'}),
            'course': forms.Select(attrs={'class': 'form-select'}),
            'price': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'price_description': forms.TextInput(attrs={'class': 'form-control'}),
            'start_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'end_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'scheduled_at': forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
        }


class OfferRecipientForm(forms.ModelForm):
    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            perm = 'change_studentoffer' if self.instance and self.instance.pk else 'add_studentoffer'
            branch_ids = [b.pk for b in user.get_branches_for_perm(perm)]
            self.fields['offer'].queryset = visible_offers(user, self.fields['offer'].queryset, perm=perm)
            self.fields['student'].queryset = _students(user, self.fields['student'].queryset, perm, branch_ids)

    class Meta:
        model = OfferRecipient
        exclude = ['sent_at', 'opened_at', 'interacted_at']
        widgets = {
            'offer': forms.Select(attrs={'class': 'form-select'}),
            'student': forms.Select(attrs={'class': 'form-select'}),
            'channel': forms.Select(attrs={'class': 'form-select'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
        }


class OfferRecipientAddForm(forms.ModelForm):
    """Form to add a recipient directly from an offer detail page (offer is preset)."""

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            branch_ids = [b.pk for b in user.get_branches_for_perm('change_studentoffer')]
            self.fields['student'].queryset = _students(user, self.fields['student'].queryset,
                                                        'change_studentoffer', branch_ids)

    class Meta:
        model = OfferRecipient
        exclude = ['offer', 'sent_at', 'opened_at', 'interacted_at']
        widgets = {
            'student': forms.Select(attrs={'class': 'form-select'}),
            'contact_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'اسم المستلم'}),
            'contact_phone': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'مثال: 966501234567'}),
            'contact_email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'email@example.com'}),
            'channel': forms.Select(attrs={'class': 'form-select'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
        }

    def clean(self):
        cleaned_data = super().clean()
        student = cleaned_data.get('student')
        contact_phone = cleaned_data.get('contact_phone')
        contact_name = cleaned_data.get('contact_name')
        if not student and not contact_phone and not contact_name:
            raise forms.ValidationError('يجب اختيار طالب مسجل أو إدخال بيانات المستلم (اسم + جوال).')
        return cleaned_data


class QuickOfferForm(forms.Form):
    """Form to quickly create an offer + recipient in one step."""
    # Offer fields
    content = forms.CharField(label=' البيان ووصف العرض ', widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3}))
    branch = forms.ModelChoiceField(queryset=None, label='الفرع', widget=forms.Select(attrs={'class': 'form-select'}))
    course = forms.ModelChoiceField(queryset=None, label='التخصص (دبلوم / دورة)', widget=forms.Select(attrs={'class': 'form-select'}))
    price = forms.DecimalField(max_digits=10, decimal_places=2, initial=0, label='السعر', widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}))
    price_description = forms.CharField(max_length=255, required=False, label='وصف السعر', widget=forms.TextInput(attrs={'class': 'form-control'}))
    # Recipient fields
    contact_name = forms.CharField(max_length=255, label='اسم المشترك', widget=forms.TextInput(attrs={'class': 'form-control'}))
    contact_phone = forms.CharField(max_length=20, label='جوال المشترك', widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'مثال: 966501234567'}))
    contact_email = forms.EmailField(required=False, label='بريد المشترك', widget=forms.EmailInput(attrs={'class': 'form-control'}))
    channel = forms.ChoiceField(choices=OfferRecipient.CHANNEL_CHOICES, initial='whatsapp', label='قناة الإرسال', widget=forms.Select(attrs={'class': 'form-select'}))

    def __init__(self, *args, user=None, **kwargs):
        from core.models import Branch
        from courses.models import Course
        super().__init__(*args, **kwargs)
        if user is not None and not user.is_executive():
            branch_ids = [b.pk for b in user.get_branches_for_perm('add_studentoffer')]
            self.fields['branch'].queryset = Branch.objects.filter(pk__in=branch_ids)
            self.fields['course'].queryset = Course.objects.filter(Q(branch__in=branch_ids) | Q(branch__isnull=True))
        else:
            self.fields['branch'].queryset = Branch.objects.all()
            self.fields['course'].queryset = Course.objects.all()
        self.fields['course'].label_from_instance = lambda obj: obj.get_display_name()

    def clean(self):
        cleaned_data = super().clean()
        branch = cleaned_data.get('branch')
        course = cleaned_data.get('course')
        if course and branch and course.branch_id not in (None, branch.pk):
            self.add_error('course', 'هذا التخصص مو تابع للفرع المختار.')
        return cleaned_data


class OfferNoteForm(forms.ModelForm):
    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            perm = 'change_offernote' if self.instance and self.instance.pk else 'add_offernote'
            branch_ids = [b.pk for b in user.get_branches_for_perm(perm)]
            self.fields['offer'].queryset = visible_offers(user, self.fields['offer'].queryset, perm=perm)

    class Meta:
        model = OfferNote
        exclude = ['person', 'created_at']
        widgets = {
            'offer': forms.Select(attrs={'class': 'form-select'}),
            'note_text': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }
