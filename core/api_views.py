"""微信小程序 REST API 视图 —— 匹配实际模型结构"""
import json
import os
import datetime
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.hashers import make_password
from django.db.models import Q, Count, Sum, Avg, F
from django.db import transaction
from django.utils import timezone

from .models import (
    Factory, Workshop, ProductionLine, Equipment, Department, Role, User, UserGroup, UserToken,
    ProductionTask,
    MaintenanceTask, MaintenanceTemplate, MaintenanceChecklistItem,
    InspectionTask, InspectionTemplate, InspectionChecklistItem, InspectionResult,
    RepairTask, RepairRecord,
    FivesTask, FivesTemplate, FivesChecklistItem, FivesResult,
    RedCardTask,
    TaskAttachment,
    GembaWalkTask, GembaChecklistResult, GembaFinding, Notification,
    DEFAULT_GEMBA_CHECKLIST,
    TaskChecklistItem,
)
from .permissions import (
    my_task_types, my_task_types_for_received, repair_acceptance_only, TASK_TYPE_KEYS, sanitize_group_permissions,
    is_factory_management, is_admin as perm_is_admin, can_create_task,
    is_team_leader, is_team_member, can_assign_team_tasks,
    team_led_lines, team_member_lines, team_lines,
    is_factory_director, is_lean_staff, full_permissions, ALL_MODULE_KEYS,
    is_task_finished,
)
from .team_utils import (
    list_team_tasks, team_members_for_lines, team_members_for_scope,
    serialize_team_member, assign_team_task, claim_team_task,
)
from .api_auth import login_required_api, _get_user_roles


# ===================== 通用辅助 =====================

def _ok(data=None, msg='ok'):
    return JsonResponse({'code': 0, 'msg': msg, 'data': data})


def _err(msg, code=400):
    status = code if isinstance(code, int) and 400 <= code < 600 else 400
    return JsonResponse({'code': code, 'msg': msg}, status=status)


def _page(request):
    try:
        page = int(request.GET.get('page', 1))
        ps = int(request.GET.get('page_size', 20))
    except ValueError:
        page, ps = 1, 20
    return max(1, page), min(max(1, ps), 100)


def _pag(qs, page, ps):
    total = qs.count()
    items = list(qs[(page - 1) * ps: page * ps])
    return items, total, (page * ps < total)


def _dt(dt):
    if dt is None:
        return None
    return dt.strftime('%Y-%m-%d %H:%M') if hasattr(dt, 'strftime') else str(dt)


def _d(d):
    if d is None:
        return None
    if isinstance(d, str):
        return d
    return d.strftime('%Y-%m-%d') if hasattr(d, 'strftime') else str(d)


def _user_name(u):
    if not u:
        return ''
    full = f'{u.last_name}{u.first_name}'.strip()
    return full or u.username


def _perm(user, module, action='view'):
    if module in ('admin', 'admin_data'):
        return perm_is_admin(user)
    if action == 'edit' and module in (
            'production', 'maintenance', 'inspection', 'repair', 'fives', 'redcard', 'gamba'):
        return can_create_task(user, module)
    if perm_is_admin(user) or is_factory_management(user):
        return True
    if module == 'my_tasks':
        return True
    if module in ('repair', 'redcard'):
        return True
    if user.user_group:
        perms = user.user_group.permissions or {}
        if isinstance(perms, str):
            perms = json.loads(perms)
        if isinstance(perms, dict) and module in perms:
            configured = perms[module]
            if isinstance(configured, dict):
                return bool(configured.get(action))
            if isinstance(configured, (list, tuple, set)):
                return action in configured
            return bool(configured)
    roles = _get_user_roles(user)
    maps = {
        'production': ['planner', 'prod_leader', 'group_leader', 'leader', 'repair_leader', 'production', 'admin'],
        'maintenance': ['maintenance_engineer', 'maintenance_leader', 'repair_leader', 'equipment', 'admin'],
        'inspection': ['prod_leader', 'group_leader', 'leader', 'repair_leader', 'equipment', 'production', 'admin'],
        'fives': ['prod_leader', 'group_leader', 'leader', 'repair_leader', 'lean', 'production', 'admin'],
        'data_review': ['prod_leader', 'maintenance_leader', 'repair_leader', 'lean', 'equipment', 'production', 'admin'],
        'gamba': ['prod_leader', 'group_leader', 'leader', 'repair_leader', 'lean', 'equipment', 'admin'],
    }
    return any(r in maps.get(module, []) for r in roles)


def _with_task_extras(view_func):
    """延迟绑定详情扩展包装器（实现定义在文件后部）。"""
    def wrapper(request, task_id, *args, **kwargs):
        response = view_func(request, task_id, *args, **kwargs)
        return _attach_task_extras_response(request, task_id, response)
    return wrapper


# ===================== 状态标签 =====================

LABELS = {
    'production': {'pending': '待执行', 'in_progress': '进行中', 'done': '已完成'},
    'maintenance': {'pending': '待执行', 'in_progress': '进行中', 'done': '已完成'},
    'inspection': {'pending': '待执行', 'in_progress': '进行中', 'done': '已完成'},
    'repair': {
        'pending': '待处理', 'accepted': '已接单', 'repairing': '维修中',
        'suspended': '已挂起', 'pending_acceptance': '待验收',
        'passed': '已通过', 'resolved': '已解决',
    },
    'fives': {'pending': '待执行', 'in_progress': '进行中', 'done': '已完成'},
    'redcard': {'pending': '待处理', 'acknowledged': '已确认', 'resolved': '已解决'},
    'gamba': {'pending': '待执行', 'in_progress': '进行中', 'done': '已完成'},
}


def _label(tp, st):
    return LABELS.get(tp, {}).get(st, st)


# ===================== 级联查询 =====================

@login_required_api
def api_factories(request):
    return _ok(list(Factory.objects.values('id', 'code', 'name')))


@login_required_api
def api_workshops_by_factory(request, factory_id):
    return _ok(list(Workshop.objects.filter(factory_id=factory_id).values('id', 'code', 'name')))


@login_required_api
def api_lines_by_workshop(request, workshop_id):
    return _ok(list(ProductionLine.objects.filter(workshop_id=workshop_id).values('id', 'code', 'name')))


@login_required_api
def api_equipment_by_line(request, line_id):
    return _ok(list(Equipment.objects.filter(production_line_id=line_id).values('id', 'code', 'name')))


@login_required_api
def api_equipment_select_data(request):
    data = []
    factory = getattr(request.user, 'factory', None)
    factories = Factory.objects.filter(id=factory.id) if factory else Factory.objects.all()
    for f in factories:
        fn = {'id': f.id, 'code': f.code, 'name': f.name, 'workshops': []}
        for ws in Workshop.objects.filter(factory=f):
            wn = {'id': ws.id, 'code': ws.code, 'name': ws.name, 'lines': []}
            for line in ProductionLine.objects.filter(workshop=ws):
                ln = {'id': line.id, 'code': line.code, 'name': line.name, 'equipment': []}
                for eq in Equipment.objects.filter(production_line=line):
                    ln['equipment'].append({'id': eq.id, 'code': eq.code, 'name': eq.name})
                wn['lines'].append(ln)
            fn['workshops'].append(wn)
        data.append(fn)
    return _ok(data)


@login_required_api
def api_line_leader(request, line_id):
    try:
        line = ProductionLine.objects.select_related('leader').get(id=line_id)
        return _ok({'id': line.leader_id, 'name': _user_name(line.leader)} if line.leader else None)
    except ProductionLine.DoesNotExist:
        return _err('产线不存在', 404)


@login_required_api
def api_assigned_users(request, line_id):
    users = list(User.objects.filter(is_active=True).values('id', 'username', 'last_name', 'first_name'))
    return _ok(users)


# ===================== 我的任务 =====================

TASK_STATUS_GROUPS = {
    'production': {'pending': ['pending'], 'in_progress': ['in_progress'], 'resolved': ['done']},
    'maintenance': {'pending': ['pending'], 'in_progress': ['in_progress'], 'resolved': ['done']},
    'inspection': {'pending': ['pending'], 'in_progress': ['in_progress'], 'resolved': ['done']},
    'repair': {'pending': ['pending', 'pending_acceptance'], 'in_progress': ['accepted', 'repairing', 'suspended'], 'resolved': ['passed', 'resolved']},
    'fives': {'pending': ['pending'], 'in_progress': ['in_progress'], 'resolved': ['done']},
    'redcard': {'pending': ['pending'], 'in_progress': ['acknowledged'], 'resolved': ['resolved', 'disabled']},
    'gamba': {'pending': ['pending'], 'in_progress': ['in_progress'], 'resolved': ['done']},
}


def _filter_task_status(qs, task_type, status):
    if status not in ('pending', 'in_progress', 'resolved'):
        return qs
    return qs.filter(status__in=TASK_STATUS_GROUPS[task_type][status])


def _task_category(task_type, raw_status):
    for category, raw_values in TASK_STATUS_GROUPS[task_type].items():
        if raw_status in raw_values:
            return category
    return 'pending'


@login_required_api
def api_my_tasks(request):
    user = request.user
    status = request.GET.get('status', '')
    created_only = request.GET.get('scope') == 'created'
    base_q = Q(assigned_to=user) | Q(created_by=user) | Q(suggested_assignee=user)
    if created_only:
        allowed_types = list(TASK_TYPE_KEYS)
        people_q = Q(created_by=user)
    else:
        allowed_types = my_task_types_for_received(user)
        people_q = base_q
    acceptance_only = (not created_only) and repair_acceptance_only(user)
    tasks = []

    for task_type in allowed_types:
        if task_type == 'production':
            qs = ProductionTask.objects.select_related('workshop', 'production_line').filter(
                people_q
            ).order_by('-date')
            qs = _api_scope(qs, user)
            qs = _filter_task_status(qs, 'production', status)
            for t in qs:
                tasks.append({
                    'id': t.id, 'type': 'production',
                    'uid': f'production-{t.id}',
                    'date': _d(t.date), 'time': _dt(t.created_at),
                    'title': t.product_name or '生产任务',
                    'status': _task_category('production', t.status), 'label': _label('production', t.status),
                    'workshop': t.workshop.name if t.workshop else '',
                    'line': t.production_line.name if t.production_line else '',
                    'equipment': '',
                })
        elif task_type == 'maintenance':
            qs = MaintenanceTask.objects.select_related('workshop', 'production_line', 'equipment').filter(
                people_q
            ).order_by('-date')
            qs = _api_scope(qs, user)
            qs = _filter_task_status(qs, 'maintenance', status)
            for t in qs:
                tasks.append({
                    'id': t.id, 'type': 'maintenance',
                    'uid': f'maintenance-{t.id}',
                    'date': _d(t.date), 'time': _dt(t.created_at),
                    'title': f'保养-{t.equipment.name if t.equipment else "未知设备"}',
                    'status': _task_category('maintenance', t.status), 'label': _label('maintenance', t.status),
                    'workshop': t.workshop.name if t.workshop else '',
                    'line': t.production_line.name if t.production_line else '',
                    'equipment': t.equipment.name if t.equipment else '',
                })
        elif task_type == 'inspection':
            qs = InspectionTask.objects.select_related('workshop', 'production_line', 'equipment').filter(
                people_q
            ).order_by('-date')
            qs = _api_scope(qs, user)
            qs = _filter_task_status(qs, 'inspection', status)
            for t in qs:
                tasks.append({
                    'id': t.id, 'type': 'inspection',
                    'uid': f'inspection-{t.id}',
                    'date': _d(t.date), 'time': _dt(t.created_at),
                    'title': f'点检-{t.equipment.name if t.equipment else "未知设备"}',
                    'status': _task_category('inspection', t.status), 'label': _label('inspection', t.status),
                    'workshop': t.workshop.name if t.workshop else '',
                    'line': t.production_line.name if t.production_line else '',
                    'equipment': t.equipment.name if t.equipment else '',
                })
        elif task_type == 'repair':
            if acceptance_only:
                # 生产/非设备域用户只看到“已完成待我验收”的维修工单
                if status in ('', 'pending'):
                    qs = RepairTask.objects.select_related('workshop', 'production_line', 'equipment').filter(
                        status='pending_acceptance', created_by=user
                    )
                    qs = _api_scope(qs, user)
                    for t in qs:
                        tasks.append({
                            'id': t.id, 'type': 'repair', 'uid': f'repair-{t.id}',
                            'date': _d(t.date), 'time': _dt(t.created_at),
                            'title': t.fault_description or '维修任务',
                            'status': 'pending', 'label': _label('repair', t.status),
                            'workshop': t.workshop.name if t.workshop else '',
                            'line': t.production_line.name if t.production_line else '',
                            'equipment': t.equipment.name if t.equipment else '',
                        })
                continue
            repair_q = people_q
            if not created_only:
                repair_q |= Q(additional_engineers=user) | Q(transferred_to=user)
                for rec in RepairRecord.objects.filter(engineer=user).values_list('task_id', flat=True):
                    repair_q |= Q(id=rec)
            qs = RepairTask.objects.select_related('workshop', 'production_line', 'equipment').filter(
                repair_q
            ).distinct().order_by('-date')
            qs = _api_scope(qs, user)
            if status == 'resolved':
                qs = qs.filter(status__in=['passed', 'resolved'])
            elif status == 'in_progress':
                qs = qs.filter(status__in=['accepted', 'repairing', 'suspended'])
            elif status == 'pending':
                # 待验收工单只出现在发起人待办中，维修工程师不再继续操作
                qs = qs.filter(Q(status='pending') | Q(status='pending_acceptance', created_by=user))
            else:
                qs = qs.exclude(Q(status='pending_acceptance') & ~Q(created_by=user))
            for t in qs:
                s = t.status
                if s in ['passed', 'resolved']:
                    cat = 'resolved'
                elif s in ['accepted', 'repairing', 'suspended']:
                    cat = 'in_progress'
                else:
                    cat = 'pending'
                tasks.append({
                    'id': t.id, 'type': 'repair', 'uid': f'repair-{t.id}',
                    'date': _d(t.date), 'time': _dt(t.created_at),
                    'title': t.fault_description or '维修任务',
                    'status': cat, 'label': _label('repair', s),
                    'workshop': t.workshop.name if t.workshop else '',
                    'line': t.production_line.name if t.production_line else '',
                    'equipment': t.equipment.name if t.equipment else '',
                })
        elif task_type == 'fives':
            qs = FivesTask.objects.select_related('workshop', 'production_line').filter(
                people_q
            ).order_by('-date')
            qs = _api_scope(qs, user)
            qs = _filter_task_status(qs, 'fives', status)
            for t in qs:
                tasks.append({
                    'id': t.id, 'type': 'fives',
                    'uid': f'fives-{t.id}',
                    'date': _d(t.date), 'time': _dt(t.created_at),
                    'title': getattr(t.fives_display(), 'name', '5S任务') if hasattr(t, 'fives_display') else '5S任务',
                    'status': _task_category('fives', t.status), 'label': _label('fives', t.status),
                    'workshop': t.workshop.name if t.workshop else '',
                    'line': t.production_line.name if t.production_line else '',
                    'equipment': '',
                })
        elif task_type == 'redcard':
            qs = RedCardTask.objects.select_related('workshop', 'production_line').filter(
                people_q
            ).order_by('-date')
            qs = _api_scope(qs, user)
            qs = _filter_task_status(qs, 'redcard', status)
            for t in qs:
                s = t.status
                tasks.append({
                    'id': t.id, 'type': 'redcard',
                    'uid': f'redcard-{t.id}',
                    'date': _d(t.date), 'time': _dt(t.created_at),
                    'title': t.problem_description or '红牌任务',
                    'status': _task_category('redcard', s), 'label': _label('redcard', s),
                    'workshop': t.workshop.name if t.workshop else '',
                    'line': t.production_line.name if t.production_line else '',
                    'equipment': '',
                })
        elif task_type == 'gamba':
            if created_only:
                gamba_q = Q(created_by=user)
            else:
                # 巡线任务仅在有指派/建议/用户组匹配时进入个人待办
                gamba_q = Q(assigned_to=user) | Q(suggested_assignee=user)
                if getattr(user, 'user_group_id', None):
                    gamba_q |= Q(assigned_group_id=user.user_group_id)
                if perm_is_admin(user) or is_factory_management(user):
                    gamba_q |= Q(created_by=user)
            qs = GembaWalkTask.objects.select_related('workshop', 'production_line').filter(
                gamba_q
            ).order_by('-date')
            qs = _api_scope(qs, user)
            qs = _filter_task_status(qs, 'gamba', status)
            for t in qs:
                tasks.append({
                    'id': t.id, 'type': 'gamba',
                    'uid': f'gamba-{t.id}',
                    'date': _d(t.date), 'time': _dt(t.created_at),
                    'title': t.title or '巡线任务',
                    'status': _task_category('gamba', t.status), 'label': _label('gamba', t.status),
                    'workshop': '全部车间' if t.all_workshops else (t.workshop.name if t.workshop else ''),
                    'line': t.production_line.name if t.production_line else '',
                    'equipment': '',
                })

    # 补充接单相关字段，便于列表展示建议接单人/用户组
    for item in tasks:
        model = {
            'production': ProductionTask, 'maintenance': MaintenanceTask,
            'inspection': InspectionTask, 'repair': RepairTask,
            'fives': FivesTask, 'redcard': RedCardTask, 'gamba': GembaWalkTask,
        }[item['type']]
        obj = model.objects.select_related('assigned_to', 'suggested_assignee', 'assigned_group').filter(pk=item['id']).first()
        item['can_delete'] = _task_can_delete(user, item['type'], obj)
        if obj:
            item['assigned_name'] = _user_name(getattr(obj, 'assigned_to', None))
            item['suggested_name'] = _user_name(getattr(obj, 'suggested_assignee', None))
            item['assigned_group_name'] = getattr(getattr(obj, 'assigned_group', None), 'name', '') or ''
            item['is_unassigned'] = getattr(obj, 'assigned_to_id', None) is None
    tasks.sort(key=lambda x: x.get('date') or '', reverse=True)
    return _ok({'tasks': tasks, 'total': len(tasks), 'allowed_types': allowed_types})


# ===================== 生产任务 API =====================

@login_required_api
def api_production_list(request):
    page, ps = _page(request)
    qs = ProductionTask.objects.select_related('workshop', 'production_line', 'assigned_to').order_by('-date', '-id')
    qs = _api_scope(qs, request.user)
    items, total, has_more = _pag(qs, page, ps)
    data = [{
        'id': t.id, 'date': _d(t.date),
        'workshop_name': t.workshop.name if t.workshop else '',
        'line_name': t.production_line.name if t.production_line else '',
        'product_name': t.product_name or '',
        'planned_qty': t.planned_quantity or 0,
        'actual_qty': t.actual_quantity or 0,
        'status': t.status, 'status_label': _label('production', t.status),
        'assigned_name': _user_name(t.assigned_to),
    } for t in items]
    return _ok({'items': data, 'total': total, 'has_more': has_more, 'page': page})


@login_required_api
@_with_task_extras
def api_production_detail(request, task_id):
    try:
        t = ProductionTask.objects.select_related('workshop', 'production_line', 'assigned_to', 'created_by').get(id=task_id)
    except ProductionTask.DoesNotExist:
        return _err('任务不存在', 404)
    if not _api_task_allowed(request.user, t):
        return _err('无权访问', 403)
    return _ok({
        'id': t.id, 'date': _d(t.date),
        'workshop': {'id': t.workshop_id, 'name': t.workshop.name} if t.workshop else None,
        'line': {'id': t.production_line_id, 'name': t.production_line.name} if t.production_line else None,
        'product_name': t.product_name or '',
        'planned_quantity': t.planned_quantity or 0,
        'actual_quantity': t.actual_quantity or 0,
        'actual_product_name': t.actual_product_name or '',
        'status': t.status, 'status_label': _label('production', t.status),
        'assigned_to': {'id': t.assigned_to_id, 'name': _user_name(t.assigned_to)},
        'created_by': {'id': t.created_by_id, 'name': _user_name(t.created_by)},
        'created_at': _dt(t.created_at),
    })


@csrf_exempt
@login_required_api
def api_production_update_status(request, task_id):
    try:
        t = ProductionTask.objects.get(id=task_id)
    except ProductionTask.DoesNotExist:
        return _err('任务不存在', 404)
    if not _api_task_allowed(request.user, t):
        return _err('无权访问', 403)
    body = json.loads(request.body)
    ns = body.get('status', '')
    if ns == 'in_progress' and t.status == 'pending':
        t.status = 'in_progress'
    elif ns == 'done':
        t.status = 'done'
        t.actual_quantity = body.get('actual_quantity', t.actual_quantity)
    else:
        return _err('无效的状态值')
    t.save()
    return _ok({'status': t.status, 'status_label': _label('production', t.status)})


# ===================== 保养任务 API =====================

@login_required_api
def api_maintenance_list(request):
    page, ps = _page(request)
    qs = MaintenanceTask.objects.select_related('workshop', 'production_line', 'equipment', 'assigned_to', 'template').order_by('-date', '-id')
    qs = _api_scope(qs, request.user)
    items, total, has_more = _pag(qs, page, ps)
    data = [{
        'id': t.id, 'date': _d(t.date),
        'workshop_name': t.workshop.name if t.workshop else '',
        'line_name': t.production_line.name if t.production_line else '',
        'equipment_name': t.equipment.name if t.equipment else '',
        'template_name': t.template.name if t.template else '',
        'status': t.status, 'status_label': _label('maintenance', t.status),
        'assigned_name': _user_name(t.assigned_to),
    } for t in items]
    return _ok({'items': data, 'total': total, 'has_more': has_more, 'page': page})


@login_required_api
@_with_task_extras
def api_maintenance_detail(request, task_id):
    try:
        t = MaintenanceTask.objects.select_related('workshop', 'production_line', 'equipment', 'assigned_to', 'template').get(id=task_id)
    except MaintenanceTask.DoesNotExist:
        return _err('任务不存在', 404)
    if not _api_task_allowed(request.user, t):
        return _err('无权访问', 403)

    items = []
    if t.template:
        for ci in MaintenanceChecklistItem.objects.filter(template=t.template).order_by('sort_order'):
            items.append({'id': ci.id, 'content': ci.content or '', 'standard': ci.standard or ''})

    results = []
    for ci in MaintenanceChecklistItem.objects.filter(task=t).order_by('sort_order'):
        results.append({
            'id': ci.id, 'content': ci.content or '', 'standard': ci.standard or '',
            'result': ci.result or '', 'remark': ci.remark or '',
        })

    return _ok({
        'id': t.id, 'date': _d(t.date),
        'workshop': {'id': t.workshop_id, 'name': t.workshop.name} if t.workshop else None,
        'line': {'id': t.production_line_id, 'name': t.production_line.name} if t.production_line else None,
        'equipment': {'id': t.equipment_id, 'name': t.equipment.name, 'code': t.equipment.code} if t.equipment else None,
        'template': {'id': t.template_id, 'name': t.template.name} if t.template else None,
        'frequency': (t.template.get_frequency_display() if t.template else '') or '',
        'frequency_key': (t.template.frequency if t.template else '') or '',
        'status': t.status, 'status_label': _label('maintenance', t.status),
        'assigned_to': {'id': t.assigned_to_id, 'name': _user_name(t.assigned_to)} if t.assigned_to else None,
        'anomaly_notes': t.anomaly_notes or '',
        'check_items': items,
        'check_results': results,
    })


@csrf_exempt
@login_required_api
def api_maintenance_execute(request, task_id):
    try:
        t = MaintenanceTask.objects.get(id=task_id)
    except MaintenanceTask.DoesNotExist:
        return _err('任务不存在', 404)
    if not _api_task_allowed(request.user, t):
        return _err('无权访问', 403)
    body = json.loads(request.body)
    if t.status == 'pending':
        t.status = 'in_progress'

    # 保存检查结果
    check_results = body.get('check_results', [])
    for cr in check_results:
        item_id = cr.get('id')
        if item_id:
            try:
                ci = MaintenanceChecklistItem.objects.get(id=item_id, template=t.template)
                ci.result = cr.get('result', '')
                ci.remark = cr.get('remark', '')
                ci.task = t
                ci.save()
            except MaintenanceChecklistItem.DoesNotExist:
                pass

    if body.get('action') == 'done' or body.get('complete'):
        t.status = 'done'
        t.completed_at = timezone.now()
    if 'anomaly_notes' in body:
        t.anomaly_notes = body['anomaly_notes']
    t.save()
    return _ok({'status': t.status, 'status_label': _label('maintenance', t.status)})


# ===================== 点检任务 API =====================

@login_required_api
def api_inspection_list(request):
    page, ps = _page(request)
    qs = InspectionTask.objects.select_related('workshop', 'production_line', 'equipment', 'assigned_to', 'template').order_by('-date', '-id')
    qs = _api_scope(qs, request.user)
    items, total, has_more = _pag(qs, page, ps)
    data = [{
        'id': t.id, 'date': _d(t.date),
        'workshop_name': t.workshop.name if t.workshop else '',
        'line_name': t.production_line.name if t.production_line else '',
        'equipment_name': t.equipment.name if t.equipment else '',
        'template_name': t.template.name if t.template else '',
        'frequency': t.get_frequency_display() or '',
        'status': t.status, 'status_label': _label('inspection', t.status),
        'triggers_repair': t.triggers_repair or False,
        'assigned_name': _user_name(t.assigned_to),
    } for t in items]
    return _ok({'items': data, 'total': total, 'has_more': has_more, 'page': page})


@login_required_api
@_with_task_extras
def api_inspection_detail(request, task_id):
    try:
        t = InspectionTask.objects.select_related('workshop', 'production_line', 'equipment', 'assigned_to', 'template').get(id=task_id)
    except InspectionTask.DoesNotExist:
        return _err('任务不存在', 404)
    if not _api_task_allowed(request.user, t):
        return _err('无权访问', 403)

    items = []
    if t.template:
        for ci in InspectionChecklistItem.objects.filter(template=t.template).order_by('sort_order'):
            items.append({'id': ci.id, 'content': ci.content or '', 'standard': ci.standard or ''})

    results = list(InspectionResult.objects.filter(task=t).order_by('sort_order').values(
        'id', 'content', 'standard', 'result', 'remark', 'sort_order'
    ))

    return _ok({
        'id': t.id, 'date': _d(t.date),
        'workshop': {'id': t.workshop_id, 'name': t.workshop.name} if t.workshop else None,
        'line': {'id': t.production_line_id, 'name': t.production_line.name} if t.production_line else None,
        'equipment': {'id': t.equipment_id, 'name': t.equipment.name, 'code': t.equipment.code} if t.equipment else None,
        'template': {'id': t.template_id, 'name': t.template.name} if t.template else None,
        'frequency': t.get_frequency_display() or '',
        'frequency_key': t.frequency or '',
        'status': t.status, 'status_label': _label('inspection', t.status),
        'triggers_repair': t.triggers_repair or False,
        'assigned_to': {'id': t.assigned_to_id, 'name': _user_name(t.assigned_to)} if t.assigned_to else None,
        'check_items': items,
        'check_results': results,
    })


@csrf_exempt
@login_required_api
def api_inspection_execute(request, task_id):
    try:
        t = InspectionTask.objects.get(id=task_id)
    except InspectionTask.DoesNotExist:
        return _err('任务不存在', 404)
    if not _api_task_allowed(request.user, t):
        return _err('无权访问', 403)
    body = json.loads(request.body)
    if t.status == 'pending':
        t.status = 'in_progress'

    check_results = body.get('check_results', [])
    for cr in check_results:
        item_id = cr.get('id')
        if item_id:
            try:
                ci = InspectionChecklistItem.objects.get(id=item_id, template=t.template)
                InspectionResult.objects.update_or_create(
                    task=t, content=ci.content, standard=ci.standard,
                    defaults={'result': cr.get('result', ''), 'remark': cr.get('remark', ''), 'sort_order': ci.sort_order}
                )
            except InspectionChecklistItem.DoesNotExist:
                pass

    if body.get('action') == 'done' or body.get('complete'):
        t.status = 'done'
    t.save()

    if body.get('create_repair') and t.equipment_id:
        repair = RepairTask.objects.create(
            date=datetime.date.today(),
            workshop=t.workshop, production_line=t.production_line,
            equipment=t.equipment,
            fault_description=body.get('repair_desc', '点检异常触发'),
            status='pending', created_by=request.user,
        )
        return _ok({'status': t.status, 'repair_id': repair.id, 'msg': '已创建维修工单'})

    return _ok({'status': t.status, 'status_label': _label('inspection', t.status)})


# ===================== 维修任务 API =====================

@login_required_api
def api_repair_list(request):
    page, ps = _page(request)
    qs = RepairTask.objects.select_related('workshop', 'production_line', 'equipment', 'assigned_to', 'created_by').order_by('-date', '-id')
    qs = _api_scope(qs, request.user)
    items, total, has_more = _pag(qs, page, ps)
    data = [{
        'id': t.id, 'date': _d(t.date),
        'workshop_name': t.workshop.name if t.workshop else '',
        'line_name': t.production_line.name if t.production_line else '',
        'equipment_name': t.equipment.name if t.equipment else '',
        'fault_description': t.fault_description or '',
        'status': t.status, 'status_label': _label('repair', t.status),
        'estimated_duration': t.estimated_duration or '',
        'total_repair_time': t.total_repair_time or '',
        'assigned_name': _user_name(t.assigned_to),
    } for t in items]
    return _ok({'items': data, 'total': total, 'has_more': has_more, 'page': page})


@login_required_api
@_with_task_extras
def api_repair_detail(request, task_id):
    try:
        t = RepairTask.objects.select_related('workshop', 'production_line', 'equipment', 'assigned_to', 'created_by').get(id=task_id)
    except RepairTask.DoesNotExist:
        return _err('任务不存在', 404)
    if not _api_task_allowed(request.user, t):
        return _err('无权访问', 403)

    records = []
    for rec in RepairRecord.objects.filter(task=t).select_related('engineer').order_by('start_time'):
        records.append({
            'id': rec.id,
            'engineer_name': _user_name(rec.engineer),
            'start_time': _dt(rec.start_time),
            'end_time': _dt(rec.end_time),
            'duration': rec.duration or '',
            'is_rework': rec.is_rework or False,
        })

    # 附加工程师
    add_eng = []
    for u in t.additional_engineers.all():
        add_eng.append({'id': u.id, 'name': _user_name(u)})

    return _ok({
        'id': t.id, 'date': _d(t.date),
        'workshop': {'id': t.workshop_id, 'name': t.workshop.name} if t.workshop else None,
        'line': {'id': t.production_line_id, 'name': t.production_line.name} if t.production_line else None,
        'equipment': {'id': t.equipment_id, 'name': t.equipment.name, 'code': t.equipment.code} if t.equipment else None,
        'fault_description': t.fault_description or '',
        'possible_cause': t.possible_cause or '',
        'contact_name': t.contact_name or '',
        'contact_phone': t.contact_phone or '',
        'status': t.status, 'status_label': _label('repair', t.status),
        'estimated_duration': t.estimated_duration or '',
        'total_repair_time': t.total_repair_time or '',
        'service_score': t.service_score,
        'acceptance_result': t.acceptance_result or '',
        'fault_cause': t.fault_cause or '',
        'solution': t.solution or '',
        'consumed_parts': t.consumed_parts or '',
        'can_accept': bool(t.created_by_id and request.user.id == t.created_by_id and t.status == 'pending_acceptance'),
        'suspension_reason': t.suspension_reason or '',
        'needs_spare_parts': t.needs_spare_parts or False,
        'spare_parts_detail': t.spare_parts_detail or '',
        'assigned_to': {'id': t.assigned_to_id, 'name': _user_name(t.assigned_to)} if t.assigned_to else None,
        'created_by': {'id': t.created_by_id, 'name': _user_name(t.created_by)} if t.created_by else None,
        'repair_records': records,
        'additional_engineers': add_eng,
    })


@csrf_exempt
@login_required_api
def api_repair_action(request, task_id):
    try:
        t = RepairTask.objects.select_related('created_by', 'assigned_to', 'equipment').get(id=task_id)
    except RepairTask.DoesNotExist:
        return _err('任务不存在', 404)
    if not _api_task_allowed(request.user, t):
        return _err('无权访问', 403)
    user = request.user
    try:
        body = json.loads(request.body or '{}')
    except (TypeError, ValueError):
        body = {}
    action = body.get('action', '')
    now = timezone.now()

    if action == 'accept':
        if t.status != 'pending':
            return _err('当前状态不可接单')
        t.status = 'accepted'
        t.assigned_to = user
        Notification.objects.create(
            user=t.created_by, title='维修任务已接单',
            content=f'{_user_name(user)} 已接单：{t.fault_description[:40]}',
            task_type='repair', task_id=t.id,
        )
    elif action == 'start':
        if t.status not in ('pending', 'accepted', 'repairing'):
            return _err('当前状态不可开始维修')
        if t.status == 'pending':
            t.assigned_to = user
        t.status = 'repairing'
        if not t.start_time:
            t.start_time = now
        RepairRecord.objects.create(task=t, engineer=user, start_time=now)
    elif action == 'suspend':
        if t.status != 'repairing':
            return _err('只有维修中任务可以挂起')
        t.status = 'suspended'
        rec = RepairRecord.objects.filter(task=t, end_time__isnull=True).last()
        if rec:
            rec.end_time = now
            rec.save()
        t.suspension_reason = body.get('suspension_reason', '')
    elif action == 'resume':
        if t.status != 'suspended':
            return _err('只有已挂起任务可以恢复')
        t.status = 'repairing'
        RepairRecord.objects.create(task=t, engineer=user, start_time=now)
    elif action in ('submit_acceptance', 'finish'):
        if t.status not in ('repairing', 'accepted', 'in_progress'):
            return _err('当前状态不可提交验收')
        solution = (body.get('solution') or '').strip()
        consumed_parts = (body.get('consumed_parts') or '').strip()
        if not solution:
            return _err('请填写解决方案')
        if not consumed_parts:
            return _err('请填写消耗备件，没有可填“无”')
        t.solution = solution
        t.consumed_parts = consumed_parts
        t.status = 'pending_acceptance'
        t.acceptance_result = 'pending'
        t.end_time = now
        rec = RepairRecord.objects.filter(task=t, end_time__isnull=True).last()
        if rec:
            rec.end_time = now
            if rec.start_time:
                rec.duration = str(int((now - rec.start_time).total_seconds()))
            rec.save()
        if t.created_by_id:
            Notification.objects.create(
                user=t.created_by, title='维修待验收',
                content=f'维修任务「{t.fault_description[:40]}」已完成，请验收并评分',
                task_type='repair', task_id=t.id,
            )
    elif action in ('pass', 'reject', 'acceptance'):
        if not t.created_by_id or user.id != t.created_by_id:
            return _err('仅工单发起人可以验收或返修', 403)
        if t.status != 'pending_acceptance':
            return _err('当前任务不是待验收状态')
        try:
            score = int(body.get('score', body.get('service_score')))
        except (TypeError, ValueError):
            return _err('请填写 0-5 的评分')
        if score < 0 or score > 5:
            return _err('评分范围必须是 0-5')
        t.service_score = score
        if action == 'reject' or body.get('acceptance_result') == 'failed':
            t.acceptance_result = 'failed'
            t.status = 'repairing'
            t.end_time = None
            RepairRecord.objects.create(
                task=t, engineer=t.assigned_to, start_time=now, is_rework=True,
            )
            if t.assigned_to_id:
                Notification.objects.create(
                    user=t.assigned_to, title='维修返修通知',
                    content=f'工单发起人要求返修：{t.fault_description[:40]}',
                    task_type='repair', task_id=t.id,
                )
            msg = '已退回返修'
        else:
            t.acceptance_result = 'passed'
            t.status = 'passed'
            t.resolved_at = now
            if t.assigned_to_id:
                Notification.objects.create(
                    user=t.assigned_to, title='维修验收通过',
                    content=f'维修任务「{t.fault_description[:40]}」验收通过，评分 {score}',
                    task_type='repair', task_id=t.id,
                )
            msg = '验收通过'
        t.save()
        return _ok({'status': t.status, 'status_label': _label('repair', t.status)}, msg)
    elif action == 'add_engineer':
        uid = body.get('user_id')
        if uid:
            u = User.objects.filter(id=uid).first()
            if u:
                t.additional_engineers.add(u)
    elif action == 'transfer':
        tid = body.get('user_id')
        if tid:
            t.transferred_to_id = tid
            t.assigned_to_id = tid
    else:
        return _err(f'未知操作: {action}')
    t.save()
    return _ok({'status': t.status, 'status_label': _label('repair', t.status)})


# ===================== 5S 任务 API =====================

@login_required_api
def api_fives_list(request):
    page, ps = _page(request)
    qs = FivesTask.objects.select_related('workshop', 'production_line', 'assigned_to').order_by('-date', '-id')
    qs = _api_scope(qs, request.user)
    items, total, has_more = _pag(qs, page, ps)
    data = [{
        'id': t.id, 'date': _d(t.date),
        'workshop_name': t.workshop.name if t.workshop else '',
        'line_name': t.production_line.name if t.production_line else '',
        'status': t.status, 'status_label': _label('fives', t.status),
        'assigned_name': _user_name(t.assigned_to),
    } for t in items]
    return _ok({'items': data, 'total': total, 'has_more': has_more, 'page': page})


@login_required_api
@_with_task_extras
def api_fives_detail(request, task_id):
    try:
        t = FivesTask.objects.select_related('workshop', 'production_line', 'assigned_to').get(id=task_id)
    except FivesTask.DoesNotExist:
        return _err('任务不存在', 404)
    if not _api_task_allowed(request.user, t):
        return _err('无权访问', 403)

    results = list(FivesResult.objects.filter(task=t).order_by('sort_order').values(
        'id', 'content', 'standard', 'result', 'remark', 'sort_order'
    ))

    return _ok({
        'id': t.id, 'date': _d(t.date),
        'workshop': {'id': t.workshop_id, 'name': t.workshop.name} if t.workshop else None,
        'line': {'id': t.production_line_id, 'name': t.production_line.name} if t.production_line else None,
        'status': t.status, 'status_label': _label('fives', t.status),
        'assigned_to': {'id': t.assigned_to_id, 'name': _user_name(t.assigned_to)} if t.assigned_to else None,
        'check_results': results,
    })


@csrf_exempt
@login_required_api
def api_fives_update_status(request, task_id):
    try:
        t = FivesTask.objects.get(id=task_id)
    except FivesTask.DoesNotExist:
        return _err('任务不存在', 404)
    if not _api_task_allowed(request.user, t):
        return _err('无权访问', 403)
    try:
        body = json.loads(request.body or '{}')
    except (TypeError, ValueError):
        return _err('参数错误')
    action = body.get('action', '')
    if action == 'in_progress':
        t.status = 'in_progress'
    elif action == 'done':
        t.status = 'done'
    elif action == 'save' and t.status == 'pending':
        t.status = 'in_progress'

    # 兼容 check_results 列表与 results/remarks 映射两种载体
    rows = body.get('check_results') or []
    if not rows and isinstance(body.get('results'), dict):
        rows = []
        remarks = body.get('remarks') or {}
        for r in t.results.all():
            key = str(r.id)
            if key in body['results'] or key in remarks:
                rows.append({
                    'id': r.id, 'content': r.content, 'standard': r.standard,
                    'result': body['results'].get(key, r.result),
                    'remark': remarks.get(key, r.remark),
                })
    for cr in rows:
        if not isinstance(cr, dict):
            continue
        result_id = cr.get('id')
        result_val = cr.get('result') or 'pending'
        remark_val = cr.get('remark', '')
        if result_id:
            obj = FivesResult.objects.filter(id=result_id, task=t).first()
            if obj:
                obj.result = result_val
                obj.remark = remark_val
                obj.save()
                continue
        FivesResult.objects.update_or_create(
            task=t, content=cr.get('content', ''), standard=cr.get('standard', ''),
            defaults={'result': result_val, 'remark': remark_val, 'sort_order': cr.get('sort_order', 0)}
        )
    t.save()
    return _ok({'status': t.status, 'status_label': _label('fives', t.status)})


# ===================== 红牌任务 API =====================

@login_required_api
def api_redcard_list(request):
    page, ps = _page(request)
    qs = RedCardTask.objects.select_related('workshop', 'production_line', 'assigned_to').order_by('-date', '-id')
    qs = _api_scope(qs, request.user)
    items, total, has_more = _pag(qs, page, ps)
    data = [{
        'id': t.id, 'date': _d(t.date),
        'workshop_name': t.workshop.name if t.workshop else '',
        'line_name': t.production_line.name if t.production_line else '',
        'problem_description': t.problem_description or '',
        'estimated_resolution_time': _dt(t.estimated_resolution_time),
        'status': t.status, 'status_label': _label('redcard', t.status),
        'assigned_name': _user_name(t.assigned_to),
    } for t in items]
    return _ok({'items': data, 'total': total, 'has_more': has_more, 'page': page})


@login_required_api
@_with_task_extras
def api_redcard_detail(request, task_id):
    try:
        t = RedCardTask.objects.select_related('workshop', 'production_line', 'assigned_to', 'created_by').get(id=task_id)
    except RedCardTask.DoesNotExist:
        return _err('任务不存在', 404)
    if not _api_task_allowed(request.user, t):
        return _err('无权访问', 403)
    return _ok({
        'id': t.id, 'date': _d(t.date),
        'workshop': {'id': t.workshop_id, 'name': t.workshop.name} if t.workshop else None,
        'line': {'id': t.production_line_id, 'name': t.production_line.name} if t.production_line else None,
        'problem_description': t.problem_description or '',
        'estimated_resolution_time': _dt(t.estimated_resolution_time),
        'resolution_detail': t.resolution_detail or '',
        'status': t.status, 'status_label': _label('redcard', t.status),
        'assigned_to': {'id': t.assigned_to_id, 'name': _user_name(t.assigned_to)} if t.assigned_to else None,
        'created_by': {'id': t.created_by_id, 'name': _user_name(t.created_by)} if t.created_by else None,
        'resolved_at': _dt(t.resolved_at),
    })


@csrf_exempt
@login_required_api
def api_redcard_update_status(request, task_id):
    try:
        t = RedCardTask.objects.get(id=task_id)
    except RedCardTask.DoesNotExist:
        return _err('任务不存在', 404)
    if not _api_task_allowed(request.user, t):
        return _err('无权访问', 403)
    body = json.loads(request.body)
    action = body.get('action', '')
    if action == 'acknowledge':
        t.status = 'acknowledged'
    elif action == 'resolve':
        t.status = 'resolved'
        t.resolved_at = timezone.now()
        t.resolution_detail = body.get('resolution_detail', t.resolution_detail)
    elif action == 'close':
        if not _perm(request.user, 'redcard', 'edit'):
            return _err('无权限', 403)
        t.status = 'disabled'
        t.resolved_at = timezone.now()
        t.resolution_detail = body.get('resolution_detail', t.resolution_detail)
    t.save()
    return _ok({'status': t.status, 'status_label': _label('redcard', t.status)})


def _stats_start_datetime(week_start):
    """获取数据复盘起始时间（时区感知），避免 naive datetime 警告。"""
    today = timezone.localdate()
    if week_start == 'last7':
        day = today - datetime.timedelta(days=7)
    elif week_start == 'last30':
        day = today - datetime.timedelta(days=30)
    else:
        try:
            day = datetime.datetime.strptime(week_start, '%Y-%m-%d').date()
        except (TypeError, ValueError):
            day = today - datetime.timedelta(days=7)
    return timezone.make_aware(datetime.datetime.combine(day, datetime.time.min))


# ===================== 数据复盘 API =====================

@login_required_api
def api_stats(request):
    if not _perm(request.user, 'data_review', 'view'):
        return _err('无权限', 403)
    week_start = request.GET.get('week_start', 'all')
    can_view_engineer_profile = bool(
        set(_get_user_roles(request.user)) & {'admin', 'maintenance_leader'}
    )
    factory = None if (request.user.is_superuser or getattr(request.user, 'can_manage', False)) \
        else getattr(request.user, 'factory', None)

    def apply_filter(qs, field='date'):
        if week_start == 'all':
            filtered = qs
        else:
            start = _stats_start_datetime(week_start)
            filtered = qs.filter(**{f'{field}__gte': start})
        if factory:
            filtered = filtered.filter(workshop__factory=factory)
        return filtered

    # 按车间故障统计
    base = apply_filter(RepairTask.objects.filter(status__in=['passed', 'resolved']).select_related('workshop'))
    ws_faults = {}
    for t in base:
        if t.workshop:
            wid = t.workshop_id
            if wid not in ws_faults:
                ws_faults[wid] = {'name': t.workshop.name, 'id': wid, 'count': 0}
            ws_faults[wid]['count'] += 1

    # Top5 故障类型
    fault_types = {}
    for t in base:
        label = (t.fault_description or '未分类')[:30]
        if label not in fault_types:
            fault_types[label] = {'name': label, 'count': 0, 'equipment': []}
        fault_types[label]['count'] += 1
        eq_name = t.equipment.name if t.equipment else ''
        if eq_name not in fault_types[label]['equipment']:
            fault_types[label]['equipment'].append(eq_name)
    top5 = sorted(fault_types.values(), key=lambda x: x['count'], reverse=True)[:5]

    # 红牌 Top3
    rc_base = apply_filter(RedCardTask.objects.filter(status='resolved').select_related('production_line'))
    rc_lines = {}
    for t in rc_base:
        if t.production_line:
            lid = t.production_line_id
            if lid not in rc_lines:
                rc_lines[lid] = {'name': t.production_line.name, 'line_id': lid, 'count': 0}
            rc_lines[lid]['count'] += 1
    rc_top3 = sorted(rc_lines.values(), key=lambda x: x['count'], reverse=True)[:3]

    # 维修工程师绩效
    engs = {}
    for t in base:
        records = RepairRecord.objects.filter(task=t).select_related('engineer')
        for rec in records:
            if rec.engineer:
                eid = rec.engineer_id
                if eid not in engs:
                    role_name = rec.engineer.role.name if rec.engineer.role else ''
                    if '工程师' not in role_name and '维修' not in role_name and not rec.engineer.is_superuser:
                        continue
                    engs[eid] = {
                        'name': _user_name(rec.engineer),
                        'total_time': 0.0, 'equipment_count': 0,
                        'avg_score': 0.0, 'task_count': 0, 'scores': [],
                        'equipment_set': set(),
                    }
                if eid in engs:
                    if rec.start_time and rec.end_time:
                        dur = (rec.end_time - rec.start_time).total_seconds() / 3600
                        engs[eid]['total_time'] += round(dur, 2)
                    if t.equipment_id:
                        engs[eid]['equipment_set'].add(t.equipment_id)
                    if t.service_score and t.service_score > 0:
                        engs[eid]['scores'].append(t.service_score)

    if can_view_engineer_profile:
        for eid in engs:
            eng = engs[eid]
            eng['equipment_count'] = len(eng['equipment_set'])
            eng['task_count'] = RepairRecord.objects.filter(engineer_id=eid).values('task_id').distinct().count()
            if eng['scores']:
                eng['avg_score'] = round(sum(eng['scores']) / len(eng['scores']), 1)
            del eng['equipment_set'], eng['scores']
    else:
        engs = {}

    return _ok({
        'fault_stats': {'workshops': sorted(ws_faults.values(), key=lambda x: x['count'], reverse=True)},
        'top5_faults': top5,
        'redcard_top3': rc_top3,
        'engineer_performance': sorted(engs.values(), key=lambda x: x['total_time'], reverse=True),
    })


@login_required_api
def api_fault_breakdown(request):
    if not _perm(request.user, 'data_review', 'view'):
        return _err('无权限', 403)
    dtype = request.GET.get('type', '')
    tid = request.GET.get('id', '')
    week_start = request.GET.get('week_start', 'all')
    factory = None if (request.user.is_superuser or getattr(request.user, 'can_manage', False)) \
        else getattr(request.user, 'factory', None)

    def time_filter(qs, field='date'):
        if week_start == 'all':
            filtered = qs
        else:
            start = _stats_start_datetime(week_start)
            filtered = qs.filter(**{f'{field}__gte': start})
        if factory:
            filtered = filtered.filter(workshop__factory=factory)
        return filtered

    if dtype == 'workshop':
        qs = time_filter(RepairTask.objects.filter(
            status__in=['passed', 'resolved'], workshop_id=tid
        ).select_related('production_line'))
        lines = {}
        for t in qs:
            if t.production_line:
                lid = t.production_line_id
                if lid not in lines:
                    lines[lid] = {'name': t.production_line.name, 'id': lid, 'count': 0}
                lines[lid]['count'] += 1
        return _ok(sorted(lines.values(), key=lambda x: x['count'], reverse=True))

    elif dtype == 'line':
        qs = time_filter(RepairTask.objects.filter(
            status__in=['passed', 'resolved'], production_line_id=tid
        ).select_related('equipment'))
        eqs = {}
        for t in qs:
            if t.equipment:
                eid = t.equipment_id
                if eid not in eqs:
                    eqs[eid] = {'name': t.equipment.name, 'id': eid, 'count': 0, 'fault_descriptions': []}
                eqs[eid]['count'] += 1
                desc = (t.fault_description or '')[:50]
                if desc and desc not in eqs[eid]['fault_descriptions']:
                    eqs[eid]['fault_descriptions'].append(desc)
        return _ok(sorted(eqs.values(), key=lambda x: x['count'], reverse=True))

    elif dtype == 'equipment':
        qs = time_filter(RepairTask.objects.filter(
            status__in=['passed', 'resolved'], equipment_id=tid
        ))
        faults = {}
        for t in qs:
            label = (t.fault_description or '未分类')[:30]
            if label not in faults:
                faults[label] = {'name': label, 'count': 0}
            faults[label]['count'] += 1
        return _ok({'top_faults': sorted(faults.values(), key=lambda x: x['count'], reverse=True)[:10]})

    elif dtype == 'redcard':
        qs = time_filter(RedCardTask.objects.filter(
            status='resolved', production_line_id=tid
        ).order_by('-date'))
        return _ok([{
            'id': t.id,
            'problem_description': t.problem_description or '',
            'resolution_detail': t.resolution_detail or '',
            'date': _d(t.date),
        } for t in qs[:50]])

    elif dtype == 'equipment_profile':
        try:
            eq = Equipment.objects.select_related('production_line__workshop').get(id=tid)
        except Equipment.DoesNotExist:
            return _err('设备不存在', 404)

        line = eq.production_line
        ws = line.workshop if line else None

        def brief(qs, tp):
            return [{
                'id': t.id, 'date': _d(t.date),
                'status': t.status, 'label': _label(tp, t.status),
                'description': getattr(t, 'fault_description', '') or getattr(t, 'product_name', '') or '',
                'assigned_name': _user_name(getattr(t, 'assigned_to', None)),
            } for t in qs[:20]]

        return _ok({
            'equipment': {
                'id': eq.id, 'code': eq.code, 'name': eq.name,
                'model': eq.model or '', 'supplier': eq.supplier or '',
                'purchase_date': _d(eq.purchase_date), 'status': eq.status,
                'workshop': ws.name if ws else '', 'line': line.name if line else '',
            },
            'maintenance_tasks': brief(MaintenanceTask.objects.filter(equipment=eq).order_by('-date'), 'maintenance'),
            'inspection_tasks': brief(InspectionTask.objects.filter(equipment=eq).order_by('-date'), 'inspection'),
            'repair_tasks': brief(RepairTask.objects.filter(equipment=eq).order_by('-date'), 'repair'),
        })

    elif dtype == 'task_detail':
        return _api_task_detail(tid, request.user)

    return _err('未知类型')


def _api_task_detail(task_id, user=None):
    allowed_fields = {
        'production': ['date', 'workshop', 'production_line', 'product_name',
                       'planned_quantity', 'actual_quantity', 'planned_start_time',
                       'planned_end_time', 'actual_start_time', 'actual_end_time', 'status'],
        'maintenance': ['date', 'workshop', 'production_line', 'equipment', 'assigned_to', 'status'],
        'inspection': ['date', 'workshop', 'production_line', 'equipment', 'assigned_to', 'status'],
        'repair': ['date', 'workshop', 'production_line', 'equipment', 'fault_description',
                   'possible_cause', 'status', 'service_score', 'total_repair_time', 'assigned_to'],
        'fives': ['date', 'workshop', 'production_line', 'assigned_to', 'status'],
        'redcard': ['date', 'workshop', 'production_line', 'problem_description',
                    'location_scope', 'status', 'assigned_to', 'solution'],
    }
    for Model, tp in [
        (ProductionTask, 'production'), (MaintenanceTask, 'maintenance'),
        (InspectionTask, 'inspection'), (RepairTask, 'repair'),
        (FivesTask, 'fives'), (RedCardTask, 'redcard'),
    ]:
        try:
            t = Model.objects.get(id=task_id)
        except Model.DoesNotExist:
            continue
        if user is not None and not _api_task_allowed(user, t):
            return _err('无权访问', 403)
        info = {}
        for name in allowed_fields[tp]:
            try:
                f = t._meta.get_field(name)
            except Exception:
                continue
            val = getattr(t, name, None)
            if val is None:
                continue
            if isinstance(val, datetime.datetime):
                val = _dt(val)
            elif isinstance(val, datetime.date):
                val = _d(val)
            elif hasattr(val, 'name'):
                val = val.name
            elif hasattr(val, 'username'):
                val = val.username
            info[f.verbose_name or name] = str(val)
        title = (getattr(t, 'fault_description', '') or getattr(t, 'product_name', '')
                 or getattr(t, 'problem_description', '') or '任务')
        return _ok({'id': t.id, 'type': tp, 'title': title, 'info': info})
    return _err('任务不存在', 404)


ALLOWED_MEDIA_EXTS = {
    '.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp',
    '.mp4', '.mov', '.webm', '.avi',
}
MAX_MEDIA_SIZE = 20 * 1024 * 1024


def _task_can_delete(user, task_type, task):
    """仅未完成的任务允许创建人/管理员删除；完成后和维修验收通过后不可删除。"""
    if task is None or is_task_finished(task_type, task):
        return False
    return bool(
        perm_is_admin(user) or is_factory_management(user) or
        (getattr(task, 'created_by_id', None) and task.created_by_id == user.id)
    )


def _task_extras(user, task_type, task_id):
    """详情公共扩展：检查清单、附件、删除权限。"""
    model = TASK_MODEL_MAP.get(task_type)
    if not model:
        return {'checklist_rows': [], 'attachments': [], 'can_delete': False}
    task = model.objects.filter(pk=task_id).first()
    if not task:
        return {'checklist_rows': [], 'attachments': [], 'can_delete': False}
    fk = TASK_CHECKLIST_FK[task_type]
    checklist = list(
        TaskChecklistItem.objects.filter(**{fk: task}).values(
            'id', 'content', 'standard', 'result', 'remark', 'sort_order'
        )
    )
    attachments = []
    for att in TaskAttachment.objects.filter(**{fk: task}):
        attachments.append({
            'id': att.id, 'filename': att.filename,
            'url': att.file.url if att.file else '', 'is_image': att.is_image(),
        })
    can_delete = _task_can_delete(user, task_type, task)
    return {'checklist_rows': checklist, 'attachments': attachments, 'can_delete': can_delete}


def _attach_task_extras_response(request, task_id, response):
    """给任务详情 API 自动附加通用清单/附件/删除权限。"""
    if response.status_code != 200:
        return response
    try:
        payload = json.loads(response.content.decode('utf-8'))
    except (TypeError, ValueError, UnicodeDecodeError):
        return response
    if payload.get('code') != 0 or not isinstance(payload.get('data'), dict):
        return response
    url_name = (getattr(request.resolver_match, 'url_name', '') or '')
    task_type = url_name.replace('api_', '').replace('_detail', '')
    payload['data'].update(_task_extras(request.user, task_type, task_id))
    return JsonResponse(payload)


@login_required_api
def api_task_extras(request, task_type, task_id):
    if task_type not in TASK_MODEL_MAP:
        return _err('未知任务类型')
    return _ok(_task_extras(request.user, task_type, task_id))


@csrf_exempt
@login_required_api
def api_task_delete(request):
    if request.method != 'POST':
        return _err('仅支持POST', 405)
    try:
        data = json.loads(request.body or '{}')
    except (TypeError, ValueError):
        return _err('请求格式错误')
    task_type = (data.get('type') or '').strip()
    model = TASK_MODEL_MAP.get(task_type)
    if not model:
        return _err('未知任务类型')
    task = model.objects.filter(pk=data.get('id')).first()
    if not task:
        return _err('任务不存在', 404)
    if is_task_finished(task_type, task):
        return _err('已完成或已验收的任务不可删除', 403)
    extras = _task_extras(request.user, task_type, task.id)
    if not extras['can_delete']:
        return _err('仅创建人或管理员可以删除', 403)
    task.delete()
    return _ok({'id': task.id, 'type': task_type}, '任务已删除')


@csrf_exempt
@login_required_api
def api_task_attachment_upload(request):
    if request.method != 'POST':
        return _err('仅支持POST', 405)
    task_type = (request.POST.get('type') or '').strip()
    model = TASK_MODEL_MAP.get(task_type)
    if not model:
        return _err('未知任务类型')
    task = model.objects.filter(pk=request.POST.get('task_id')).first()
    if not task:
        return _err('任务不存在', 404)
    f = request.FILES.get('file')
    if not f:
        return _err('请选择文件')
    ext = os.path.splitext(f.name)[-1].lower()
    if ext not in ALLOWED_MEDIA_EXTS:
        return _err('仅支持图片和常见视频格式')
    if f.size > MAX_MEDIA_SIZE:
        return _err('文件大小不能超过20MB')
    if not _perm(request.user, task_type, 'edit') and not _task_extras(request.user, task_type, task.id)['can_delete']:
        return _err('无权限', 403)
    kwargs = {TASK_ATTACHMENT_FK[task_type]: task, 'file': f, 'filename': f.name}
    att = TaskAttachment.objects.create(**kwargs)
    return _ok({'id': att.id, 'filename': att.filename, 'url': att.file.url, 'is_image': att.is_image()}, '上传成功')


@login_required_api
def api_assignee_groups(request):
    groups = UserGroup.objects.all().order_by('id')
    return _ok([{'id': g.id, 'name': g.name, 'description': g.description} for g in groups])


@login_required_api
def api_assignee_users(request):
    users = User.objects.filter(is_active=True).select_related('role', 'user_group').order_by('id')
    return _ok([{
        'id': u.id,
        'name': _user_name(u),
        'username': u.username,
        'group': u.user_group.name if u.user_group else '',
        'role': u.role.name if u.role else '',
    } for u in users])


# ===================== 后台管理 API =====================

@login_required_api
def api_admin_factories(request):
    if not _perm(request.user, 'admin_data', 'view'):
        return _err('无权限', 403)
    qs = Factory.objects.all()
    factory = getattr(request.user, 'factory', None)
    if factory and not request.user.is_superuser:
        qs = qs.filter(id=factory.id)
    return _ok(list(qs.values('id', 'code', 'name')))


@csrf_exempt
@login_required_api
def api_admin_save_factory(request):
    if not _perm(request.user, 'admin_data', 'edit'):
        return _err('无权限', 403)
    body = json.loads(request.body)
    fid = body.get('id')
    if fid:
        Factory.objects.filter(id=fid).update(code=body.get('code', ''), name=body.get('name', ''))
    else:
        Factory.objects.create(code=body.get('code', ''), name=body.get('name', ''))
    return _ok(msg='保存成功')


@csrf_exempt
@login_required_api
def api_admin_delete_factory(request, fid):
    if not _perm(request.user, 'admin_data', 'edit'):
        return _err('无权限', 403)
    Factory.objects.filter(id=fid).delete()
    return _ok(msg='已删除')


@login_required_api
def api_admin_workshops(request):
    if not _perm(request.user, 'admin_data', 'view'):
        return _err('无权限', 403)
    fid = request.GET.get('factory_id', '')
    qs = Workshop.objects.select_related('factory').all()
    factory = getattr(request.user, 'factory', None)
    if factory and not request.user.is_superuser:
        qs = qs.filter(factory=factory)
    if fid:
        qs = qs.filter(factory_id=fid)
    return _ok([{'id': w.id, 'code': w.code, 'name': w.name, 'factory_id': w.factory_id, 'factory_name': w.factory.name} for w in qs])


@csrf_exempt
@login_required_api
def api_admin_save_workshop(request):
    if not _perm(request.user, 'admin_data', 'edit'):
        return _err('无权限', 403)
    body = json.loads(request.body)
    wid = body.get('id')
    if wid:
        Workshop.objects.filter(id=wid).update(code=body.get('code', ''), name=body.get('name', ''), factory_id=body.get('factory_id'))
    else:
        Workshop.objects.create(code=body.get('code', ''), name=body.get('name', ''), factory_id=body.get('factory_id'))
    return _ok(msg='保存成功')


@csrf_exempt
@login_required_api
def api_admin_delete_workshop(request, wid):
    if not _perm(request.user, 'admin_data', 'edit'):
        return _err('无权限', 403)
    Workshop.objects.filter(id=wid).delete()
    return _ok(msg='已删除')


@login_required_api
def api_admin_lines(request):
    if not _perm(request.user, 'admin_data', 'view'):
        return _err('无权限', 403)
    wid = request.GET.get('workshop_id', '')
    qs = ProductionLine.objects.select_related('workshop').all()
    factory = getattr(request.user, 'factory', None)
    if factory and not request.user.is_superuser:
        qs = qs.filter(workshop__factory=factory)
    if wid:
        qs = qs.filter(workshop_id=wid)
    return _ok([{
        'id': l.id, 'code': l.code, 'name': l.name,
        'workshop_id': l.workshop_id, 'workshop_name': l.workshop.name if l.workshop else '',
        'leader_id': l.leader_id, 'leader_name': _user_name(l.leader),
    } for l in qs])


@csrf_exempt
@login_required_api
def api_admin_save_line(request):
    if not _perm(request.user, 'admin_data', 'edit'):
        return _err('无权限', 403)
    body = json.loads(request.body)
    lid = body.get('id')
    if lid:
        ProductionLine.objects.filter(id=lid).update(
            code=body.get('code', ''), name=body.get('name', ''),
            workshop_id=body.get('workshop_id'), leader_id=body.get('leader_id') or None)
    else:
        ProductionLine.objects.create(
            code=body.get('code', ''), name=body.get('name', ''),
            workshop_id=body.get('workshop_id'), leader_id=body.get('leader_id') or None)
    return _ok(msg='保存成功')


@csrf_exempt
@login_required_api
def api_admin_delete_line(request, lid):
    if not _perm(request.user, 'admin_data', 'edit'):
        return _err('无权限', 403)
    ProductionLine.objects.filter(id=lid).delete()
    return _ok(msg='已删除')


@login_required_api
def api_admin_equipment(request):
    if not _perm(request.user, 'admin_data', 'view'):
        return _err('无权限', 403)
    lid = request.GET.get('line_id', '')
    qs = Equipment.objects.select_related('production_line__workshop').all()
    factory = getattr(request.user, 'factory', None)
    if factory and not request.user.is_superuser:
        qs = qs.filter(production_line__workshop__factory=factory)
    if lid:
        qs = qs.filter(production_line_id=lid)
    return _ok([{
        'id': e.id, 'code': e.code, 'name': e.name,
        'model': e.model or '', 'supplier': e.supplier or '',
        'purchase_date': _d(e.purchase_date), 'status': e.status,
        'line_id': e.production_line_id,
        'production_line_id': e.production_line_id,
        'line_name': e.production_line.name if e.production_line else '',
        'workshop_name': e.production_line.workshop.name if e.production_line and e.production_line.workshop else '',
    } for e in qs])


@csrf_exempt
@login_required_api
def api_admin_save_equipment(request):
    if not _perm(request.user, 'admin_data', 'edit'):
        return _err('无权限', 403)
    body = json.loads(request.body)
    eid = body.get('id')
    fields = {
        'code': body.get('code', ''), 'name': body.get('name', ''),
        'model': body.get('model', ''), 'supplier': body.get('supplier', ''),
        'purchase_date': body.get('purchase_date') or None,
        'status': body.get('status', '正常运行'),
        'production_line_id': body.get('production_line_id') or body.get('line_id'),
    }
    if eid:
        Equipment.objects.filter(id=eid).update(**fields)
    else:
        Equipment.objects.create(**fields)
    return _ok(msg='保存成功')


@csrf_exempt
@login_required_api
def api_admin_delete_equipment(request, eid):
    if not _perm(request.user, 'admin_data', 'edit'):
        return _err('无权限', 403)
    Equipment.objects.filter(id=eid).delete()
    return _ok(msg='已删除')


@login_required_api
def api_admin_users(request):
    if not _perm(request.user, 'admin_data', 'view'):
        return _err('无权限', 403)
    users = User.objects.select_related('role', 'user_group').all()
    factory = getattr(request.user, 'factory', None)
    if factory and not request.user.is_superuser:
        users = users.filter(factory=factory)
    return _ok([{
        'id': u.id, 'username': u.username,
        'last_name': u.last_name, 'first_name': u.first_name,
        'phone': u.phone or '', 'email': u.email or '',
        'role_id': u.role_id, 'role_name': u.role.name if u.role else '',
        'user_group_id': u.user_group_id, 'user_group_name': u.user_group.name if u.user_group else '',
        'is_superuser': u.is_superuser, 'can_manage': u.can_manage, 'is_active': u.is_active,
    } for u in users])


@csrf_exempt
@login_required_api
def api_admin_save_user(request):
    if not perm_is_admin(request.user):
        return _err('仅系统管理员可管理用户', 403)
    body = json.loads(request.body)
    uid = body.get('id')
    defaults = {
        'last_name': body.get('last_name', ''), 'first_name': body.get('first_name', ''),
        'phone': body.get('phone', ''), 'email': body.get('email', ''),
        'role_id': body.get('role_id') or None, 'user_group_id': body.get('user_group_id') or None,
        'factory_id': body.get('factory_id') or None,
        'is_active': body.get('is_active', True),
    }
    if 'is_superuser' in body:
        defaults['is_superuser'] = bool(body.get('is_superuser'))
    if 'can_manage' in body:
        defaults['can_manage'] = bool(body.get('can_manage'))
    if uid:
        target = User.objects.filter(id=uid).first()
        if not target:
            return _err('用户不存在', 404)
        if target.is_superuser and target.id != request.user.id and not request.user.is_superuser:
            return _err('不能修改超级管理员', 403)
        if 'username' in body and body.get('username'):
            defaults['username'] = body['username']
        User.objects.filter(id=uid).update(**defaults)
    else:
        defaults['username'] = body.get('username', '')
        if not defaults['username']:
            return _err('请填写用户名')
        if body.get('password'):
            defaults['password'] = make_password(body['password'])
        User.objects.create(**defaults)
    return _ok(msg='保存成功')


@csrf_exempt
@login_required_api
def api_admin_delete_user(request, uid):
    if not perm_is_admin(request.user):
        return _err('仅系统管理员可删除用户', 403)
    target = User.objects.filter(id=uid).first()
    if not target:
        return _err('用户不存在', 404)
    if target.id == request.user.id:
        return _err('不能删除自己')
    if target.is_superuser and User.objects.filter(is_superuser=True, is_active=True).count() <= 1:
        return _err('必须保留至少一名超级管理员')
    target.is_active = False
    target.save(update_fields=['is_active'])
    return _ok(msg='已停用')


@login_required_api
def api_admin_roles(request):
    if not _perm(request.user, 'admin_data', 'view'):
        return _err('无权限', 403)
    return _ok(list(Role.objects.select_related('department').values('id', 'name', 'department_id', 'department__name')))


@login_required_api
def api_admin_departments(request):
    if not _perm(request.user, 'admin_data', 'view'):
        return _err('无权限', 403)
    return _ok(list(Department.objects.values('id', 'code', 'name')))


@login_required_api
def api_admin_groups(request):
    if not _perm(request.user, 'admin_data', 'view'):
        return _err('无权限', 403)
    return _ok(list(UserGroup.objects.values('id', 'name', 'description', 'permissions')))


@csrf_exempt
@login_required_api
def api_admin_save_group(request):
    if not _perm(request.user, 'admin_data', 'edit'):
        return _err('无权限', 403)
    try:
        body = json.loads(request.body or '{}')
    except (TypeError, ValueError):
        return _err('参数错误')
    gid = body.get('id')
    name = (body.get('name') or '').strip()
    if not name:
        return _err('请填写用户组名称')
    if UserGroup.objects.filter(name=name).exclude(pk=gid or 0).exists():
        return _err('用户组名称已存在')
    perms = body.get('permissions')
    if perms is None:
        perms = {}
    if isinstance(perms, str):
        try:
            perms = json.loads(perms)
        except ValueError:
            perms = {}
    if not isinstance(perms, dict):
        perms = {}
    # 清理未知模块/后台管理权限，并确保值为 action 列表
    clean = sanitize_group_permissions(perms)
    if name == '工厂管理层' and not clean:
        clean = full_permissions()
    if gid:
        grp = UserGroup.objects.filter(pk=gid).first()
        if not grp:
            return _err('用户组不存在', 404)
        grp.name = name
        grp.description = body.get('description', grp.description) or ''
        grp.permissions = clean
        grp.save()
    else:
        grp = UserGroup.objects.create(name=name, description=body.get('description', '') or '', permissions=clean)
    return _ok({'id': grp.id}, '保存成功')


@csrf_exempt
@login_required_api
def api_admin_delete_group(request, gid):
    if not _perm(request.user, 'admin_data', 'edit'):
        return _err('无权限', 403)
    grp = UserGroup.objects.filter(pk=gid).first()
    if not grp:
        return _err('用户组不存在', 404)
    if grp.name == '工厂管理层':
        return _err('系统内置用户组不可删除')
    User.objects.filter(user_group=grp).update(user_group=None)
    grp.delete()
    return _ok(msg='已删除')


@login_required_api
def api_team_info(request):
    user = request.user
    led = team_led_lines(user)
    member_lines = team_member_lines(user)
    lines = team_lines(user)
    members = team_members_for_lines(lines)
    return _ok({
        'is_leader': bool(led.exists() or can_assign_team_tasks(user)),
        'is_member': bool(is_team_member(user)),
        'led_lines': list(led.values('id', 'name', 'workshop__name')),
        'member_lines': list(member_lines.values('id', 'name', 'workshop__name')),
        'members': [serialize_team_member(u) for u in members],
    })


@login_required_api
def api_team_tasks(request):
    scope = request.GET.get('scope', 'assign')
    if scope not in ('assign', 'available'):
        return _err('无效的类型')
    tasks = list_team_tasks(request.user, scope=scope)
    members = team_members_for_scope(request.user, scope)
    return _ok({
        'tasks': tasks,
        'total': len(tasks),
        'members': [serialize_team_member(u) for u in members],
    })


@csrf_exempt
@login_required_api
def api_team_assign(request):
    try:
        body = json.loads(request.body or '{}')
    except (TypeError, ValueError):
        return _err('参数错误')
    task_type = body.get('task_type') or body.get('type')
    task_id = body.get('task_id') or body.get('id')
    assignee_id = body.get('assignee_id') or body.get('user_id')
    if not task_type or not task_id or not assignee_id:
        return _err('缺少参数')
    task, err = assign_team_task(request.user, task_type, task_id, assignee_id)
    if err:
        return _err(err, 403 if '班组长' in err else 400)
    return _ok({'uid': f'{task_type}-{task.id}'}, '分活成功')


@csrf_exempt
@login_required_api
def api_team_claim(request):
    try:
        body = json.loads(request.body or '{}')
    except (TypeError, ValueError):
        return _err('参数错误')
    task_type = body.get('task_type') or body.get('type')
    task_id = body.get('task_id') or body.get('id')
    if not task_type or not task_id:
        return _err('缺少参数')
    task, err = claim_team_task(request.user, task_type, task_id)
    if err:
        return _err(err, 403 if '班组' in err else 400)
    return _ok({'uid': f'{task_type}-{task.id}'}, '接单成功')


@login_required_api
def api_templates_for_equipment(request, equip_id):
    maint = list(MaintenanceTemplate.objects.filter(equipment_id=equip_id, is_active=True).values('id', 'name'))
    insp = list(InspectionTemplate.objects.filter(equipment_id=equip_id, is_active=True).values('id', 'name'))
    return _ok({'maintenance_templates': maint, 'inspection_templates': insp})


def _api_task_allowed(user, obj):
    """REST API 任务级租户校验。"""
    if user.is_superuser or getattr(user, 'can_manage', False):
        return True
    factory = getattr(user, 'factory', None)
    if not factory:
        return True
    workshop = getattr(obj, 'workshop', None)
    if workshop is not None:
        return workshop.factory_id == factory.id
    if getattr(obj, 'all_workshops', False):
        creator = getattr(obj, 'created_by', None)
        return (not creator) or (not creator.factory_id) or creator.factory_id == factory.id
    line = getattr(obj, 'production_line', None)
    if line is not None:
        return line.workshop.factory_id == factory.id
    return True


def _api_scope(qs, user, field='workshop__factory_id'):
    """REST API 工厂租户隔离。"""
    user = getattr(user, 'user', user)  # 兼容 request 或 user 传入
    if user.is_superuser or getattr(user, 'can_manage', False):
        return qs
    factory = getattr(user, 'factory', None)
    if factory:
        if hasattr(qs.model, 'all_workshops'):
            return qs.filter(Q(workshop__factory_id=factory.id) |
                             Q(all_workshops=True, created_by__factory_id=factory.id))
        return qs.filter(**{field: factory.id})
    return qs


# ===================== 巡线任务 API =====================

@login_required_api
def api_gamba_list(request):
    user = request.user
    qs = _api_scope(GembaWalkTask.objects.select_related(
        'workshop', 'production_line', 'assigned_to'
    ).all(), user)
    if not (perm_is_admin(user) or is_factory_management(user) or is_lean_staff(user) or getattr(user, 'can_manage', False)):
        related = Q(assigned_to=user) | Q(suggested_assignee=user) | Q(created_by=user)
        if getattr(user, 'user_group_id', None):
            related |= Q(assigned_group_id=user.user_group_id)
        line_ids = list(team_lines(user).values_list('id', flat=True))
        if line_ids:
            related |= Q(production_line_id__in=line_ids)
        qs = qs.filter(related).distinct()
    status = request.GET.get('status', '').strip()
    if status:
        qs = qs.filter(status=status)
    qs = qs.order_by('-date')
    page, ps = _page(request)
    items, total, has_more = _pag(qs, page, ps)
    return _ok({
        'total': total, 'has_more': has_more,
        'items': [{
            'id': t.id, 'date': _dt(t.date), 'title': t.title,
            'workshop': ('全部车间' if t.all_workshops else (t.workshop.name if t.workshop_id else '')),
            'all_workshops': t.all_workshops,
            'line': t.production_line.name if t.production_line_id else '',
            'route': t.route,
            'assigned': _user_name(t.assigned_to),
            'status': t.status, 'status_label': t.get_status_display(),
            'findings': t.findings.count(),
            'open_findings': t.findings.filter(status__in=['open', 'in_progress']).count(),
        } for t in items],
    })


@login_required_api
@_with_task_extras
def api_gamba_detail(request, task_id):
    try:
        task = GembaWalkTask.objects.select_related('workshop', 'production_line', 'assigned_to', 'suggested_assignee', 'assigned_group').get(pk=task_id)
    except GembaWalkTask.DoesNotExist:
        return _err('任务不存在', 404)
    if not _gamba_can_operate(request.user, task):
        return _err('无权访问', 403)
    return _ok({
        'id': task.id, 'title': task.title, 'date': _dt(task.date),
        'workshop': '全部车间' if task.all_workshops else (task.workshop.name if task.workshop_id else ''),
        'all_workshops': task.all_workshops,
        'line': task.production_line.name if task.production_line_id else '',
        'route': task.route, 'status': task.status,
        'status_label': task.get_status_display(),
        'assigned': _user_name(task.assigned_to),
        'suggested_assignee': _user_name(task.suggested_assignee),
        'assigned_group': task.assigned_group.name if task.assigned_group_id else '',
        'checklist': [{
            'id': i.id, 'content': i.content, 'standard': i.standard,
            'result': i.result, 'remark': i.remark,
        } for i in task.checklist_results.all()],
        'findings': [{
            'id': f.id, 'description': f.description, 'severity': f.severity,
            'status': f.status, 'status_label': f.get_status_display(),
            'assigned_to': f.assigned_to_id, 'assigned': _user_name(f.assigned_to),
            'due_date': _d(f.due_date), 'resolution': f.resolution,
        } for f in task.findings.all()],
    })


def _api_parse_date(value, default=None):
    if not value:
        return default
    try:
        return datetime.datetime.strptime(value, '%Y-%m-%d').date()
    except (TypeError, ValueError):
        return None


def _api_parse_time(value, default):
    if not value:
        return default
    try:
        return datetime.datetime.strptime(value, '%H:%M').time()
    except (TypeError, ValueError):
        return default


def _api_checklist_pairs(value):
    items = value or []
    if isinstance(items, str):
        try:
            items = json.loads(items)
        except (TypeError, ValueError):
            items = []
    pairs = []
    for item in items if isinstance(items, (list, tuple)) else []:
        if isinstance(item, dict):
            content = str(item.get('content') or '').strip()
            standard = str(item.get('standard') or '').strip()
        elif isinstance(item, (list, tuple)):
            content = str(item[0] if item else '').strip()
            standard = str(item[1] if len(item) > 1 else '').strip()
        else:
            content = str(item).strip()
            standard = ''
        if content:
            pairs.append((content, standard))
    return pairs


def _api_checklist_rows(value):
    items = value or []
    if isinstance(items, str):
        try:
            items = json.loads(items)
        except (TypeError, ValueError):
            items = []
    rows = []
    for item in items if isinstance(items, (list, tuple)) else []:
        if not isinstance(item, dict):
            continue
        content = str(item.get('content') or '').strip()
        if not content:
            continue
        rows.append({
            'content': content,
            'standard': str(item.get('standard') or '').strip(),
            'result': str(item.get('result') or 'pending').strip() or 'pending',
        })
    return rows


TASK_MODEL_MAP = {
    'production': ProductionTask,
    'maintenance': MaintenanceTask,
    'inspection': InspectionTask,
    'repair': RepairTask,
    'fives': FivesTask,
    'redcard': RedCardTask,
    'gamba': GembaWalkTask,
}

TASK_CHECKLIST_FK = {
    'production': 'production_task',
    'maintenance': 'maintenance_task',
    'inspection': 'inspection_task',
    'repair': 'repair_task',
    'fives': 'fives_task',
    'redcard': 'redcard_task',
    'gamba': 'gamba_task',
}

TASK_ATTACHMENT_FK = dict(TASK_CHECKLIST_FK)


def _save_task_checklist(task_type, task, rows):
    fk = TASK_CHECKLIST_FK.get(task_type)
    if not fk:
        return
    for idx, row in enumerate(rows):
        TaskChecklistItem.objects.create(
            **{fk: task, 'content': row['content'], 'standard': row['standard'],
               'result': row.get('result') or 'pending', 'sort_order': idx}
        )


@csrf_exempt
@login_required_api
def api_task_create(request):
    """小程序统一派单接口：按权限创建七类任务/模板。"""
    if request.method != 'POST':
        return _err('仅支持POST', 405)
    try:
        data = json.loads(request.body or '{}')
    except (TypeError, ValueError):
        return _err('请求格式错误')

    task_type = (data.get('type') or '').strip()
    if task_type not in TASK_MODEL_MAP:
        return _err('未知任务类型')
    if not _perm(request.user, task_type, 'edit'):
        return _err('无权限', 403)

    from .views import can_access_factory
    all_workshops = bool(data.get('all_workshops')) or (task_type == 'gamba' and not data.get('workshop_id'))
    workshop = None
    if not all_workshops:
        workshop = Workshop.objects.filter(pk=data.get('workshop_id')).first() if data.get('workshop_id') else None
        if not workshop or not can_access_factory(request.user, workshop):
            return _err('车间不存在或无权访问')

    line_value = data.get('line_id')
    line = None
    if line_value not in (None, '', 0, '0'):
        line_qs = ProductionLine.objects.filter(pk=line_value)
        if workshop:
            line_qs = line_qs.filter(workshop=workshop)
        line = line_qs.first()
        if not line or not can_access_factory(request.user, line):
            return _err('产线不存在或无权访问')
    if task_type != 'gamba' and not line:
        return _err('请选择产线')

    equipment = None
    if data.get('equipment_id'):
        equipment = Equipment.objects.filter(pk=data['equipment_id']).first()
        if not equipment or not can_access_factory(request.user, equipment):
            return _err('设备不存在或无权访问')
        if line and equipment.production_line_id != line.id:
            return _err('设备不属于所选产线')

    assigned_group = None
    if data.get('assigned_group_id'):
        assigned_group = UserGroup.objects.filter(pk=data['assigned_group_id']).first()
        if not assigned_group:
            return _err('接单用户组不存在')
    suggested_id = data.get('suggested_assignee_id') or data.get('suggested_to') or None
    suggested_assignee = None
    if suggested_id:
        suggested_assignee = User.objects.filter(pk=suggested_id, is_active=True).first()
        if not suggested_assignee:
            return _err('建议接单人不存在')
    assigned_to_id = data.get('assigned_to') or None
    if not assigned_to_id and not assigned_group and not suggested_assignee and line and line.leader_id:
        assigned_to_id = line.leader_id

    rows = _api_checklist_rows(data.get('checklist_items'))

    if task_type == 'production':
        product_name = (data.get('product_name') or '').strip()
        try:
            planned_quantity = int(data.get('planned_quantity') or 0)
        except (TypeError, ValueError):
            planned_quantity = 0
        task_date = _api_parse_date(data.get('date'), datetime.date.today())
        if not product_name or planned_quantity <= 0 or not task_date:
            return _err('请填写产品名称、计划产量和有效日期')
        task = ProductionTask.objects.create(
            date=task_date, workshop=workshop, production_line=line,
            product_name=product_name, planned_quantity=planned_quantity,
            assigned_to_id=assigned_to_id, assigned_group=assigned_group,
            suggested_assignee=suggested_assignee, created_by=request.user,
        )
        _save_task_checklist(task_type, task, rows)
        return _ok({'id': task.id, 'type': task_type}, '生产任务已创建')

    if task_type == 'repair':
        fault_description = (data.get('fault_description') or '').strip()
        if not equipment or not fault_description:
            return _err('请选择设备并填写故障现象')
        if not assigned_to_id and not assigned_group and not suggested_assignee:
            engineer = User.objects.filter(
                role__department__code__in=['equipment', 'eq'],
                role__name__icontains='工程师',
            ).first()
            assigned_to_id = engineer.id if engineer else None
        task = RepairTask.objects.create(
            workshop=workshop, production_line=line, equipment=equipment,
            fault_description=fault_description,
            possible_cause=(data.get('possible_cause') or '').strip(),
            contact_name=(data.get('contact_name') or '').strip(),
            contact_phone=(data.get('contact_phone') or '').strip(),
            estimated_duration=(data.get('estimated_duration') or '').strip(),
            assigned_to_id=assigned_to_id, assigned_group=assigned_group,
            suggested_assignee=suggested_assignee, created_by=request.user,
        )
        _save_task_checklist(task_type, task, rows)
        return _ok({'id': task.id, 'type': task_type}, '维修任务已创建')

    if task_type == 'redcard':
        problem_description = (data.get('problem_description') or '').strip()
        if not problem_description:
            return _err('请填写问题描述')
        task = RedCardTask.objects.create(
            workshop=workshop, production_line=line,
            problem_description=problem_description,
            assigned_to_id=assigned_to_id, assigned_group=assigned_group,
            suggested_assignee=suggested_assignee, created_by=request.user,
        )
        _save_task_checklist(task_type, task, rows)
        return _ok({'id': task.id, 'type': task_type}, '红牌任务已创建')

    if task_type == 'gamba':
        title = (data.get('title') or '').strip()
        if not title:
            return _err('请填写巡线主题')
        task = GembaWalkTask.objects.create(
            title=title, workshop=workshop, all_workshops=all_workshops,
            production_line=line,
            route=(data.get('route') or '').strip(),
            assigned_to_id=assigned_to_id, assigned_group=assigned_group,
            suggested_assignee=suggested_assignee, created_by=request.user,
        )
        checklist = rows or [
            {'content': c, 'standard': s, 'result': 'pending'} for c, s in DEFAULT_GEMBA_CHECKLIST
        ]
        for idx, row in enumerate(checklist):
            GembaChecklistResult.objects.create(
                task=task, content=row['content'], standard=row['standard'],
                result=row.get('result') or 'pending', sort_order=idx,
            )
        _save_task_checklist(task_type, task, checklist)
        return _ok({'id': task.id, 'type': task_type}, '巡线任务已创建')

    start_date = _api_parse_date(data.get('start_date'))
    if not start_date:
        return _err('请填写开始日期')
    line_name = line.name if line else '全产线'
    ws_name = workshop.name if workshop else '全部车间'
    name = (data.get('name') or '').strip() or f'{ws_name}-{line_name}-{start_date:%m%d}'
    frequency = (data.get('frequency') or 'monthly').strip()
    end_date = _api_parse_date(data.get('end_date'))

    if task_type == 'maintenance':
        if not equipment:
            return _err('请选择设备')
        template = MaintenanceTemplate.objects.create(
            name=name, workshop=workshop, production_line=line, equipment=equipment,
            start_date=start_date, end_date=end_date, frequency=frequency,
            assigned_to_id=assigned_to_id, assigned_group=assigned_group,
            suggested_assignee=suggested_assignee, created_by=request.user,
        )
        item_model = MaintenanceChecklistItem
    elif task_type == 'inspection':
        if not equipment:
            return _err('请选择设备')
        template = InspectionTemplate.objects.create(
            name=name, workshop=workshop, production_line=line, equipment=equipment,
            start_date=start_date, end_date=end_date, frequency=frequency,
            execution_time=_api_parse_time(data.get('execution_time'), datetime.time(8, 0)),
            assigned_to_id=assigned_to_id, assigned_group=assigned_group,
            suggested_assignee=suggested_assignee, created_by=request.user,
        )
        item_model = InspectionChecklistItem
    else:
        template = FivesTemplate.objects.create(
            name=name, workshop=workshop, production_line=line,
            start_date=start_date, end_date=end_date, frequency=frequency,
            execution_time=_api_parse_time(data.get('execution_time'), datetime.time(17, 0)),
            assigned_to_id=assigned_to_id, assigned_group=assigned_group,
            suggested_assignee=suggested_assignee, created_by=request.user,
        )
        item_model = FivesChecklistItem

    for idx, row in enumerate(rows):
        item_model.objects.create(
            template=template, content=row['content'], standard=row['standard'],
            result=row.get('result') or 'pending', sort_order=idx,
        )
    count = template.generate_tasks()
    return _ok({'id': template.id, 'type': task_type, 'generated': count},
               f'{task_type}模板已创建，生成 {count} 个任务')


@csrf_exempt
@login_required_api
def api_gamba_create(request):
    if not _perm(request.user, 'gamba', 'edit'):
        return _err('无权限', 403)
    if request.method != 'POST':
        return _err('仅支持POST', 405)
    data = json.loads(request.body or '{}')
    title = (data.get('title') or '').strip()
    workshop_id = data.get('workshop_id')
    all_workshops = bool(data.get('all_workshops')) or not workshop_id
    if not title:
        return _err('缺少巡线主题')
    if not all_workshops and not workshop_id:
        return _err('请选择车间')
    task = GembaWalkTask.objects.create(
        title=title, workshop_id=None if all_workshops else workshop_id,
        all_workshops=all_workshops,
        production_line_id=None if all_workshops else (data.get('line_id') or None),
        route=data.get('route', ''),
        assigned_to_id=data.get('assigned_to') or None,
        assigned_group_id=data.get('assigned_group_id') or None,
        suggested_assignee_id=data.get('suggested_assignee_id') or None,
        created_by=request.user,
    )
    for idx, (content, standard) in enumerate(DEFAULT_GEMBA_CHECKLIST):
        GembaChecklistResult.objects.create(
            task=task, content=content, standard=standard, sort_order=idx,
        )
    return _ok({'id': task.id}, '巡线任务已创建')


def _gamba_can_operate(user, task):
    """巡线任务查看/执行统一权限：租户一致且（管理员/管理层/创建人/建议人/接单人/用户组匹配）。"""
    from .views import can_access_factory
    if not _api_task_allowed(user, task) and not can_access_factory(user, task):
        return False
    if perm_is_admin(user) or is_factory_management(user) or is_lean_staff(user):
        return True
    if user.id in (task.assigned_to_id, task.created_by_id, task.suggested_assignee_id):
        return True
    if task.assigned_group_id and task.assigned_group_id == getattr(user, 'user_group_id', None):
        return True
    line_ids = list(team_lines(user).values_list('id', flat=True))
    if task.production_line_id and task.production_line_id in line_ids:
        return True
    # 同工厂班组长/相关角色可执行本厂巡线
    return bool(getattr(user, 'can_manage', False))


@csrf_exempt
@login_required_api
def api_gamba_action(request, task_id):
    try:
        task = GembaWalkTask.objects.get(pk=task_id)
    except GembaWalkTask.DoesNotExist:
        return _err('任务不存在', 404)
    if not _gamba_can_operate(request.user, task):
        return _err('无权访问', 403)
    try:
        data = json.loads(request.body or '{}')
    except (TypeError, ValueError):
        return _err('参数错误')
    action = data.get('action', '')
    if action == 'save_checklist':
        results = data.get('results') or {}
        remarks = data.get('remarks') or {}
        if not isinstance(results, dict):
            results = {}
        if not isinstance(remarks, dict):
            remarks = {}
        for item in task.checklist_results.all():
            key = str(item.id)
            if key in results:
                item.result = results.get(key) or 'pending'
            if key in remarks:
                item.remark = remarks.get(key) or ''
            item.save()
        if task.status == 'pending':
            task.status = 'in_progress'
            task.save()
        return _ok({'status': task.status}, '检查记录已保存')
    elif action == 'add_finding':
        description = (data.get('description') or '').strip()
        if not description:
            return _err('请填写问题描述')
        due_date = _api_parse_date(data.get('due_date'))
        assigned_to = User.objects.filter(pk=data.get('assigned_to')).first() if data.get('assigned_to') else None
        GembaFinding.objects.create(
            task=task, description=description,
            severity=data.get('severity', 'low'),
            assigned_to=assigned_to, due_date=due_date,
        )
        if assigned_to:
            Notification.objects.create(
                user=assigned_to, title='巡线问题待跟进',
                content=f'{task.title}：{description}',
                task_type='gamba', task_id=task.id,
            )
    elif action == 'finding_status':
        finding = GembaFinding.objects.filter(id=data.get('finding_id'), task=task).first()
        if not finding:
            return _err('问题不存在', 404)
        finding.status = data.get('status', finding.status)
        finding.resolution = data.get('resolution', finding.resolution)
        if finding.status == 'closed':
            finding.resolved_at = timezone.now()
        finding.save()
    elif action == 'complete':
        task.status = 'done'
        task.completed_at = timezone.now()
        task.save()
    else:
        return _err('未知操作')
    return _ok(msg='操作成功')


# ===================== 通知 API =====================

@csrf_exempt
@login_required_api
def api_notifications(request):
    qs = Notification.objects.filter(user=request.user)
    unread = qs.filter(is_read=False).count()
    return _ok({
        'unread': unread,
        'items': [{
            'id': n.id, 'title': n.title, 'content': n.content,
            'task_type': n.task_type, 'url': n.url,
            'is_read': n.is_read, 'created_at': _dt(n.created_at),
        } for n in qs[:100]],
    })


@csrf_exempt
@login_required_api
def api_notification_read(request):
    data = json.loads(request.body or '{}')
    if data.get('all'):
        Notification.objects.filter(user=request.user).update(is_read=True)
    elif data.get('id'):
        Notification.objects.filter(id=data['id'], user=request.user).update(is_read=True)
    else:
        return _err('缺少参数')
    return _ok(msg='已标记为已读')
