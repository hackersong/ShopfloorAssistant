"""小程序 REST API - Token 认证"""
import secrets
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth import authenticate
from .models import User, UserToken
from .permissions import is_factory_management, is_admin as perm_is_admin, my_task_types, repair_acceptance_only


def make_token(user):
    """使用密码学安全随机数生成 Token（256 bit）"""
    return secrets.token_urlsafe(32)


def check_token(request):
    """从请求头中提取并验证 Token，返回 user 或 None"""
    token = request.META.get('HTTP_AUTHORIZATION', '').replace('Bearer ', '')
    if not token:
        return None
    try:
        ut = UserToken.objects.select_related('user').get(token=token)
        if ut.is_valid() and ut.user.is_active:
            return ut.user
    except UserToken.DoesNotExist:
        pass
    return None


def login_required_api(view_func):
    """API 视图装饰器：验证 Token 并注入 request.user"""
    def wrapper(request, *args, **kwargs):
        user = check_token(request)
        if user is None:
            return JsonResponse({'code': 401, 'msg': '未登录或令牌已过期'}, status=401)
        request.user = user
        return view_func(request, *args, **kwargs)
    return wrapper


@csrf_exempt
def api_login(request):
    """POST /api/login/  小程序登录"""
    import json
    try:
        body = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'code': 400, 'msg': '请求格式错误'}, status=400)

    from .ratelimit import clear_failures, client_ip, is_locked, record_failure
    username = body.get('username', '')
    password = body.get('password', '')
    ip = client_ip(request)
    if is_locked('api', username, ip):
        return JsonResponse({'code': 429, 'msg': '尝试次数过多，请 15 分钟后再试'}, status=429)
    user = authenticate(request, username=username, password=password)
    if user is None:
        record_failure('api', username, ip)
        return JsonResponse({'code': 401, 'msg': '用户名或密码错误'}, status=401)
    clear_failures('api', username, ip)

    # 生成新 Token（有效期 7 天）；允许同一用户多端登录，避免历史重复 Token 导致 500
    from datetime import timedelta
    from django.utils import timezone
    now = timezone.now()
    UserToken.objects.filter(user=user, expired_at__isnull=False, expired_at__lte=now).delete()
    token = make_token(user)
    UserToken.objects.create(
        user=user,
        token=token,
        expired_at=now + timedelta(days=7),
    )

    return JsonResponse({
        'code': 0,
        'msg': '登录成功',
        'data': {
            'token': token,
            'user_id': user.id,
            'username': user.username,
            'name': f'{user.last_name}{user.first_name}' or user.username,
            'phone': user.phone or '',
            'role_name': user.role.name if user.role else '',
            'is_superuser': user.is_superuser,
            'can_manage': user.can_manage,
        }
    })


@csrf_exempt
@login_required_api
def api_logout(request):
    """POST /api/logout/  退出登录"""
    token = request.META.get('HTTP_AUTHORIZATION', '').replace('Bearer ', '')
    UserToken.objects.filter(token=token).delete()
    return JsonResponse({'code': 0, 'msg': '已退出'})


def _my_task_types_with_acceptance(user):
    from .models import RepairTask
    types = list(my_task_types(user))
    if 'repair' not in types and RepairTask.objects.filter(
            created_by=user, status='pending_acceptance').exists():
        types.append('repair')
    order = ('production', 'maintenance', 'inspection', 'repair', 'fives', 'redcard', 'gamba')
    return [t for t in order if t in set(types)]


@login_required_api
def api_user_info(request):
    """GET /api/user-info/  获取当前用户信息"""
    user = request.user
    roles = _get_user_roles(user)
    from django.db.models import Q
    from .api_views import _perm, _api_scope
    from .models import (
        ProductionTask, MaintenanceTask, InspectionTask, RepairTask,
        FivesTask, RedCardTask, GembaWalkTask,
    )
    from .permissions import can_create_task, is_admin as perm_is_admin, is_team_leader, is_team_member, can_assign_team_tasks, team_lines, my_task_types
    modules = ('production', 'maintenance', 'inspection', 'repair', 'fives',
               'redcard', 'gamba', 'data_review', 'admin_data')
    permissions = {}
    for module in modules:
        view = _perm(user, module, 'view')
        if module in ('production', 'maintenance', 'inspection', 'repair', 'fives', 'redcard', 'gamba'):
            edit = can_create_task(user, module)
        else:
            edit = _perm(user, module, 'edit')
        permissions[module] = {'view': view or edit, 'edit': edit}

    department = ''
    if user.role and user.role.department:
        department = user.role.department.name
    superior = ''
    for model in (ProductionTask, MaintenanceTask, InspectionTask, RepairTask, RedCardTask, GembaWalkTask):
        task = model.objects.filter(
            assigned_to=user, production_line__leader__isnull=False
        ).select_related('production_line__leader').first()
        if task and task.production_line and task.production_line.leader:
            leader = task.production_line.leader
            superior = f'{leader.last_name}{leader.first_name}' or leader.username
            break
    else:
        superior = ''

    summary_models = (
        (ProductionTask, ('done',)),
        (MaintenanceTask, ('done',)),
        (InspectionTask, ('done',)),
        (RepairTask, ('passed', 'resolved')),
        (FivesTask, ('done',)),
        (RedCardTask, ('resolved', 'disabled')),
        (GembaWalkTask, ('done',)),
    )
    task_total = 0
    closed_total = 0
    repair_seconds = 0
    for model, closed_statuses in summary_models:
        q = Q(assigned_to=user) | Q(created_by=user)
        if model is RepairTask:
            q |= Q(additional_engineers=user)
        qs = model.objects.filter(q).distinct()
        qs = _api_scope(qs, user)
        task_total += qs.count()
        closed_total += qs.filter(status__in=closed_statuses).count()
        if model is RepairTask:
            for value in qs.values_list('total_repair_time', flat=True):
                try:
                    repair_seconds += int(value or 0)
                except (TypeError, ValueError):
                    pass

    task_summary = {
        'total': task_total,
        'closed': closed_total,
        'close_rate': round(closed_total * 100 / task_total) if task_total else 0,
        'effective_hours': round(repair_seconds / 3600, 1),
    }

    return JsonResponse({
        'code': 0,
        'data': {
            'user_id': user.id,
            'username': user.username,
            'name': f'{user.last_name}{user.first_name}' or user.username,
            'phone': user.phone or '',
            'role_name': user.role.name if user.role else '',
            'department': department,
            'superior': superior,
            'factory_name': user.factory.name if user.factory else '',
            'is_superuser': user.is_superuser,
            'can_manage': user.can_manage,
            'roles': roles,
            'permissions': permissions,
            'can_create': [m for m in ('production','maintenance','inspection','repair','fives','redcard','gamba')
                           if permissions[m]['edit']],
            'task_types': _my_task_types_with_acceptance(user),
            'acceptance_only': repair_acceptance_only(user),
            'is_admin': perm_is_admin(user),
            'is_team_leader': can_assign_team_tasks(user),
            'is_team_member': is_team_member(user),
            'team_lines': [{'id': l.id, 'name': l.name, 'workshop': l.workshop.name,
                            'is_leader': l.leader_id == user.id}
                           for l in team_lines(user).select_related('workshop')],
            'language': getattr(user, 'language', 'zh') or 'zh',
            'task_summary': task_summary,
        }
    })


def _get_user_roles(user):
    """获取用户角色标签（复用 core.views 逻辑）"""
    roles = []
    if user.role:
        dept_code = (user.role.department.code if user.role.department else '').lower()
        role_name = (user.role.name if user.role.name else '').lower()
        if perm_is_admin(user):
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
        if 'planner' not in roles and ('生产' in dept_code or 'prod' in dept_code):
            roles.append('production')
    if perm_is_admin(user) and 'admin' not in roles:
        roles.append('admin')
    if is_factory_management(user):
        if 'factory_management' not in roles:
            roles.append('factory_management')
    return roles


@csrf_exempt
@login_required_api
def api_set_language(request):
    import json
    from .api_views import _ok, _err
    try:
        data = json.loads(request.body or '{}')
    except (TypeError, ValueError):
        data = {}
    lang = (data.get('language') or data.get('lang') or 'zh').lower()
    if lang not in ('zh', 'en'):
        return _err('不支持的语言')
    request.user.language = lang
    request.user.save(update_fields=['language'])
    return _ok({'language': lang}, '语言已切换')
