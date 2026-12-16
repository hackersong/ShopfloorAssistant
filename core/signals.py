"""任务指派时自动生成站内通知。"""
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import (
    Notification, ProductionTask, MaintenanceTask, InspectionTask,
    RepairTask, FivesTask, RedCardTask, GembaWalkTask,
)

TASK_META = {
    ProductionTask: ('生产任务', 'production_task_detail'),
    MaintenanceTask: ('保养任务', 'maintenance_task_detail'),
    InspectionTask: ('点检任务', 'inspection_task_detail'),
    RepairTask: ('维修任务', 'repair_task_detail'),
    FivesTask: ('5S任务', 'fives_task_detail'),
    RedCardTask: ('红牌任务', 'redcard_task_detail'),
    GembaWalkTask: ('巡线任务', 'gamba_task_detail'),
}


def _notify_assigned(sender, instance, created, **kwargs):
    if not created:
        return
    meta = TASK_META.get(sender)
    if not meta:
        return
    label, url_name = meta
    if not instance.assigned_to_id:
        return
    from django.urls import reverse
    try:
        url = reverse(url_name, args=[instance.pk])
    except Exception:
        url = ''
    Notification.objects.create(
        user=instance.assigned_to,
        title=f'新{label}待办',
        content=f'{label} #{instance.pk} 已指派给您，请及时处理。',
        task_type=label,
        task_id=instance.pk,
        url=url,
    )


for _model in TASK_META:
    post_save.connect(_notify_assigned, sender=_model, dispatch_uid=f'notify_{_model.__name__}')


@receiver(post_save, sender=RepairTask, dispatch_uid='notify_repair_acceptance')
def notify_repair_acceptance(sender, instance, created, **kwargs):
    """维修完成后通知产线班长验收。"""
    if created or instance.status != 'pending_acceptance':
        return
    leader = None
    if instance.production_line_id:
        leader = instance.production_line.leader
    if not leader:
        return
    if Notification.objects.filter(
        user=leader, task_type='维修任务', task_id=instance.pk,
        title='维修待验收'
    ).exists():
        return
    from django.urls import reverse
    Notification.objects.create(
        user=leader,
        title='维修待验收',
        content=f'维修任务 #{instance.pk} 已完成，请到现场验收。',
        task_type='维修任务',
        task_id=instance.pk,
        url=reverse('repair_task_detail', args=[instance.pk]),
    )
