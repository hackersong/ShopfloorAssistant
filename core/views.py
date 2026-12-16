"""车间助手 - 视图（完整版）"""
import json
import csv
import io
import os
from datetime import datetime, date, timedelta
from collections import Counter, defaultdict

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login as auth_login, logout as auth_logout, authenticate
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.http import JsonResponse, HttpResponse, Http404
from django.utils import timezone
from django.db.models import Sum, Count, Avg, Q
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt
import pandas as pd

from .models import *
from .forms import *
from .permissions import (
    sanitize_group_permissions,
    is_factory_management, full_permissions, FACTORY_MANAGEMENT_GROUP,
    is_admin as perm_is_admin, can_create_task, is_team_leader as perm_is_team_leader,
    can_assign_team_tasks as perm_can_assign_team_tasks,
    is_team_member as perm_is_team_member, team_led_lines, team_member_lines, team_lines,
    is_factory_director, is_lean_staff, ALL_MODULE_KEYS,
    my_task_types, my_task_types_for_received, repair_acceptance_only, is_task_finished,
)
from .team_utils import (
    list_team_tasks, team_members_for_scope,
    serialize_team_member, assign_team_task, claim_team_task,
)


# ==================== 帮助函数 ====================


def _aware_week_bounds(week_start):
    """把 YYYY-MM-DD 周起始日转换为时区感知的 [start, end) 区间。"""
    day = datetime.strptime(week_start, '%Y-%m-%d').date()
    start = timezone.make_aware(datetime.combine(day, datetime.min.time()))
    return start, start + timedelta(days=7)

def get_production_leaders():
    """获取所有生产班长/组长"""
    return User.objects.filter(
        role__department__code__in=['production', 'sc']
    ).filter(
        Q(role__name__icontains='班长') | Q(role__name__icontains='组长') |
        Q(role__name__icontains='leader') | Q(role__name__icontains='supervisor') |
        Q(role__name__icontains='Leader') | Q(role__name__icontains='Supervisor')
    ) | User.objects.filter(id__in=ProductionLine.objects.values_list('leader_id', flat=True))


def get_maintenance_engineers():
    """获取保养/设备工程师"""
    return User.objects.filter(
        Q(role__department__code__in=['equipment', 'eq']) &
        (Q(role__name__icontains='工程师') | Q(role__name__icontains='engineer') |
         Q(role__name__icontains='Engineer') | Q(role__name__icontains='技师'))
    )


def get_repair_engineers():
    """获取维修工程师"""
    return User.objects.filter(
        Q(role__department__code__in=['equipment', 'eq']) &
        (Q(role__name__icontains='工程师') | Q(role__name__icontains='engineer') |
         Q(role__name__icontains='Engineer') | Q(role__name__icontains='维修') |
         Q(role__name__icontains='技师'))
    )


def get_user_roles(user):
    """获取用户角色标签"""
    roles = []
    if user.role:
        dept_code = (user.role.department.code if user.role.department else '').lower()
        role_name = (user.role.name if user.role.name else '').lower()
        # 管理员角色
        if '管理员' in role_name or 'admin' in role_name.lower():
            roles.append('admin')
        if '班长' in role_name or 'leader' in role_name or 'supervisor' in role_name:
            if 'prod' in dept_code or 'sc' in dept_code or '生产' in dept_code:
                roles.append('prod_leader')
            elif 'equip' in dept_code or '设备' in dept_code:
                roles.append('maintenance_leader')
            else:
                roles.append('leader')
        if '组长' in role_name:
            roles.append('group_leader')
        if '维修' in role_name or 'repair' in role_name or ('equip' in dept_code and ('工程师' in role_name or 'engineer' in role_name)):
            roles.append('repair_engineer')
        if ('维修' in role_name or 'repair' in role_name) and ('班长' in role_name or 'leader' in role_name or 'supervisor' in role_name):
            roles.append('repair_leader')
        if '保养' in role_name or 'maintenance' in role_name or ('equip' in dept_code and '工程师' in role_name):
            roles.append('maintenance_engineer')
        if '计划' in role_name or 'planner' in role_name:
            roles.append('planner')
        if '精益' in role_name or 'lean' in role_name:
            roles.append('lean')
        if '设备' in dept_code or 'equip' in dept_code:
            roles.append('equipment')
        # Planner不添加production避免看到多余菜单
        if 'planner' not in roles and ('生产' in dept_code or 'prod' in dept_code):
            roles.append('production')
    if perm_is_admin(user) and 'admin' not in roles:
        roles.append('admin')
    if is_factory_management(user):
        if 'factory_management' not in roles:
            roles.append('factory_management')
    return roles


def is_admin(user):
    return perm_is_admin(user)


def can_manage(user):
    roles = get_user_roles(user)
    return 'admin' in roles or 'maintenance_leader' in roles or 'equipment' in roles


def can_manage_users(user):
    """用户与权限管理仅限系统管理员 / 超级管理员。"""
    return perm_is_admin(user)


def get_user_factory(user):
    """返回用户所属工厂；管理员返回 None 表示不限制。"""
    if not getattr(user, 'is_authenticated', False):
        return None
    if user.is_superuser or getattr(user, 'can_manage', False):
        return None
    return getattr(user, 'factory', None)


def scope_to_factory(queryset, user, field='workshop__factory_id'):
    """按工厂租户过滤查询集。"""
    factory = get_user_factory(user)
    if factory:
        return queryset.filter(**{field: factory.id})
    return queryset


def can_access_factory(user, obj):
    """检查用户是否可访问某个带车间/工厂层级的对象。"""
    factory = get_user_factory(user)
    if not factory:
        return True
    workshop = getattr(obj, 'workshop', None)
    if workshop is not None:
        return workshop.factory_id == factory.id
    if isinstance(obj, Workshop):
        return obj.factory_id == factory.id
    if isinstance(obj, Factory):
        return obj.id == factory.id
    line = getattr(obj, 'production_line', None)
    if line is not None:
        return line.workshop.factory_id == factory.id
    return False


def _form_in_user_factory(form, user):
    """校验表单中车间/产线/设备是否属于当前用户工厂。"""
    if not get_user_factory(user):
        return True
    for field in ('workshop', 'production_line', 'equipment'):
        obj = form.cleaned_data.get(field)
        if obj is not None and not can_access_factory(user, obj):
            return False
    return True


def has_group_permission(user, module, action='view'):
    """统一权限判定：后台管理仅 admin；任务创建按统一矩阵；其余按用户组/角色。"""
    if module in ('admin', 'admin_data'):
        return is_admin(user)
    if action == 'edit' and module in (
            'production', 'maintenance', 'inspection', 'repair', 'fives', 'redcard', 'gamba'):
        return can_create_task(user, module)
    if perm_is_admin(user) or is_factory_management(user):
        return True
    if module == 'my_tasks':
        return True
    if module in ('repair', 'redcard'):
        return True
    grp = getattr(user, 'user_group', None)
    if grp is not None:
        perms = grp.permissions or {}
        if module in perms:
            configured = perms[module]
            if isinstance(configured, dict):
                return bool(configured.get(action))
            if isinstance(configured, (list, tuple, set)):
                return action in configured
            return bool(configured)
    roles = get_user_roles(user)
    role_module_map = {
        'production': ['planner', 'admin', 'production', 'prod_leader', 'group_leader', 'leader', 'repair_leader'],
        'maintenance': ['equipment', 'admin', 'maintenance_engineer', 'maintenance_leader', 'repair_leader'],
        'inspection': ['equipment', 'admin', 'prod_leader', 'group_leader', 'leader', 'production', 'repair_leader'],
        'fives': ['lean', 'admin', 'prod_leader', 'group_leader', 'leader', 'production', 'repair_leader'],
        'data_review': ['admin', 'lean', 'production', 'prod_leader', 'equipment', 'maintenance_leader', 'repair_leader'],
        'gamba': ['admin', 'lean', 'production', 'prod_leader', 'equipment', 'maintenance_leader', 'leader', 'group_leader', 'repair_leader'],
    }
    return bool(set(roles) & set(role_module_map.get(module, [])))


# ==================== JSON API ====================

@login_required
def get_lines_by_workshop(request, workshop_id):
    """级联：获取车间下的产线"""
    lines = ProductionLine.objects.filter(workshop_id=workshop_id).values('id', 'code', 'name', 'leader_id')
    return JsonResponse(list(lines), safe=False)


@login_required
def get_line_leader(request, line_id):
    """获取产线的班长"""
    line = get_object_or_404(ProductionLine, id=line_id)
    leader_info = None
    if line.leader:
        leader_info = {'id': line.leader.id, 'name': f'{line.leader.last_name}{line.leader.first_name} ({line.leader.username})'}
    return JsonResponse({'leader': leader_info})


@login_required
def get_equipment_by_line(request, line_id):
    """级联：获取产线下的设备"""
    equipment = Equipment.objects.filter(production_line_id=line_id).values('id', 'code', 'name')
    return JsonResponse(list(equipment), safe=False)


@login_required
def equipment_select_data(request):
    """设备档案级联选择数据：工厂→车间→产线→设备"""
    factories = list(Factory.objects.values('id', 'name'))
    equipment = list(Equipment.objects.select_related(
        'production_line__workshop__factory'
    ).values(
        'id', 'code', 'name',
        'production_line_id', 'production_line__name',
        'production_line__workshop_id', 'production_line__workshop__name',
        'production_line__workshop__factory_id'
    ))
    data = {
        'factories': factories,
        'equipment': [{
            'id': e['id'], 'code': e['code'] or '', 'name': e['name'],
            'line_id': e['production_line_id'], 'line_name': e['production_line__name'],
            'workshop_id': e['production_line__workshop_id'], 'workshop_name': e['production_line__workshop__name'],
            'factory_id': e['production_line__workshop__factory_id'],
        } for e in equipment],
    }
    return JsonResponse(data)


@login_required
def get_assigned_users(request, line_id):
    """获取产线可接单人员（班长+组长）"""
    line = get_object_or_404(ProductionLine, id=line_id)
    users = [{'id': line.leader_id, 'name': str(line.leader)}] if line.leader else []
    # 也可获取同一部门的生产组长
    if line.leader and line.leader.role and line.leader.role.department:
        dept = line.leader.role.department
        group_leaders = User.objects.filter(
            role__department=dept,
            role__name__icontains='组长'
        )
        for gl in group_leaders:
            if gl.id not in [u['id'] for u in users]:
                users.append({'id': gl.id, 'name': str(gl)})
    return JsonResponse(users, safe=False)


# ==================== 认证 ====================

def login_view(request):
    if request.method == 'POST':
        from .ratelimit import clear_failures, client_ip, is_locked, record_failure
        username = request.POST.get('username', '')
        password = request.POST.get('password', '')
        ip = client_ip(request)
        if is_locked('web', username, ip):
            messages.error(request, '登录失败次数过多，请 15 分钟后再试')
            return render(request, 'registration/login.html')
        user = authenticate(request, username=username, password=password)
        if user:
            clear_failures('web', username, ip)
            auth_login(request, user)
            next_url = request.GET.get('next', '/my-tasks/')
            return redirect(next_url)
        record_failure('web', username, ip)
        messages.error(request, '用户名或密码错误')
    return render(request, 'registration/login.html')


def logout_view(request):
    auth_logout(request)
    return redirect('login')




@login_required
def set_language_view(request):
    lang = (request.GET.get('lang') or request.POST.get('lang') or 'zh').lower()
    if lang not in ('zh', 'en'):
        lang = 'zh'
    request.session['lang'] = lang
    if request.user.is_authenticated:
        request.user.language = lang
        request.user.save(update_fields=['language'])
    nxt = request.GET.get('next') or request.POST.get('next') or '/'
    return redirect(nxt)


# ==================== 主页 - 我的任务 ====================

@login_required
def my_tasks(request):
    user = request.user
    allowed_types = list(my_task_types(user))
    if not repair_acceptance_only(user) or RepairTask.objects.filter(
            created_by=user, status='pending_acceptance').exists():
        if 'repair' not in allowed_types:
            allowed_types.append('repair')
    type_labels = {
        'production': '生产', 'maintenance': '保养', 'inspection': '点检',
        'repair': '维修待验收' if repair_acceptance_only(user) else '维修',
        'fives': '5S', 'redcard': '红牌', 'gamba': '巡线',
    }
    return render(request, 'core/my_tasks.html', {
        'is_team_leader': bool(team_led_lines(user).exists() or perm_can_assign_team_tasks(user)),
        'is_team_member': bool(perm_is_team_member(user)),
        'led_lines_count': team_led_lines(user).count(),
        'member_lines_count': team_member_lines(user).count(),
        'task_types': allowed_types,
        'task_type_options': [{'key': k, 'label': type_labels[k]} for k in allowed_types],
    })


@login_required
def team_tasks_data(request):
    scope = request.GET.get('scope', 'assign')
    if scope not in ('assign', 'available'):
        return JsonResponse({'error': '无效类型'}, status=400)
    tasks = list_team_tasks(request.user, scope=scope)
    members = [serialize_team_member(u) for u in team_members_for_scope(request.user, scope)]
    return JsonResponse({'tasks': tasks, 'members': members}, safe=False)


@login_required
@require_POST
def team_assign_view(request):
    task, err = assign_team_task(
        request.user, request.POST.get('task_type'), request.POST.get('task_id'),
        request.POST.get('assignee_id'),
    )
    if err:
        return JsonResponse({'error': err}, status=403 if '班组长' in err else 400)
    return JsonResponse({'status': 'ok'})


@login_required
@require_POST
def team_claim_view(request):
    task, err = claim_team_task(request.user, request.POST.get('task_type'), request.POST.get('task_id'))
    if err:
        return JsonResponse({'error': err}, status=403 if '班组' in err else 400)
    return JsonResponse({'status': 'ok'})


@login_required
def my_tasks_data(request):
    """获取我收的任务数据（Web 与小程序使用同一套口径）。"""
    user = request.user
    tab = request.GET.get('tab', 'pending')
    groups = {
        'production': {'pending': ['pending'], 'in_progress': ['in_progress'], 'resolved': ['done']},
        'maintenance': {'pending': ['pending'], 'in_progress': ['in_progress'], 'resolved': ['done']},
        'inspection': {'pending': ['pending'], 'in_progress': ['in_progress'], 'resolved': ['done']},
        'repair': {'pending': ['pending', 'pending_acceptance'],
                   'in_progress': ['accepted', 'repairing', 'suspended'],
                   'resolved': ['passed', 'resolved']},
        'fives': {'pending': ['pending'], 'in_progress': ['in_progress'], 'resolved': ['done']},
        'redcard': {'pending': ['pending'], 'in_progress': ['acknowledged'], 'resolved': ['resolved', 'disabled']},
        'gamba': {'pending': ['pending'], 'in_progress': ['in_progress'], 'resolved': ['done']},
    }
    models_map = {
        'production': ProductionTask, 'maintenance': MaintenanceTask,
        'inspection': InspectionTask, 'repair': RepairTask,
        'fives': FivesTask, 'redcard': RedCardTask, 'gamba': GembaWalkTask,
    }
    if tab not in ('pending', 'in_progress', 'resolved'):
        tab = 'pending'
    allowed_types = my_task_types_for_received(user)
    acceptance_only = repair_acceptance_only(user)
    tasks = []

    for task_type in allowed_types:
        model = models_map[task_type]
        related_q = Q(assigned_to=user) | Q(created_by=user) | Q(suggested_assignee=user)
        if task_type == 'gamba':
            related_q = Q(assigned_to=user) | Q(suggested_assignee=user)
            if getattr(user, 'user_group_id', None):
                related_q |= Q(assigned_group_id=user.user_group_id)
            if perm_is_admin(user) or is_factory_management(user):
                related_q |= Q(created_by=user)
        if task_type == 'repair':
            if acceptance_only:
                # 生产/非设备域：仅展示待本人验收的维修工单
                if tab != 'pending':
                    continue
                qs = model.objects.select_related().filter(
                    status='pending_acceptance', created_by=user
                )
            else:
                repair_q = related_q | Q(additional_engineers=user) | Q(transferred_to=user)
                for rec in RepairRecord.objects.filter(engineer=user).values_list('task_id', flat=True):
                    repair_q |= Q(id=rec)
                if tab == 'pending':
                    qs = model.objects.select_related().filter(
                        (Q(status='pending') & repair_q) |
                        Q(status='pending_acceptance', created_by=user)
                    )
                elif tab == 'in_progress':
                    qs = model.objects.select_related().filter(
                        status__in=groups['repair']['in_progress'], **{}
                    ).filter(repair_q)
                else:
                    qs = model.objects.select_related().filter(
                        status__in=groups['repair']['resolved']
                    ).filter(repair_q).exclude(
                        Q(status='pending_acceptance') & ~Q(created_by=user)
                    )
        else:
            qs = model.objects.select_related().filter(
                status__in=groups[task_type].get(tab, [])
            ).filter(related_q)
        qs = scope_to_factory(qs, user)
        tasks.extend(qs.distinct())

    week_start = request.GET.get('week_start', '').strip()
    if week_start:
        try:
            ws_date = datetime.strptime(week_start, '%Y-%m-%d').date()
            we_date = ws_date + timedelta(days=7)
            tasks = [t for t in tasks if ws_date <= _get_task_sort_date(t) < we_date]
        except ValueError:
            pass
    tasks.sort(key=lambda x: _get_task_sort_date(x))
    result = []
    for t in tasks:
        d = _task_to_dict(t)
        if acceptance_only and d.get('type') == 'repair':
            d['type_name'] = '维修待验收'
        result.append(d)
    return JsonResponse(result, safe=False)


@login_required
def my_tasks_calendar(request):
    """获取日历上的任务日期标记"""
    year = int(request.GET.get('year', timezone.now().year))
    month = int(request.GET.get('month', timezone.now().month))
    user = request.user
    roles = get_user_roles(user)

    start_date = timezone.make_aware(datetime(year, month, 1))
    if month == 12:
        end_date = timezone.make_aware(datetime(year + 1, 1, 1))
    else:
        end_date = timezone.make_aware(datetime(year, month + 1, 1))

    events = {}

    def add_events(qs, task_type, date_field='date'):
        for obj in qs:
            d = getattr(obj, date_field)
            if isinstance(d, datetime):
                d = d.date()
            if d:
                d_str = d.strftime('%Y-%m-%d')
                if d_str not in events:
                    events[d_str] = []
                if task_type not in events[d_str]:
                    events[d_str].append(task_type)

    # 生产任务
    qs = ProductionTask.objects.filter(date__gte=start_date, date__lt=end_date)
    qs = scope_to_factory(qs, request.user)
    if 'admin' not in roles:
        qs = qs.filter(Q(assigned_to=user) | Q(created_by=user))
    add_events(qs, 'production')

    # 保养
    qs = MaintenanceTask.objects.filter(date__gte=start_date, date__lt=end_date)
    qs = scope_to_factory(qs, request.user)
    if 'admin' not in roles:
        qs = qs.filter(Q(assigned_to=user) | Q(created_by=user))
    add_events(qs, 'maintenance')

    # 点检
    qs = InspectionTask.objects.filter(date__gte=start_date, date__lt=end_date)
    qs = scope_to_factory(qs, request.user)
    if 'admin' not in roles:
        qs = qs.filter(Q(assigned_to=user) | Q(created_by=user))
    add_events(qs, 'inspection')

    # 维修
    qs = RepairTask.objects.filter(date__gte=start_date, date__lt=end_date)
    qs = scope_to_factory(qs, request.user)
    if 'admin' not in roles:
        qs = qs.filter(
            Q(assigned_to=user) | Q(transferred_to=user) | Q(additional_engineers=user) | Q(created_by=user)
        ).distinct()
    add_events(qs, 'repair')

    # 5S
    qs = FivesTask.objects.filter(date__gte=start_date, date__lt=end_date)
    qs = scope_to_factory(qs, request.user)
    if 'admin' not in roles:
        qs = qs.filter(Q(assigned_to=user) | Q(created_by=user))
    add_events(qs, 'fives')

    # 红牌
    qs = RedCardTask.objects.filter(date__gte=start_date, date__lt=end_date)
    qs = scope_to_factory(qs, request.user)
    if 'admin' not in roles:
        qs = qs.filter(Q(assigned_to=user) | Q(created_by=user))
    add_events(qs, 'redcard')

    # 巡线
    qs = GembaWalkTask.objects.filter(date__gte=start_date, date__lt=end_date)
    qs = scope_to_factory(qs, request.user)
    if 'admin' not in roles:
        qs = qs.filter(Q(assigned_to=user) | Q(created_by=user))
    add_events(qs, 'gamba')

    return JsonResponse(events)


def _task_to_dict(task):
    """将任务转为JSON可序列化字典"""
    task_type = ''
    task_url = ''
    task_id = task.id

    if isinstance(task, ProductionTask):
        task_type = 'production'
        task_type_name = '生产任务'
        task_url = f'/production/{task.id}/'
        date_val = task.date
        title = f'{task.product_name} 计划{task.planned_quantity}'
        assigned = task.assigned_to
        status = task.get_status_display()
        status_raw = task.status
    elif isinstance(task, MaintenanceTask):
        task_type = 'maintenance'
        task_type_name = '设备保养'
        task_url = f'/maintenance/{task.id}/'
        date_val = task.date
        title = f'{task.equipment.name} 保养'
        assigned = task.assigned_to
        status = task.get_status_display()
        status_raw = task.status
    elif isinstance(task, InspectionTask):
        task_type = 'inspection'
        task_type_name = '设备点检'
        task_url = f'/inspection/{task.id}/'
        date_val = task.date
        title = f'{task.equipment.name} {task.get_frequency_display()}'
        assigned = task.assigned_to
        status = task.get_status_display()
        status_raw = task.status
    elif isinstance(task, RepairTask):
        task_type = 'repair'
        task_type_name = '设备维修'
        task_url = f'/repair/{task.id}/'
        date_val = task.date.date() if isinstance(task.date, datetime) else task.date
        title = f'{task.equipment.name} 故障维修'
        assigned = task.assigned_to
        status = task.get_status_display()
        status_raw = task.status
    elif isinstance(task, FivesTask):
        task_type = 'fives'
        task_type_name = '5S任务'
        task_url = f'/fives/{task.id}/'
        date_val = task.date
        title = f'{task.production_line.name} 5S'
        assigned = task.assigned_to
        status = task.get_status_display()
        status_raw = task.status
    elif isinstance(task, RedCardTask):
        task_type = 'redcard'
        task_type_name = '红牌任务'
        task_url = f'/redcard/{task.id}/'
        date_val = task.date.date() if isinstance(task.date, datetime) else task.date
        title = f'红牌 - {task.problem_description[:30]}'
        assigned = task.assigned_to
        status = task.get_status_display()
        status_raw = task.status
    elif isinstance(task, GembaWalkTask):
        task_type = 'gamba'
        task_type_name = '巡线任务'
        task_url = f'/gamba/{task.id}/'
        date_val = task.date.date() if isinstance(task.date, datetime) else task.date
        title = f'巡线 - {task.title}'
        assigned = task.assigned_to
        status = task.get_status_display()
        status_raw = task.status
    else:
        return {}

    date_val = date_val if isinstance(date_val, datetime) else date_val
    date_str = date_val.strftime('%Y-%m-%d') if hasattr(date_val, 'strftime') else str(date_val)
    if isinstance(date_val, datetime):
        time_str = date_val.strftime('%H:%M')
    else:
        time_str = ''

    assigned_name = str(assigned) if assigned else '未指派'

    return {
        'id': task_id,
        'type': task_type,
        'type_name': task_type_name,
        'url': task_url,
        'date': date_str,
        'time': time_str,
        'title': title,
        'assigned': assigned_name,
        'status': status,
        'status_raw': status_raw,
    }


def _get_task_sort_date(task):
    if isinstance(task, ProductionTask):
        d = task.date
    elif isinstance(task, MaintenanceTask):
        d = task.date
    elif isinstance(task, InspectionTask):
        d = task.date
    elif isinstance(task, RepairTask):
        d = task.date.date() if isinstance(task.date, datetime) else task.date
    elif isinstance(task, FivesTask):
        d = task.date
    elif isinstance(task, RedCardTask):
        d = task.date.date() if isinstance(task.date, datetime) else task.date
    elif isinstance(task, GembaWalkTask):
        d = task.date.date() if isinstance(task.date, datetime) else task.date
    else:
        d = timezone.now().date()
    return d


@login_required
def my_tasks_export(request):
    """导出任务清单为Excel"""
    tab = request.GET.get('tab', 'pending')
    user = request.user
    roles = get_user_roles(user)
    tasks = []

    # 收集任务 (同上逻辑，略做简化)
    def collect():
        nonlocal tasks

        if any(r in roles for r in ['prod_leader', 'leader', 'group_leader', 'admin']):
            qs = ProductionTask.objects.all()
            qs = scope_to_factory(qs, request.user)
            if 'admin' not in roles:
                qs = qs.filter(assigned_to=user)
            for t in qs:
                s = t.status
                if (tab == 'pending' and s == 'pending') or (tab == 'in_progress' and s == 'in_progress') or (tab == 'resolved' and s == 'done'):
                    tasks.append(t)

        if any(r in roles for r in ['maintenance_engineer', 'admin']):
            qs = MaintenanceTask.objects.all()
            qs = scope_to_factory(qs, request.user)
            if 'admin' not in roles:
                qs = qs.filter(assigned_to=user)
            for t in qs:
                s = t.status
                if (tab == 'pending' and s == 'pending') or (tab == 'in_progress' and s == 'in_progress') or (tab == 'resolved' and s == 'done'):
                    tasks.append(t)

        if any(r in roles for r in ['prod_leader', 'leader', 'group_leader', 'admin']):
            qs = InspectionTask.objects.all()
            qs = scope_to_factory(qs, request.user)
            if 'admin' not in roles:
                qs = qs.filter(assigned_to=user)
            for t in qs:
                s = t.status
                if (tab == 'pending' and s == 'pending') or (tab == 'in_progress' and s == 'in_progress') or (tab == 'resolved' and s == 'done'):
                    tasks.append(t)

        if any(r in roles for r in ['repair_engineer', 'maintenance_leader', 'admin']):
            qs = RepairTask.objects.all()
            qs = scope_to_factory(qs, request.user)
            if 'admin' not in roles:
                qs = qs.filter(Q(assigned_to=user) | Q(transferred_to=user) | Q(additional_engineers=user)).distinct()
            for t in qs:
                s = t.status
                in_progress_statuses = ['accepted', 'repairing', 'in_progress', 'suspended', 'pending_acceptance']
                if (tab == 'pending' and s == 'pending') or (tab == 'in_progress' and s in in_progress_statuses) or (tab == 'resolved' and s in ['passed', 'resolved']):
                    tasks.append(t)

        if any(r in roles for r in ['prod_leader', 'leader', 'group_leader', 'admin']):
            qs = FivesTask.objects.all()
            qs = scope_to_factory(qs, request.user)
            if 'admin' not in roles:
                qs = qs.filter(assigned_to=user)
            for t in qs:
                s = t.status
                if (tab == 'pending' and s == 'pending') or (tab == 'resolved' and s == 'done'):
                    tasks.append(t)

        if any(r in roles for r in ['prod_leader', 'leader', 'group_leader', 'admin']):
            qs = RedCardTask.objects.all()
            qs = scope_to_factory(qs, request.user)
            if 'admin' not in roles:
                qs = qs.filter(assigned_to=user)
            for t in qs:
                s = t.status
                if (tab == 'pending' and s == 'pending') or (tab == 'in_progress' and s == 'acknowledged') or (tab == 'resolved' and s == 'resolved'):
                    tasks.append(t)

        if any(r in roles for r in ['prod_leader', 'leader', 'group_leader', 'admin', 'lean', 'production']):
            qs = GembaWalkTask.objects.all()
            qs = scope_to_factory(qs, request.user)
            if 'admin' not in roles:
                qs = qs.filter(Q(assigned_to=user) | Q(created_by=user))
            for t in qs:
                s = t.status
                if (tab == 'pending' and s == 'pending') or (tab == 'in_progress' and s == 'in_progress') or (tab == 'resolved' and s == 'done'):
                    tasks.append(t)

    collect()

    # 生成Excel
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = 'attachment; filename="my_tasks.xlsx"'

    rows = []
    for t in tasks:
        d = _task_to_dict(t)
        rows.append({
            '日期': d.get('date', ''),
            '时间': d.get('time', ''),
            '任务类型': d.get('type_name', ''),
            '标题': d.get('title', ''),
            '指派给': d.get('assigned', ''),
            '状态': d.get('status', ''),
        })

    df = pd.DataFrame(rows)
    with io.BytesIO() as buf:
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='任务清单')
        response.write(buf.getvalue())
    return response


# ==================== 生产任务 ====================

@login_required
def production_task_list(request):
    roles = get_user_roles(request.user)
    can_create = has_group_permission(request.user, 'production', 'edit')
    return render(request, 'core/production_task_list.html', {'can_create': can_create, 'roles': roles})


@login_required
def production_task_create(request):
    if not has_group_permission(request.user, 'production', 'edit'):
        messages.error(request, '没有创建生产任务的权限')
        return redirect('production_task_list')
    if request.method == 'POST':
        form = ProductionTaskForm(request.POST)
        if form.is_valid():
            if not _form_in_user_factory(form, request.user):
                messages.error(request, '无权操作其他工厂的数据')
                return redirect('my_tasks')
            task = form.save(commit=False)
            task.created_by = request.user
            if not task.assigned_to and not task.assigned_group_id and not task.suggested_assignee_id and task.production_line and task.production_line.leader:
                if not task.assigned_group_id and not task.suggested_assignee_id:
                    task.assigned_to = task.production_line.leader
            task.save()
            _handle_attachments(request, task, 'production')
            _save_checklist_from_post(request, task, 'production')
            messages.success(request, '生产任务创建成功')
            return redirect('production_task_list')
        messages.error(request, '创建失败，请检查输入')
    else:
        form = ProductionTaskForm()
    return render(request, 'core/production_task_create.html', {'form': form})


@login_required
def production_task_import(request):
    if not has_group_permission(request.user, 'production', 'edit'):
        messages.error(request, '没有导入生产任务的权限')
        return redirect('production_task_list')
    if request.method == 'POST':
        import_form = ExcelUploadForm(request.POST, request.FILES)
        if import_form.is_valid():
            file = request.FILES['file']
            try:
                df = pd.read_excel(file)
                count = 0
                for _, row in df.iterrows():
                    workshop_name = str(row.get('车间', '')).strip()
                    line_name = str(row.get('产线', '')).strip()
                    workshop = Workshop.objects.filter(name__icontains=workshop_name).first()
                    line = ProductionLine.objects.filter(name__icontains=line_name).first() if workshop else None
                    if not line:
                        line = ProductionLine.objects.filter(name__icontains=line_name).first()
                    if line:
                        pt = ProductionTask.objects.create(
                            date=pd.to_datetime(row['日期']).date(),
                            workshop=line.workshop,
                            production_line=line,
                            product_name=str(row.get('产品名称', '')),
                            planned_quantity=int(row.get('计划产量', 0)),
                            assigned_to=line.leader,
                            created_by=request.user,
                        )
                        count += 1
                messages.success(request, f'成功导入{count}条生产任务')
            except Exception as e:
                messages.error(request, f'导入失败: {e}')
            return redirect('production_task_list')
    return render(request, 'core/production_task_import.html')


@login_required
def production_task_template_download(request):
    """下载生产任务导入Excel模板"""
    # 创建示例数据行，帮助用户理解填写格式
    sample_data = {
        '日期': ['2026-08-01', '2026-08-01', '2026-08-02'],
        '车间': ['一车间', '二车间', '一车间'],
        '产线': ['产线A', '产线B', '产线A'],
        '产品名称': ['产品X', '产品Y', '产品Z'],
        '计划产量': [1000, 500, 800],
    }
    df_template = pd.DataFrame(sample_data)

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df_template.to_excel(writer, index=False, sheet_name='生产任务导入模板')
        # 添加一个空白工作表作为格式参考
        df_empty = pd.DataFrame(columns=['日期', '车间', '产线', '产品名称', '计划产量'])
        df_empty.to_excel(writer, index=False, sheet_name='空白模板')

    output.seek(0)
    response = HttpResponse(
        output.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename="production_task_template.xlsx"'
    return response


@login_required
def production_task_detail(request, pk):
    task = get_object_or_404(ProductionTask, pk=pk)
    if not can_access_factory(request.user, task):
        raise Http404
    roles = get_user_roles(request.user)
    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'feedback':
            task.actual_quantity = request.POST.get('actual_quantity')
            task.actual_product_name = request.POST.get('actual_product_name', '')
            task.actual_production_line = request.POST.get('actual_production_line', '')
            task.status = 'done'
            task.feedback_time = timezone.now()
            task.save()
            _handle_attachments(request, task, 'production')
            messages.success(request, '反馈成功')
            return redirect('my_tasks')
        elif action == 'start':
            task.status = 'in_progress'
            task.save()
        return redirect('production_task_detail', pk=pk)
    return render(request, 'core/production_task_detail.html', {'task': task, 'roles': roles})


def _production_task_to_dict(obj):
    return _task_to_dict(obj)


# ==================== 保养任务 ====================

@login_required
def maintenance_task_list(request):
    roles = get_user_roles(request.user)
    can_create = has_group_permission(request.user, 'maintenance', 'edit')
    templates = MaintenanceTemplate.objects.all()
    return render(request, 'core/maintenance_task_list.html', {
        'can_create': can_create, 'roles': roles, 'templates': templates,
    })


@login_required
def maintenance_template_create(request):
    """创建保养模板+自动生成任务"""
    if not has_group_permission(request.user, 'maintenance', 'edit'):
        messages.error(request, '没有创建保养模板的权限')
        return redirect('maintenance_task_list')
    if request.method == 'POST':
        form = MaintenanceTemplateForm(request.POST)
        if form.is_valid():
            if not _form_in_user_factory(form, request.user):
                messages.error(request, '无权操作其他工厂的数据')
                return redirect('my_tasks')
            template = form.save(commit=False)
            template.created_by = request.user
            if not template.name:
                template.name = f'{template.workshop.name}-{template.production_line.name if template.production_line else "全产线"}-{template.start_date:%m%d}'
            if not template.assigned_to and not template.assigned_group_id and not template.suggested_assignee_id:
                # 默认分配设备部门的工程师
                default_engineer = User.objects.filter(
                    role__department__code__in=['equipment', 'eq']
                ).first()
                template.assigned_to = default_engineer
            template.save()
            # 处理清单项
            items_json = request.POST.get('checklist_items', '[]')
            items = json.loads(items_json)
            for i, item in enumerate(items):
                MaintenanceChecklistItem.objects.create(
                    template=template,
                    content=item.get('content', ''),
                    standard=item.get('standard', ''),
                    result=item.get('result', 'pending'),
                    sort_order=i
                )
            # 生成任务
            count = template.generate_tasks()
            _handle_attachments(request, template, 'maintenance_template')
            messages.success(request, f'保养模板创建成功，已生成{count}个保养任务')
            return redirect('maintenance_task_list')
        messages.error(request, f'创建失败: {form.errors}')
    else:
        form = MaintenanceTemplateForm()
    return render(request, 'core/maintenance_template_create.html', {'form': form})


@login_required
def maintenance_template_edit(request, pk):
    template = get_object_or_404(MaintenanceTemplate, pk=pk)
    if request.method == 'POST':
        form = MaintenanceTemplateForm(request.POST, instance=template)
        if form.is_valid():
            if not _form_in_user_factory(form, request.user):
                messages.error(request, '无权操作其他工厂的数据')
                return redirect('my_tasks')
            template = form.save(commit=False)
            template.save()
            # 更新清单项
            items_json = request.POST.get('checklist_items', '[]')
            items = json.loads(items_json)
            template.checklist_items.all().delete()
            for i, item in enumerate(items):
                MaintenanceChecklistItem.objects.create(
                    template=template,
                    content=item.get('content', ''),
                    standard=item.get('standard', ''),
                    result=item.get('result', 'pending'),
                    sort_order=i,
                )
            # 重新生成任务
            template.tasks.all().delete()
            count = template.generate_tasks()
            messages.success(request, f'保养模板更新成功，已重新生成{count}个任务')
            return redirect('maintenance_task_list')
    else:
        form = MaintenanceTemplateForm(instance=template)
    checklist_items = list(template.checklist_items.values('id', 'content', 'standard', 'result', 'sort_order'))
    return render(request, 'core/maintenance_template_create.html', {
        'form': form, 'template': template, 'checklist_items': json.dumps(checklist_items),
        'is_edit': True,
    })


@login_required
def maintenance_template_toggle(request, pk):
    template = get_object_or_404(MaintenanceTemplate, pk=pk)
    template.is_active = not template.is_active
    template.save()
    if template.is_active:
        # 重新启用：清除已停用任务，重新生成
        template.tasks.filter(status='disabled').delete()
        template.generate_tasks()
    else:
        # 停用：将待处理和进行中的任务标记为已停用
        template.tasks.filter(status__in=['pending', 'in_progress']).update(status='disabled')
    return JsonResponse({'status': 'ok', 'is_active': template.is_active})


@login_required
def maintenance_template_delete(request, pk):
    template = get_object_or_404(MaintenanceTemplate, pk=pk)
    template.delete()
    messages.success(request, '保养模板已删除')
    return redirect('maintenance_task_list')


@login_required
def maintenance_task_detail(request, pk):
    task = get_object_or_404(MaintenanceTask, pk=pk)
    if not can_access_factory(request.user, task):
        raise Http404
    roles = get_user_roles(request.user)
    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'feedback':
            task.anomaly_notes = request.POST.get('anomaly_notes', '')
            task.completed_at = timezone.now()
            # 更新清单项
            for item in task.checklist_items.all():
                result_key = f'result_{item.id}'
                remark_key = f'remark_{item.id}'
                if result_key in request.POST:
                    item.result = request.POST[result_key]
                if remark_key in request.POST:
                    item.remark = request.POST[remark_key]
                item.save()
            task.status = 'done'
            task.save()
            _handle_attachments(request, task, 'maintenance')
            messages.success(request, '保养反馈成功')
            return redirect('my_tasks')
        elif action == 'start':
            task.status = 'in_progress'
            task.save()
        elif action == 'edit' and can_manage(request.user):
            task.assigned_to_id = request.POST.get('assigned_to', task.assigned_to_id)
            task.save()
            messages.success(request, '已修改指派')
        elif action == 'disable' and can_manage(request.user):
            task.status = 'disabled'
            task.save()
            messages.success(request, '已停用')
        elif action == 'delete' and can_manage(request.user) and not is_task_finished('maintenance', task):
            task.delete()
            messages.success(request, '已删除')
            return redirect('maintenance_task_list')
        return redirect('maintenance_task_detail', pk=pk)

    checklist_items = task.checklist_items.all()
    return render(request, 'core/maintenance_task_detail.html', {
        'task': task, 'roles': roles, 'checklist_items': checklist_items,
    })


# ==================== 点检任务 ====================

@login_required
def inspection_task_list(request):
    roles = get_user_roles(request.user)
    can_create = has_group_permission(request.user, 'inspection', 'edit')
    templates = InspectionTemplate.objects.all()
    return render(request, 'core/inspection_task_list.html', {
        'can_create': can_create, 'roles': roles, 'templates': templates,
    })


@login_required
def inspection_template_create(request):
    if not has_group_permission(request.user, 'inspection', 'edit'):
        messages.error(request, '没有创建点检模板的权限')
        return redirect('inspection_task_list')
    if request.method == 'POST':
        form = InspectionTemplateForm(request.POST)
        if form.is_valid():
            if not _form_in_user_factory(form, request.user):
                messages.error(request, '无权操作其他工厂的数据')
                return redirect('my_tasks')
            template = form.save(commit=False)
            template.created_by = request.user
            if not template.name:
                template.name = f'{template.workshop.name}-{template.production_line.name if template.production_line else "全产线"}-{template.start_date:%m%d}'
            if not template.assigned_to and not template.assigned_group_id and not template.suggested_assignee_id and template.production_line:
                template.assigned_to = template.production_line.leader
            template.save()
            items_json = request.POST.get('checklist_items', '[]')
            items = json.loads(items_json)
            for i, item in enumerate(items):
                InspectionChecklistItem.objects.create(
                    template=template, content=item.get('content', ''),
                    standard=item.get('standard', ''), result=item.get('result', 'pending'),
                    sort_order=i,
                )
            count = template.generate_tasks()
            messages.success(request, f'点检模板创建成功，已生成{count}个点检任务')
            return redirect('inspection_task_list')
    else:
        form = InspectionTemplateForm()
    return render(request, 'core/inspection_template_create.html', {'form': form})


@login_required
def inspection_template_edit(request, pk):
    template = get_object_or_404(InspectionTemplate, pk=pk)
    if request.method == 'POST':
        form = InspectionTemplateForm(request.POST, instance=template)
        if form.is_valid():
            if not _form_in_user_factory(form, request.user):
                messages.error(request, '无权操作其他工厂的数据')
                return redirect('my_tasks')
            template = form.save(commit=False)
            template.save()
            items_json = request.POST.get('checklist_items', '[]')
            items = json.loads(items_json)
            template.checklist_items.all().delete()
            for i, item in enumerate(items):
                InspectionChecklistItem.objects.create(
                    template=template, content=item.get('content', ''),
                    standard=item.get('standard', ''), result=item.get('result', 'pending'),
                    sort_order=i,
                )
            template.tasks.all().delete()
            count = template.generate_tasks()
            messages.success(request, f'模板已更新，重新生成{count}个任务')
            return redirect('inspection_task_list')
    else:
        form = InspectionTemplateForm(instance=template)
    checklist_items = list(template.checklist_items.values('id', 'content', 'standard', 'result', 'sort_order'))
    return render(request, 'core/inspection_template_create.html', {
        'form': form, 'template': template, 'checklist_items': json.dumps(checklist_items),
        'is_edit': True,
    })


@login_required
def inspection_template_toggle(request, pk):
    template = get_object_or_404(InspectionTemplate, pk=pk)
    template.is_active = not template.is_active
    template.save()
    if template.is_active:
        # 重新启用：清除已停用任务，重新生成
        template.tasks.filter(status='disabled').delete()
        template.generate_tasks()
    else:
        # 停用：将待处理和进行中的任务标记为已停用
        template.tasks.filter(status__in=['pending', 'in_progress']).update(status='disabled')
    return JsonResponse({'status': 'ok', 'is_active': template.is_active})


@login_required
def inspection_template_delete(request, pk):
    template = get_object_or_404(InspectionTemplate, pk=pk)
    template.delete()
    messages.success(request, '点检模板已删除')
    return redirect('inspection_task_list')


@login_required
def inspection_task_detail(request, pk):
    task = get_object_or_404(InspectionTask, pk=pk)
    if not can_access_factory(request.user, task):
        raise Http404
    roles = get_user_roles(request.user)
    results = task.results.all()
    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'submit':
            triggers_repair = False
            for result in results:
                result_key = f'result_{result.id}'
                remark_key = f'remark_{result.id}'
                if result_key in request.POST:
                    result.result = request.POST[result_key]
                if remark_key in request.POST:
                    result.remark = request.POST[remark_key]
                if result.result == 'fail':
                    triggers_repair = True
                result.save()
            task.status = 'done'
            task.triggers_repair = triggers_repair
            task.save()
            _handle_attachments(request, task, 'inspection')
            if triggers_repair:
                messages.warning(request, '点检完成，已发现异常，请创建维修任务')
            else:
                messages.success(request, '点检完成')
            return redirect('my_tasks')
        elif action == 'start':
            task.status = 'in_progress'
            task.save()
        elif action == 'disable' and can_manage(request.user):
            task.status = 'disabled'
            task.save()
        elif action == 'delete' and can_manage(request.user) and not is_task_finished('inspection', task):
            task.delete()
            return redirect('inspection_task_list')
        return redirect('inspection_task_detail', pk=pk)
    return render(request, 'core/inspection_task_detail.html', {
        'task': task, 'roles': roles, 'results': results,
    })


# ==================== 维修任务 ====================

def _format_duration_label(seconds):
    """把秒数格式化为“X小时Y分钟Z秒”。"""
    seconds = max(0, int(seconds or 0))
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    parts = []
    if hours:
        parts.append(f'{hours}小时')
    if minutes:
        parts.append(f'{minutes}分钟')
    if secs or not parts:
        parts.append(f'{secs}秒')
    return ''.join(parts)


def _repair_elapsed_seconds(task):
    """维修中实时计时，其余状态使用累计时长。"""
    if task.status == 'repairing' and task.start_time:
        return max(0, int((timezone.now() - task.start_time).total_seconds()))
    try:
        return max(0, int(task.total_repair_time or 0))
    except (TypeError, ValueError):
        return 0


@login_required
def repair_task_list(request):
    roles = get_user_roles(request.user)
    can_create = has_group_permission(request.user, 'repair', 'edit')
    return render(request, 'core/repair_task_list.html', {'can_create': can_create, 'roles': roles})


@login_required
def repair_task_create(request):
    if not has_group_permission(request.user, 'repair', 'edit'):
        messages.error(request, '没有创建维修任务的权限')
        return redirect('repair_task_list')
    if request.method == 'POST':
        form = RepairTaskForm(request.POST)
        if form.is_valid():
            if not _form_in_user_factory(form, request.user):
                messages.error(request, '无权操作其他工厂的数据')
                return redirect('my_tasks')
            task = form.save(commit=False)
            task.created_by = request.user
            if not task.assigned_to_id and not task.assigned_group_id and not task.suggested_assignee_id:
                default_engineer = User.objects.filter(
                    role__department__code__in=['equipment', 'eq'],
                    role__name__icontains='工程师'
                ).first()
                task.assigned_to = default_engineer
            task.save()
            _handle_attachments(request, task, 'repair')
            _save_checklist_from_post(request, task, 'repair')
            messages.success(request, '维修任务创建成功')
            return redirect('repair_task_list')
    else:
        form = RepairTaskForm()
    return render(request, 'core/repair_task_create.html', {'form': form})


@login_required
def repair_task_detail(request, pk):
    task = get_object_or_404(RepairTask, pk=pk)
    if not can_access_factory(request.user, task):
        raise Http404
    roles = get_user_roles(request.user)
    repair_engineers = get_repair_engineers()

    if request.method == 'POST':
        action = request.POST.get('action', '')

        if action == 'accept':
            task.status = 'accepted'
            task.save()
            messages.success(request, '已接单')

        elif action == 'feedback':
            task.estimated_duration = request.POST.get('estimated_duration', '')
            task.needs_spare_parts = request.POST.get('needs_spare_parts') == 'on'
            task.spare_parts_detail = request.POST.get('spare_parts_detail', '')
            task.status = 'accepted'
            task.save()
            messages.success(request, '反馈已提交')

        elif action == 'start':
            task.start_time = timezone.now()
            task.status = 'repairing'
            task.save()
            RepairRecord.objects.create(
                task=task, engineer=request.user,
                start_time=task.start_time,
            )
            messages.success(request, '开始维修，计时已启动')

        elif action in ('submit_acceptance', 'stop'):
            solution = (request.POST.get('solution') or '').strip()
            consumed_parts = (request.POST.get('consumed_parts') or request.POST.get('spare_parts_detail') or '').strip()
            if not solution:
                messages.error(request, '结束维修前必须填写解决方案')
                return redirect('repair_task_detail', pk=pk)
            if not consumed_parts:
                messages.error(request, '结束维修前必须填写消耗备件，没有请填“无”')
                return redirect('repair_task_detail', pk=pk)
            end_time = timezone.now()
            prev_seconds = 0
            if task.total_repair_time:
                try:
                    prev_seconds = int(task.total_repair_time)
                except Exception:
                    pass
            if task.start_time:
                duration_seconds = int((end_time - task.start_time).total_seconds())
                task.total_repair_time = str(prev_seconds + duration_seconds)
            task.end_time = end_time
            last_record = task.repair_records.filter(end_time__isnull=True).last()
            if last_record:
                last_record.end_time = end_time
                if last_record.start_time:
                    last_record.duration = str(int((end_time - last_record.start_time).total_seconds()))
                last_record.save()
            task.solution = solution
            task.consumed_parts = consumed_parts
            task.status = 'pending_acceptance'
            task.acceptance_result = 'pending'
            task.save()
            if task.created_by_id:
                Notification.objects.create(
                    user=task.created_by, title='维修待验收',
                    content=f'维修任务「{task.fault_description[:40]}」已完成，请验收并评分',
                    task_type='repair', task_id=task.id,
                )
            _handle_attachments(request, task, 'repair')
            messages.success(request, '维修已结束，等待工单发起人验收')
            return redirect('my_tasks')

        elif action == 'transfer':
            new_engineer_id = request.POST.get('transfer_to')
            if new_engineer_id:
                task.transferred_to_id = new_engineer_id
                task.assigned_to_id = new_engineer_id
                task.save()
                messages.success(request, '已转单')

        elif action == 'add_engineer':
            engineer_id = request.POST.get('add_engineer')
            if engineer_id:
                engineer = get_object_or_404(User, pk=engineer_id)
                task.additional_engineers.add(engineer)
                messages.success(request, f'已添加 {engineer} 协作')

        elif action == 'suspend':
            task.status = 'suspended'
            task.suspension_reason = request.POST.get('suspension_reason', '')
            task.save()
            messages.warning(request, '维修已挂起')

        elif action == 'resume':
            task.status = 'repairing'
            task.save()
            messages.success(request, '维修已恢复')

        elif action == 'reassign' and 'repair_leader' in roles:
            new_engineer_id = request.POST.get('new_engineer')
            if new_engineer_id:
                task.assigned_to_id = new_engineer_id
                task.save()
                messages.success(request, '已改派')

        elif action == 'acceptance':
            if not task.created_by_id or request.user.id != task.created_by_id:
                messages.error(request, '仅工单发起人可以验收或返修')
                return redirect('repair_task_detail', pk=pk)
            if task.status != 'pending_acceptance':
                messages.error(request, '当前任务不是待验收状态')
                return redirect('repair_task_detail', pk=pk)
            form = RepairAcceptanceForm(request.POST)
            if form.is_valid():
                task.acceptance_result = form.cleaned_data['acceptance_result']
                task.service_score = form.cleaned_data['service_score']
                if task.acceptance_result == 'passed':
                    task.status = 'passed'
                    task.resolved_at = timezone.now()
                    messages.success(request, '验收通过')
                else:
                    task.status = 'repairing'
                    task.end_time = None
                    RepairRecord.objects.create(
                        task=task, engineer=task.assigned_to, is_rework=True,
                    )
                    if task.assigned_to_id:
                        Notification.objects.create(
                            user=task.assigned_to, title='维修返修通知',
                            content=f'工单发起人要求返修：{task.fault_description[:40]}',
                            task_type='repair', task_id=task.id,
                        )
                    messages.warning(request, '已退回返修')
                task.save()
                if task.acceptance_result == 'passed':
                    _handle_attachments(request, task, 'repair')
                    return redirect('my_tasks')

        elif action == 'update_estimate' and ('repair_engineer' in roles or 'repair_leader' in roles):
            task.estimated_duration = request.POST.get('estimated_duration', task.estimated_duration)
            task.save()
            messages.success(request, '预计时长已更新')
        elif action == 'edit' and can_manage(request.user):
            task.fault_description = request.POST.get('fault_description', task.fault_description)
            task.contact_name = request.POST.get('contact_name', task.contact_name)
            task.contact_phone = request.POST.get('contact_phone', task.contact_phone)
            task.save()
            messages.success(request, '已修改')

        elif action == 'disable' and can_manage(request.user):
            task.status = 'disabled'
            task.save()

        elif action == 'delete' and can_manage(request.user) and not is_task_finished('repair', task):
            task.delete()
            return redirect('repair_task_list')

        _handle_attachments(request, task, 'repair')
        return redirect('repair_task_detail', pk=pk)

    elapsed_seconds = _repair_elapsed_seconds(task)
    return render(request, 'core/repair_task_detail.html', {
        'task': task, 'roles': roles, 'repair_engineers': repair_engineers,
        'elapsed_seconds': elapsed_seconds, 'elapsed_label': _format_duration_label(elapsed_seconds),
    })


# ==================== 5S任务 ====================

@login_required
def fives_task_list(request):
    roles = get_user_roles(request.user)
    can_create = has_group_permission(request.user, 'fives', 'edit')
    templates = FivesTemplate.objects.all()
    return render(request, 'core/fives_task_list.html', {
        'can_create': can_create, 'roles': roles, 'templates': templates,
    })


@login_required
def fives_template_create(request):
    if not has_group_permission(request.user, 'fives', 'edit'):
        messages.error(request, '没有创建5S模板的权限')
        return redirect('fives_task_list')
    if request.method == 'POST':
        form = FivesTemplateForm(request.POST)
        if form.is_valid():
            if not _form_in_user_factory(form, request.user):
                messages.error(request, '无权操作其他工厂的数据')
                return redirect('my_tasks')
            template = form.save(commit=False)
            template.created_by = request.user
            if not template.name:
                template.name = f'{template.workshop.name}-{template.production_line.name if template.production_line else "全产线"}-{template.start_date:%m%d}'
            if not template.assigned_to and not template.assigned_group_id and not template.suggested_assignee_id and template.production_line:
                template.assigned_to = template.production_line.leader
            template.save()
            items_json = request.POST.get('checklist_items', '[]')
            items = json.loads(items_json)
            for i, item in enumerate(items):
                FivesChecklistItem.objects.create(
                    template=template, content=item.get('content', ''),
                    standard=item.get('standard', ''), result=item.get('result', 'pending'),
                    sort_order=i,
                )
            count = template.generate_tasks()
            messages.success(request, f'5S模板创建成功，已生成{count}个任务')
            return redirect('fives_task_list')
    else:
        form = FivesTemplateForm()
    return render(request, 'core/fives_template_create.html', {'form': form})


@login_required
def fives_template_edit(request, pk):
    template = get_object_or_404(FivesTemplate, pk=pk)
    if request.method == 'POST':
        form = FivesTemplateForm(request.POST, instance=template)
        if form.is_valid():
            if not _form_in_user_factory(form, request.user):
                messages.error(request, '无权操作其他工厂的数据')
                return redirect('my_tasks')
            template = form.save(commit=False)
            template.save()
            items_json = request.POST.get('checklist_items', '[]')
            items = json.loads(items_json)
            template.checklist_items.all().delete()
            for i, item in enumerate(items):
                FivesChecklistItem.objects.create(
                    template=template, content=item.get('content', ''),
                    standard=item.get('standard', ''), result=item.get('result', 'pending'),
                    sort_order=i,
                )
            template.tasks.all().delete()
            count = template.generate_tasks()
            messages.success(request, f'模板已更新，重新生成{count}个任务')
            return redirect('fives_task_list')
    else:
        form = FivesTemplateForm(instance=template)
    checklist_items = list(template.checklist_items.values('id', 'content', 'standard', 'result', 'sort_order'))
    return render(request, 'core/fives_template_create.html', {
        'form': form, 'template': template, 'checklist_items': json.dumps(checklist_items),
        'is_edit': True,
    })


@login_required
def fives_template_toggle(request, pk):
    template = get_object_or_404(FivesTemplate, pk=pk)
    template.is_active = not template.is_active
    template.save()
    if template.is_active:
        # 重新启用：清除已停用任务，重新生成
        template.tasks.filter(status='disabled').delete()
        template.generate_tasks()
    else:
        # 停用：将待处理的任务标记为已停用
        template.tasks.filter(status='pending').update(status='disabled')
    return JsonResponse({'status': 'ok', 'is_active': template.is_active})


@login_required
def fives_template_delete(request, pk):
    template = get_object_or_404(FivesTemplate, pk=pk)
    template.delete()
    messages.success(request, '5S模板已删除')
    return redirect('fives_task_list')


@login_required
def fives_task_detail(request, pk):
    task = get_object_or_404(FivesTask, pk=pk)
    if not can_access_factory(request.user, task):
        raise Http404
    roles = get_user_roles(request.user)
    results = task.results.all()
    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action in ('submit', 'save'):
            for result in results:
                result_key = f'result_{result.id}'
                remark_key = f'remark_{result.id}'
                if result_key in request.POST:
                    result.result = request.POST[result_key]
                if remark_key in request.POST:
                    result.remark = request.POST[remark_key]
                result.save()
            if action == 'submit':
                task.status = 'done'
                messages.success(request, '5S执行结果已提交')
            elif task.status == 'pending':
                task.status = 'in_progress'
                messages.success(request, '5S检查记录已保存')
            else:
                messages.success(request, '5S检查记录已保存')
            task.save()
            _handle_attachments(request, task, 'fives')
            if action == 'submit':
                return redirect('my_tasks')
        elif action == 'disable' and can_manage(request.user):
            task.status = 'disabled'
            task.save()
        elif action == 'delete' and can_manage(request.user) and not is_task_finished('fives', task):
            task.delete()
            return redirect('fives_task_list')
        return redirect('fives_task_detail', pk=pk)
    return render(request, 'core/fives_task_detail.html', {
        'task': task, 'roles': roles, 'results': results,
    })


# ==================== 红牌任务 ====================

@login_required
def redcard_task_list(request):
    roles = get_user_roles(request.user)
    can_create = has_group_permission(request.user, 'redcard', 'edit')
    return render(request, 'core/redcard_task_list.html', {'roles': roles, 'can_create': can_create})


@login_required
def redcard_task_create(request):
    if not has_group_permission(request.user, 'redcard', 'edit'):
        messages.error(request, '没有创建红牌任务的权限')
        return redirect('redcard_task_list')
    if request.method == 'POST':
        form = RedCardTaskForm(request.POST)
        if form.is_valid():
            if not _form_in_user_factory(form, request.user):
                messages.error(request, '无权操作其他工厂的数据')
                return redirect('my_tasks')
            task = form.save(commit=False)
            task.created_by = request.user
            if task.production_line and task.production_line.leader:
                if not task.assigned_group_id and not task.suggested_assignee_id:
                    task.assigned_to = task.production_line.leader
            task.save()
            _handle_attachments(request, task, 'redcard')
            _save_checklist_from_post(request, task, 'redcard')
            messages.success(request, '红牌任务创建成功，已自动指派给产线班长')
            return redirect('redcard_task_list')
    else:
        form = RedCardTaskForm()
    return render(request, 'core/redcard_task_create.html', {'form': form})


@login_required
def redcard_task_detail(request, pk):
    task = get_object_or_404(RedCardTask, pk=pk)
    if not can_access_factory(request.user, task):
        raise Http404
    roles = get_user_roles(request.user)
    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'acknowledge':
            task.status = 'acknowledged'
            et_str = request.POST.get('estimated_resolution_time')
            if et_str:
                task.estimated_resolution_time = timezone.make_aware(
                    datetime.strptime(et_str, '%Y-%m-%dT%H:%M')
                )
            task.save()
            messages.success(request, '已确认问题')
        elif action == 'resolve':
            task.status = 'resolved'
            task.resolution_detail = request.POST.get('resolution_detail', task.resolution_detail)
            task.resolved_at = timezone.now()
            task.save()
            _handle_attachments(request, task, 'redcard')
            messages.success(request, '已标记解决')
            return redirect('my_tasks')
        elif action == 'close':
            if task.status not in ('acknowledged', 'resolved'):
                messages.error(request, '只有已确认或已解决的任务可以关闭')
            else:
                task.status = 'disabled'
                task.resolution_detail = request.POST.get('resolution_detail', task.resolution_detail)
                task.resolved_at = timezone.now()
                task.save()
                _handle_attachments(request, task, 'redcard')
                messages.success(request, '已关闭任务')
                return redirect('my_tasks')
        elif action == 'edit' and can_manage(request.user):
            task.problem_description = request.POST.get('problem_description', task.problem_description)
            task.save()
        elif action == 'disable' and can_manage(request.user):
            task.status = 'disabled'
            task.save()
        elif action == 'delete' and can_manage(request.user) and not is_task_finished('redcard', task):
            task.delete()
            return redirect('redcard_task_list')
        return redirect('redcard_task_detail', pk=pk)
    can_close = task.status in ('acknowledged', 'resolved') and bool(
        set(roles) & {'prod_leader', 'repair_leader', 'leader', 'admin'}
    )
    return render(request, 'core/redcard_task_detail.html', {
        'task': task, 'roles': roles, 'can_close': can_close,
    })


# ==================== 附件上传 ====================

ALLOWED_UPLOAD_EXTS = {
    '.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp',
    '.mp4', '.mov', '.webm', '.avi',
    '.pdf', '.doc', '.docx', '.xls', '.xlsx', '.txt', '.csv',
}
MAX_UPLOAD_SIZE = 20 * 1024 * 1024


TASK_CHECKLIST_FK_MAP = {
    'production': 'production_task', 'maintenance': 'maintenance_task',
    'inspection': 'inspection_task', 'repair': 'repair_task',
    'fives': 'fives_task', 'redcard': 'redcard_task', 'gamba': 'gamba_task',
}


def _save_checklist_from_post(request, task, task_type):
    fk = TASK_CHECKLIST_FK_MAP.get(task_type)
    if not fk:
        return
    try:
        rows = json.loads(request.POST.get('checklist_items') or '[]')
    except (TypeError, ValueError):
        rows = []
    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        content = str(row.get('content') or '').strip()
        if not content:
            continue
        TaskChecklistItem.objects.create(
            **{
                fk: task,
                'content': content,
                'standard': str(row.get('standard') or '').strip(),
                'result': row.get('result') or 'pending',
                'sort_order': idx,
            }
        )


def _handle_attachments(request, task_instance, task_type):
    """处理文件上传（扩展名与大小白名单校验）"""
    files = request.FILES.getlist('attachments')
    field_map = {
        'production': 'production_task',
        'maintenance': 'maintenance_task',
        'maintenance_template': 'maintenance_task',
        'inspection': 'inspection_task',
        'repair': 'repair_task',
        'fives': 'fives_task',
        'redcard': 'redcard_task',
        'gamba': 'gamba_task',
    }
    field_name = field_map.get(task_type)
    if field_name and files:
        for f in files:
            ext = os.path.splitext(f.name)[1].lower()
            if ext not in ALLOWED_UPLOAD_EXTS:
                messages.warning(request, f'附件 {f.name} 类型不允许，已跳过')
                continue
            if f.size > MAX_UPLOAD_SIZE:
                messages.warning(request, f'附件 {f.name} 超过 20MB，已跳过')
                continue
            TaskAttachment.objects.create(
                file=f, filename=f.name,
                **{field_name: task_instance}
            )


def _can_edit_attachment(user, att):
    if can_manage(user) or user.is_superuser:
        return True
    for field in ('production_task', 'maintenance_task', 'inspection_task',
                  'repair_task', 'fives_task', 'redcard_task', 'gamba_task'):
        task = getattr(att, field, None)
        if task and (task.created_by_id == user.id or getattr(task, 'assigned_to_id', None) == user.id):
            return True
    return False


@login_required
@require_POST
def attachment_delete(request, pk):
    att = get_object_or_404(TaskAttachment, pk=pk)
    if not _can_edit_attachment(request.user, att):
        return JsonResponse({'status': 'forbidden'}, status=403)
    att.file.delete(save=False)
    att.delete()
    return JsonResponse({'status': 'ok'})


# ==================== 数据API端点 ====================

@login_required
def production_tasks_data(request):
    """生产任务列表API"""
    roles = get_user_roles(request.user)
    qs = ProductionTask.objects.select_related('workshop', 'production_line').all()
    qs = scope_to_factory(qs, request.user)
    if 'admin' not in roles:
        qs = qs.filter(Q(assigned_to=request.user) | Q(created_by=request.user) | Q(production_line__leader=request.user)).distinct()
    # 按周过滤
    week_start = request.GET.get('week_start', '').strip()
    if week_start:
        try:
            ws = datetime.strptime(week_start, '%Y-%m-%d').date()
            we = ws + timedelta(days=7)
            qs = qs.filter(date__gte=ws, date__lt=we)
        except ValueError:
            pass
    # 列筛选支持
    for param, field in [('filter_date', 'date'), ('filter_status', 'status')]:
        val = request.GET.get(param, '').strip()
        if val:
            qs = qs.filter(**{field: val})
    for param, field in [('filter_product_name', 'product_name'), ('filter_workshop', 'workshop__name'), ('filter_line', 'production_line__name')]:
        val = request.GET.get(param, '').strip()
        if val:
            qs = qs.filter(**{field + '__icontains': val})
    # 排序支持
    sort_by = request.GET.get('sort', 'date')
    sort_order = request.GET.get('order', 'asc')
    allowed_sort = ['date', 'product_name', 'planned_quantity', 'actual_quantity', 'workshop__name', 'production_line__name', 'status']
    if sort_by not in allowed_sort:
        sort_by = 'date'
    if sort_order == 'desc':
        sort_by = '-' + sort_by
    qs = qs.order_by(sort_by)
    data = [{
        'id': t.id, 'date': str(t.date), 'product': t.product_name,
        'planned_qty': t.planned_quantity, 'actual_qty': t.actual_quantity or '-',
        'workshop': t.workshop.name, 'line': t.production_line.name,
        'status': t.get_status_display(), 'status_raw': t.status,
    } for t in qs[:200]]
    return JsonResponse(data, safe=False)


@login_required
def maintenance_tasks_data(request):
    """保养任务列表API"""
    roles = get_user_roles(request.user)
    qs = MaintenanceTask.objects.select_related('workshop', 'production_line', 'equipment', 'assigned_to').all()
    qs = scope_to_factory(qs, request.user)
    if 'admin' not in roles:
        qs = qs.filter(Q(assigned_to=request.user) | Q(created_by=request.user))
    # 列筛选支持（无筛选时默认排除待处理任务）
    status_filter = request.GET.get('filter_status', '').strip()
    if status_filter:
        qs = qs.filter(status=status_filter)
    else:
        qs = qs.exclude(status='pending')
    # 按周过滤
    week_start = request.GET.get('week_start', '').strip()
    if week_start:
        try:
            ws, we = _aware_week_bounds(week_start)
            qs = qs.filter(date__gte=ws, date__lt=we)
        except ValueError:
            pass
    for param, field in [('filter_date', 'date')]:
        val = request.GET.get(param, '').strip()
        if val:
            qs = qs.filter(**{field: val})
    for param, field in [('filter_equipment', 'equipment__name'), ('filter_workshop', 'workshop__name'), ('filter_line', 'production_line__name')]:
        val = request.GET.get(param, '').strip()
        if val:
            qs = qs.filter(**{field + '__icontains': val})
    # 排序支持
    sort_by = request.GET.get('sort', 'date')
    sort_order = request.GET.get('order', 'asc')
    allowed_sort = ['date', 'equipment__name', 'workshop__name', 'production_line__name', 'status']
    if sort_by not in allowed_sort:
        sort_by = 'date'
    if sort_order == 'desc':
        sort_by = '-' + sort_by
    qs = qs.order_by(sort_by)
    data = []
    for t in qs[:200]:
        data.append({
            'id': t.id, 'date': str(t.date), 'equipment': t.equipment.name,
            'workshop': t.workshop.name, 'line': t.production_line.name,
            'status': t.get_status_display(), 'status_raw': t.status,
            'progress': t.get_progress(), 'assigned': str(t.assigned_to) if t.assigned_to else '',
        })
    return JsonResponse(data, safe=False)


@login_required
def inspection_tasks_data(request):
    """点检任务列表API"""
    roles = get_user_roles(request.user)
    qs = InspectionTask.objects.select_related('workshop', 'production_line', 'equipment').all()
    qs = scope_to_factory(qs, request.user)
    if 'admin' not in roles:
        # 班长和组长可以看到自己负责产线的点检任务
        qs = qs.filter(
            Q(assigned_to=request.user) | Q(created_by=request.user) |
            Q(production_line__leader=request.user)
        ).distinct()
    # 列筛选支持（无筛选时默认排除待处理任务）
    status_filter = request.GET.get('filter_status', '').strip()
    if status_filter:
        qs = qs.filter(status=status_filter)
    else:
        qs = qs.exclude(status='pending')
    # 按周过滤
    week_start = request.GET.get('week_start', '').strip()
    if week_start:
        try:
            ws, we = _aware_week_bounds(week_start)
            qs = qs.filter(date__gte=ws, date__lt=we)
        except ValueError:
            pass
    for param, field in [('filter_date', 'date')]:  # inspection
        val = request.GET.get(param, '').strip()
        if val:
            qs = qs.filter(**{field: val})
    for param, field in [('filter_equipment', 'equipment__name'), ('filter_line', 'production_line__name')]:
        val = request.GET.get(param, '').strip()
        if val:
            qs = qs.filter(**{field + '__icontains': val})
    # 支持排序参数
    sort_by = request.GET.get('sort', 'date')
    sort_order = request.GET.get('order', 'asc')
    allowed_sort = ['date', 'equipment__name', 'production_line__name', 'status', 'execution_time']
    if sort_by not in allowed_sort:
        sort_by = 'date'
    if sort_order == 'desc':
        sort_by = '-' + sort_by
    qs = qs.order_by(sort_by)
    data = []
    for t in qs[:200]:
        data.append({
            'id': t.id, 'date': str(t.date), 'equipment': t.equipment.name,
            'line': t.production_line.name, 'freq': t.get_frequency_display(),
            'time': str(t.execution_time), 'status': t.get_status_display(),
            'status_raw': t.status,
        })
    return JsonResponse(data, safe=False)


@login_required
def repair_tasks_data(request):
    """维修任务列表API"""
    roles = get_user_roles(request.user)
    qs = RepairTask.objects.select_related('workshop', 'production_line', 'equipment', 'assigned_to').all()
    qs = scope_to_factory(qs, request.user)
    if 'admin' not in roles:
        qs = qs.filter(
            Q(assigned_to=request.user) | Q(transferred_to=request.user) |
            Q(additional_engineers=request.user) | Q(created_by=request.user)
        ).distinct()
    # 按周过滤
    week_start = request.GET.get('week_start', '').strip()
    if week_start:
        try:
            ws, we = _aware_week_bounds(week_start)
            qs = qs.filter(date__gte=ws, date__lt=we)
        except ValueError:
            pass
    # 列筛选支持
    for param, field in [('filter_date', 'date'), ('filter_status', 'status')]:
        val = request.GET.get(param, '').strip()
        if val:
            qs = qs.filter(**{field: val})
    for param, field in [('filter_equipment', 'equipment__name'), ('filter_workshop', 'workshop__name'), ('filter_line', 'production_line__name')]:
        val = request.GET.get(param, '').strip()
        if val:
            qs = qs.filter(**{field + '__icontains': val})
    # 排序支持
    sort_by = request.GET.get('sort', 'date')
    sort_order = request.GET.get('order', 'desc')
    allowed_sort = ['date', 'equipment__name', 'workshop__name', 'production_line__name', 'status']
    if sort_by not in allowed_sort:
        sort_by = 'date'
    if sort_order == 'desc':
        sort_by = '-' + sort_by
    qs = qs.order_by(sort_by)
    data = []
    for t in qs[:200]:
        data.append({
            'id': t.id, 'date': t.date.strftime('%Y-%m-%d %H:%M') if t.date else '',
            'equipment': t.equipment.name, 'workshop': t.workshop.name,
            'line': t.production_line.name,
            'contact_name': t.contact_name, 'contact_phone': t.contact_phone,
            'fault': t.fault_description[:60], 'status': t.get_status_display(),
            'status_raw': t.status, 'assigned': str(t.assigned_to) if t.assigned_to else '',
            'estimated_duration': t.estimated_duration or '',
            'total_repair_time': t.total_repair_time or '',
            'elapsed_seconds': _repair_elapsed_seconds(t),
            'elapsed_label': _format_duration_label(_repair_elapsed_seconds(t)),
        })
    return JsonResponse(data, safe=False)


@login_required
def fives_tasks_data(request):
    """5S任务列表API"""
    roles = get_user_roles(request.user)
    qs = FivesTask.objects.select_related('workshop', 'production_line').all()
    qs = scope_to_factory(qs, request.user)
    if 'admin' not in roles:
        qs = qs.filter(
            Q(assigned_to=request.user) | Q(created_by=request.user) |
            Q(production_line__leader=request.user)
        ).distinct()
    # 按周过滤
    week_start = request.GET.get('week_start', '').strip()
    if week_start:
        try:
            ws, we = _aware_week_bounds(week_start)
            qs = qs.filter(date__gte=ws, date__lt=we)
        except ValueError:
            pass
    # 列筛选支持
    for param, field in [('filter_date', 'date'), ('filter_status', 'status')]:
        val = request.GET.get(param, '').strip()
        if val:
            qs = qs.filter(**{field: val})
    for param, field in [('filter_workshop', 'workshop__name'), ('filter_line', 'production_line__name')]:
        val = request.GET.get(param, '').strip()
        if val:
            qs = qs.filter(**{field + '__icontains': val})
    # 支持排序
    sort_by = request.GET.get('sort', 'date')
    sort_order = request.GET.get('order', 'asc')
    allowed_sort = ['date', 'workshop__name', 'production_line__name', 'status', 'execution_time']
    if sort_by not in allowed_sort:
        sort_by = 'date'
    if sort_order == 'desc':
        sort_by = '-' + sort_by
    qs = qs.order_by(sort_by)
    data = []
    for t in qs[:200]:
        data.append({
            'id': t.id, 'date': str(t.date), 'workshop': t.workshop.name,
            'line': t.production_line.name, 'freq': t.get_frequency_display(),
            'time': str(t.execution_time), 'status': t.get_status_display(),
            'status_raw': t.status,
        })
    return JsonResponse(data, safe=False)


@login_required
def redcard_tasks_data(request):
    """红牌任务列表API"""
    roles = get_user_roles(request.user)
    qs = RedCardTask.objects.select_related('workshop', 'production_line', 'assigned_to').all()
    qs = scope_to_factory(qs, request.user)
    if 'admin' not in roles:
        qs = qs.filter(Q(assigned_to=request.user) | Q(created_by=request.user) | Q(production_line__leader=request.user)).distinct()
    # 按周过滤
    week_start = request.GET.get('week_start', '').strip()
    if week_start:
        try:
            ws, we = _aware_week_bounds(week_start)
            qs = qs.filter(date__gte=ws, date__lt=we)
        except ValueError:
            pass
    # 列筛选支持
    for param, field in [('filter_date', 'date'), ('filter_status', 'status')]:
        val = request.GET.get(param, '').strip()
        if val:
            qs = qs.filter(**{field: val})
    for param, field in [('filter_workshop', 'workshop__name'), ('filter_line', 'production_line__name')]:
        val = request.GET.get(param, '').strip()
        if val:
            qs = qs.filter(**{field + '__icontains': val})
    # 排序支持
    sort_by = request.GET.get('sort', 'date')
    sort_order = request.GET.get('order', 'desc')
    allowed_sort = ['date', 'workshop__name', 'production_line__name', 'status']
    if sort_by not in allowed_sort:
        sort_by = 'date'
    if sort_order == 'desc':
        sort_by = '-' + sort_by
    qs = qs.order_by(sort_by)
    data = []
    for t in qs[:200]:
        data.append({
            'id': t.id, 'date': t.date.strftime('%Y-%m-%d %H:%M') if t.date else '',
            'workshop': t.workshop.name, 'line': t.production_line.name,
            'problem': t.problem_description[:60], 'status': t.get_status_display(),
            'status_raw': t.status,
            'assigned': str(t.assigned_to) if t.assigned_to else '',
        })
    return JsonResponse(data, safe=False)


# ==================== 数据复盘 ====================

@login_required
def data_review(request):
    roles = get_user_roles(request.user)
    equipments = scope_to_factory(Equipment.objects.select_related('production_line__workshop__factory').all(), request.user, 'production_line__workshop__factory_id')

    # 级联筛选数据：工厂 → 车间 → 设备
    factories = Factory.objects.all()
    user_factory = get_user_factory(request.user)
    if user_factory:
        factories = factories.filter(id=user_factory.id)
    workshops = Workshop.objects.select_related('factory').all()
    if user_factory:
        workshops = workshops.filter(factory=user_factory)

    # 构建前端级联用的 JSON 数据
    cascade_data = []
    for eq in equipments:
        cascade_data.append({
            'equipment_id': eq.id,
            'equipment_name': eq.name,
            'equipment_code': eq.code,
            'line_id': eq.production_line.id,
            'line_name': eq.production_line.name,
            'workshop_id': eq.production_line.workshop.id,
            'workshop_name': eq.production_line.workshop.name,
            'factory_id': eq.production_line.workshop.factory.id,
            'factory_name': eq.production_line.workshop.factory.name,
        })

    # 故障统计
    fault_stats = _get_fault_stats(factory=get_user_factory(request.user))
    # Top5故障
    top5_faults = _get_top5_faults(factory=get_user_factory(request.user))
    # 红牌Top3
    redcard_top3 = _get_redcard_top3(factory=get_user_factory(request.user))
    # 维修工程师档案仅维修班长与管理员可见
    can_view_engineer_profile = bool(set(roles) & {'admin', 'maintenance_leader'})
    engineer_performance = _get_engineer_performance(factory=get_user_factory(request.user)) if can_view_engineer_profile else []

    return render(request, 'core/data_review.html', {
        'factories': factories,
        'workshops': workshops,
        'equipments': equipments,
        'cascade_data': cascade_data,
        'fault_stats': json.dumps(fault_stats),
        'top5_faults': json.dumps(top5_faults),
        'redcard_top3': json.dumps(redcard_top3),
        'engineer_performance': json.dumps(engineer_performance),
        'can_view_engineer_profile': can_view_engineer_profile,
        'roles': roles,
    })


@login_required
def data_review_stats(request):
    """数据复盘统计 API（支持按周/7天/30天/全部过滤）"""
    week_start = request.GET.get('week_start', '').strip()
    ws_date = None

    if week_start == 'all' or week_start == '':
        ws_date = None  # 不过滤
    elif week_start == 'last7':
        ws_date = date.today() - timedelta(days=7)
    elif week_start == 'last30':
        ws_date = date.today() - timedelta(days=30)
    else:
        try:
            ws_date = datetime.strptime(week_start, '%Y-%m-%d').date()
        except ValueError:
            ws_date = None

    # 如果设置了 ws_date，使用 7 天窗口；否则不使用过滤
    return JsonResponse({
        'fault_stats': _get_fault_stats(ws_date, factory=get_user_factory(request.user)),
        'top5_faults': _get_top5_faults(ws_date, factory=get_user_factory(request.user)),
        'redcard_top3': _get_redcard_top3(ws_date, factory=get_user_factory(request.user)),
        'engineer_performance': _get_engineer_performance(ws_date, factory=get_user_factory(request.user)),
    })


def _get_fault_stats(date_from=None, factory=None):
    if date_from is not None and not isinstance(date_from, datetime):
        date_from = timezone.make_aware(datetime.combine(date_from, datetime.min.time()))
    """故障统计（仅已完成），date_from 为 None 表示不过滤时间"""
    workshops = Workshop.objects.all()
    if factory:
        workshops = workshops.filter(factory=factory)
    data = {'workshops': [], 'lines': [], 'equipment': []}

    for ws in workshops:
        qs = RepairTask.objects.filter(workshop=ws, status__in=['passed', 'resolved'])
        if date_from:
            qs = qs.filter(date__gte=date_from)
        count = qs.count()
        if count > 0:
            data['workshops'].append({'name': ws.name, 'count': count, 'id': ws.id})

    # By line
    lines = ProductionLine.objects.select_related('workshop').all()
    if factory:
        lines = lines.filter(workshop__factory=factory)
    for line in lines:
        qs = RepairTask.objects.filter(production_line=line, status__in=['passed', 'resolved'])
        if date_from:
            qs = qs.filter(date__gte=date_from)
        count = qs.count()
        if count > 0:
            data['lines'].append({'name': f'{line.workshop.name}-{line.name}', 'count': count, 'line_id': line.id})

    # By equipment
    equipments = Equipment.objects.select_related('production_line__workshop').all()
    if factory:
        equipments = equipments.filter(production_line__workshop__factory=factory)
    for eq in equipments:
        qs = RepairTask.objects.filter(equipment=eq, status__in=['passed', 'resolved'])
        if date_from:
            qs = qs.filter(date__gte=date_from)
        count = qs.count()
        if count > 0:
            data['equipment'].append({
                'name': eq.name, 'count': count, 'equipment_id': eq.id,
                'workshop': eq.production_line.workshop.name,
                'line': eq.production_line.name,
            })

    return data


def _get_top5_faults(date_from=None, factory=None):
    if date_from is not None and not isinstance(date_from, datetime):
        date_from = timezone.make_aware(datetime.combine(date_from, datetime.min.time()))
    """Top5故障（仅已完成）"""
    qs = RepairTask.objects.filter(status__in=['passed', 'resolved']).exclude(fault_description='')
    if factory:
        qs = qs.filter(workshop__factory=factory)
    if date_from:
        qs = qs.filter(date__gte=date_from)
    tasks = qs.values_list('fault_description', 'equipment__name')
    # Group by common keywords
    fault_counter = Counter()
    fault_details = defaultdict(list)
    for desc, eq_name in tasks:
        # Use first 20 chars as label
        label = desc[:30] if len(desc) > 30 else desc
        fault_counter[label] += 1
        fault_details[label].append(eq_name)

    top5 = fault_counter.most_common(5)
    return [
        {'name': name, 'count': count, 'equipment': list(set(fault_details[name]))}
        for name, count in top5
    ]


def _get_redcard_top3(date_from=None, factory=None):
    if date_from is not None and not isinstance(date_from, datetime):
        date_from = timezone.make_aware(datetime.combine(date_from, datetime.min.time()))
    """红牌Top3区域（仅已完成）"""
    qs = RedCardTask.objects.filter(status='resolved')
    if factory:
        qs = qs.filter(workshop__factory=factory)
    if date_from:
        qs = qs.filter(date__gte=date_from)
    by_line = qs.values(
        'production_line__name', 'production_line__workshop__name', 'production_line_id'
    ).annotate(count=Count('id')).order_by('-count')[:3]
    return [
        {
            'name': f"{item['production_line__workshop__name']}-{item['production_line__name']}",
            'count': item['count'],
            'line_id': item['production_line_id'],
        }
        for item in by_line
    ]


def _get_engineer_performance(date_from=None, factory=None):
    if date_from is not None and not isinstance(date_from, datetime):
        date_from = timezone.make_aware(datetime.combine(date_from, datetime.min.time()))
    """维修工程师绩效（仅已完成）"""
    engineers = User.objects.filter(
        Q(role__name__icontains='工程师') | Q(role__name__icontains='维修')
    )
    if factory:
        engineers = engineers.filter(factory=factory)
    result = []
    for eng in engineers:
        tasks = RepairTask.objects.filter(
            Q(assigned_to=eng) | Q(transferred_to=eng) | Q(additional_engineers=eng),
            status__in=['passed', 'resolved'],
        ).distinct()
        if factory:
            tasks = tasks.filter(workshop__factory=factory)
        if date_from:
            tasks = tasks.filter(date__gte=date_from)
        total_time = 0
        for t in tasks:
            if t.total_repair_time:
                try:
                    total_time += int(t.total_repair_time)
                except:
                    pass
        equipment_count = tasks.values('equipment').distinct().count()
        avg_score = tasks.exclude(service_score__isnull=True).aggregate(avg=Avg('service_score'))['avg'] or 0

        if tasks.exists():
            result.append({
                'name': str(eng),
                'total_time': f'{total_time // 3600}小时{(total_time % 3600) // 60}分钟' if total_time else '0小时',
                'equipment_count': equipment_count,
                'avg_score': round(float(avg_score), 1),
                'task_count': tasks.count(),
            })

    return result


@login_required
def fault_breakdown(request):
    """故障下钻数据 API"""
    breakdown_type = request.GET.get('type', 'workshop')  # workshop, line, equipment
    parent_id = request.GET.get('id', '')
    # 按周/按月/全部过滤
    week_start = request.GET.get('week_start', '').strip()
    ws_date = None
    if week_start == 'last7':
        ws_date = date.today() - timedelta(days=7)
    elif week_start == 'last30':
        ws_date = date.today() - timedelta(days=30)
    elif week_start and week_start != 'all':
        try:
            ws_date = datetime.strptime(week_start, '%Y-%m-%d').date()
        except ValueError:
            pass

    if breakdown_type == 'line' and parent_id:
        # 返回车间下各产线的故障（仅已完成）
        lines = ProductionLine.objects.filter(workshop_id=parent_id)
        data = []
        for line in lines:
            qs = RepairTask.objects.filter(production_line=line, status__in=['passed', 'resolved'])
            if ws_date:
                qs = qs.filter(date__gte=ws_date)
            count = qs.count()
            if count > 0:
                data.append({
                    'name': line.name,
                    'count': count,
                    'id': line.id,
                    'type': 'equipment',
                })
        return JsonResponse(data, safe=False)

    elif breakdown_type == 'equipment' and parent_id:
        # 返回产线下各设备的故障（仅已完成）
        equipment = Equipment.objects.filter(production_line_id=parent_id)
        data = []
        for eq in equipment:
            qs = RepairTask.objects.filter(equipment=eq, status__in=['passed', 'resolved'])
            if ws_date:
                qs = qs.filter(date__gte=ws_date)
            count = qs.count()
            if count > 0:
                fault_descs = list(qs.values_list('fault_description', flat=True)[:5])
                data.append({
                    'name': eq.name,
                    'count': count,
                    'id': eq.id,
                    'fault_descriptions': fault_descs,
                })
        return JsonResponse(data, safe=False)

    elif breakdown_type == 'equipment_detail' and parent_id:
        # 按设备筛选的汇总数据
        try:
            eq = Equipment.objects.select_related('production_line__workshop').get(pk=int(parent_id))
        except (Equipment.DoesNotExist, ValueError):
            return JsonResponse({'error': '设备不存在'}, status=404)

        qs = RepairTask.objects.filter(equipment=eq, status__in=['passed', 'resolved'])
        if ws_date:
            qs = qs.filter(date__gte=ws_date)

        # 故障Top5
        tops = qs.values('fault_description').annotate(count=Count('id')).order_by('-count')[:5]
        top_faults = [{'name': t['fault_description'][:30], 'count': t['count']} for t in tops]

        # 工程师绩效
        eng_result = []
        for task in qs.exclude(assigned_to=None):
            eng = task.assigned_to
            existing = next((e for e in eng_result if e['name'] == eng.get_full_name() or e['name'] == eng.username), None)
            if existing:
                existing['task_count'] += 1
                existing['equipment_count'] = 1
                if task.service_score:
                    existing['total_score'] += task.service_score
                if task.total_repair_time:
                    try:
                        existing['total_secs'] += int(task.total_repair_time)
                    except (ValueError, TypeError):
                        pass
            else:
                entry = {
                    'name': eng.get_full_name() or eng.username,
                    'task_count': 1,
                    'equipment_count': 1,
                    'total_score': task.service_score or 0,
                    'total_secs': 0,
                }
                if task.total_repair_time:
                    try:
                        entry['total_secs'] = int(task.total_repair_time)
                    except (ValueError, TypeError):
                        pass
                eng_result.append(entry)

        for e in eng_result:
            e['total_time'] = f"{e['total_secs']//3600}h{(e['total_secs']%3600)//60}m"
            e['avg_score'] = f"{e['total_score']/e['task_count']:.1f}" if e['task_count'] > 0 else '-'

        return JsonResponse({
            'equipment_name': eq.name,
            'workshop_name': eq.production_line.workshop.name,
            'fault_count': qs.count(),
            'top_faults': top_faults,
            'engineers': eng_result,
        })

    elif breakdown_type == 'equipment_profile' and parent_id:
        """完整设备档案：保养/点检/维修列表（每类最近20条），含工单详情链接"""
        try:
            eq = Equipment.objects.select_related('production_line__workshop__factory').get(pk=int(parent_id))
        except (Equipment.DoesNotExist, ValueError, TypeError):
            return JsonResponse({'error': '设备不存在'}, status=400)

        # 保养列表（排除待指派）
        maintenance_qs = MaintenanceTask.objects.filter(equipment=eq).exclude(status='pending').order_by('-date')[:20]
        # 点检列表
        inspection_qs = InspectionTask.objects.filter(equipment=eq).exclude(status='pending').order_by('-date')[:20]
        # 维修列表
        repair_qs = RepairTask.objects.filter(equipment=eq).order_by('-date')[:20]

        return JsonResponse({
            'equipment': {
                'id': eq.id,
                'code': eq.code,
                'name': eq.name,
                'workshop': eq.production_line.workshop.name,
                'line': eq.production_line.name,
                'factory': eq.production_line.workshop.factory.name,
            },
            'maintenance_tasks': [{
                'id': t.id,
                'date': t.date.strftime('%Y-%m-%d %H:%M') if t.date else '-',
                'status': t.get_status_display(),
                'engineer': str(t.assigned_to) if t.assigned_to else '-',
                'notes': t.anomaly_notes or '-',
                'url': f'/maintenance/{t.id}/',
            } for t in maintenance_qs],
            'inspection_tasks': [{
                'id': t.id,
                'date': t.date.strftime('%Y-%m-%d %H:%M') if t.date else '-',
                'frequency': t.get_frequency_display(),
                'status': t.get_status_display(),
                'triggers_repair': '是' if t.triggers_repair else '否',
                'url': f'/inspection/{t.id}/',
            } for t in inspection_qs],
            'repair_tasks': [{
                'id': t.id,
                'date': t.date.strftime('%Y-%m-%d %H:%M') if t.date else '-',
                'fault_description': t.fault_description or '-',
                'status': t.get_status_display(),
                'engineer': str(t.assigned_to) if t.assigned_to else '-',
                'score': t.service_score or '-',
                'url': f'/repair/{t.id}/',
            } for t in repair_qs],
        })

    elif breakdown_type == 'redcard' and parent_id:
        # 红牌下钻：返回指定产线的红牌问题详情
        try:
            parent_id_int = int(parent_id)
        except (ValueError, TypeError):
            return JsonResponse({'error': '无效的产线ID'}, status=400)
        qs = RedCardTask.objects.filter(production_line_id=parent_id_int, status='resolved')
        if ws_date:
            qs = qs.filter(date__gte=ws_date)
        data = []
        for task in qs:
            data.append({
                'id': task.id,
                'problem_description': task.problem_description,
                'resolution_detail': task.resolution_detail or '',
                'date': task.date.strftime('%Y-%m-%d %H:%M'),
                'workshop': task.workshop.name,
                'line': task.production_line.name,
            })
        return JsonResponse(data, safe=False)

    elif breakdown_type == 'task_detail' and parent_id:
        """工单详情（弹窗用）：返回保养/点检/维修的完整明细"""
        task_type = request.GET.get('task_type', 'maintenance')
        try:
            task_id = int(parent_id)
        except (ValueError, TypeError):
            return JsonResponse({'error': '无效的任务ID'}, status=400)

        if task_type == 'maintenance':
            try:
                task = MaintenanceTask.objects.select_related(
                    'workshop', 'production_line', 'equipment', 'assigned_to'
                ).prefetch_related('checklist_items').get(pk=task_id)
            except MaintenanceTask.DoesNotExist:
                return JsonResponse({'error': '保养任务不存在'}, status=404)
            items = []
            for item in task.checklist_items.all():
                items.append({
                    'content': item.content,
                    'standard': item.standard or '-',
                    'result': item.get_result_display(),
                    'remark': item.remark or '-',
                })
            return JsonResponse({
                'task_type': 'maintenance',
                'title': f'保养工单 #{task.id}',
                'info': [
                    {'label': '保养日期', 'value': task.date.strftime('%Y-%m-%d') if task.date else '-'},
                    {'label': '车间', 'value': task.workshop.name},
                    {'label': '产线', 'value': task.production_line.name},
                    {'label': '设备', 'value': task.equipment.name},
                    {'label': '保养工程师', 'value': str(task.assigned_to) if task.assigned_to else '-'},
                    {'label': '状态', 'value': task.get_status_display()},
                    {'label': '完成时间', 'value': task.completed_at.strftime('%Y-%m-%d %H:%M') if task.completed_at else '-'},
                    {'label': '异常备注', 'value': task.anomaly_notes or '-'},
                ],
                'checklist': items,
            })

        elif task_type == 'inspection':
            try:
                task = InspectionTask.objects.select_related(
                    'workshop', 'production_line', 'equipment', 'assigned_to'
                ).prefetch_related('results').get(pk=task_id)
            except InspectionTask.DoesNotExist:
                return JsonResponse({'error': '点检任务不存在'}, status=404)
            items = []
            for item in task.results.all():
                items.append({
                    'content': item.content,
                    'standard': item.standard or '-',
                    'result': item.get_result_display(),
                    'remark': item.remark or '-',
                })
            return JsonResponse({
                'task_type': 'inspection',
                'title': f'点检工单 #{task.id}',
                'info': [
                    {'label': '点检日期', 'value': task.date.strftime('%Y-%m-%d') if task.date else '-'},
                    {'label': '车间', 'value': task.workshop.name},
                    {'label': '产线', 'value': task.production_line.name},
                    {'label': '设备', 'value': task.equipment.name},
                    {'label': '频率', 'value': task.get_frequency_display()},
                    {'label': '执行时间', 'value': str(task.execution_time)},
                    {'label': '负责班长', 'value': str(task.assigned_to) if task.assigned_to else '-'},
                    {'label': '状态', 'value': task.get_status_display()},
                    {'label': '触发维修', 'value': '是' if task.triggers_repair else '否'},
                ],
                'checklist': items,
            })

        elif task_type == 'repair':
            try:
                task = RepairTask.objects.select_related(
                    'workshop', 'production_line', 'equipment', 'assigned_to'
                ).prefetch_related('repair_records__engineer').get(pk=task_id)
            except RepairTask.DoesNotExist:
                return JsonResponse({'error': '维修任务不存在'}, status=404)
            records = []
            for rec in task.repair_records.all():
                records.append({
                    'engineer': str(rec.engineer) if rec.engineer else '-',
                    'start_time': rec.start_time.strftime('%Y-%m-%d %H:%M') if rec.start_time else '-',
                    'end_time': rec.end_time.strftime('%Y-%m-%d %H:%M') if rec.end_time else '-',
                    'duration': rec.duration or '-',
                    'is_rework': '是' if rec.is_rework else '否',
                })
            # 协助工程师
            additional = ', '.join([str(u) for u in task.additional_engineers.all()]) if task.additional_engineers.exists() else '-'
            return JsonResponse({
                'task_type': 'repair',
                'title': f'维修工单 #{task.id}',
                'info': [
                    {'label': '报修日期', 'value': task.date.strftime('%Y-%m-%d %H:%M') if task.date else '-'},
                    {'label': '车间', 'value': task.workshop.name},
                    {'label': '产线', 'value': task.production_line.name},
                    {'label': '设备', 'value': task.equipment.name},
                    {'label': '故障现象', 'value': task.fault_description or '-'},
                    {'label': '可能原因', 'value': task.possible_cause or '-'},
                    {'label': '故障原因', 'value': task.fault_cause or '-'},
                    {'label': '状态', 'value': task.get_status_display()},
                    {'label': '指派工程师', 'value': str(task.assigned_to) if task.assigned_to else '-'},
                    {'label': '协助工程师', 'value': additional},
                    {'label': '联系人', 'value': task.contact_name or '-'},
                    {'label': '联系电话', 'value': task.contact_phone or '-'},
                    {'label': '预计时长', 'value': task.estimated_duration or '-'},
                    {'label': '累计维修时长(秒)', 'value': task.total_repair_time or '-'},
                    {'label': '需要备件', 'value': '是' if task.needs_spare_parts else '否'},
                    {'label': '备件详情', 'value': task.spare_parts_detail or '-'},
                    {'label': '挂起原因', 'value': task.suspension_reason or '-'},
                    {'label': '服务评分', 'value': str(task.service_score) if task.service_score is not None else '-'},
                    {'label': '验收结果', 'value': task.get_acceptance_result_display()},
                ],
                'records': records,
            })

        return JsonResponse({'error': f'未知任务类型: {task_type}'}, status=400)

    return JsonResponse([], safe=False)


@login_required
def equipment_profile(request, equipment_id):
    """设备档案"""
    equipment = get_object_or_404(Equipment, pk=equipment_id)
    if not can_access_factory(request.user, equipment):
        raise Http404
    roles = get_user_roles(request.user)

    maintenance_tasks = MaintenanceTask.objects.filter(equipment=equipment).exclude(status='pending').order_by('-date').select_related('workshop', 'production_line')
    inspection_tasks = InspectionTask.objects.filter(equipment=equipment).exclude(status='pending').order_by('-date').select_related('workshop', 'production_line')
    repair_tasks = RepairTask.objects.filter(equipment=equipment).order_by('-date').select_related('workshop', 'production_line')

    return render(request, 'core/equipment_profile.html', {
        'equipment': equipment,
        'maintenance_tasks': maintenance_tasks,
        'inspection_tasks': inspection_tasks,
        'repair_tasks': repair_tasks,
        'roles': roles,
    })


# ==================== 后台管理 ====================

@login_required
def admin_base_data(request):
    """基础数据管理"""
    if not is_admin(request.user):
        messages.error(request, '无权限访问')
        return redirect('my_tasks')

    factories = Factory.objects.all()
    workshops = Workshop.objects.all()
    lines = ProductionLine.objects.select_related('workshop', 'leader').all()
    equipment = Equipment.objects.select_related('production_line__workshop').all()
    departments = Department.objects.all()
    db_roles = Role.objects.all()
    users = User.objects.select_related('role', 'user_group').all()
    groups = UserGroup.objects.all()

    return render(request, 'core/admin_base_data.html', {
        'factories': factories, 'workshops': workshops, 'lines': lines,
        'equipment': equipment, 'departments': departments, 'db_roles': db_roles,
        'users': users, 'groups': groups,
    })


@login_required
@require_POST
def admin_save_factory(request):
    if not is_admin(request.user):
        return JsonResponse({'error': 'no permission'}, status=403)
    pk = request.POST.get('id')
    if pk:
        obj = get_object_or_404(Factory, pk=pk)
    else:
        obj = Factory()
    obj.code = request.POST.get('code', '')
    obj.name = request.POST.get('name', '')
    obj.save()
    return JsonResponse({'status': 'ok', 'id': obj.id})


@login_required
@require_POST
def admin_delete_factory(request, pk):
    if not is_admin(request.user):
        return JsonResponse({'error': 'no permission'}, status=403)
    get_object_or_404(Factory, pk=pk).delete()
    return JsonResponse({'status': 'ok'})


@login_required
@require_POST
def admin_save_workshop(request):
    if not is_admin(request.user):
        return JsonResponse({'error': 'no permission'}, status=403)
    pk = request.POST.get('id')
    if pk:
        obj = get_object_or_404(Workshop, pk=pk)
    else:
        obj = Workshop()
    obj.code = request.POST.get('code', '')
    obj.name = request.POST.get('name', '')
    obj.factory_id = request.POST.get('factory_id')
    obj.save()
    return JsonResponse({'status': 'ok', 'id': obj.id})


@login_required
@require_POST
def admin_delete_workshop(request, pk):
    if not is_admin(request.user):
        return JsonResponse({'error': 'no permission'}, status=403)
    get_object_or_404(Workshop, pk=pk).delete()
    return JsonResponse({'status': 'ok'})


@login_required
@require_POST
def admin_save_line(request):
    if not is_admin(request.user):
        return JsonResponse({'error': 'no permission'}, status=403)
    pk = request.POST.get('id')
    if pk:
        obj = get_object_or_404(ProductionLine, pk=pk)
    else:
        obj = ProductionLine()
    obj.code = request.POST.get('code', '')
    obj.name = request.POST.get('name', '')
    obj.workshop_id = request.POST.get('workshop_id')
    obj.leader_id = request.POST.get('leader_id') or None
    obj.save()
    return JsonResponse({'status': 'ok', 'id': obj.id})


@login_required
@require_POST
def admin_delete_line(request, pk):
    if not is_admin(request.user):
        return JsonResponse({'error': 'no permission'}, status=403)
    get_object_or_404(ProductionLine, pk=pk).delete()
    return JsonResponse({'status': 'ok'})


@login_required
@require_POST
def admin_save_equipment(request):
    if not is_admin(request.user):
        return JsonResponse({'error': 'no permission'}, status=403)
    pk = request.POST.get('id')
    if pk:
        obj = get_object_or_404(Equipment, pk=pk)
    else:
        obj = Equipment()
    obj.code = request.POST.get('code', '')
    obj.name = request.POST.get('name', '')
    obj.model = request.POST.get('model', getattr(obj, 'model', '') or '')
    obj.production_line_id = request.POST.get('production_line_id')
    obj.save()
    return JsonResponse({'status': 'ok', 'id': obj.id})


@login_required
@require_POST
def admin_delete_equipment(request, pk):
    if not is_admin(request.user):
        return JsonResponse({'error': 'no permission'}, status=403)
    get_object_or_404(Equipment, pk=pk).delete()
    return JsonResponse({'status': 'ok'})


@login_required
@require_POST
def admin_save_user(request):
    if not is_admin(request.user):
        return JsonResponse({'error': 'no permission'}, status=403)
    pk = request.POST.get('id')
    if pk:
        obj = get_object_or_404(User, pk=pk)
        if obj.is_superuser and not request.user.is_superuser:
            return JsonResponse({'error': '不能修改超级管理员'}, status=403)
    else:
        obj = User()
    obj.username = request.POST.get('username', '')
    obj.first_name = request.POST.get('first_name', '')
    obj.last_name = request.POST.get('last_name', '')
    obj.phone = request.POST.get('phone', '')
    obj.role_id = request.POST.get('role_id') or None
    obj.user_group_id = request.POST.get('user_group_id') or None
    if request.user.is_superuser:
        obj.factory_id = request.POST.get('factory_id') or None
    else:
        obj.factory_id = request.user.factory_id
    # 只有超级管理员可以授予超级管理员/管理权限
    if request.user.is_superuser:
        obj.is_superuser = request.POST.get('is_superuser') == '1'
        obj.can_manage = request.POST.get('can_manage') == '1'
    obj.is_active = request.POST.get('is_active', 'true') == 'true'
    password = request.POST.get('password', '')
    if password:
        obj.set_password(password)
    obj.save()
    return JsonResponse({'status': 'ok', 'id': obj.id})


@login_required
@require_POST
def admin_delete_user(request, pk):
    if not is_admin(request.user):
        return JsonResponse({'error': 'no permission'}, status=403)
    target = get_object_or_404(User, pk=pk)
    if target.id == request.user.id:
        return JsonResponse({'error': '不能删除自己'}, status=400)
    if target.is_superuser and not request.user.is_superuser:
        return JsonResponse({'error': '不能删除超级管理员'}, status=403)
    if target.is_superuser and User.objects.filter(is_superuser=True, is_active=True).count() <= 1:
        return JsonResponse({'error': '必须保留至少一名超级管理员'}, status=400)
    # 软删除，保留历史任务关联
    target.is_active = False
    target.save(update_fields=['is_active'])
    return JsonResponse({'status': 'ok'})


# ==================== 管理后台 - 用户组 ====================

@login_required
@require_POST
def admin_save_group(request):
    if not is_admin(request.user):
        return JsonResponse({'error': 'no permission'}, status=403)
    pk = request.POST.get('id') or None
    name = request.POST.get('name', '').strip()
    description = request.POST.get('description', '').strip()
    if not name:
        return JsonResponse({'error': '组名不能为空'}, status=400)
    if pk:
        grp = get_object_or_404(UserGroup, pk=int(pk))
    else:
        if UserGroup.objects.filter(name=name).exists():
            return JsonResponse({'error': '组名已存在'}, status=400)
        grp = UserGroup()
    grp.name = name
    grp.description = description
    # 解析权限 JSON（剥离后台管理权限）
    perm_json = request.POST.get('permissions', '{}')
    try:
        parsed = json.loads(perm_json)
    except ValueError:
        parsed = {}
    grp.permissions = sanitize_group_permissions(parsed)
    if grp.name == FACTORY_MANAGEMENT_GROUP and not grp.permissions:
        grp.permissions = full_permissions()
    grp.save()
    return JsonResponse({'status': 'ok', 'id': grp.id})


def admin_delete_group(request, pk):
    if not is_admin(request.user):
        return JsonResponse({'error': 'no permission'}, status=403)
    grp = get_object_or_404(UserGroup, pk=pk)
    if grp.name == FACTORY_MANAGEMENT_GROUP:
        return JsonResponse({'error': '系统内置用户组不可删除'}, status=400)
    User.objects.filter(user_group=grp).update(user_group=None)
    grp.delete()
    return JsonResponse({'status': 'ok'})


# ==================== 通用模板级联 API ====================

@login_required
def get_templates_for_equipment(request, equipment_id):
    """获取设备关联的模板"""
    maint_templates = list(MaintenanceTemplate.objects.filter(
        equipment_id=equipment_id, is_active=True
    ).values('id', 'name', 'frequency'))

    insp_templates = list(InspectionTemplate.objects.filter(
        equipment_id=equipment_id, is_active=True
    ).values('id', 'name', 'frequency'))

    return JsonResponse({
        'maintenance': maint_templates,
        'inspection': insp_templates,
    })


# ==================== 工厂→车间级联 API ====================

@login_required
def get_workshops_by_factory(request, factory_id):
    """根据工厂ID获取车间列表"""
    ws_list = list(Workshop.objects.filter(factory_id=factory_id).values('id', 'name'))
    return JsonResponse(ws_list, safe=False)


# ==================== 巡线任务（Gemba Walk）====================

@login_required
def gamba_task_list(request):
    roles = get_user_roles(request.user)
    return render(request, 'core/gamba_task_list.html', {
        'roles': roles,
        'can_create': has_group_permission(request.user, 'gamba', 'edit'),
    })


@login_required
def gamba_tasks_data(request):
    qs = GembaWalkTask.objects.select_related(
        'workshop', 'production_line', 'assigned_to', 'created_by'
    ).all()
    qs = scope_to_factory(qs, request.user)
    roles = get_user_roles(request.user)
    if 'admin' not in roles:
        qs = qs.filter(Q(assigned_to=request.user) | Q(created_by=request.user)).distinct()

    week_start = request.GET.get('week_start', '').strip()
    if week_start:
        try:
            ws, we = _aware_week_bounds(week_start)
            qs = qs.filter(date__gte=ws, date__lt=we)
        except ValueError:
            pass
    status_filter = request.GET.get('filter_status', '').strip()
    if status_filter:
        qs = qs.filter(status=status_filter)
    keyword = request.GET.get('filter_keyword', '').strip()
    if keyword:
        qs = qs.filter(Q(title__icontains=keyword) | Q(route__icontains=keyword))

    sort_by = request.GET.get('sort', 'date')
    if sort_by not in ('date', 'title', 'status', 'workshop__name'):
        sort_by = 'date'
    if request.GET.get('order', 'desc') == 'desc':
        sort_by = '-' + sort_by

    data = [{
        'id': t.id,
        'date': t.date.strftime('%Y-%m-%d %H:%M'),
        'title': t.title,
        'workshop': t.workshop.name if t.workshop_id else '',
        'line': t.production_line.name if t.production_line_id else '',
        'route': t.route,
        'assigned': str(t.assigned_to) if t.assigned_to_id else '',
        'status': t.get_status_display(),
        'status_raw': t.status,
        'finding_count': t.findings.count(),
        'open_findings': t.findings.filter(status__in=['open', 'in_progress']).count(),
    } for t in qs.order_by(sort_by)[:200]]
    return JsonResponse(data, safe=False)


@login_required
def gamba_task_create(request):
    if not has_group_permission(request.user, 'gamba', 'edit'):
        messages.error(request, '没有创建巡线任务的权限')
        return redirect('gamba_task_list')

    workshops = scope_to_factory(Workshop.objects.all(), request.user, 'factory_id')
    if request.method == 'POST':
        workshop_id = request.POST.get('workshop') or None
        line_id = request.POST.get('production_line') or None
        title = request.POST.get('title', '').strip()
        all_workshops = request.POST.get('all_workshops') == 'on' or not workshop_id
        if not title or (not all_workshops and not workshop_id):
            messages.error(request, '请填写巡线主题并选择车间')
        else:
            task = GembaWalkTask.objects.create(
                title=title,
                workshop_id=None if all_workshops else workshop_id,
                all_workshops=all_workshops,
                production_line_id=None if all_workshops else line_id,
                route=request.POST.get('route', '').strip(),
                assigned_to_id=request.POST.get('assigned_to') or None,
                assigned_group_id=request.POST.get('assigned_group') or None,
                suggested_assignee_id=request.POST.get('suggested_assignee') or None,
                created_by=request.user,
            )
            rows = []
            try:
                rows = json.loads(request.POST.get('checklist_items') or '[]')
            except (TypeError, ValueError):
                rows = []
            if not rows:
                rows = [{'content': c, 'standard': s, 'result': 'pending'} for c, s in DEFAULT_GEMBA_CHECKLIST]
            for idx, row in enumerate(rows):
                content = str(row.get('content') or '').strip()
                if not content:
                    continue
                GembaChecklistResult.objects.create(
                    task=task, content=content,
                    standard=str(row.get('standard') or '').strip(),
                    result=row.get('result') or 'pending', sort_order=idx,
                )
                TaskChecklistItem.objects.create(
                    gamba_task=task, content=content,
                    standard=str(row.get('standard') or '').strip(),
                    result=row.get('result') or 'pending', sort_order=idx,
                )
            _handle_attachments(request, task, 'gamba')
            messages.success(request, '巡线任务已创建')
            return redirect('gamba_task_detail', pk=task.pk)
    return render(request, 'core/gamba_task_create.html', {
        'workshops': workshops,
        'users': User.objects.filter(is_active=True).order_by('username'),
        'groups': UserGroup.objects.all().order_by('id'),
        'checklist': DEFAULT_GEMBA_CHECKLIST,
        'checklist_json': json.dumps([
            {'content': c, 'standard': s, 'result': 'pending'}
            for c, s in DEFAULT_GEMBA_CHECKLIST
        ], ensure_ascii=False),
    })


@login_required
def gamba_task_detail(request, pk):
    task = get_object_or_404(GembaWalkTask, pk=pk)
    if not can_access_factory(request.user, task):
        from django.http import Http404
        raise Http404

    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'save_checklist':
            for item in task.checklist_results.all():
                item.result = request.POST.get(f'result_{item.id}', item.result)
                item.remark = request.POST.get(f'remark_{item.id}', item.remark)
                item.save()
            if task.status == 'pending':
                task.status = 'in_progress'
                task.save()
            messages.success(request, '巡线检查记录已保存')

        elif action == 'add_finding':
            description = request.POST.get('description', '').strip()
            if description:
                GembaFinding.objects.create(
                    task=task,
                    description=description,
                    severity=request.POST.get('severity', 'low'),
                    assigned_to_id=request.POST.get('assigned_to') or None,
                    due_date=request.POST.get('due_date') or None,
                )
                messages.success(request, '问题已登记，进入整改跟踪')

        elif action == 'finding_status':
            finding = get_object_or_404(GembaFinding, pk=request.POST.get('finding_id'), task=task)
            finding.status = request.POST.get('status', finding.status)
            finding.resolution = request.POST.get('resolution', finding.resolution)
            if finding.status == 'closed':
                finding.resolved_at = timezone.now()
            finding.save()
            messages.success(request, '整改状态已更新')

        elif action == 'complete':
            task.status = 'done'
            task.completed_at = timezone.now()
            task.save()
            messages.success(request, '巡线任务已完成')
            return redirect('my_tasks')

        elif action in ('disable', 'delete') and can_manage(request.user):
            if action == 'disable':
                task.status = 'disabled'
                task.save()
            elif not is_task_finished('gamba', task):
                task.delete()
                return redirect('gamba_task_list')

        return redirect('gamba_task_detail', pk=pk)

    return render(request, 'core/gamba_task_detail.html', {
        'task': task,
        'users': User.objects.filter(is_active=True).order_by('username'),
        'roles': get_user_roles(request.user),
    })


# ==================== 通知中心 ====================

@login_required
def notification_list(request):
    return render(request, 'core/notification_list.html')


@login_required
def notifications_data(request):
    qs = Notification.objects.filter(user=request.user)
    unread = qs.filter(is_read=False).count()
    data = [{
        'id': n.id, 'title': n.title, 'content': n.content,
        'task_type': n.task_type, 'url': n.url,
        'is_read': n.is_read,
        'created_at': n.created_at.strftime('%Y-%m-%d %H:%M'),
    } for n in qs[:100]]
    return JsonResponse({'unread': unread, 'items': data})


@login_required
@require_POST
def notification_read(request):
    nid = request.POST.get('id')
    if nid:
        Notification.objects.filter(id=nid, user=request.user).update(is_read=True)
    elif request.POST.get('all'):
        Notification.objects.filter(user=request.user).update(is_read=True)
    return JsonResponse({'status': 'ok'})
