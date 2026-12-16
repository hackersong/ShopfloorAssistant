"""车间助手 - 数据模型（完整版）"""
from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils import timezone
from django.core.files.storage import FileSystemStorage
import os

# 文件存储 - 保存到 media/uploads/
fs = FileSystemStorage(location='media/uploads')


class Department(models.Model):
    """部门：生产/设备/精益/EHS/质量"""
    name = models.CharField(max_length=50, unique=True, verbose_name='部门名称')
    code = models.CharField(max_length=20, unique=True, verbose_name='部门编码', default='')

    class Meta:
        verbose_name = '部门'
        verbose_name_plural = '部门'

    def __str__(self):
        return self.name


class Role(models.Model):
    """角色：经理/班长/组长/工程师"""
    name = models.CharField(max_length=50, verbose_name='角色名称')
    department = models.ForeignKey(Department, on_delete=models.CASCADE, verbose_name='所属部门')

    class Meta:
        verbose_name = '角色'
        verbose_name_plural = '角色'
        unique_together = ('name', 'department')

    def __str__(self):
        return f'{self.department.name}-{self.name}'


class UserGroup(models.Model):
    """用户组"""
    name = models.CharField(max_length=50, unique=True, verbose_name='组名')
    description = models.TextField(blank=True, verbose_name='描述')
    permissions = models.JSONField(default=dict, blank=True, verbose_name='模块权限')
    # permissions 格式: {"my_tasks": ["view","edit"], "production": ["view"], ...}
    # 模块 key: my_tasks, production, maintenance, inspection, repair, fives, redcard, data_review, admin

    class Meta:
        verbose_name = '用户组'
        verbose_name_plural = '用户组'

    def __str__(self):
        return self.name

    def has_permission(self, module, action='view'):
        """检查该组是否有某模块的 view/edit 权限"""
        perms = self.permissions or {}
        actions = perms.get(module, [])
        return action in actions

    @property
    def permissions_json(self):
        import json
        return json.dumps(self.permissions or {}, ensure_ascii=False)


class User(AbstractUser):
    """自定义用户"""
    role = models.ForeignKey(Role, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='角色')
    user_group = models.ForeignKey(UserGroup, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='用户组')
    factory = models.ForeignKey('Factory', on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='staff', verbose_name='所属工厂')
    phone = models.CharField(max_length=20, blank=True, default='', verbose_name='联系电话')
    can_manage = models.BooleanField(default=False, verbose_name='管理权限')
    language = models.CharField(max_length=10, choices=[('zh', '中文'), ('en', 'English')], default='zh', verbose_name='语言')

    class Meta:
        verbose_name = '用户'
        verbose_name_plural = '用户'


class Factory(models.Model):
    """工厂"""
    code = models.CharField(max_length=30, unique=True, verbose_name='工厂编码')
    name = models.CharField(max_length=100, verbose_name='工厂名称')

    class Meta:
        verbose_name = '工厂'
        verbose_name_plural = '工厂'

    def __str__(self):
        return f'{self.code} {self.name}'


class Workshop(models.Model):
    """车间"""
    code = models.CharField(max_length=30, unique=True, verbose_name='车间编码')
    name = models.CharField(max_length=100, verbose_name='车间名称')
    factory = models.ForeignKey(Factory, on_delete=models.CASCADE, verbose_name='所属工厂')

    class Meta:
        verbose_name = '车间'
        verbose_name_plural = '车间'

    def __str__(self):
        return f'{self.code} {self.name}'


class ProductionLine(models.Model):
    """产线"""
    code = models.CharField(max_length=30, unique=True, verbose_name='产线编码')
    name = models.CharField(max_length=100, verbose_name='产线名称')
    workshop = models.ForeignKey(Workshop, on_delete=models.CASCADE, verbose_name='所属车间')
    leader = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='led_lines', verbose_name='班长')
    members = models.ManyToManyField(User, blank=True, related_name='member_lines', verbose_name='班组成员')

    class Meta:
        verbose_name = '产线'
        verbose_name_plural = '产线'

    def __str__(self):
        return f'{self.code} {self.name}'


class Equipment(models.Model):
    """设备"""
    code = models.CharField(max_length=50, unique=True, verbose_name='设备编码')
    name = models.CharField(max_length=100, verbose_name='设备名称')
    production_line = models.ForeignKey(ProductionLine, on_delete=models.CASCADE, verbose_name='所属产线')
    model = models.CharField(max_length=100, blank=True, default='', verbose_name='规格型号')
    supplier = models.CharField(max_length=100, blank=True, default='', verbose_name='供应商')
    purchase_date = models.DateField(null=True, blank=True, verbose_name='购买日期')
    status = models.CharField(max_length=20, blank=True, default='正常运行', verbose_name='状态')

    class Meta:
        verbose_name = '设备'
        verbose_name_plural = '设备'

    def __str__(self):
        return f'{self.code} {self.name}'


class UserToken(models.Model):
    """小程序登录 Token"""
    user = models.ForeignKey('User', on_delete=models.CASCADE, verbose_name='用户')
    token = models.CharField(max_length=128, unique=True, verbose_name='令牌')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    expired_at = models.DateTimeField(null=True, blank=True, verbose_name='过期时间')

    class Meta:
        verbose_name = '用户令牌'
        verbose_name_plural = '用户令牌'

    def is_valid(self):
        if self.expired_at:
            from django.utils import timezone
            return timezone.now() < self.expired_at
        return True


class TaskAttachment(models.Model):
    """通用附件模型"""
    file = models.FileField(upload_to='attachments/%Y/%m/', storage=fs, verbose_name='文件')
    filename = models.CharField(max_length=255, blank=True, verbose_name='文件名')
    uploaded_at = models.DateTimeField(auto_now_add=True, verbose_name='上传时间')
    # 多态关联
    production_task = models.ForeignKey('ProductionTask', on_delete=models.CASCADE, null=True, blank=True, related_name='attachments')
    maintenance_task = models.ForeignKey('MaintenanceTask', on_delete=models.CASCADE, null=True, blank=True, related_name='attachments')
    inspection_task = models.ForeignKey('InspectionTask', on_delete=models.CASCADE, null=True, blank=True, related_name='attachments')
    repair_task = models.ForeignKey('RepairTask', on_delete=models.CASCADE, null=True, blank=True, related_name='attachments')
    fives_task = models.ForeignKey('FivesTask', on_delete=models.CASCADE, null=True, blank=True, related_name='attachments')
    redcard_task = models.ForeignKey('RedCardTask', on_delete=models.CASCADE, null=True, blank=True, related_name='attachments')
    gamba_task = models.ForeignKey('GembaWalkTask', on_delete=models.CASCADE, null=True, blank=True, related_name='attachments')

    class Meta:
        verbose_name = '附件'
        verbose_name_plural = '附件'

    def save(self, *args, **kwargs):
        if not self.filename and self.file:
            self.filename = os.path.basename(self.file.name)
        super().save(*args, **kwargs)

    def is_image(self):
        ext = os.path.splitext(self.filename)[-1].lower()
        return ext in ['.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp']

    def __str__(self):
        return self.filename or str(self.id)


CHECK_RESULT_CHOICES = [
    ('pending', '待检查'), ('pass', '合格'), ('fail', '不合格'), ('na', '不适用'),
]


class TaskChecklistItem(models.Model):
    """通用任务检查清单：内容 / 标准 / 结果"""

    production_task = models.ForeignKey('ProductionTask', on_delete=models.CASCADE, null=True, blank=True, related_name='checklist_rows')
    maintenance_task = models.ForeignKey('MaintenanceTask', on_delete=models.CASCADE, null=True, blank=True, related_name='checklist_rows')
    inspection_task = models.ForeignKey('InspectionTask', on_delete=models.CASCADE, null=True, blank=True, related_name='checklist_rows')
    repair_task = models.ForeignKey('RepairTask', on_delete=models.CASCADE, null=True, blank=True, related_name='checklist_rows')
    fives_task = models.ForeignKey('FivesTask', on_delete=models.CASCADE, null=True, blank=True, related_name='checklist_rows')
    redcard_task = models.ForeignKey('RedCardTask', on_delete=models.CASCADE, null=True, blank=True, related_name='checklist_rows')
    gamba_task = models.ForeignKey('GembaWalkTask', on_delete=models.CASCADE, null=True, blank=True, related_name='checklist_rows')
    content = models.CharField(max_length=500, verbose_name='内容')
    standard = models.CharField(max_length=300, blank=True, default='', verbose_name='标准')
    result = models.CharField(max_length=20, choices=CHECK_RESULT_CHOICES, default='pending', verbose_name='结果')
    remark = models.CharField(max_length=300, blank=True, default='', verbose_name='备注')
    sort_order = models.IntegerField(default=0, verbose_name='排序')

    class Meta:
        verbose_name = '任务检查清单项'
        verbose_name_plural = '任务检查清单项'
        ordering = ['sort_order']

    def __str__(self):
        return self.content[:50]


# ==================== 保养模板和清单 ====================

class MaintenanceChecklistItem(models.Model):
    """保养内容清单项 - 关联到模板"""
    template = models.ForeignKey('MaintenanceTemplate', on_delete=models.CASCADE, related_name='checklist_items', null=True, blank=True)
    task = models.ForeignKey('MaintenanceTask', on_delete=models.CASCADE, related_name='checklist_items', null=True, blank=True)
    content = models.CharField(max_length=500, verbose_name='保养内容')
    standard = models.CharField(max_length=300, blank=True, default='', verbose_name='标准')
    sort_order = models.IntegerField(default=0, verbose_name='排序')
    result = models.CharField(max_length=20, choices=[('pending', '待执行'), ('pass', '合格'), ('fail', '异常')], default='pending', verbose_name='执行结果')
    remark = models.CharField(max_length=300, blank=True, default='', verbose_name='备注')

    class Meta:
        verbose_name = '保养清单项'
        verbose_name_plural = '保养清单项'
        ordering = ['sort_order']

    def __str__(self):
        return self.content[:50]


class MaintenanceTemplate(models.Model):
    """保养模板"""
    name = models.CharField(max_length=200, blank=True, default='', verbose_name='模板名称（可自动生成）')
    workshop = models.ForeignKey(Workshop, on_delete=models.CASCADE, verbose_name='车间')
    production_line = models.ForeignKey(ProductionLine, on_delete=models.CASCADE, verbose_name='产线')
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, verbose_name='设备')
    start_date = models.DateField(verbose_name='开始日期')
    end_date = models.DateField(null=True, blank=True, verbose_name='结束日期')
    frequency = models.CharField(max_length=20, choices=[
        ('daily', '每日'), ('weekly', '每周'), ('biweekly', '每两周'),
        ('monthly', '每月'), ('quarterly', '每季度'), ('semiyearly', '每半年'), ('yearly', '每年'),
    ], default='monthly', verbose_name='保养频率')
    assigned_to = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='指派保养工程师')
    assigned_group = models.ForeignKey(UserGroup, on_delete=models.SET_NULL, null=True, blank=True, related_name='maintenance_templates', verbose_name='接单用户组')
    suggested_assignee = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='suggested_maintenance_templates', verbose_name='建议接单人')
    is_active = models.BooleanField(default=True, verbose_name='是否启用')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_maintenance_templates', verbose_name='创建人')

    class Meta:
        verbose_name = '保养模板'
        verbose_name_plural = '保养模板'

    def __str__(self):
        return self.name

    def generate_tasks(self):
        """根据频率自动生成保养任务"""
        from datetime import timedelta
        current = self.start_date
        end = self.end_date or (self.start_date + timedelta(days=365))
        task_count = 0

        while current <= end:
            # 检查是否已存在当日保养任务
            if not MaintenanceTask.objects.filter(
                template=self, date=current
            ).exists():
                task = MaintenanceTask.objects.create(
                    template=self,
                    date=current,
                    workshop=self.workshop,
                    production_line=self.production_line,
                    equipment=self.equipment,
                    assigned_to=self.assigned_to,
                    assigned_group=self.assigned_group,
                    suggested_assignee=self.suggested_assignee,
                    created_by=self.created_by,
                )
                # 从模板的checklist_item复制到任务的checklist_item
                for item in self.checklist_items.all():
                    MaintenanceChecklistItem.objects.create(
                        task=task,
                        content=item.content,
                        standard=item.standard,
                        sort_order=item.sort_order,
                    )
                task_count += 1

            # 根据频率计算下一个日期
            if self.frequency == 'daily':
                current += timedelta(days=1)
            elif self.frequency == 'weekly':
                current += timedelta(weeks=1)
            elif self.frequency == 'biweekly':
                current += timedelta(weeks=2)
            elif self.frequency == 'monthly':
                next_month = current.replace(day=1) + timedelta(days=32)
                current = next_month.replace(day=self.start_date.day) if self.start_date.day <= 28 else next_month.replace(day=min(self.start_date.day, 28))
            elif self.frequency == 'quarterly':
                current += timedelta(weeks=13)
            elif self.frequency == 'semiyearly':
                current += timedelta(weeks=26)
            elif self.frequency == 'yearly':
                next_year = current.year + 1
                try:
                    current = current.replace(year=next_year)
                except ValueError:
                    current = current.replace(year=next_year, day=28)

        return task_count


# ==================== 生产任务 ====================

class ProductionTask(models.Model):
    """生产任务"""
    date = models.DateField(verbose_name='生产日期')
    workshop = models.ForeignKey(Workshop, on_delete=models.CASCADE, verbose_name='车间')
    production_line = models.ForeignKey(ProductionLine, on_delete=models.CASCADE, verbose_name='产线')
    product_name = models.CharField(max_length=200, verbose_name='产品名称')
    planned_quantity = models.IntegerField(verbose_name='计划产量')
    actual_quantity = models.IntegerField(null=True, blank=True, verbose_name='实际产量')
    actual_product_name = models.CharField(max_length=200, blank=True, default='', verbose_name='实际产品名称')
    actual_production_line = models.CharField(max_length=200, blank=True, default='', verbose_name='实际产线')
    status = models.CharField(max_length=20, choices=[
        ('pending', '待执行'), ('in_progress', '进行中'), ('done', '已完成'),
        ('disabled', '已停用')
    ], default='pending', verbose_name='状态')
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_production_tasks', verbose_name='创建人')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    assigned_to = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='production_tasks', verbose_name='指派班长')
    assigned_group = models.ForeignKey(UserGroup, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_production_tasks', verbose_name='接单用户组')
    suggested_assignee = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='suggested_production_tasks', verbose_name='建议接单人')
    feedback_time = models.DateTimeField(null=True, blank=True, verbose_name='反馈时间')

    class Meta:
        verbose_name = '生产任务'
        verbose_name_plural = '生产任务'
        ordering = ['-date']

    def __str__(self):
        return f'{self.date} {self.product_name} x{self.planned_quantity}'


# ==================== 保养任务 ====================

class MaintenanceTask(models.Model):
    """设备保养任务"""
    template = models.ForeignKey(MaintenanceTemplate, on_delete=models.SET_NULL, null=True, blank=True, related_name='tasks', verbose_name='来源模板')
    date = models.DateField(verbose_name='保养日期')
    workshop = models.ForeignKey(Workshop, on_delete=models.CASCADE, verbose_name='车间')
    production_line = models.ForeignKey(ProductionLine, on_delete=models.CASCADE, verbose_name='产线')
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, verbose_name='设备')
    assigned_to = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='maintenance_tasks', verbose_name='保养工程师')
    assigned_group = models.ForeignKey(UserGroup, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_maintenance_tasks', verbose_name='接单用户组')
    suggested_assignee = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='suggested_maintenance_tasks', verbose_name='建议接单人')
    status = models.CharField(max_length=20, choices=[
        ('pending', '待执行'), ('in_progress', '进行中'), ('done', '已完成'),
        ('disabled', '已停用')
    ], default='pending', verbose_name='状态')
    anomaly_notes = models.TextField(blank=True, default='', verbose_name='异常备注')
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name='完成时间')
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_maintenance_tasks', verbose_name='创建人')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')

    class Meta:
        verbose_name = '保养任务'
        verbose_name_plural = '保养任务'
        ordering = ['-date']

    def __str__(self):
        return f'{self.date} {self.equipment.name} 保养'

    def get_progress(self):
        total = self.checklist_items.count()
        if total == 0:
            return '0%'
        done = self.checklist_items.filter(result__in=['pass', 'fail']).count()
        return f'{int(done / total * 100)}%'


# ==================== 点检模板和任务 ====================

class InspectionTemplate(models.Model):
    """点检模板"""
    name = models.CharField(max_length=200, blank=True, default='', verbose_name='模板名称（可自动生成）')
    workshop = models.ForeignKey(Workshop, on_delete=models.CASCADE, verbose_name='车间')
    production_line = models.ForeignKey(ProductionLine, on_delete=models.CASCADE, verbose_name='产线')
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, verbose_name='设备')
    start_date = models.DateField(verbose_name='开始日期')
    end_date = models.DateField(null=True, blank=True, verbose_name='结束日期')
    frequency = models.CharField(max_length=20, choices=[
        ('daily', '每日'), ('weekly', '每周'), ('monthly', '每月'), ('quarterly', '每季度'), ('yearly', '每年'),
    ], default='daily', verbose_name='点检频率')
    execution_time = models.TimeField(default='08:00', verbose_name='执行时间')
    assigned_to = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='指派班长')
    assigned_group = models.ForeignKey(UserGroup, on_delete=models.SET_NULL, null=True, blank=True, related_name='inspection_templates', verbose_name='接单用户组')
    suggested_assignee = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='suggested_inspection_templates', verbose_name='建议接单人')
    is_active = models.BooleanField(default=True, verbose_name='是否启用')
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_inspection_templates', verbose_name='创建人')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')

    class Meta:
        verbose_name = '点检模板'
        verbose_name_plural = '点检模板'

    def __str__(self):
        return self.name

    def generate_tasks(self):
        from datetime import timedelta
        current = self.start_date
        end = self.end_date or (self.start_date + timedelta(days=365))
        task_count = 0
        while current <= end:
            if not InspectionTask.objects.filter(template=self, date=current).exists():
                task = InspectionTask.objects.create(
                    template=self, date=current, workshop=self.workshop,
                    production_line=self.production_line, equipment=self.equipment,
                    frequency=self.frequency, execution_time=self.execution_time,
                    assigned_to=self.assigned_to, assigned_group=self.assigned_group,
                    suggested_assignee=self.suggested_assignee, created_by=self.created_by,
                )
                for item in self.checklist_items.all():
                    InspectionResult.objects.create(
                        task=task, content=item.content, standard=item.standard,
                        sort_order=item.sort_order,
                    )
                task_count += 1
            # 频率迭代
            if self.frequency == 'daily':
                current += timedelta(days=1)
            elif self.frequency == 'weekly':
                current += timedelta(weeks=1)
            elif self.frequency == 'monthly':
                if current.month == 12:
                    current = current.replace(year=current.year + 1, month=1)
                else:
                    current = current.replace(month=current.month + 1)
            elif self.frequency == 'quarterly':
                current += timedelta(weeks=13)
            elif self.frequency == 'yearly':
                current = current.replace(year=current.year + 1)
        return task_count


class InspectionChecklistItem(models.Model):
    """点检清单模板项"""
    template = models.ForeignKey(InspectionTemplate, on_delete=models.CASCADE, related_name='checklist_items')
    content = models.CharField(max_length=500, verbose_name='点检内容')
    standard = models.CharField(max_length=300, blank=True, default='', verbose_name='标准')
    result = models.CharField(max_length=20, choices=CHECK_RESULT_CHOICES, default='pending', verbose_name='结果')
    sort_order = models.IntegerField(default=0, verbose_name='排序')

    class Meta:
        verbose_name = '点检清单模板项'
        verbose_name_plural = '点检清单模板项'
        ordering = ['sort_order']

    def __str__(self):
        return self.content[:60]


class InspectionTask(models.Model):
    """点检任务"""
    template = models.ForeignKey(InspectionTemplate, on_delete=models.SET_NULL, null=True, blank=True, related_name='tasks', verbose_name='来源模板')
    date = models.DateField(verbose_name='点检日期')
    workshop = models.ForeignKey(Workshop, on_delete=models.CASCADE, verbose_name='车间')
    production_line = models.ForeignKey(ProductionLine, on_delete=models.CASCADE, verbose_name='产线')
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, verbose_name='设备')
    frequency = models.CharField(max_length=20, choices=[
        ('daily', '日检'), ('weekly', '周检'), ('monthly', '月检'), ('quarterly', '季检'), ('yearly', '年检'),
    ], default='daily', verbose_name='频率')
    execution_time = models.TimeField(default='08:00', verbose_name='执行时间')
    assigned_to = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='inspection_tasks', verbose_name='指派班长')
    assigned_group = models.ForeignKey(UserGroup, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_inspection_tasks', verbose_name='接单用户组')
    suggested_assignee = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='suggested_inspection_tasks', verbose_name='建议接单人')
    status = models.CharField(max_length=20, choices=[
        ('pending', '待执行'), ('in_progress', '进行中'), ('done', '已完成'),
        ('disabled', '已停用')
    ], default='pending', verbose_name='状态')
    triggers_repair = models.BooleanField(default=False, verbose_name='触发维修')
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_inspection_tasks', verbose_name='创建人')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')

    class Meta:
        verbose_name = '点检任务'
        verbose_name_plural = '点检任务'
        ordering = ['-date', 'execution_time']

    def __str__(self):
        return f'{self.date} {self.equipment.name} 点检'


class InspectionResult(models.Model):
    """点检结果"""
    task = models.ForeignKey(InspectionTask, on_delete=models.CASCADE, related_name='results')
    content = models.CharField(max_length=500, verbose_name='点检内容')
    standard = models.CharField(max_length=300, blank=True, default='', verbose_name='标准')
    result = models.CharField(max_length=20, choices=[
        ('pending', '待检'), ('pass', '合格'), ('fail', '不合格'), ('na', '不适用')
    ], default='pending', verbose_name='结果')
    remark = models.CharField(max_length=300, blank=True, default='', verbose_name='备注')
    sort_order = models.IntegerField(default=0, verbose_name='排序')

    class Meta:
        verbose_name = '点检结果'
        verbose_name_plural = '点检结果'
        ordering = ['sort_order']

    def __str__(self):
        return self.content[:60]


# ==================== 维修任务 ====================

class RepairTask(models.Model):
    """维修任务"""
    date = models.DateTimeField(default=timezone.now, verbose_name='报修日期')
    workshop = models.ForeignKey(Workshop, on_delete=models.CASCADE, verbose_name='车间')
    production_line = models.ForeignKey(ProductionLine, on_delete=models.CASCADE, verbose_name='产线')
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, verbose_name='设备')
    fault_description = models.TextField(verbose_name='故障现象')
    possible_cause = models.TextField(blank=True, default='', verbose_name='可能原因')
    # 车间联系人信息
    contact_name = models.CharField(max_length=100, blank=True, default='', verbose_name='车间联系人')
    contact_phone = models.CharField(max_length=20, blank=True, default='', verbose_name='联系电话')
    status = models.CharField(max_length=30, choices=[
        ('pending', '待接单'), ('accepted', '已接单'), ('repairing', '维修中'),
        ('in_progress', '维修中'), ('suspended', '已挂起'), ('pending_acceptance', '待验收'),
        ('passed', '验收通过'), ('resolved', '已解决'),
        ('disabled', '已停用'),
    ], default='pending', verbose_name='状态')
    assigned_to = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='repair_tasks_assigned', verbose_name='指派工程师')
    assigned_group = models.ForeignKey(UserGroup, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_repair_tasks', verbose_name='接单用户组')
    suggested_assignee = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='suggested_repair_tasks', verbose_name='建议接单人')
    transferred_to = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='repair_tasks_transferred', verbose_name='转单给')
    additional_engineers = models.ManyToManyField(User, blank=True, related_name='repair_tasks_additional', verbose_name='协助工程师')
    estimated_duration = models.CharField(max_length=100, blank=True, default='', verbose_name='预计维修时长')
    needs_spare_parts = models.BooleanField(default=False, verbose_name='需要备件')
    spare_parts_detail = models.TextField(blank=True, default='', verbose_name='备件详情')
    suspension_reason = models.TextField(blank=True, default='', verbose_name='挂起原因')
    total_repair_time = models.CharField(max_length=100, blank=True, default='', verbose_name='累计维修时长(秒)')
    start_time = models.DateTimeField(null=True, blank=True, verbose_name='开始维修时间')
    end_time = models.DateTimeField(null=True, blank=True, verbose_name='结束维修时间')
    fault_cause = models.TextField(blank=True, default='', verbose_name='故障原因')
    solution = models.TextField(blank=True, default='', verbose_name='解决方案')
    consumed_parts = models.TextField(blank=True, default='', verbose_name='消耗备件')
    service_score = models.IntegerField(null=True, blank=True, verbose_name='服务评分(0-5)')
    acceptance_result = models.CharField(max_length=20, choices=[
        ('passed', '验收通过'), ('failed', '继续重修'),
        ('pending', '待验收')
    ], default='pending', verbose_name='验收结果')
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_repair_tasks', verbose_name='创建人')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    resolved_at = models.DateTimeField(null=True, blank=True, verbose_name='解决时间')

    class Meta:
        verbose_name = '维修任务'
        verbose_name_plural = '维修任务'
        ordering = ['-date']

    def __str__(self):
        return f'{self.date} {self.equipment.name} 维修 - {self.fault_description[:30]}'

    def get_repair_history(self):
        """获取维修历史记录"""
        return self.repair_records.all()


class RepairRecord(models.Model):
    """维修操作历史记录"""
    task = models.ForeignKey(RepairTask, on_delete=models.CASCADE, related_name='repair_records')
    engineer = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name='工程师')
    start_time = models.DateTimeField(null=True, blank=True, verbose_name='开始时间')
    end_time = models.DateTimeField(null=True, blank=True, verbose_name='结束时间')
    duration = models.CharField(max_length=60, blank=True, default='', verbose_name='时长')
    is_rework = models.BooleanField(default=False, verbose_name='是否重修')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')

    class Meta:
        verbose_name = '维修记录'
        verbose_name_plural = '维修记录'
        ordering = ['-created_at']

    def __str__(self):
        return f'维修记录 #{self.id} - 任务 #{self.task_id}'


# ==================== 5S任务 ====================

class FivesTemplate(models.Model):
    """5S模板"""
    name = models.CharField(max_length=200, blank=True, default='', verbose_name='模板名称（可自动生成）')
    workshop = models.ForeignKey(Workshop, on_delete=models.CASCADE, verbose_name='车间')
    production_line = models.ForeignKey(ProductionLine, on_delete=models.CASCADE, verbose_name='产线')
    start_date = models.DateField(verbose_name='开始日期')
    end_date = models.DateField(null=True, blank=True, verbose_name='结束日期')
    frequency = models.CharField(max_length=20, choices=[
        ('daily', '每日'), ('weekly', '每周'), ('monthly', '每月'),
    ], default='daily', verbose_name='频率')
    execution_time = models.TimeField(default='17:00', verbose_name='执行时间')
    assigned_to = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='指派班长')
    assigned_group = models.ForeignKey(UserGroup, on_delete=models.SET_NULL, null=True, blank=True, related_name='fives_templates', verbose_name='接单用户组')
    suggested_assignee = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='suggested_fives_templates', verbose_name='建议接单人')
    is_active = models.BooleanField(default=True, verbose_name='是否启用')
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_fives_templates', verbose_name='创建人')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')

    class Meta:
        verbose_name = '5S模板'
        verbose_name_plural = '5S模板'

    def __str__(self):
        return self.name

    def generate_tasks(self):
        from datetime import timedelta
        current = self.start_date
        end = self.end_date or (self.start_date + timedelta(days=365))
        task_count = 0
        while current <= end:
            if not FivesTask.objects.filter(template=self, date=current).exists():
                task = FivesTask.objects.create(
                    template=self, date=current, workshop=self.workshop,
                    production_line=self.production_line, frequency=self.frequency,
                    execution_time=self.execution_time, assigned_to=self.assigned_to,
                    assigned_group=self.assigned_group, suggested_assignee=self.suggested_assignee,
                    created_by=self.created_by,
                )
                for item in self.checklist_items.all():
                    FivesResult.objects.create(
                        task=task, content=item.content, standard=item.standard,
                        sort_order=item.sort_order,
                    )
                task_count += 1
            if self.frequency == 'daily':
                current += timedelta(days=1)
            elif self.frequency == 'weekly':
                current += timedelta(weeks=1)
            elif self.frequency == 'monthly':
                if current.month == 12:
                    current = current.replace(year=current.year + 1, month=1)
                else:
                    current = current.replace(month=current.month + 1)
        return task_count


class FivesChecklistItem(models.Model):
    """5S清单模板项"""
    template = models.ForeignKey(FivesTemplate, on_delete=models.CASCADE, related_name='checklist_items')
    content = models.CharField(max_length=500, verbose_name='5S内容')
    standard = models.CharField(max_length=300, blank=True, default='', verbose_name='标准')
    result = models.CharField(max_length=20, choices=CHECK_RESULT_CHOICES, default='pending', verbose_name='结果')
    sort_order = models.IntegerField(default=0, verbose_name='排序')

    class Meta:
        verbose_name = '5S清单模板项'
        verbose_name_plural = '5S清单模板项'
        ordering = ['sort_order']

    def __str__(self):
        return self.content[:60]


class FivesTask(models.Model):
    """5S任务"""
    template = models.ForeignKey(FivesTemplate, on_delete=models.SET_NULL, null=True, blank=True, related_name='tasks', verbose_name='来源模板')
    date = models.DateField(verbose_name='日期')
    workshop = models.ForeignKey(Workshop, on_delete=models.CASCADE, verbose_name='车间')
    production_line = models.ForeignKey(ProductionLine, on_delete=models.CASCADE, verbose_name='产线')
    frequency = models.CharField(max_length=20, choices=[
        ('daily', '每日'), ('weekly', '每周'), ('monthly', '每月'),
    ], default='daily', verbose_name='频率')
    execution_time = models.TimeField(default='17:00', verbose_name='执行时间')
    assigned_to = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='fives_tasks', verbose_name='指派班长')
    assigned_group = models.ForeignKey(UserGroup, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_fives_tasks', verbose_name='接单用户组')
    suggested_assignee = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='suggested_fives_tasks', verbose_name='建议接单人')
    status = models.CharField(max_length=20, choices=[
        ('pending', '待执行'), ('done', '已完成'),
        ('disabled', '已停用')
    ], default='pending', verbose_name='状态')
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_fives_tasks', verbose_name='创建人')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')

    class Meta:
        verbose_name = '5S任务'
        verbose_name_plural = '5S任务'
        ordering = ['-date', 'execution_time']

    def __str__(self):
        return f'{self.date} {self.production_line.name} 5S任务'


class FivesResult(models.Model):
    """5S执行结果"""
    task = models.ForeignKey(FivesTask, on_delete=models.CASCADE, related_name='results')
    content = models.CharField(max_length=500, verbose_name='5S内容')
    standard = models.CharField(max_length=300, blank=True, default='', verbose_name='标准')
    result = models.CharField(max_length=20, choices=[
        ('pending', '待检'), ('pass', '合格'), ('fail', '不合格'),
    ], default='pending', verbose_name='结果')
    remark = models.CharField(max_length=300, blank=True, default='', verbose_name='备注')
    sort_order = models.IntegerField(default=0, verbose_name='排序')

    class Meta:
        verbose_name = '5S结果'
        verbose_name_plural = '5S结果'
        ordering = ['sort_order']

    def __str__(self):
        return self.content[:60]


# ==================== 红牌任务 ====================

class RedCardTask(models.Model):
    """红牌任务"""
    date = models.DateTimeField(default=timezone.now, verbose_name='创建日期')
    workshop = models.ForeignKey(Workshop, on_delete=models.CASCADE, verbose_name='车间')
    production_line = models.ForeignKey(ProductionLine, on_delete=models.CASCADE, verbose_name='产线')
    problem_description = models.TextField(verbose_name='问题描述')
    status = models.CharField(max_length=20, choices=[
        ('pending', '待确认'), ('acknowledged', '已确认'), ('resolved', '已解决'),
        ('disabled', '已关闭'),
    ], default='pending', verbose_name='状态')
    assigned_to = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='redcard_tasks', verbose_name='指派班长')
    assigned_group = models.ForeignKey(UserGroup, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_redcard_tasks', verbose_name='接单用户组')
    suggested_assignee = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='suggested_redcard_tasks', verbose_name='建议接单人')
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_redcard_tasks', verbose_name='创建人')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    estimated_resolution_time = models.DateTimeField(null=True, blank=True, verbose_name='预计解决时间')
    resolution_detail = models.TextField(blank=True, default='', verbose_name='解决详情')
    resolved_at = models.DateTimeField(null=True, blank=True, verbose_name='解决时间')

    class Meta:
        verbose_name = '红牌任务'
        verbose_name_plural = '红牌任务'
        ordering = ['-date']

    def save(self, *args, **kwargs):
        # 自动指派产线班长
        if not self.assigned_to and self.production_line:
            self.assigned_to = self.production_line.leader
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.date} 红牌 - {self.problem_description[:30]}'


# ==================== 巡线任务（Gemba Walk）====================

DEFAULT_GEMBA_CHECKLIST = [
    ('现场人员是否按标准作业指导书操作', '作业方法与SOP一致，无擅自简化步骤'),
    ('员工劳保用品穿戴是否规范', '安全帽/劳保鞋/手套等按要求穿戴'),
    ('设备安全防护装置是否完好', '防护罩、光栅、急停按钮有效'),
    ('产线5S状态是否达标', '物料定位摆放，通道畅通，地面无杂物'),
    ('在制品与标识是否清晰', '批次、数量、状态标识完整准确'),
    ('异常可视化看板是否及时更新', '异常呼叫与响应记录当日更新'),
    ('质量问题是否有隔离与追溯', '不合格品分区存放并标识'),
    ('消防通道与灭火器材是否可用', '通道无堵塞，灭火器在有效期'),
    ('员工是否理解当班质量目标', '能说出关键质量指标与当前达成情况'),
    ('现场改善建议是否已记录跟踪', '改善项有责任人、完成期限'),
]

DEFAULT_FIVES_CHECKLIST = [
    ('整理(SEIRI)：清除不需要物品', '工作区域仅保留当班必需物品'),
    ('整理：废弃物料分类处置', '废料、边角料按类别投放指定容器'),
    ('整顿(SEITON)：工具定置归位', '工具100%定位摆放，标识清晰'),
    ('整顿：物料与半成品定位', '物料摆放不越过划线区域'),
    ('整顿：通道与消防区域划线', '通道线、消防区域线清晰无遮挡'),
    ('清扫(SEISO)：设备表面清洁', '设备无积尘、无油污'),
    ('清扫：地面与排水沟清理', '地面无杂物、无积水、无油污'),
    ('清扫：工位器具清洁', '周转箱、托盘干净无破损'),
    ('清洁(SEIKETSU)：清洁标准可视化', '标准照片/检查表张贴在工位'),
    ('清洁：点检记录完整', '当班点检记录填写及时、真实'),
    ('素养(SHITSUKE)：员工着装与纪律', '按规范穿戴PPE，遵守作息与纪律'),
    ('素养：班前会与安全提醒', '班前会记录完整，安全提示到位'),
    ('安全(SECURITY)：危险源辨识与防护', '危险源标识清楚，防护措施落实'),
    ('安全：应急通道与器材', '应急通道畅通，器材完好可及'),
]


class GembaWalkTask(models.Model):
    """巡线任务（Gemba Walk / 走动管理）"""
    date = models.DateTimeField(default=timezone.now, verbose_name='巡线日期')
    title = models.CharField(max_length=200, verbose_name='巡线主题')
    workshop = models.ForeignKey(Workshop, on_delete=models.CASCADE, null=True, blank=True, verbose_name='车间')
    all_workshops = models.BooleanField(default=False, verbose_name='全部车间')
    production_line = models.ForeignKey(ProductionLine, on_delete=models.SET_NULL,
                                        null=True, blank=True, verbose_name='产线')
    route = models.CharField(max_length=500, blank=True, default='', verbose_name='巡线路线')
    assigned_to = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='gamba_tasks', verbose_name='巡线负责人')
    assigned_group = models.ForeignKey(UserGroup, on_delete=models.SET_NULL, null=True, blank=True,
                                       related_name='gamba_tasks', verbose_name='接单用户组')
    suggested_assignee = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                           related_name='suggested_gamba_tasks', verbose_name='建议接单人')
    status = models.CharField(max_length=20, choices=[
        ('pending', '待执行'), ('in_progress', '进行中'), ('done', '已完成'),
        ('disabled', '已停用'),
    ], default='pending', verbose_name='状态')
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True,
                                   related_name='created_gamba_tasks', verbose_name='创建人')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name='完成时间')

    class Meta:
        verbose_name = '巡线任务'
        verbose_name_plural = '巡线任务'
        ordering = ['-date']

    def __str__(self):
        return f'{self.date:%Y-%m-%d} {self.title}'


class GembaChecklistResult(models.Model):
    """巡线检查项结果"""
    task = models.ForeignKey(GembaWalkTask, on_delete=models.CASCADE, related_name='checklist_results')
    content = models.CharField(max_length=500, verbose_name='检查内容')
    standard = models.CharField(max_length=300, blank=True, default='', verbose_name='标准')
    result = models.CharField(max_length=20, choices=[
        ('pending', '待检查'), ('pass', '符合'), ('fail', '不符合'), ('na', '不适用'),
    ], default='pending', verbose_name='结果')
    remark = models.CharField(max_length=300, blank=True, default='', verbose_name='备注')
    sort_order = models.IntegerField(default=0, verbose_name='排序')

    class Meta:
        verbose_name = '巡线检查项'
        verbose_name_plural = '巡线检查项'
        ordering = ['sort_order']


class GembaFinding(models.Model):
    """巡线发现问题 / 整改跟踪"""
    task = models.ForeignKey(GembaWalkTask, on_delete=models.CASCADE, related_name='findings')
    description = models.TextField(verbose_name='问题描述')
    severity = models.CharField(max_length=10, choices=[
        ('low', '一般'), ('medium', '重要'), ('high', '紧急'),
    ], default='low', verbose_name='严重程度')
    assigned_to = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='gamba_findings', verbose_name='整改责任人')
    due_date = models.DateField(null=True, blank=True, verbose_name='整改期限')
    status = models.CharField(max_length=20, choices=[
        ('open', '待整改'), ('in_progress', '整改中'), ('closed', '已关闭'),
    ], default='open', verbose_name='状态')
    resolution = models.TextField(blank=True, default='', verbose_name='整改结果')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    resolved_at = models.DateTimeField(null=True, blank=True, verbose_name='关闭时间')

    class Meta:
        verbose_name = '巡线问题'
        verbose_name_plural = '巡线问题'
        ordering = ['-created_at']


class Notification(models.Model):
    """站内通知"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=200, verbose_name='标题')
    content = models.TextField(blank=True, default='', verbose_name='内容')
    task_type = models.CharField(max_length=30, blank=True, default='', verbose_name='任务类型')
    task_id = models.IntegerField(null=True, blank=True, verbose_name='任务ID')
    url = models.CharField(max_length=300, blank=True, default='', verbose_name='跳转链接')
    is_read = models.BooleanField(default=False, verbose_name='已读')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')

    class Meta:
        verbose_name = '通知'
        verbose_name_plural = '通知'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.user} - {self.title}'
