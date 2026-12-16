"""车间助手 - 表单定义"""
from django import forms
from .models import *


class UserForm(forms.ModelForm):
    password = forms.CharField(widget=forms.PasswordInput, required=False, label='密码')

    class Meta:
        model = User
        fields = ['username', 'password', 'first_name', 'last_name', 'email', 'role', 'user_group', 'phone', 'language', 'is_active']

    def save(self, commit=True):
        user = super().save(commit=False)
        if self.cleaned_data.get('password'):
            user.set_password(self.cleaned_data['password'])
        if commit:
            user.save()
        return user


class ProductionLineForm(forms.ModelForm):
    class Meta:
        model = ProductionLine
        fields = ['code', 'name', 'workshop', 'leader', 'members']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from .views import get_production_leaders
        self.fields['leader'].queryset = get_production_leaders()
        self.fields['leader'].required = False


class EquipmentForm(forms.ModelForm):
    class Meta:
        model = Equipment
        fields = ['code', 'name', 'production_line']


# ==================== 生产任务 ====================

class ProductionTaskForm(forms.ModelForm):
    class Meta:
        model = ProductionTask
        fields = ['date', 'workshop', 'production_line', 'product_name', 'planned_quantity', 'assigned_group', 'suggested_assignee', 'assigned_to']
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'planned_quantity': forms.NumberInput(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from .views import get_production_leaders
        self.fields['assigned_to'].queryset = get_production_leaders()
        self.fields['assigned_to'].required = False
        self.fields['assigned_group'].required = False
        self.fields['suggested_assignee'].queryset = User.objects.filter(is_active=True)
        self.fields['suggested_assignee'].required = False


class ProductionTaskFeedbackForm(forms.ModelForm):
    class Meta:
        model = ProductionTask
        fields = ['actual_quantity', 'actual_product_name', 'actual_production_line']
        widgets = {
            'actual_quantity': forms.NumberInput(attrs={'class': 'form-control'}),
        }


# ==================== 保养任务 ====================

class MaintenanceTemplateForm(forms.ModelForm):
    class Meta:
        model = MaintenanceTemplate
        fields = ['workshop', 'production_line', 'equipment', 'start_date', 'end_date',
                  'frequency', 'assigned_group', 'suggested_assignee', 'assigned_to']
        widgets = {
            'start_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'end_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['end_date'].required = False
        from .views import get_maintenance_engineers
        self.fields['assigned_to'].queryset = get_maintenance_engineers()
        self.fields['assigned_to'].required = False
        self.fields['assigned_group'].required = False
        self.fields['suggested_assignee'].queryset = User.objects.filter(is_active=True)
        self.fields['suggested_assignee'].required = False


class MaintenanceChecklistItemForm(forms.ModelForm):
    class Meta:
        model = MaintenanceChecklistItem
        fields = ['content', 'standard', 'sort_order']


class MaintenanceTaskFeedbackForm(forms.Form):
    """保养任务反馈"""
    anomaly_notes = forms.CharField(widget=forms.Textarea(attrs={'rows': 3, 'class': 'form-control'}), required=False, label='异常备注')


# ==================== 点检任务 ====================

class InspectionTemplateForm(forms.ModelForm):
    class Meta:
        model = InspectionTemplate
        fields = ['workshop', 'production_line', 'equipment', 'start_date', 'end_date',
                  'frequency', 'execution_time', 'assigned_group', 'suggested_assignee', 'assigned_to']
        widgets = {
            'execution_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
            'start_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'end_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['end_date'].required = False
        from .views import get_production_leaders
        self.fields['assigned_to'].queryset = get_production_leaders()
        self.fields['assigned_to'].required = False
        self.fields['assigned_group'].required = False
        self.fields['suggested_assignee'].queryset = User.objects.filter(is_active=True)
        self.fields['suggested_assignee'].required = False


class InspectionChecklistItemForm(forms.ModelForm):
    class Meta:
        model = InspectionChecklistItem
        fields = ['content', 'standard', 'sort_order']


class InspectionResultForm(forms.ModelForm):
    class Meta:
        model = InspectionResult
        fields = ['result', 'remark']


# ==================== 维修任务 ====================

class RepairTaskForm(forms.ModelForm):
    class Meta:
        model = RepairTask
        fields = ['date', 'workshop', 'production_line', 'equipment', 'fault_description',
                  'possible_cause', 'contact_name', 'contact_phone', 'assigned_group',
                  'suggested_assignee', 'assigned_to']
        widgets = {
            'date': forms.DateTimeInput(attrs={'type': 'datetime-local', 'class': 'form-control'}),
            'fault_description': forms.Textarea(attrs={'rows': 3, 'class': 'form-control'}),
            'possible_cause': forms.Textarea(attrs={'rows': 2, 'class': 'form-control'}),
        }


class RepairFinishForm(forms.Form):
    solution = forms.CharField(widget=forms.Textarea(attrs={'rows': 3, 'class': 'form-control'}), label='解决方案')
    consumed_parts = forms.CharField(widget=forms.Textarea(attrs={'rows': 2, 'class': 'form-control'}), label='消耗备件')


class RepairEngineerFeedbackForm(forms.ModelForm):
    class Meta:
        model = RepairTask
        fields = ['estimated_duration', 'needs_spare_parts', 'spare_parts_detail']
        widgets = {
            'spare_parts_detail': forms.Textarea(attrs={'rows': 2, 'class': 'form-control'}),
        }


class RepairAcceptanceForm(forms.Form):
    acceptance_result = forms.ChoiceField(choices=[('passed', '验收通过'), ('failed', '返修')], label='验收结果')
    service_score = forms.IntegerField(min_value=0, max_value=5, label='服务评分(0-5)')


# ==================== 5S任务 ====================

class FivesTemplateForm(forms.ModelForm):
    class Meta:
        model = FivesTemplate
        fields = ['workshop', 'production_line', 'start_date', 'end_date',
                  'frequency', 'execution_time', 'assigned_group', 'suggested_assignee', 'assigned_to']
        widgets = {
            'start_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'end_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'execution_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['end_date'].required = False
        from .views import get_production_leaders
        self.fields['assigned_to'].queryset = get_production_leaders()
        self.fields['assigned_to'].required = False
        self.fields['assigned_group'].required = False
        self.fields['suggested_assignee'].queryset = User.objects.filter(is_active=True)
        self.fields['suggested_assignee'].required = False


class FivesChecklistItemForm(forms.ModelForm):
    class Meta:
        model = FivesChecklistItem
        fields = ['content', 'standard', 'sort_order']


class FivesResultForm(forms.ModelForm):
    class Meta:
        model = FivesResult
        fields = ['result', 'remark']


# ==================== 红牌任务 ====================

class RedCardTaskForm(forms.ModelForm):
    class Meta:
        model = RedCardTask
        fields = ['date', 'workshop', 'production_line', 'problem_description', 'assigned_group', 'suggested_assignee']
        widgets = {
            'date': forms.DateTimeInput(attrs={'type': 'datetime-local', 'class': 'form-control'}),
            'problem_description': forms.Textarea(attrs={'rows': 3, 'class': 'form-control'}),
        }


class RedCardResolveForm(forms.ModelForm):
    class Meta:
        model = RedCardTask
        fields = ['resolution_detail']


# ==================== Excel上传 ====================

class ExcelUploadForm(forms.Form):
    file = forms.FileField(label='上传Excel文件')
