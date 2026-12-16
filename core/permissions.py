"""统一权限常量、用户组判定与任务创建矩阵。"""

FACTORY_MANAGEMENT_GROUP = '工厂管理层'

ALL_MODULE_KEYS = (
    'my_tasks', 'production', 'maintenance', 'inspection', 'repair',
    'fives', 'redcard', 'gamba', 'data_review', 'admin', 'admin_data',
)


ADMIN_ONLY_MODULES = ('admin', 'admin_data')

TASK_TYPE_KEYS = (
    'production', 'maintenance', 'inspection', 'repair', 'fives', 'redcard', 'gamba',
)


def full_permissions():
    """工厂管理层拥有的业务模块权限（后台管理后台数据仅 admin 可用，不下发给用户组）。"""
    return {module: ['view', 'edit'] for module in ALL_MODULE_KEYS
            if module not in ADMIN_ONLY_MODULES}


def sanitize_group_permissions(perms):
    """清洗用户组权限：剥离后台管理类权限，避免通过用户组绕过 admin 限制。"""
    if not isinstance(perms, dict):
        return {}
    clean = {}
    for key, value in perms.items():
        if key not in ALL_MODULE_KEYS or key in ADMIN_ONLY_MODULES:
            continue
        if isinstance(value, dict):
            actions = [a for a in ('view', 'edit') if value.get(a)]
        elif isinstance(value, (list, tuple, set)):
            actions = [a for a in value if a in ('view', 'edit')]
        elif value:
            actions = ['view', 'edit']
        else:
            actions = []
        if actions:
            clean[key] = actions
    return clean


def _role_name(user):
    return (user.role.name if getattr(user, 'role', None) and user.role.name else '')


def _dept_code(user):
    dept = getattr(getattr(user, 'role', None), 'department', None)
    return ((dept.code if dept and dept.code else '') or '').lower()


def _dept_name(user):
    dept = getattr(getattr(user, 'role', None), 'department', None)
    return ((dept.name if dept and dept.name else '') or '')


def _group_name(user):
    group = getattr(user, 'user_group', None)
    return (group.name if group and group.name else '') or ''


def is_production_domain(user):
    """生产域用户：生产部/生产组/生产班长/班组成员/计划员等。"""
    if not getattr(user, 'is_authenticated', False):
        return False
    dept = _dept_code(user)
    dept_name = _dept_name(user)
    role = _role_name(user)
    group = _group_name(user).lower()
    if dept in ('prod', 'production', 'sc') or 'prod' in dept or 'production' in dept or '生产' in dept_name:
        return True
    if '生产' in group:
        return True
    try:
        if user.led_lines.exists() or user.member_lines.exists():
            return True
    except Exception:
        pass
    if ('班长' in role or '组长' in role or 'leader' in role.lower()) and '维修' not in role and '设备' not in role and '保养' not in role:
        return True
    if '计划' in role or 'planner' in role.lower() or '生产' in role:
        return True
    return False


def is_equipment_domain(user):
    """设备/维修域用户：设备部、维修/保养工程师及班组长等。"""
    if not getattr(user, 'is_authenticated', False):
        return False
    dept = _dept_code(user)
    dept_name = _dept_name(user)
    role = _role_name(user)
    role_l = role.lower()
    group = _group_name(user).lower()
    if dept in ('equipment', 'eq') or 'equip' in dept or '设备' in dept_name:
        return True
    if '设备' in group or '维修' in group or '保养' in group:
        return True
    if any(key in role for key in ('维修', '保养', '设备')) or             any(key in role_l for key in ('repair', 'maintenance', 'equipment')):
        return True
    return False


def my_task_types(user):
    """用户“我收的任务”可见任务类型（Web 与小程序统一）。

    - admin / 工厂管理层：全部任务类型
    - 生产域：生产、点检、5S、红牌、巡线（维修仅保留发起人待验收场景，单独处理）
    - 设备/维修域：保养、维修、红牌、巡线
    - 精益：5S、红牌、巡线
    其他用户回退为生产域常用类型；任务本身仍受分配/建议/发起关系约束。
    """
    if not getattr(user, 'is_authenticated', False):
        return []
    if is_admin(user) or is_factory_management(user):
        return list(TASK_TYPE_KEYS)
    types = []
    if is_production_domain(user):
        types += ['production', 'inspection', 'fives', 'redcard', 'gamba']
    if is_equipment_domain(user):
        types += ['maintenance', 'repair', 'redcard', 'gamba']
    if is_lean_staff(user):
        types += ['fives', 'gamba', 'redcard']
    if not types:
        types = ['production', 'inspection', 'fives', 'redcard', 'gamba']
    return [t for t in TASK_TYPE_KEYS if t in set(types)]


def my_task_types_for_received(user):
    """“我收的任务”实际需要遍历的类型：按域过滤并补充待本人验收的维修类型。"""
    types = list(my_task_types(user))
    if repair_acceptance_only(user) and 'repair' not in types:
        try:
            from .models import RepairTask
            if RepairTask.objects.filter(created_by=user, status='pending_acceptance').exists():
                types.append('repair')
        except Exception:
            pass
    order = TASK_TYPE_KEYS
    return [t for t in order if t in set(types)]


def repair_acceptance_only(user):
    """非设备域/非管理员用户，维修任务仅允许看到待其验收的工单。"""
    return not (is_admin(user) or is_factory_management(user) or is_equipment_domain(user))


def is_admin(user):
    """系统管理员：仅超级管理员、管理员角色或管理员用户组（工厂管理层不视为 admin）。"""
    if not getattr(user, 'is_authenticated', False):
        return False
    raw_role = _role_name(user)
    if user.is_superuser:
        # 防御历史脏数据：设备/生产/精益域角色即使误设 superuser 也不视为系统管理员
        if not (is_equipment_domain(user) or is_production_domain(user) or is_lean_staff(user)):
            return True
    role = raw_role.lower()
    if ('管理员' in role or 'admin' in role) and '设备' not in role and '设备管理员' not in raw_role:
        return True
    group = getattr(user, 'user_group', None)
    if group:
        name = (group.name or '').lower()
        if ('管理员' in name or 'admin' in name) and '工厂管理层' not in name:
            return True
    return False


def is_factory_management(user):
    group = getattr(user, 'user_group', None)
    if not group:
        return False
    name = group.name or ''
    return FACTORY_MANAGEMENT_GROUP in name or '管理层' in name


def is_factory_director(user):
    role = _role_name(user)
    return '厂长' in role or 'director' in role.lower()


def is_lean_staff(user):
    role = _role_name(user)
    dept = _dept_code(user)
    return '精益' in role or 'lean' in role.lower() or 'lean' in dept or '精益' in dept


def is_team_leader(user):
    """班组长：负责产线的班长，或生产部门的班长/组长。"""
    if not getattr(user, 'is_authenticated', False):
        return False
    try:
        if user.led_lines.exists():
            return True
    except Exception:
        pass
    role = _role_name(user)
    dept = _dept_code(user)
    production_dept = ('prod' in dept or 'production' in dept or 'sc' in dept or '生产' in dept)
    return production_dept and (('班长' in role) or ('组长' in role)
                                or 'leader' in role.lower() or 'supervisor' in role.lower())


def is_equipment_leader(user):
    """设备/维修域班组长（如维修班长、设备组长）。"""
    if not getattr(user, 'is_authenticated', False):
        return False
    if not is_equipment_domain(user):
        return False
    role = _role_name(user)
    role_l = role.lower()
    return ('班长' in role or '组长' in role or 'leader' in role_l
            or 'supervisor' in role_l)


def can_assign_team_tasks(user):
    """是否具备班组长任务分配入口（生产班组长或设备/维修班组长）。"""
    return is_team_leader(user) or is_equipment_leader(user)


def is_team_member(user):
    """普通员工（可主动接单）：产线成员，或非管理员/管理层/班组长的普通员工。"""
    if not getattr(user, 'is_authenticated', False):
        return False
    try:
        if user.member_lines.exists():
            return True
    except Exception:
        pass
    if is_admin(user) or is_factory_management(user) or getattr(user, 'can_manage', False):
        return False
    if can_assign_team_tasks(user):
        return False
    role = _role_name(user)
    role_l = role.lower()
    if (any(key in role for key in ('经理', '厂长', '总监', '计划'))
            or any(key in role_l for key in ('manager', 'director', 'planner'))):
        return False
    return bool(my_task_types(user))


def team_led_lines(user):
    from .models import ProductionLine
    return ProductionLine.objects.filter(leader=user).distinct()


def team_member_lines(user):
    from .models import ProductionLine
    return ProductionLine.objects.filter(members=user).distinct()


def team_lines(user, leader_only=False):
    from .models import ProductionLine
    from django.db.models import Q
    if leader_only:
        return ProductionLine.objects.filter(leader=user).distinct()
    return ProductionLine.objects.filter(Q(leader=user) | Q(members=user)).distinct()


def _explicit_group_permission(user, module, action):
    group = getattr(user, 'user_group', None)
    if not group:
        return None
    perms = group.permissions or {}
    if module not in perms:
        return None
    configured = perms.get(module)
    if isinstance(configured, dict):
        return bool(configured.get(action))
    if isinstance(configured, (list, tuple, set)):
        return action in configured
    return bool(configured)


FINISHED_TASK_STATUSES = {
    'production': {'done'},
    'maintenance': {'done'},
    'inspection': {'done'},
    'fives': {'done'},
    'gamba': {'done'},
    'redcard': {'resolved', 'disabled'},
    'repair': {'passed', 'resolved'},
}


def is_task_finished(task_type, task):
    """任务是否已完成/已关闭/已验收通过（完成后不再允许删除）。"""
    if task is None:
        return False
    if getattr(task, 'status', None) in FINISHED_TASK_STATUSES.get(task_type, set()):
        return True
    if task_type == 'repair' and getattr(task, 'acceptance_result', None) == 'passed':
        return True
    return False


def can_create_task(user, task_type):
    """统一的“发起任务”权限矩阵（Web 与小程序共用）。"""
    if not getattr(user, 'is_authenticated', False):
        return False
    # 维修与红牌：所有登录用户均可创建
    if task_type in ('repair', 'redcard'):
        return True
    # 巡线：仅 admin、厂长、工厂管理层、精益人员
    if task_type == 'gamba':
        return bool(is_admin(user) or is_factory_director(user)
                    or is_factory_management(user) or is_lean_staff(user))
    # 设备保养、设备点检：仅班组长
    if task_type in ('maintenance', 'inspection'):
        return bool(is_team_leader(user))
    # 生产、5S 保留原有权限配置与角色回退
    if is_admin(user) or is_factory_management(user):
        return True
    explicit = _explicit_group_permission(user, task_type, 'edit')
    if explicit is not None:
        return explicit
    role = _role_name(user)
    dept = _dept_code(user)
    is_prod_leader = ('生产' in dept or 'prod' in dept) and ('班长' in role or '组长' in role
                                                              or 'leader' in role.lower())
    if task_type == 'production':
        return is_prod_leader or dept in ('prod', 'production', 'sc') or '计划' in role or 'planner' in role.lower()
    if task_type == 'fives':
        return is_prod_leader or is_lean_staff(user) or dept in ('prod', 'production', 'sc')
    return False
