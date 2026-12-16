"""班组任务分配与主动接活公共逻辑（Web / API 共用）。"""
from django.db import transaction
from django.db.models import Q, F

from .models import (
    ProductionTask, MaintenanceTask, InspectionTask, RepairTask,
    FivesTask, RedCardTask, GembaWalkTask, Notification, User, ProductionLine,
)
from .permissions import (
    FINISHED_TASK_STATUSES, team_led_lines, team_member_lines,
    is_team_leader, is_equipment_leader, is_equipment_domain,
    is_admin, is_factory_management,
    is_team_member, my_task_types, repair_acceptance_only,
    is_task_finished,
)

TASK_MODELS = {
    'production': ProductionTask,
    'maintenance': MaintenanceTask,
    'inspection': InspectionTask,
    'repair': RepairTask,
    'fives': FivesTask,
    'redcard': RedCardTask,
    'gamba': GembaWalkTask,
}


def _title(task_type, obj):
    if task_type == 'production':
        return obj.product_name or '生产任务'
    if task_type == 'maintenance':
        return f'保养-{obj.equipment.name if obj.equipment_id else "未知设备"}'
    if task_type == 'inspection':
        return f'点检-{obj.equipment.name if obj.equipment_id else "未知设备"}'
    if task_type == 'repair':
        return (obj.fault_description or '维修任务')[:60]
    if task_type == 'redcard':
        return (obj.problem_description or '红牌任务')[:60]
    if task_type == 'gamba':
        return obj.title or '巡线任务'
    return '5S任务'


def _workshop_name(obj):
    if getattr(obj, 'workshop_id', None) and getattr(obj, 'workshop', None):
        return obj.workshop.name
    return ''


def _line_name(obj):
    if getattr(obj, 'production_line_id', None) and getattr(obj, 'production_line', None):
        return obj.production_line.name
    return ''


def _sort_date(obj):
    value = getattr(obj, 'date', None) or getattr(obj, 'created_at', None)
    if not value:
        return 0
    try:
        if hasattr(value, 'timestamp'):
            return value.timestamp()
        from datetime import datetime, time
        return datetime.combine(value, time.min).timestamp()
    except Exception:
        return 0


def _is_pool_task(obj):
    """任务是否在班组任务池中：未分配，或默认挂在产线班长名下待分配。"""
    if getattr(obj, 'assigned_to_id', None) is None:
        return True
    line = getattr(obj, 'production_line', None)
    return bool(line and line.leader_id and obj.assigned_to_id == line.leader_id)


def _task_factory_id(task):
    if getattr(task, 'workshop_id', None) and getattr(task, 'workshop', None):
        return task.workshop.factory_id
    if getattr(task, 'production_line_id', None) and getattr(task, 'production_line', None):
        return task.production_line.workshop.factory_id
    if getattr(task, 'all_workshops', False):
        creator = getattr(task, 'created_by', None)
        return getattr(creator, 'factory_id', None) if creator else None
    return None


def _same_factory(user, task):
    factory = getattr(user, 'factory', None)
    if not factory:
        return True
    task_factory = _task_factory_id(task)
    if not task_factory:
        return True
    return factory.id == task_factory


def serialize_team_task(task_type, obj):
    assigned = getattr(obj, 'assigned_to', None)
    suggested = getattr(obj, 'suggested_assignee', None)
    group = getattr(obj, 'assigned_group', None)
    return {
        'id': obj.id,
        'uid': f'{task_type}-{obj.id}',
        'type': task_type,
        'title': _title(task_type, obj),
        'workshop': _workshop_name(obj),
        'line': _line_name(obj),
        'date': str(getattr(obj, 'date', '') or ''),
        'status': getattr(obj, 'status', ''),
        'status_label': obj.get_status_display() if hasattr(obj, 'get_status_display') else '',
        'assigned_to': assigned.id if assigned else None,
        'assigned_name': (f'{assigned.last_name}{assigned.first_name}'.strip() or assigned.username) if assigned else '',
        'suggested_assignee_id': suggested.id if suggested else None,
        'suggested_name': (f'{suggested.last_name}{suggested.first_name}'.strip() or suggested.username) if suggested else '',
        'assigned_group': group.id if group else None,
        'assigned_group_name': group.name if group else '',
        'is_unassigned': assigned is None,
        'is_pool': _is_pool_task(obj),
        'can_assign': False,
        'can_claim': False,
    }


def serialize_team_member(user):
    name = f'{user.last_name}{user.first_name}'.strip() or user.username
    return {
        'id': user.id,
        'name': name,
        'username': user.username,
        'group_id': user.user_group_id,
        'group': user.user_group.name if user.user_group else '',
        'task_types': my_task_types(user),
    }


def team_members_for_lines(lines):
    line_ids = list(lines.values_list('id', flat=True))
    if not line_ids:
        return User.objects.none()
    return User.objects.filter(
        is_active=True
    ).select_related('role__department', 'user_group').filter(
        Q(member_lines__id__in=line_ids) | Q(led_lines__id__in=line_ids)
    ).distinct().order_by('username')


def _equipment_team_scope(user):
    return is_equipment_leader(user) and not is_team_leader(user)


def _is_equipment_team_member(leader, member):
    if member.id == leader.id or not getattr(member, 'is_active', False):
        return False
    if getattr(leader, 'factory_id', None) and member.factory_id != leader.factory_id:
        return False
    if not is_equipment_domain(member):
        return False
    if is_admin(member) or is_factory_management(member) or getattr(member, 'can_manage', False):
        return False
    role = (getattr(getattr(member, 'role', None), 'name', '') or '')
    if any(key in role for key in ('经理', '厂长', '总监')):
        return False
    return bool(set(my_task_types(member)) & {'maintenance', 'repair'})


def team_members_for_scope(user, scope):
    lines = team_lines_for_scope(user, scope)
    if scope == 'assign' and _equipment_team_scope(user):
        qs = User.objects.filter(
            is_active=True, factory_id=getattr(user, 'factory_id', None),
        ).select_related('role__department', 'user_group').order_by('username')
        return [u for u in qs if _is_equipment_team_member(user, u)]
    return team_members_for_lines(lines)


def team_lines_for_scope(user, scope):
    """scope=assign: 班组长负责的产线（按岗位兜底）；scope=available: 员工所在产线。"""
    if scope == 'assign':
        if _equipment_team_scope(user):
            factory_id = getattr(user, 'factory_id', None)
            if not factory_id:
                return ProductionLine.objects.none()
            return ProductionLine.objects.filter(
                workshop__factory_id=factory_id).distinct()
        lines = team_led_lines(user)
        if not lines.exists() and is_team_leader(user):
            lines = team_member_lines(user)
        return lines
    lines = team_member_lines(user)
    if not lines.exists() and is_team_leader(user):
        lines = team_led_lines(user)
    return lines


def _filter_factory(qs, task_type, factory_id):
    if not factory_id:
        return qs
    if task_type == 'gamba':
        return qs.filter(
            Q(production_line__workshop__factory_id=factory_id) |
            (Q(production_line__isnull=True) & Q(all_workshops=True) &
             (Q(created_by__factory__isnull=True) | Q(created_by__factory_id=factory_id)))
        )
    return qs.filter(production_line__workshop__factory_id=factory_id)


def _base_queryset(task_type):
    fields = [
        'workshop', 'production_line__workshop', 'production_line__leader',
        'assigned_to', 'assigned_group', 'suggested_assignee', 'created_by',
    ]
    if task_type in ('maintenance', 'inspection', 'repair'):
        fields.append('equipment')
    return TASK_MODELS[task_type].objects.select_related(*fields)


def _assign_queryset(task_type, line_ids, factory_id):
    qs = _base_queryset(task_type)
    if task_type == 'gamba':
        qs = qs.filter(Q(production_line_id__in=line_ids) | Q(all_workshops=True))
    else:
        qs = qs.filter(production_line_id__in=line_ids)
    qs = _filter_factory(qs, task_type, factory_id)
    return qs.exclude(status__in=FINISHED_TASK_STATUSES[task_type] | {'disabled'})


def _available_queryset(task_type, line_ids, factory_id, user):
    qs = _base_queryset(task_type).filter(status='pending')
    pool_q = Q(assigned_to__isnull=True) | Q(assigned_to=F('production_line__leader'))
    if line_ids:
        if task_type == 'gamba':
            qs = qs.filter(Q(production_line_id__in=line_ids) | Q(all_workshops=True))
        else:
            qs = qs.filter(production_line_id__in=line_ids)
        qs = qs.filter(pool_q)
    else:
        # 未配置产线的普通员工：可接本工厂未分配任务；设备域员工可接设备任务池
        if is_equipment_domain(user):
            qs = qs.filter(pool_q)
        else:
            qs = qs.filter(assigned_to__isnull=True)
    qs = _filter_factory(qs, task_type, factory_id)
    group_id = getattr(user, 'user_group_id', None)
    if group_id:
        qs = qs.filter(Q(assigned_group__isnull=True) | Q(assigned_group_id=group_id))
    else:
        qs = qs.filter(assigned_group__isnull=True)
    return qs.exclude(status='disabled')


def list_team_tasks(user, scope='assign'):
    """scope=assign: 班组长查看本班组可分配任务；scope=available: 员工查看可主动接取的任务。"""
    if scope not in ('assign', 'available'):
        return []
    allowed_types = [t for t in my_task_types(user) if t in TASK_MODELS]
    if repair_acceptance_only(user) and 'repair' in allowed_types:
        allowed_types.remove('repair')
    if scope == 'assign' and _equipment_team_scope(user):
        allowed_types = [t for t in allowed_types if t in ('maintenance', 'repair')]
    if not allowed_types:
        return []

    lines = team_lines_for_scope(user, scope)
    line_ids = list(lines.values_list('id', flat=True))
    factory_id = getattr(user, 'factory_id', None)
    if scope == 'available' and not team_member_lines(user).exists() and not is_team_member(user):
        return []
    if scope == 'available' and not line_ids:
        if not is_team_member(user) or not factory_id:
            return []

    items = []
    for task_type in allowed_types:
        if scope == 'assign':
            if not line_ids:
                continue
            qs = _assign_queryset(task_type, line_ids, factory_id)
            for obj in qs:
                if is_task_finished(task_type, obj):
                    continue
                data = serialize_team_task(task_type, obj)
                allowed = bool(task_type == 'gamba' and getattr(obj, 'all_workshops', False)) or (
                    getattr(obj, 'production_line_id', None) in line_ids
                )
                if _equipment_team_scope(user):
                    data['can_assign'] = bool(
                        allowed and (data['is_pool'] or data['assigned_to'] == user.id)
                    )
                else:
                    data['can_assign'] = bool(
                        allowed and (data['assigned_to'] is None or data['assigned_to'] == user.id)
                    )
                data['_sort'] = _sort_date(obj)
                items.append(data)
        else:
            qs = _available_queryset(task_type, line_ids, factory_id, user)
            for obj in qs:
                if is_task_finished(task_type, obj):
                    continue
                data = serialize_team_task(task_type, obj)
                data['can_claim'] = True
                data['_sort'] = _sort_date(obj)
                data['_suggested_rank'] = 0 if data.get('suggested_assignee_id') == user.id else 1
                items.append(data)

    if scope == 'assign':
        items.sort(key=lambda x: (0 if x.get('can_assign') and x.get('is_pool') else 1, -x['_sort']))
    else:
        items.sort(key=lambda x: (x.get('_suggested_rank', 1), -x['_sort']))
    for item in items:
        item.pop('_sort', None)
        item.pop('_suggested_rank', None)
    return items


def _get_task_for_update(task_type, task_id):
    model = TASK_MODELS.get(task_type)
    if not model:
        return None
    fields = [
        'workshop', 'production_line__workshop', 'production_line__leader',
        'assigned_to', 'assigned_group', 'suggested_assignee', 'created_by',
    ]
    if task_type in ('maintenance', 'inspection', 'repair'):
        fields.append('equipment')
    return model.objects.select_for_update().select_related(*fields).filter(pk=task_id).first()


def assign_team_task(leader, task_type, task_id, assignee_id):
    if task_type not in TASK_MODELS or task_type not in my_task_types(leader) or (
            task_type == 'repair' and repair_acceptance_only(leader)):
        return None, '无权分配该类型任务'
    equipment_scope = _equipment_team_scope(leader)
    if equipment_scope and task_type not in ('maintenance', 'repair'):
        return None, '无权分配该类型任务'
    try:
        assignee_id = int(assignee_id)
    except (TypeError, ValueError):
        return None, '请选择员工'
    if not getattr(leader, 'is_authenticated', False):
        return None, '请先登录'

    with transaction.atomic():
        task = _get_task_for_update(task_type, task_id)
        if not task:
            return None, '任务不存在'
        if is_task_finished(task_type, task) or getattr(task, 'status', '') == 'disabled':
            return None, '已完成的任务不能分配'
        line_id = getattr(task, 'production_line_id', None)
        led_ids = set(team_led_lines(leader).values_list('id', flat=True))
        if not led_ids and is_team_leader(leader):
            led_ids = set(team_member_lines(leader).values_list('id', flat=True))
        all_workshops_gamba = task_type == 'gamba' and getattr(task, 'all_workshops', False)
        if equipment_scope:
            if not _same_factory(leader, task):
                return None, '班组长只能分配本工厂的任务'
        elif all_workshops_gamba:
            if not led_ids or not _same_factory(leader, task):
                return None, '只有该任务所属班组/工厂的班组长可以分活'
        else:
            if line_id not in led_ids:
                return None, '只有该任务所属产线的班组长可以分活'
            if not _same_factory(leader, task):
                return None, '班组长只能分配本工厂的任务'
        if getattr(task, 'assigned_to_id', None) and task.assigned_to_id != leader.id:
            if not (equipment_scope and _is_pool_task(task)):
                return None, '该任务已分配，不能重复分配'

        assignee = User.objects.select_related('role__department', 'user_group').filter(
            pk=assignee_id, is_active=True
        ).first()
        if not assignee:
            return None, '员工不存在'
        if assignee.id == leader.id:
            return None, '请选择其他班组成员'
        if task_type not in my_task_types(assignee) or (
                task_type == 'repair' and repair_acceptance_only(assignee)):
            return None, '该员工无此类型任务的接单权限'
        if getattr(task, 'assigned_group_id', None) and assignee.user_group_id != task.assigned_group_id:
            return None, '该任务仅限指定用户组接单'

        if equipment_scope:
            if not _is_equipment_team_member(leader, assignee):
                return None, '只能分配给本班组员工'
        elif all_workshops_gamba:
            team_line_ids = set(team_led_lines(leader).values_list('id', flat=True))
            if not team_line_ids and is_team_leader(leader):
                team_line_ids = set(team_member_lines(leader).values_list('id', flat=True))
            member_ids = set(User.objects.filter(
                Q(member_lines__id__in=team_line_ids) | Q(led_lines__id__in=team_line_ids)
            ).values_list('id', flat=True))
            if assignee.id not in member_ids:
                return None, '只能分配给本班组员工'
        else:
            member_ids = set(User.objects.filter(
                Q(member_lines__id=line_id) | Q(led_lines__id=line_id)
            ).values_list('id', flat=True))
            if assignee.id not in member_ids:
                return None, '只能分配给本班组员工'

        task.assigned_to = assignee
        task.save()
        creator = getattr(task, 'created_by', None)
        if creator and creator.id not in (assignee.id, leader.id):
            Notification.objects.create(
                user=creator, title='任务已分活',
                content=f'任务「{_title(task_type, task)}」已由 {leader} 分配给 {assignee}',
                task_type=task_type, task_id=task.id,
            )
        Notification.objects.create(
            user=assignee, title='您有新任务',
            content=f'班组长 {leader} 将任务「{_title(task_type, task)}」分配给您',
            task_type=task_type, task_id=task.id,
        )
    return task, None


def claim_team_task(user, task_type, task_id):
    if task_type not in TASK_MODELS or task_type not in my_task_types(user) or (
            task_type == 'repair' and repair_acceptance_only(user)):
        return None, '无权接取该类型任务'
    if not team_member_lines(user).exists() and not is_team_member(user):
        return None, '班组长请使用任务分配功能'

    with transaction.atomic():
        task = _get_task_for_update(task_type, task_id)
        if not task:
            return None, '任务不存在'
        if is_task_finished(task_type, task) or getattr(task, 'status', '') != 'pending':
            return None, '该任务当前状态不可接单'
        line = getattr(task, 'production_line', None)
        line_id = getattr(task, 'production_line_id', None)
        if getattr(task, 'assigned_to_id', None):
            if task.assigned_to_id == user.id:
                return None, '您已接取该任务'
            if not (line and line.leader_id and task.assigned_to_id == line.leader_id):
                return None, '该任务已被接单'
        if getattr(task, 'assigned_group_id', None) and task.assigned_group_id != getattr(user, 'user_group_id', None):
            return None, '该任务仅限指定用户组接单'
        if not _same_factory(user, task):
            return None, '只能接取本工厂的任务'

        all_workshops_gamba = task_type == 'gamba' and getattr(task, 'all_workshops', False)
        if not all_workshops_gamba:
            member_line_ids = set(team_member_lines(user).values_list('id', flat=True))
            led_line_ids = set(team_led_lines(user).values_list('id', flat=True))
            if member_line_ids or led_line_ids:
                if line_id not in member_line_ids and line_id not in led_line_ids:
                    return None, '只能接自己班组的任务'
            else:
                if getattr(task, 'assigned_to_id', None) is not None:
                    if not (is_equipment_domain(user) and _is_pool_task(task)):
                        return None, '该任务需由所属班组接单'
                if not is_team_member(user):
                    return None, '只能接自己班组的任务'
        else:
            if not is_team_member(user):
                return None, '只能接自己班组的任务'

        task.assigned_to = user
        task.save()
        creator = getattr(task, 'created_by', None)
        if creator and creator.id != user.id:
            Notification.objects.create(
                user=creator, title='任务已被接单',
                content=f'任务「{_title(task_type, task)}」已被 {user} 接单',
                task_type=task_type, task_id=task.id,
            )
        if line and line.leader_id and line.leader_id not in (user.id, getattr(creator, 'id', None)):
            Notification.objects.create(
                user=line.leader, title='组员已主动接单',
                content=f'组员 {user} 已接取任务「{_title(task_type, task)}」',
                task_type=task_type, task_id=task.id,
            )
    return task, None
