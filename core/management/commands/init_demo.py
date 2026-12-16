"""初始化演示数据"""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from datetime import date, timedelta


class Command(BaseCommand):
    help = '初始化车间助手演示数据（仅限 DEBUG 或显式 --allow-demo）'

    def add_arguments(self, parser):
        parser.add_argument(
            '--allow-demo', action='store_true',
            help='在非 DEBUG 环境也允许写入演示账号（不推荐）',
        )

    def handle(self, *args, **options):
        from core import models as m
        from core.permissions import full_permissions, FACTORY_MANAGEMENT_GROUP, sanitize_group_permissions

        if not settings.DEBUG and not options['allow_demo']:
            raise CommandError(
                '演示数据包含弱口令账号，仅允许在 DEBUG=True 时执行；'
                '如确认风险可加 --allow-demo'
            )

        self.stdout.write('正在初始化演示数据...')

        # 工厂（租户）
        factory, _ = m.Factory.objects.get_or_create(code='F001', defaults={'name': '一号工厂'})
        factory2, _ = m.Factory.objects.get_or_create(code='F002', defaults={'name': '二号工厂'})

        # 创建部门 - 带编码
        production_dept, _ = m.Department.objects.get_or_create(code='production', defaults={'name': '生产部'})
        equipment_dept, _ = m.Department.objects.get_or_create(code='equipment', defaults={'name': '设备部'})
        lean_dept, _ = m.Department.objects.get_or_create(code='lean', defaults={'name': '精益部'})
        ehs_dept, _ = m.Department.objects.get_or_create(code='ehs', defaults={'name': 'EHS部'})
        quality_dept, _ = m.Department.objects.get_or_create(code='quality', defaults={'name': '质量部'})

        # 创建角色
        prod_manager, _ = m.Role.objects.get_or_create(name='生产经理', department=production_dept)
        equip_manager, _ = m.Role.objects.get_or_create(name='设备经理', department=equipment_dept)
        lean_manager, _ = m.Role.objects.get_or_create(name='精益经理', department=lean_dept)
        repair_eng, _ = m.Role.objects.get_or_create(name='维修工程师', department=equipment_dept)
        mtn_eng, _ = m.Role.objects.get_or_create(name='保养工程师', department=equipment_dept)
        prod_leader, _ = m.Role.objects.get_or_create(name='生产班长', department=production_dept)
        prod_group_leader, _ = m.Role.objects.get_or_create(name='生产组长', department=production_dept)
        equip_leader, _ = m.Role.objects.get_or_create(name='维修班长', department=equipment_dept)
        lean_eng, _ = m.Role.objects.get_or_create(name='精益工程师', department=lean_dept)
        planner_role, _ = m.Role.objects.get_or_create(name='计划员', department=production_dept)
        quality_manager, _ = m.Role.objects.get_or_create(name='质量经理', department=quality_dept)
        ehs_manager, _ = m.Role.objects.get_or_create(name='EHS经理', department=ehs_dept)

        # 创建用户组
        admin_group, _ = m.UserGroup.objects.get_or_create(name='管理员', defaults={'description': '系统管理员组'})
        prod_group, _ = m.UserGroup.objects.get_or_create(name='生产组', defaults={'description': '生产部门用户组'})
        equip_group, _ = m.UserGroup.objects.get_or_create(name='设备组', defaults={'description': '设备部门用户组'})
        lean_group, _ = m.UserGroup.objects.get_or_create(name='精益组', defaults={'description': '精益部门用户组'})
        mgmt_group, created = m.UserGroup.objects.get_or_create(
            name=FACTORY_MANAGEMENT_GROUP,
            defaults={'description': '厂长与各部门经理，拥有系统全部权限', 'permissions': full_permissions()},
        )
        mgmt_group.permissions = sanitize_group_permissions(full_permissions())
        mgmt_group.save()
        for grp in (prod_group, equip_group, lean_group):
            grp.permissions = sanitize_group_permissions(grp.permissions or {})
            grp.save()

        # 创建用户
        users_data = [
            ('admin', 'admin@shopfloor.com', '系统管理员', None, admin_group, True),
            ('factory_director', 'director@shopfloor.com', '厂长', None, mgmt_group, True),
            ('production_manager', 'production_manager@shopfloor.com', '生产经理', prod_manager, mgmt_group, True),
            ('equipment_manager', 'equipment_manager@shopfloor.com', '设备经理', equip_manager, mgmt_group, True),
            ('lean_manager', 'lean_manager@shopfloor.com', '精益经理', lean_manager, mgmt_group, True),
            ('quality_manager', 'quality_manager@shopfloor.com', '质量经理', quality_manager, mgmt_group, True),
            ('ehs_manager', 'ehs_manager@shopfloor.com', 'EHS经理', ehs_manager, mgmt_group, True),
            ('planner', 'planner@shopfloor.com', '计划员', planner_role, prod_group, True),
            ('prod_leader', 'leader@shopfloor.com', '生产班长', prod_leader, prod_group, True),
            ('equip_admin', 'equip@shopfloor.com', '设备管理员', equip_manager, equip_group, True),
            ('mtn_engineer', 'mtn@shopfloor.com', '保养工程师', mtn_eng, equip_group, True),
            ('repair_engineer', 'repair@shopfloor.com', '维修工程师', repair_eng, equip_group, True),
            ('repair_leader', 'repair_leader@shopfloor.com', '维修班长', equip_leader, equip_group, True),
            ('lean_engineer', 'lean@shopfloor.com', '精益工程师', lean_eng, lean_group, True),
            # 组长 - 每条线2个组长
            ('group_leader_1', 'gl1@shopfloor.com', 'A1组长甲', prod_group_leader, prod_group, True),
            ('group_leader_2', 'gl2@shopfloor.com', 'A1组长乙', prod_group_leader, prod_group, True),
            ('group_leader_3', 'gl3@shopfloor.com', 'A2组长甲', prod_group_leader, prod_group, True),
            ('group_leader_4', 'gl4@shopfloor.com', 'A2组长乙', prod_group_leader, prod_group, True),
            ('group_leader_5', 'gl5@shopfloor.com', 'B1组长甲', prod_group_leader, prod_group, True),
            ('group_leader_6', 'gl6@shopfloor.com', 'B1组长乙', prod_group_leader, prod_group, True),
            ('group_leader_7', 'gl7@shopfloor.com', 'B2组长甲', prod_group_leader, prod_group, True),
            ('group_leader_8', 'gl8@shopfloor.com', 'B2组长乙', prod_group_leader, prod_group, True),
            ('group_leader_9', 'gl9@shopfloor.com', 'C1组长甲', prod_group_leader, prod_group, True),
            ('group_leader_10', 'gl10@shopfloor.com', 'C1组长乙', prod_group_leader, prod_group, True),
            ('group_leader_11', 'gl11@shopfloor.com', 'C2组长甲', prod_group_leader, prod_group, True),
            ('group_leader_12', 'gl12@shopfloor.com', 'C2组长乙', prod_group_leader, prod_group, True),
        ]
        users_data.append(('factory2_user', 'f2@shopfloor.com', '二号工厂员工', prod_leader,
                           prod_group, False))

        users = {}
        for username, email, first_name, role, group, _is_staff in users_data:
            is_super = (username == 'admin')
            factory_for_user = factory2 if username == 'factory2_user' else factory
            user, created = m.User.objects.get_or_create(username=username, defaults={
                'email': email, 'first_name': first_name, 'role': role,
                'user_group': group, 'is_staff': is_super,
                'is_superuser': is_super, 'factory': factory_for_user,
                'can_manage': (username == 'equip_admin'),
            })
            if created:
                user.set_password('123456')
                user.phone = '13800138000' if username.startswith('group_leader') else ''
                user.is_superuser = is_super
                user.save()
            else:
                changed = False
                # 仅系统管理员可进入 Django 后台；其他账号一律不是 staff
                if bool(user.is_staff) != bool(is_super):
                    user.is_staff = is_super
                    changed = True
                if bool(user.is_superuser) != bool(is_super):
                    user.is_superuser = is_super
                    changed = True
                if changed:
                    user.save()
            users[username] = user

        # 创建车间
        workshop_a, _ = m.Workshop.objects.get_or_create(code='WS-A', factory=factory, defaults={'name': 'A车间（冲压）'})
        workshop_b, _ = m.Workshop.objects.get_or_create(code='WS-B', factory=factory, defaults={'name': 'B车间（焊接）'})
        workshop_c, _ = m.Workshop.objects.get_or_create(code='WS-C', factory=factory, defaults={'name': 'C车间（总装）'})

        # 创建产线并指派班长
        lines_data = [
            ('WS-A-L1', 'A车间 第1线', workshop_a, users.get('prod_leader')),
            ('WS-A-L2', 'A车间 第2线', workshop_a, users.get('group_leader_3')),
            ('WS-B-L1', 'B车间 第1线', workshop_b, users.get('group_leader_5')),
            ('WS-B-L2', 'B车间 第2线', workshop_b, users.get('group_leader_7')),
            ('WS-C-L1', 'C车间 第1线', workshop_c, users.get('group_leader_9')),
            ('WS-C-L2', 'C车间 第2线', workshop_c, users.get('group_leader_11')),
        ]
        lines = {}
        for code, name, ws, leader in lines_data:
            line, _ = m.ProductionLine.objects.get_or_create(code=code, workshop=ws, defaults={'name': name, 'leader': leader})
            if not line.leader:
                line.leader = leader
                line.save()
            lines[code] = line
        members_map = {
            'WS-A-L1': ['group_leader_1', 'group_leader_2'],
            'WS-A-L2': ['group_leader_4'],
            'WS-B-L1': ['group_leader_6'],
            'WS-B-L2': ['group_leader_8'],
            'WS-C-L1': ['group_leader_10'],
            'WS-C-L2': ['group_leader_12'],
        }
        for code, usernames in members_map.items():
            if code in lines:
                for un in usernames:
                    if un in users:
                        lines[code].members.add(users[un])

        # 创建设备
        equipment_list = []
        for line_code, line in lines.items():
            for i in range(1, 4):
                code = f'{line_code}-E{i}'
                equip, _ = m.Equipment.objects.get_or_create(code=code, production_line=line, defaults={
                    'name': f'设备-{line.workshop.code}-{i}'
                })
                equipment_list.append(equip)

        # 二号工厂的基础数据（演示多租户隔离）
        ws_f2, _ = m.Workshop.objects.get_or_create(code='F2-WS-A', factory=factory2,
                                                    defaults={'name': '二号工厂 A车间'})
        line_f2, _ = m.ProductionLine.objects.get_or_create(code='F2-WS-A-L1', workshop=ws_f2,
                                                           defaults={'name': '二号工厂 A线',
                                                                     'leader': users['factory2_user']})
        equip_f2, _ = m.Equipment.objects.get_or_create(code='F2-WS-A-L1-E1', production_line=line_f2,
                                                       defaults={'name': '二号工厂 包装机'})

        # 创建保养模板 + 清单项 + 生成任务
        if not m.MaintenanceTemplate.objects.exists():
            maint_tpl = m.MaintenanceTemplate.objects.create(
                name='冲压线月度保养',
                workshop=workshop_a, production_line=lines['WS-A-L1'],
                equipment=equipment_list[0],
                start_date=timezone.now().date(),
                end_date=timezone.now().date() + timedelta(days=90),
                frequency='monthly', assigned_to=users['mtn_engineer'],
                created_by=users['equip_admin'],
            )
            maint_items = [
                ('检查液压站油位', '油位应在L-H标记之间'),
                ('更换液压油滤芯', '每3个月更换，使用原厂滤芯'),
                ('检查液压管路密封性', '无渗漏，接头紧固'),
                ('清洁电机散热风扇', '无积尘，散热良好'),
                ('检测油缸行程是否正常', '行程偏差≤2mm'),
                ('检查限位开关灵敏度', '触发距离≤5mm'),
                ('检查润滑系统运行状态', '各注油点出油正常'),
                ('紧固模具安装螺栓', '扭矩达到标准值80N·m'),
                ('检查安全光栅', '遮挡触发急停'),
                ('记录保养参数', '填写设备运行参数表'),
            ]
            for i, (content, standard) in enumerate(maint_items):
                m.MaintenanceChecklistItem.objects.create(
                    template=maint_tpl, content=content, standard=standard, sort_order=i,
                )
            maint_tpl.generate_tasks()

        # 创建点检模板（每个车间至少一条产线）
        if not m.InspectionTemplate.objects.exists():
            insp_by_ws = {}
            for code, line in lines.items():
                ws_code = code[:4]  # WS-A, WS-B, WS-C
                if ws_code not in insp_by_ws:
                    insp_by_ws[ws_code] = line
            insp_items = [
                ('检查电源指示灯', '绿灯常亮'),
                ('检查气压表读数', '0.5-0.7MPa'),
                ('检查焊枪电极头磨损', '磨损量≤0.3mm'),
                ('检查冷却水流量', '≥2L/min'),
                ('检查安全门联锁', '开门即停'),
                ('检查烟尘排放口', '通风正常无异味'),
            ]
            for ws_code, line in insp_by_ws.items():
                ws = line.workshop
                equip = line.equipment_set.first() or equipment_list[0]
                insp_tpl = m.InspectionTemplate.objects.create(
                    name=f'{ws.name}日点检',
                    workshop=ws, production_line=line,
                    equipment=equip,
                    start_date=timezone.now().date(),
                    end_date=timezone.now().date() + timedelta(days=30),
                    frequency='daily', execution_time='08:00',
                    assigned_to=line.leader,
                    created_by=users['equip_admin'],
                )
                for i, (content, standard) in enumerate(insp_items):
                    m.InspectionChecklistItem.objects.create(
                        template=insp_tpl, content=content, standard=standard, sort_order=i,
                    )
                insp_tpl.generate_tasks()

        # 创建5S模板（每个车间至少一条产线）
        if not m.FivesTemplate.objects.exists():
            fives_by_ws = {}
            for code, line in lines.items():
                ws_code = code[:4]
                if ws_code not in fives_by_ws:
                    fives_by_ws[ws_code] = line
            fives_items = m.DEFAULT_FIVES_CHECKLIST
            for ws_code, line in fives_by_ws.items():
                ws = line.workshop
                fives_tpl = m.FivesTemplate.objects.create(
                    name=f'{ws.name}每日5S',
                    workshop=ws, production_line=line,
                    start_date=timezone.now().date(),
                    end_date=timezone.now().date() + timedelta(days=30),
                    frequency='daily', execution_time='17:00',
                    assigned_to=line.leader,
                    created_by=users['lean_engineer'],
                )
                for i, (content, standard) in enumerate(fives_items):
                    m.FivesChecklistItem.objects.create(
                        template=fives_tpl, content=content, standard=standard, sort_order=i,
                    )
                fives_tpl.generate_tasks()

        # 创建示例生产任务
        if not m.ProductionTask.objects.exists():
            today = timezone.now().date()
            for d in [today, today - timedelta(days=1), today - timedelta(days=2)]:
                m.ProductionTask.objects.create(
                    date=d, workshop=workshop_a, production_line=lines['WS-A-L1'],
                    product_name='汽车前保险杠', planned_quantity=500,
                    created_by=users['planner'], assigned_to=users['prod_leader']
                )

        # 创建示例维修任务（带联系人）
        if not m.RepairTask.objects.exists():
            today = timezone.now().date()
            m.RepairTask.objects.create(
                date=timezone.now(), workshop=workshop_b, production_line=lines['WS-B-L1'],
                equipment=equipment_list[3],
                fault_description='焊接机器人臂动作异常，焊接点位偏移约3mm，影响焊接质量',
                possible_cause='编码器故障或程序参数丢失',
                contact_name='张工', contact_phone='13800138001',
                created_by=users['group_leader_5'], assigned_to=users['repair_engineer'],
            )
            m.RepairTask.objects.create(
                date=timezone.now() - timedelta(hours=5), workshop=workshop_a,
                production_line=lines['WS-A-L1'], equipment=equipment_list[1],
                fault_description='液压机压力不稳定，保压阶段压力下降明显',
                possible_cause='液压阀卡滞或密封圈老化',
                contact_name='李班长', contact_phone='13900139001',
                created_by=users['prod_leader'], assigned_to=users['repair_engineer'],
            )

        # 创建示例红牌任务
        if not m.RedCardTask.objects.exists():
            m.RedCardTask.objects.create(
                date=timezone.now(), workshop=workshop_c, production_line=lines['WS-C-L2'],
                problem_description='总装线第2线地面有油渍未清理，存在人员滑倒风险',
                created_by=users['lean_engineer'],
            )

        # 创建示例巡线任务（Gemba Walk）
        if not m.GembaWalkTask.objects.exists():
            gamba = m.GembaWalkTask.objects.create(
                title='A车间现场走动管理', workshop=workshop_a,
                production_line=lines['WS-A-L1'],
                route='车间入口 → 冲压线 → 焊接线 → 成品区',
                assigned_to=users['prod_leader'], created_by=users['equip_admin'],
                status='in_progress',
            )
            for idx, (content, standard) in enumerate(m.DEFAULT_GEMBA_CHECKLIST):
                m.GembaChecklistResult.objects.create(
                    task=gamba, content=content, standard=standard, sort_order=idx,
                    result='pass' if idx < 6 else 'pending',
                )
            m.GembaFinding.objects.create(
                task=gamba,
                description='冲压线工具车未定位摆放，占用部分通道',
                severity='medium', assigned_to=users['prod_leader'],
                status='in_progress',
            )

        self.stdout.write(self.style.SUCCESS('演示数据初始化完成！'))
        self.stdout.write('=' * 50)
        self.stdout.write('管理员账号: admin / 123456')
        self.stdout.write('计划员: planner / 123456')
        self.stdout.write('生产班长: prod_leader / 123456')
        self.stdout.write('设备管理员: equip_admin / 123456')
        self.stdout.write('保养工程师: mtn_engineer / 123456')
        self.stdout.write('维修工程师: repair_engineer / 123456')
        self.stdout.write('维修班长: repair_leader / 123456')
        self.stdout.write('精益工程师: lean_engineer / 123456')
        self.stdout.write('组长账号: group_leader_1~12 / 123456')
        self.stdout.write('二号工厂员工: factory2_user / 123456（仅可见二号工厂数据）')
        self.stdout.write('=' * 50)
