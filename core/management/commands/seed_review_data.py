"""为数据复盘页面生成测试数据（维修任务 + 红牌任务）"""
import random
from datetime import datetime, timedelta
from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils import timezone


class Command(BaseCommand):
    help = '生成数据复盘测试数据，覆盖最近8周的维修和红牌记录'

    def handle(self, *args, **options):
        from core import models as m

        today = timezone.now().date()
        # 获取基础数据
        workshops = list(m.Workshop.objects.all())
        lines = list(m.ProductionLine.objects.select_related('workshop').all())
        equipment = {eq.production_line_id: eq for eq in m.Equipment.objects.all().prefetch_related('production_line')}
        equipment_list = list(m.Equipment.objects.all())
        engineers = list(m.User.objects.filter(
            Q(role__name__icontains='工程师') |
            Q(role__name__icontains='维修') |
            Q(role__name__icontains='设备')
        )) or list(m.User.objects.all()[:5])
        lean_users = list(m.User.objects.filter(
            Q(role__name__icontains='精益') | Q(role__name__icontains='lean')
        )) or list(m.User.objects.all()[:3])
        all_users = list(m.User.objects.all()[:5])

        self.stdout.write(f'Workshops: {len(workshops)}, Lines: {len(lines)}, Equipment: {len(equipment_list)}')
        self.stdout.write(f'Engineers: {len(engineers)}, Users: {len(all_users)}')

        # 故障描述池（按种类分组）
        fault_pool = [
            # 机械故障
            '液压机压力不稳定，保压阶段压力下降明显',
            '冲压模具间隙超差，产品出现毛刺',
            '轴承异响，高速运转时振动超标',
            '传动皮带打滑，节拍下降15%',
            '气缸动作迟缓，响应时间超过标准2秒',
            '齿轮啮合异常噪音，需更换齿轮组',
            '导轨磨损严重，定位精度超差0.05mm',
            '联轴器松动导致传动效率下降',
            # 电气故障
            'PLC通讯中断，触摸屏显示离线',
            '伺服驱动器报警E-07，电机过载保护触发',
            '传感器信号丢失，检测不到工件到位',
            '变频器过流保护，无法正常启动',
            '控制柜温度过高报警，散热风扇故障',
            '光电开关灵敏度下降，频繁误检',
            '接线端子松动，间歇性接触不良',
            '继电器触点烧蚀，信号传输不稳定',
            # 焊接故障
            '焊接机器人臂动作异常，焊接点位偏移约3mm',
            '焊枪电极头磨损，焊点强度不达标',
            '焊接电流不稳定，出现虚焊现象',
            '冷却水流量不足，焊枪过热保护',
            '送丝机构卡滞，焊接断弧',
            # 其他
            '传送带跑偏，工件定位不准',
            '安全门联锁失效，无法自动复位',
            '润滑系统油压不足报警',
            '真空吸盘老化，抓取工件时脱落',
        ]

        redcard_pool = [
            '地面有油渍未清理，存在人员滑倒风险',
            '工具未归位，工作台凌乱',
            '消防通道堆放物料，存在安全隐患',
            '电线裸露未做防护，有触电风险',
            '危化品未按规定存放，标签脱落',
            '叉车充电区域积水，电气安全隐患',
            '安全标识褪色严重，无法辨识',
            '废料堆积超过警戒线未及时清运',
            '员工未正确佩戴安全帽',
            '应急照明灯不亮，需更换电池',
            '灭火器过期未更换',
            '设备急停按钮被杂物遮挡',
            '化学品泄漏未设置围堰',
            '配电箱柜门未关闭锁好',
        ]

        # ===== 生成维修任务 (每周10-15条，覆盖8周) =====
        repair_created = 0
        for week_offset in range(7, -1, -1):  # 从7周前到本周
            week_start = today - timedelta(days=today.weekday()) - timedelta(weeks=week_offset)
            week_end = week_start + timedelta(days=6)
            task_count = random.randint(10, 15)
            for _ in range(task_count):
                day_offset = random.randint(0, 6)
                task_date = datetime.combine(
                    week_start + timedelta(days=day_offset),
                    datetime.min.time()
                ) + timedelta(hours=random.randint(7, 18))
                task_date = timezone.make_aware(task_date)

                line = random.choice(lines)
                eq = m.Equipment.objects.filter(production_line=line).first() or random.choice(equipment_list)
                engine = random.choice(engineers) if random.random() > 0.2 else None
                creator = random.choice(all_users) if random.random() > 0.3 else None

                # 状态分布：60% passed/resolved, 40% 其他
                status_roll = random.random()
                if status_roll < 0.55:
                    status = random.choice(['passed', 'resolved'])
                elif status_roll < 0.75:
                    status = random.choice(['accepted', 'repairing', 'in_progress'])
                elif status_roll < 0.85:
                    status = 'pending_acceptance'
                elif status_roll < 0.95:
                    status = 'pending'
                else:
                    status = 'suspended'

                fault_desc = random.choice(fault_pool)

                task = m.RepairTask.objects.create(
                    date=task_date,
                    workshop=line.workshop,
                    production_line=line,
                    equipment=eq,
                    fault_description=fault_desc,
                    possible_cause=random.choice(['部件老化', '操作不当', '外部因素', '设计缺陷', '保养不到位']),
                    contact_name=random.choice(['张工', '李工', '王班长', '赵工', '陈工']),
                    contact_phone=f'138{random.randint(10000000,99999999)}',
                    status=status,
                    assigned_to=engine,
                    created_by=creator,
                    # 已完成的才填评分和耗时
                    total_repair_time=str(random.randint(1800, 28800)) if status in ('passed', 'resolved') else '',
                    service_score=random.randint(3, 5) if status in ('passed', 'resolved') else None,
                )

                # 为已完成的任务创建维修记录
                if status in ('passed', 'resolved') and engine:
                    start_t = task_date - timedelta(hours=random.randint(1, 8))
                    end_t = task_date
                    m.RepairRecord.objects.create(
                        task=task,
                        engineer=engine,
                        start_time=start_t,
                        end_time=end_t,
                        duration=str(int((end_t - start_t).total_seconds())),
                    )
                repair_created += 1

        self.stdout.write(f'创建维修任务: {repair_created} 条')

        # ===== 生成红牌任务 (每周3-6条，覆盖8周) =====
        redcard_created = 0
        for week_offset in range(7, -1, -1):
            week_start = today - timedelta(days=today.weekday()) - timedelta(weeks=week_offset)
            task_count = random.randint(3, 6)
            for _ in range(task_count):
                day_offset = random.randint(0, 6)
                task_date = datetime.combine(
                    week_start + timedelta(days=day_offset),
                    datetime.min.time()
                ) + timedelta(hours=random.randint(8, 17))
                task_date = timezone.make_aware(task_date)

                line = random.choice(lines)
                creator = random.choice(lean_users) if lean_users else random.choice(all_users)

                # 60% resolved, 40% pending/acknowledged
                status = 'resolved' if random.random() < 0.6 else random.choice(['pending', 'acknowledged'])

                task = m.RedCardTask.objects.create(
                    date=task_date,
                    workshop=line.workshop,
                    production_line=line,
                    problem_description=random.choice(redcard_pool),
                    status=status,
                    created_by=creator,
                    estimated_resolution_time=task_date + timedelta(days=random.randint(1, 7)) if status != 'resolved' else None,
                    resolution_detail='已按要求完成整改，现场复查合格' if status == 'resolved' else '',
                    resolved_at=task_date + timedelta(days=random.randint(1, 5)) if status == 'resolved' else None,
                )
                redcard_created += 1

        self.stdout.write(f'创建红牌任务: {redcard_created} 条')

        # 汇总统计
        total_resolved = m.RepairTask.objects.filter(status__in=['passed', 'resolved']).count()
        total_redcard_resolved = m.RedCardTask.objects.filter(status='resolved').count()
        self.stdout.write(self.style.SUCCESS(
            f'测试数据生成完毕！已完成维修任务: {total_resolved} 条，已解决红牌: {total_redcard_resolved} 条'
        ))
        self.stdout.write('覆盖最近8周，每周维修10-15条 + 红牌3-6条')
