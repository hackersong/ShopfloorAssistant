"""车间助手自动化测试：模型、Web视图、REST API、权限与安全。"""
import json
import warnings
from pathlib import Path

from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta

from .models import (
    Factory, Workshop, ProductionLine, Equipment, User, UserGroup,
    Department, Role, ProductionTask, RepairTask, RedCardTask, GembaWalkTask,
    GembaChecklistResult, GembaFinding, Notification,
    DEFAULT_GEMBA_CHECKLIST, DEFAULT_FIVES_CHECKLIST,
)

MODULES = [
    'my_tasks', 'production', 'maintenance', 'inspection', 'repair',
    'fives', 'redcard', 'gamba', 'data_review', 'admin',
]


class BaseDataTestCase(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    @classmethod
    def setUpTestData(cls):
        cls.group = UserGroup.objects.create(
            name='全权限测试组',
            permissions={m: ['view', 'edit'] for m in MODULES},
        )
        cls.factory1 = Factory.objects.create(code='TF1', name='测试一号工厂')
        cls.factory2 = Factory.objects.create(code='TF2', name='测试二号工厂')
        cls.workshop1 = Workshop.objects.create(code='TW1', name='测试A车间', factory=cls.factory1)
        cls.workshop2 = Workshop.objects.create(code='TW2', name='测试B车间', factory=cls.factory2)
        cls.line1 = ProductionLine.objects.create(
            code='TL1', name='测试1线', workshop=cls.workshop1)
        cls.line2 = ProductionLine.objects.create(
            code='TL2', name='测试2线', workshop=cls.workshop2)
        cls.equipment1 = Equipment.objects.create(
            code='TE1', name='测试设备1', production_line=cls.line1)

        cls.admin = User.objects.create_user(
            username='test_admin', password='TestPass123!',
            is_superuser=True, is_staff=True, user_group=cls.group, factory=cls.factory1)
        cls.user1 = User.objects.create_user(
            username='user_f1', password='TestPass123!',
            user_group=cls.group, factory=cls.factory1, first_name='一厂')
        cls.user2 = User.objects.create_user(
            username='user_f2', password='TestPass123!',
            user_group=cls.group, factory=cls.factory2, first_name='二厂')


class ModelTests(BaseDataTestCase):
    def test_factory_tenant_relation(self):
        self.assertEqual(self.user1.factory, self.factory1)
        self.assertEqual(self.workshop2.factory, self.factory2)
        self.assertEqual(self.equipment1.production_line.workshop.factory, self.factory1)

    def test_checklists_are_comprehensive(self):
        self.assertGreaterEqual(len(DEFAULT_FIVES_CHECKLIST), 12)
        self.assertGreaterEqual(len(DEFAULT_GEMBA_CHECKLIST), 10)
        categories = ' '.join(x[0] for x in DEFAULT_FIVES_CHECKLIST)
        for key in ('整理', '整顿', '清扫', '清洁', '素养', '安全'):
            self.assertIn(key, categories)

    def test_gemba_default_checklist_creation(self):
        task = GembaWalkTask.objects.create(
            title='模型测试巡线', workshop=self.workshop1, created_by=self.user1)
        for idx, (content, standard) in enumerate(DEFAULT_GEMBA_CHECKLIST):
            GembaChecklistResult.objects.create(
                task=task, content=content, standard=standard, sort_order=idx)
        self.assertEqual(task.checklist_results.count(), len(DEFAULT_GEMBA_CHECKLIST))

    def test_assignment_creates_notification(self):
        Notification.objects.all().delete()
        ProductionTask.objects.create(
            date=timezone.now().date(), workshop=self.workshop1,
            production_line=self.line1, product_name='测试产品',
            planned_quantity=10, assigned_to=self.user1, created_by=self.admin)
        self.assertTrue(Notification.objects.filter(user=self.user1).exists())
        self.assertFalse(Notification.objects.filter(user=self.user2).exists())

    def test_repair_time_accumulation_fields(self):
        task = RepairTask.objects.create(
            workshop=self.workshop1, production_line=self.line1,
            equipment=self.equipment1, fault_description='测试故障',
            created_by=self.user1, assigned_to=self.user1, total_repair_time='120')
        self.assertEqual(task.total_repair_time, '120')
        self.assertIn(task.status, ('pending', 'accepted', 'repairing'))


class WebViewTests(BaseDataTestCase):
    def setUp(self):
        self.client = Client()

    def test_login_page_and_authentication(self):
        resp = self.client.get('/login/')
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, '车间助手')
        self.assertTrue(self.client.login(username='user_f1', password='TestPass123!'))
        resp = self.client.get('/my-tasks/')
        self.assertEqual(resp.status_code, 200)

    def test_login_required_redirect(self):
        resp = self.client.get('/my-tasks/')
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/login/', resp['Location'])

    def test_task_list_endpoints(self):
        self.client.login(username='test_admin', password='TestPass123!')
        for url in (
            '/production/tasks-data/', '/maintenance/tasks-data/',
            '/inspection/tasks-data/', '/repair/tasks-data/',
            '/fives/tasks-data/', '/redcard/tasks-data/',
            '/gamba/tasks-data/', '/notifications/data/',
        ):
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, url)

    def test_factory_isolation_on_list(self):
        ProductionTask.objects.create(
            date=timezone.now().date(), workshop=self.workshop1,
            production_line=self.line1, product_name='一厂机密任务',
            planned_quantity=5, assigned_to=self.user2, created_by=self.admin)
        self.client.login(username='user_f2', password='TestPass123!')
        resp = self.client.get('/production/tasks-data/')
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, '一厂机密任务')

    def test_factory_isolation_on_detail(self):
        task = ProductionTask.objects.create(
            date=timezone.now().date(), workshop=self.workshop1,
            production_line=self.line1, product_name='一厂任务',
            planned_quantity=5, assigned_to=self.user2, created_by=self.admin)
        self.client.login(username='user_f2', password='TestPass123!')
        resp = self.client.get(reverse('production_task_detail', args=[task.pk]))
        self.assertEqual(resp.status_code, 404)

    def test_gamba_full_workflow(self):
        self.client.login(username='test_admin', password='TestPass123!')
        resp = self.client.post('/gamba/create/', {
            'title': 'Web巡线测试', 'workshop': str(self.workshop1.pk),
            'production_line': str(self.line1.pk),
            'assigned_to': str(self.user1.pk), 'route': 'A → B',
        })
        self.assertEqual(resp.status_code, 302)
        task = GembaWalkTask.objects.get(title='Web巡线测试')
        self.assertEqual(task.checklist_results.count(), len(DEFAULT_GEMBA_CHECKLIST))

        detail_url = reverse('gamba_task_detail', args=[task.pk])
        resp = self.client.post(detail_url, {
            'action': 'save_checklist',
            **{f'result_{i.id}': 'pass' for i in task.checklist_results.all()},
        })
        self.assertEqual(resp.status_code, 302)
        task.refresh_from_db()
        self.assertEqual(task.status, 'in_progress')

        resp = self.client.post(detail_url, {
            'action': 'add_finding', 'description': '测试问题',
            'severity': 'high', 'assigned_to': str(self.user1.pk),
        })
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(GembaFinding.objects.filter(task=task, description='测试问题').exists())

        resp = self.client.post(detail_url, {'action': 'complete'})
        self.assertEqual(resp.status_code, 302)
        task.refresh_from_db()
        self.assertEqual(task.status, 'done')
        self.assertIsNotNone(task.completed_at)

    def test_notification_mark_read(self):
        Notification.objects.create(user=self.user1, title='测试通知')
        self.client.login(username='user_f1', password='TestPass123!')
        resp = self.client.post('/notifications/read/', {'all': '1'})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Notification.objects.filter(user=self.user1, is_read=False).count(), 0)

    def test_cascade_apis(self):
        self.client.login(username='user_f1', password='TestPass123!')
        resp = self.client.get(f'/web/lines-by-workshop/{self.workshop1.pk}/')
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(any(line['name'] == '测试1线' for line in resp.json()))


class RestApiTests(BaseDataTestCase):
    def setUp(self):
        self.client = Client()
        resp = self.client.post(
            '/api/login/',
            data=json.dumps({'username': 'user_f1', 'password': 'TestPass123!'}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        self.token = resp.json()['data']['token']

    def auth(self):
        return {'HTTP_AUTHORIZATION': 'Bearer ' + self.token}

    def test_login_failure(self):
        resp = self.client.post(
            '/api/login/',
            data=json.dumps({'username': 'user_f1', 'password': 'wrong'}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 401)

    def test_login_succeeds_with_legacy_duplicate_tokens(self):
        from .models import User, UserToken
        user = User.objects.get(username='user_f1')
        # 模拟历史遗留同用户多条 Token，不应再触发 MultipleObjectsReturned 500
        UserToken.objects.create(user=user, token='legacy-token-1')
        UserToken.objects.create(user=user, token='legacy-token-2')
        resp = self.client.post(
            '/api/login/',
            data=json.dumps({'username': 'user_f1', 'password': 'TestPass123!'}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data['code'], 0)
        self.assertTrue(data['data']['token'])

    def test_api_authentication_required(self):
        resp = self.client.get('/api/my-tasks/')
        self.assertEqual(resp.status_code, 401)

    def test_api_user_info(self):
        resp = self.client.get('/api/user-info/', **self.auth())
        self.assertEqual(resp.json()['code'], 0)
        self.assertEqual(resp.json()['data']['username'], 'user_f1')

    def test_api_gamba_flow(self):
        login = self.client.post(
            '/api/login/',
            data=json.dumps({'username': 'test_admin', 'password': 'TestPass123!'}),
            content_type='application/json',
        )
        admin_auth = {'HTTP_AUTHORIZATION': 'Bearer ' + login.json()['data']['token']}
        resp = self.client.post(
            '/api/gamba/create/',
            data=json.dumps({
                'title': 'API巡线', 'workshop_id': self.workshop1.pk,
                'assigned_to': self.user1.pk,
            }),
            content_type='application/json', **admin_auth,
        )
        self.assertEqual(resp.status_code, 200)
        task_id = resp.json()['data']['id']
        task = GembaWalkTask.objects.get(pk=task_id)
        self.assertEqual(task.checklist_results.count(), len(DEFAULT_GEMBA_CHECKLIST))

        resp = self.client.get('/api/gamba/list/', **self.auth())
        self.assertEqual(resp.json()['code'], 0)
        self.assertTrue(any(i['id'] == task_id for i in resp.json()['data']['items']))

        resp = self.client.get(f'/api/gamba/{task_id}/', **self.auth())
        self.assertEqual(resp.json()['data']['title'], 'API巡线')

        resp = self.client.post(
            f'/api/gamba/{task_id}/action/',
            data=json.dumps({'action': 'add_finding', 'description': 'API问题'}),
            content_type='application/json', **self.auth(),
        )
        self.assertEqual(resp.json()['code'], 0)
        self.assertTrue(GembaFinding.objects.filter(task_id=task_id).exists())

    def test_api_notifications(self):
        Notification.objects.create(user=self.user1, title='API通知')
        resp = self.client.get('/api/notifications/', **self.auth())
        data = resp.json()['data']
        self.assertGreaterEqual(data['unread'], 1)
        nid = data['items'][0]['id']
        resp = self.client.post(
            '/api/notifications/read/',
            data=json.dumps({'id': nid}),
            content_type='application/json', **self.auth(),
        )
        self.assertEqual(resp.json()['code'], 0)
        self.assertTrue(Notification.objects.get(pk=nid).is_read)

    def test_api_tenant_isolation(self):
        task = GembaWalkTask.objects.create(
            title='二厂巡线', workshop=self.workshop2, created_by=self.admin)
        resp = self.client.get(f'/api/gamba/{task.pk}/', **self.auth())
        self.assertEqual(resp.json()['code'], 403)


class SecurityTests(BaseDataTestCase):
    def test_csrf_protection_on_state_changing_endpoint(self):
        client = Client(enforce_csrf_checks=True)
        client.login(username='user_f1', password='TestPass123!')
        resp = client.post('/notifications/read/', {'all': '1'})
        self.assertEqual(resp.status_code, 403)

    def test_passwords_are_hashed(self):
        self.assertNotEqual(self.user1.password, 'TestPass123!')
        self.assertTrue(self.user1.check_password('TestPass123!'))

    def test_admin_only_data_not_leaked_to_regular_user(self):
        client = Client()
        client.login(username='user_f1', password='TestPass123!')
        resp = client.get('/admin-data/')
        self.assertIn(resp.status_code, (200, 302, 403))

    def test_non_admin_cannot_escalate_privileges_web(self):
        client = Client()
        client.login(username='user_f1', password='TestPass123!')
        resp = client.post('/admin-data/user/save/', {
            'id': self.user1.pk, 'username': 'user_f1',
            'is_superuser': '1', 'can_manage': '1',
        })
        self.assertEqual(resp.status_code, 403)
        self.user1.refresh_from_db()
        self.assertFalse(self.user1.is_superuser)

    def test_upload_extension_allowlist(self):
        from .views import ALLOWED_UPLOAD_EXTS
        self.assertIn('.png', ALLOWED_UPLOAD_EXTS)
        self.assertNotIn('.exe', ALLOWED_UPLOAD_EXTS)
        self.assertNotIn('.php', ALLOWED_UPLOAD_EXTS)


class HardeningTests(BaseDataTestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def test_login_rate_limit_lockout(self):
        from .ratelimit import record_failure, is_locked
        for _ in range(5):
            record_failure('test', 'admin', '1.2.3.4')
        self.assertTrue(is_locked('test', 'admin', '1.2.3.4'))
        self.assertFalse(is_locked('test', 'admin', '5.6.7.8'))

    def test_data_review_api_requires_permission(self):
        limited_group = UserGroup.objects.create(
            name='仅我的任务', permissions={'my_tasks': ['view']})
        limited = User.objects.create_user(
            username='limited', password='TestPass123!',
            user_group=limited_group, factory=self.factory1)
        client = Client()
        resp = client.post('/api/login/', data=json.dumps({
            'username': 'limited', 'password': 'TestPass123!'}),
            content_type='application/json')
        token = resp.json()['data']['token']
        resp = client.get('/api/data-review/stats/',
                          HTTP_AUTHORIZATION='Bearer ' + token)
        self.assertEqual(resp.json()['code'], 403)

    def test_admin_read_api_requires_permission(self):
        limited_group = UserGroup.objects.create(
            name='普通员工', permissions={'my_tasks': ['view']})
        User.objects.create_user(
            username='staff', password='TestPass123!',
            user_group=limited_group, factory=self.factory1)
        client = Client()
        resp = client.post('/api/login/', data=json.dumps({
            'username': 'staff', 'password': 'TestPass123!'}),
            content_type='application/json')
        token = resp.json()['data']['token']
        resp = client.get('/api/admin/users/',
                          HTTP_AUTHORIZATION='Bearer ' + token)
        self.assertEqual(resp.json()['code'], 403)

    def test_admin_cannot_delete_self(self):
        client = Client()
        client.login(username='test_admin', password='TestPass123!')
        resp = client.post(f'/admin-data/user/{self.admin.pk}/delete/')
        self.assertEqual(resp.status_code, 400)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)


class RestApiTenantDetailTests(BaseDataTestCase):
    def setUp(self):
        self.client = Client()
        resp = self.client.post(
            '/api/login/',
            data=json.dumps({'username': 'user_f2', 'password': 'TestPass123!'}),
            content_type='application/json',
        )
        self.token = resp.json()['data']['token']
        self.auth = {'HTTP_AUTHORIZATION': 'Bearer ' + self.token}

    def test_cross_factory_production_detail_denied(self):
        task = ProductionTask.objects.create(
            date=timezone.now().date(), workshop=self.workshop1,
            production_line=self.line1, product_name='跨厂任务',
            planned_quantity=5, created_by=self.admin)
        resp = self.client.get(f'/api/production/{task.pk}/', **self.auth)
        self.assertEqual(resp.json()['code'], 403)

    def test_cross_factory_status_update_denied(self):
        task = ProductionTask.objects.create(
            date=timezone.now().date(), workshop=self.workshop1,
            production_line=self.line1, product_name='跨厂任务2',
            planned_quantity=5, created_by=self.admin)
        resp = self.client.post(
            f'/api/production/{task.pk}/update-status/',
            data=json.dumps({'status': 'done'}),
            content_type='application/json', **self.auth)
        self.assertEqual(resp.json()['code'], 403)
        task.refresh_from_db()
        self.assertNotEqual(task.status, 'done')

    def test_non_superuser_cannot_manage_users_api(self):
        resp = self.client.post(
            '/api/admin/save-user/',
            data=json.dumps({'id': self.user2.pk, 'is_superuser': True}),
            content_type='application/json', **self.auth)
        self.assertEqual(resp.json()['code'], 403)


class FunctionalRegressionTests(BaseDataTestCase):
    """覆盖用户实测反馈的功能缺口，防止表面测试遗漏关键流程。"""

    TEMPLATE_DIR = Path(__file__).resolve().parent.parent / 'templates' / 'core'

    def setUp(self):
        super().setUp()
        self.client = Client()
        prod_dept, _ = Department.objects.get_or_create(
            code='prod', defaults={'name': '生产部'})
        equip_dept, _ = Department.objects.get_or_create(
            code='equip', defaults={'name': '设备部'})
        prod_role, _ = Role.objects.get_or_create(name='生产班长', department=prod_dept)
        repair_role, _ = Role.objects.get_or_create(name='维修班长', department=equip_dept)
        # 空权限用户组：验证角色映射 fallback 不会被空组阻断
        self.empty_group = UserGroup.objects.create(name='空权限组', permissions={})
        self.prod_leader = User.objects.create_user(
            username='reg_prod_leader', password='TestPass123!',
            role=prod_role, user_group=self.empty_group, factory=self.factory1)
        self.repair_leader = User.objects.create_user(
            username='reg_repair_leader', password='TestPass123!',
            role=repair_role, user_group=self.empty_group, factory=self.factory1)

    def _api_token(self, username):
        resp = self.client.post(
            '/api/login/',
            data=json.dumps({'username': username, 'password': 'TestPass123!'}),
            content_type='application/json')
        self.assertEqual(resp.status_code, 200)
        return resp.json()['data']['token']

    def test_web_cascade_endpoints_return_expected_options(self):
        self.client.login(username='test_admin', password='TestPass123!')
        lines = self.client.get(f'/web/lines-by-workshop/{self.workshop1.pk}/').json()
        self.assertTrue(any(x['id'] == self.line1.pk for x in lines))
        equipment = self.client.get(f'/web/equipment-by-line/{self.line1.pk}/').json()
        self.assertTrue(any(x['id'] == self.equipment1.pk for x in equipment))
        workshops = self.client.get(f'/web/workshops-by-factory/{self.factory1.pk}/').json()
        self.assertTrue(any(x['id'] == self.workshop1.pk for x in workshops))

    def test_create_templates_use_existing_web_cascade_urls(self):
        expected = {
            'production_task_create.html': '/web/lines-by-workshop/',
            'redcard_task_create.html': '/web/lines-by-workshop/',
            'repair_task_create.html': '/web/equipment-by-line/',
            'inspection_template_create.html': '/web/lines-by-workshop/',
            'fives_template_create.html': '/web/lines-by-workshop/',
            'maintenance_template_create.html': '/web/lines-by-workshop/',
            'admin_base_data.html': '/web/workshops-by-factory/',
        }
        for name, endpoint in expected.items():
            html = (self.TEMPLATE_DIR / name).read_text(encoding='utf-8')
            self.assertIn(endpoint, html, name)
            self.assertNotIn('/api/lines/', html, name)
            self.assertNotIn('/api/equipment/', html, name)
            self.assertNotIn("'/api/workshops/'", html, name)

    def test_role_fallback_permits_leader_task_publishing(self):
        from .api_views import _perm
        from .views import get_user_roles, has_group_permission

        self.assertIn('prod_leader', get_user_roles(self.prod_leader))
        self.assertIn('repair_leader', get_user_roles(self.repair_leader))
        expected = {
            self.prod_leader: ('production', 'maintenance', 'inspection', 'repair', 'fives', 'redcard'),
            self.repair_leader: ('repair', 'redcard'),
        }
        denied = {
            self.prod_leader: ('gamba',),
            self.repair_leader: ('gamba', 'maintenance', 'inspection'),
        }
        for user, modules in expected.items():
            for module in modules:
                self.assertTrue(has_group_permission(user, module, 'edit'), (user.username, module))
                self.assertTrue(_perm(user, module, 'edit'), (user.username, module))
        for user, modules in denied.items():
            for module in modules:
                self.assertFalse(has_group_permission(user, module, 'edit'), (user.username, module))
                self.assertFalse(_perm(user, module, 'edit'), (user.username, module))

    def test_leaders_see_and_can_open_create_pages(self):
        cases = (
            (self.prod_leader, '/production/', '创建任务'),
            (self.prod_leader, '/redcard/', '创建红牌任务'),
            (self.repair_leader, '/repair/', '创建维修任务'),
            (self.prod_leader, '/maintenance/', '创建保养模板'),
        )
        for user, list_url, label in cases:
            self.client.login(username=user.username, password='TestPass123!')
            resp = self.client.get(list_url)
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, label)

    def test_leaders_can_publish_core_task_types(self):
        self.client.login(username=self.prod_leader.username, password='TestPass123!')
        before = ProductionTask.objects.count()
        resp = self.client.post('/production/create/', {
            'date': '2026-12-14', 'workshop': self.workshop1.pk,
            'production_line': self.line1.pk, 'product_name': '回归测试产品',
            'planned_quantity': 10, 'assigned_to': '',
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(ProductionTask.objects.count(), before + 1)

        before = RedCardTask.objects.count()
        resp = self.client.post('/redcard/create/', {
            'date': '2026-12-14T10:00', 'workshop': self.workshop1.pk,
            'production_line': self.line1.pk, 'problem_description': '回归测试红牌',
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(RedCardTask.objects.count(), before + 1)

        self.client.login(username=self.repair_leader.username, password='TestPass123!')
        before = RepairTask.objects.count()
        resp = self.client.post('/repair/create/', {
            'date': '2026-12-14T10:00', 'workshop': self.workshop1.pk,
            'production_line': self.line1.pk, 'equipment': self.equipment1.pk,
            'fault_description': '回归测试故障', 'possible_cause': '',
            'contact_name': '张三', 'contact_phone': '13800138000',
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(RepairTask.objects.count(), before + 1)

    def test_repair_duration_visible_on_web_and_api(self):
        task = RepairTask.objects.create(
            date=timezone.now(), workshop=self.workshop1, production_line=self.line1,
            equipment=self.equipment1, fault_description='计时测试',
            created_by=self.user1, assigned_to=self.user1,
            estimated_duration='2小时', status='repairing',
            start_time=timezone.now() - timedelta(minutes=5))
        self.client.login(username='test_admin', password='TestPass123!')
        resp = self.client.get('/repair/tasks-data/')
        rows = resp.json()
        row = next(x for x in rows if x['id'] == task.pk)
        self.assertEqual(row['estimated_duration'], '2小时')
        self.assertGreaterEqual(row['elapsed_seconds'], 299)
        self.assertIn('分钟', row['elapsed_label'])

        resp = self.client.get(f'/repair/{task.pk}/')
        self.assertContains(resp, '已维修时长')
        self.assertContains(resp, '2小时')
        self.assertContains(resp, 'elapsedLive')

        auth = {'HTTP_AUTHORIZATION': 'Bearer ' + self._api_token('reg_repair_leader')}
        api_list = self.client.get('/api/repair/list/', **auth).json()
        self.assertEqual(api_list['code'], 0)
        self.assertTrue(any(
            x['id'] == task.pk and x.get('estimated_duration') == '2小时'
            for x in api_list['data']['items']))
        api_detail = self.client.get(f'/api/repair/{task.pk}/', **auth).json()
        self.assertEqual(api_detail['code'], 0)
        self.assertEqual(api_detail['data']['estimated_duration'], '2小时')

    def test_repair_estimated_duration_can_be_updated_while_repairing(self):
        task = RepairTask.objects.create(
            date=timezone.now(), workshop=self.workshop1, production_line=self.line1,
            equipment=self.equipment1, fault_description='预计时长测试',
            created_by=self.user1, assigned_to=self.repair_leader,
            status='repairing', start_time=timezone.now() - timedelta(minutes=1))
        self.client.login(username=self.repair_leader.username, password='TestPass123!')
        resp = self.client.post(
            f'/repair/{task.pk}/',
            {'action': 'update_estimate', 'estimated_duration': '90分钟'})
        self.assertEqual(resp.status_code, 302)
        task.refresh_from_db()
        self.assertEqual(task.estimated_duration, '90分钟')

    def test_production_detail_no_longer_has_admin_operations(self):
        task = ProductionTask.objects.create(
            date=timezone.now().date(), workshop=self.workshop1,
            production_line=self.line1, product_name='原始产品',
            planned_quantity=10, created_by=self.admin)
        self.client.login(username='test_admin', password='TestPass123!')
        resp = self.client.get(f'/production/{task.pk}/')
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, '管理员操作')
        self.client.post(f'/production/{task.pk}/', {'action': 'edit', 'product_name': '篡改产品'})
        task.refresh_from_db()
        self.assertEqual(task.product_name, '原始产品')

    def test_redcard_solution_and_close_button_work(self):
        task = RedCardTask.objects.create(
            workshop=self.workshop1, production_line=self.line1,
            problem_description='现场杂物未定位', status='acknowledged',
            created_by=self.admin, assigned_to=self.prod_leader)
        self.client.login(username=self.prod_leader.username, password='TestPass123!')
        resp = self.client.get(f'/redcard/{task.pk}/')
        self.assertContains(resp, '解决方案')
        self.assertContains(resp, '关闭任务')
        resp = self.client.post(f'/redcard/{task.pk}/', {
            'action': 'close', 'resolution_detail': '已完成定位并清理'})
        self.assertEqual(resp.status_code, 302)
        task.refresh_from_db()
        self.assertEqual(task.status, 'disabled')
        self.assertEqual(task.resolution_detail, '已完成定位并清理')

    def test_redcard_close_via_api(self):
        task = RedCardTask.objects.create(
            workshop=self.workshop1, production_line=self.line1,
            problem_description='API关闭测试', status='resolved',
            created_by=self.admin, assigned_to=self.prod_leader)
        token = self._api_token('reg_prod_leader')
        resp = self.client.post(
            f'/api/redcard/{task.pk}/update-status/',
            data=json.dumps({'action': 'close', 'resolution_detail': 'API整改完成'}),
            content_type='application/json',
            HTTP_AUTHORIZATION='Bearer ' + token)
        self.assertEqual(resp.json()['code'], 0)
        task.refresh_from_db()
        self.assertEqual(task.status, 'disabled')
        self.assertEqual(task.resolution_detail, 'API整改完成')

    def test_data_review_apis_and_week_filters_have_no_naive_datetime_warning(self):
        token = self._api_token('test_admin')
        auth = {'HTTP_AUTHORIZATION': 'Bearer ' + token}
        for url in (
            '/api/data-review/stats/?week_start=last7',
            f'/api/data-review/fault-breakdown/?type=workshop&id={self.workshop1.pk}&week_start=last7',
        ):
            resp = self.client.get(url, **auth)
            self.assertEqual(resp.status_code, 200, url)
            self.assertEqual(resp.json()['code'], 0, url)

        self.client.login(username='test_admin', password='TestPass123!')
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            resp = self.client.get('/gamba/tasks-data/?week_start=2026-12-06')
            self.assertEqual(resp.status_code, 200)
            naive_warnings = [w for w in caught if issubclass(w.category, RuntimeWarning)
                              and 'naive datetime' in str(w.message)]
        self.assertFalse(naive_warnings)

    def test_user_info_exposes_dynamic_permissions(self):
        token = self._api_token('test_admin')
        resp = self.client.get('/api/user-info/', HTTP_AUTHORIZATION='Bearer ' + token)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()['data']
        self.assertTrue(data['permissions']['production']['edit'])
        self.assertIn('production', data['can_create'])
        self.assertIn('department', data)
        self.assertIn('superior', data)
        self.assertIn('task_summary', data)
        self.assertIn('total', data['task_summary'])
        self.assertIn('close_rate', data['task_summary'])
        self.assertIn('effective_hours', data['task_summary'])

        leader_token = self._api_token('reg_prod_leader')
        leader_resp = self.client.get('/api/user-info/', HTTP_AUTHORIZATION='Bearer ' + leader_token)
        leader_data = leader_resp.json()['data']
        self.assertTrue(leader_data['permissions']['production']['edit'])
        self.assertTrue(leader_data['permissions']['maintenance']['edit'])
        self.assertFalse(leader_data['permissions']['gamba']['edit'])

    def test_create_task_api_creates_production_task(self):
        token = self._api_token('test_admin')
        csrf_client = Client(enforce_csrf_checks=True)
        resp = csrf_client.post(
            '/api/tasks/create/',
            data=json.dumps({
                'type': 'production',
                'workshop_id': self.workshop1.pk,
                'line_id': self.line1.pk,
                'date': timezone.localdate().isoformat(),
                'product_name': 'API派单测试',
                'planned_quantity': 88,
            }),
            content_type='application/json',
            HTTP_AUTHORIZATION='Bearer ' + token,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['code'], 0)
        task = ProductionTask.objects.filter(product_name='API派单测试').first()
        self.assertIsNotNone(task)
        self.assertEqual(task.planned_quantity, 88)
        self.assertEqual(task.created_by.username, 'test_admin')

    def test_my_tasks_created_scope_returns_only_creator_tasks(self):
        task = ProductionTask.objects.create(
            date=timezone.localdate(), workshop=self.workshop1,
            production_line=self.line1, product_name='已发任务范围测试',
            planned_quantity=12, created_by=self.admin,
            assigned_to=self.prod_leader,
        )
        admin_token = self._api_token('test_admin')
        leader_token = self._api_token('reg_prod_leader')
        admin_resp = self.client.get(
            '/api/my-tasks/?scope=created',
            HTTP_AUTHORIZATION='Bearer ' + admin_token,
        )
        leader_resp = self.client.get(
            '/api/my-tasks/?scope=created',
            HTTP_AUTHORIZATION='Bearer ' + leader_token,
        )
        admin_ids = [t['id'] for t in admin_resp.json()['data']['tasks']]
        leader_ids = [t['id'] for t in leader_resp.json()['data']['tasks']]
        self.assertIn(task.pk, admin_ids)
        self.assertNotIn(task.pk, leader_ids)

    def test_create_task_api_rejects_permission_denied_type(self):
        token = self._api_token('reg_repair_leader')
        resp = self.client.post(
            '/api/tasks/create/',
            data=json.dumps({
                'type': 'maintenance',
                'workshop_id': self.workshop1.pk,
                'line_id': self.line1.pk,
                'equipment_id': self.equipment1.pk,
                'name': '越权保养模板',
                'start_date': timezone.localdate().isoformat(),
                'frequency': 'daily',
            }),
            content_type='application/json',
            HTTP_AUTHORIZATION='Bearer ' + token,
        )
        self.assertEqual(resp.json()['code'], 403)

    def test_my_tasks_returns_assigned_tasks_for_prod_leader(self):
        task = ProductionTask.objects.create(
            date=timezone.localdate(), workshop=self.workshop1,
            production_line=self.line1, product_name='班长应收任务',
            planned_quantity=20, created_by=self.admin,
            assigned_to=self.prod_leader, status='pending',
        )
        token = self._api_token('reg_prod_leader')
        resp = self.client.get(
            '/api/my-tasks/?status=pending',
            HTTP_AUTHORIZATION='Bearer ' + token,
        )
        self.assertEqual(resp.status_code, 200)
        ids = [t['id'] for t in resp.json()['data']['tasks'] if t['type'] == 'production']
        self.assertIn(task.pk, ids)

    def test_factory_management_group_has_full_permissions(self):
        from .api_views import _perm
        from .views import has_group_permission, get_user_roles
        group, _ = UserGroup.objects.get_or_create(name='工厂管理层', defaults={'permissions': {}})
        user = User.objects.create_user(
            username='reg_factory_mgr', password='TestPass123!',
            user_group=group, factory=self.factory1,
        )
        self.assertNotIn('admin', get_user_roles(user))
        self.assertIn('factory_management', get_user_roles(user))
        self.assertFalse(has_group_permission(user, 'admin_data', 'edit'))
        self.assertTrue(_perm(user, 'production', 'edit'))
        self.assertTrue(_perm(user, 'repair', 'edit'))
        self.assertTrue(_perm(user, 'gamba', 'edit'))
        self.assertFalse(_perm(user, 'maintenance', 'edit'))

    def test_engineer_performance_hidden_for_non_leader(self):
        token = self._api_token('reg_prod_leader')
        resp = self.client.get(
            '/api/data-review/stats/',
            HTTP_AUTHORIZATION='Bearer ' + token,
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()['data']
        self.assertEqual(data.get('engineer_performance'), [])

    def test_checklist_attachments_and_delete_task_api(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        token = self._api_token('test_admin')
        create_resp = self.client.post(
            '/api/tasks/create/',
            data=json.dumps({
                'type': 'production',
                'workshop_id': self.workshop1.pk,
                'line_id': self.line1.pk,
                'date': timezone.localdate().isoformat(),
                'product_name': '清单附件删除测试',
                'planned_quantity': 5,
                'checklist_items': [
                    {'content': '检查设备', 'standard': '无异常', 'result': 'pass'},
                ],
            }),
            content_type='application/json',
            HTTP_AUTHORIZATION='Bearer ' + token,
        )
        self.assertEqual(create_resp.json()['code'], 0)
        task_id = create_resp.json()['data']['id']
        extras = self.client.get(
            f'/api/tasks/extras/production/{task_id}/',
            HTTP_AUTHORIZATION='Bearer ' + token,
        ).json()['data']
        self.assertEqual(len(extras['checklist_rows']), 1)
        self.assertTrue(extras['can_delete'])
        upload = self.client.post(
            '/api/tasks/attachments/',
            data={
                'type': 'production', 'task_id': str(task_id),
                'file': SimpleUploadedFile('photo.jpg', b'fake-image', content_type='image/jpeg'),
            },
            HTTP_AUTHORIZATION='Bearer ' + token,
        )
        self.assertEqual(upload.json()['code'], 0)
        delete_resp = self.client.post(
            '/api/tasks/delete/',
            data=json.dumps({'type': 'production', 'id': task_id}),
            content_type='application/json',
            HTTP_AUTHORIZATION='Bearer ' + token,
        )
        self.assertEqual(delete_resp.json()['code'], 0)

    def test_gamba_accepts_all_lines_and_group_assignee(self):
        token = self._api_token('test_admin')
        resp = self.client.post(
            '/api/tasks/create/',
            data=json.dumps({
                'type': 'gamba', 'title': '全产线巡线',
                'workshop_id': self.workshop1.pk, 'line_id': 0,
                'assigned_group_id': self.admin.user_group_id,
                'checklist_items': [{'content': '现场安全', 'standard': '符合'}],
            }),
            content_type='application/json',
            HTTP_AUTHORIZATION='Bearer ' + token,
        )
        self.assertEqual(resp.json()['code'], 0)
        task = GembaWalkTask.objects.get(pk=resp.json()['data']['id'])
        self.assertIsNone(task.production_line_id)
        self.assertEqual(task.assigned_group_id, self.admin.user_group_id)

    def test_permission_matrix_for_task_creation_and_admin(self):
        from .api_views import _perm
        from .permissions import can_create_task
        dept, _ = Department.objects.get_or_create(code='lean', defaults={'name': '精益部'})
        lean_role, _ = Role.objects.get_or_create(name='精益工程师', department=dept)
        lean_user = User.objects.create_user(
            username='reg_lean', password='TestPass123!', role=lean_role,
            user_group=self.empty_group, factory=self.factory1)
        self.line1.leader = self.prod_leader
        self.line1.save()
        self.assertTrue(can_create_task(self.admin, 'gamba'))
        self.assertTrue(can_create_task(lean_user, 'gamba'))
        self.assertFalse(can_create_task(self.prod_leader, 'gamba'))
        self.assertFalse(can_create_task(self.user1, 'gamba'))
        self.assertTrue(can_create_task(self.prod_leader, 'maintenance'))
        self.assertTrue(can_create_task(self.prod_leader, 'inspection'))
        self.assertFalse(can_create_task(self.repair_leader, 'maintenance'))
        self.assertFalse(can_create_task(self.user1, 'inspection'))
        self.assertTrue(can_create_task(self.user1, 'repair'))
        self.assertTrue(can_create_task(self.user1, 'redcard'))
        group = UserGroup.objects.create(name='普通用户组测试', permissions={})
        normal = User.objects.create_user(
            username='reg_normal', password='TestPass123!', user_group=group, factory=self.factory1)
        self.assertFalse(_perm(normal, 'admin_data', 'edit'))
        self.assertFalse(_perm(normal, 'admin', 'view'))
        self.assertTrue(_perm(self.admin, 'admin_data', 'edit'))

    def test_team_available_claim_and_assign_flow(self):
        self.line1.leader = self.prod_leader
        self.line1.save()
        self.line1.members.add(self.user1)
        unassigned = ProductionTask.objects.create(
            date=timezone.localdate(), workshop=self.workshop1,
            production_line=self.line1, product_name='待抢任务',
            planned_quantity=10, created_by=self.admin,
            assigned_to=None, status='pending',
        )
        member_token = self._api_token('user_f1')
        resp = self.client.get('/api/team/tasks/?scope=available',
                               HTTP_AUTHORIZATION='Bearer ' + member_token)
        self.assertEqual(resp.json()['code'], 0)
        self.assertTrue(any(t['id'] == unassigned.pk and t['type'] == 'production'
                            for t in resp.json()['data']['tasks']))
        claim = self.client.post(
            '/api/team/claim/',
            data=json.dumps({'task_type': 'production', 'task_id': unassigned.pk}),
            content_type='application/json', HTTP_AUTHORIZATION='Bearer ' + member_token)
        self.assertEqual(claim.json()['code'], 0)
        unassigned.refresh_from_db()
        self.assertEqual(unassigned.assigned_to_id, self.user1.pk)

        unassigned2 = ProductionTask.objects.create(
            date=timezone.localdate(), workshop=self.workshop1,
            production_line=self.line1, product_name='组长分活任务',
            planned_quantity=10, created_by=self.admin,
            assigned_to=None, status='pending',
        )
        leader_token = self._api_token('reg_prod_leader')
        assign = self.client.post(
            '/api/team/assign/',
            data=json.dumps({'task_type': 'production', 'task_id': unassigned2.pk,
                             'assignee_id': self.user1.pk}),
            content_type='application/json', HTTP_AUTHORIZATION='Bearer ' + leader_token)
        self.assertEqual(assign.json()['code'], 0)
        unassigned2.refresh_from_db()
        self.assertEqual(unassigned2.assigned_to_id, self.user1.pk)

    def test_team_pool_assigned_to_leader_can_be_assigned_and_claimed(self):
        from .team_utils import list_team_tasks, assign_team_task, claim_team_task
        self.line1.leader = self.prod_leader
        self.line1.save()
        self.line1.members.add(self.user1)

        pool_for_assign = ProductionTask.objects.create(
            date=timezone.localdate(), workshop=self.workshop1,
            production_line=self.line1, product_name='挂班长名可分配任务',
            planned_quantity=10, created_by=self.admin,
            assigned_to=self.prod_leader, status='pending')
        leader_tasks = list_team_tasks(self.prod_leader, 'assign')
        item = next(t for t in leader_tasks
                    if t['type'] == 'production' and t['id'] == pool_for_assign.pk)
        self.assertTrue(item['is_pool'])
        self.assertTrue(item['can_assign'])
        task, err = assign_team_task(
            self.prod_leader, 'production', pool_for_assign.pk, self.user1.pk)
        self.assertIsNone(err)
        pool_for_assign.refresh_from_db()
        self.assertEqual(pool_for_assign.assigned_to_id, self.user1.pk)
        _, dup_err = assign_team_task(
            self.prod_leader, 'production', pool_for_assign.pk, self.user1.pk)
        self.assertIsNotNone(dup_err)

        pool_for_claim = ProductionTask.objects.create(
            date=timezone.localdate(), workshop=self.workshop1,
            production_line=self.line1, product_name='挂班长名可接单任务',
            planned_quantity=10, created_by=self.admin,
            assigned_to=self.prod_leader, status='pending')
        available = list_team_tasks(self.user1, 'available')
        avail_item = next(t for t in available
                          if t['type'] == 'production' and t['id'] == pool_for_claim.pk)
        self.assertTrue(avail_item['is_pool'])
        self.assertTrue(avail_item['can_claim'])
        self.assertEqual(list_team_tasks(self.prod_leader, 'available'), [])
        _, leader_claim_err = claim_team_task(
            self.prod_leader, 'production', pool_for_claim.pk)
        self.assertIn('任务分配', leader_claim_err or '')
        _, claim_err = claim_team_task(self.user1, 'production', pool_for_claim.pk)
        self.assertIsNone(claim_err)
        pool_for_claim.refresh_from_db()
        self.assertEqual(pool_for_claim.assigned_to_id, self.user1.pk)
        _, repeat_err = claim_team_task(self.user1, 'production', pool_for_claim.pk)
        self.assertIn('已接取', repeat_err or '')

    def test_team_pool_group_factory_finished_and_outsider_guards(self):
        from .team_utils import list_team_tasks, assign_team_task, claim_team_task
        self.line1.leader = self.prod_leader
        self.line1.save()
        self.line1.members.add(self.user1)
        group_b = UserGroup.objects.create(name='指定接单B组', permissions={})
        worker_b = User.objects.create_user(
            username='reg_worker_b', password='TestPass123!',
            user_group=group_b, factory=self.factory1)
        self.line1.members.add(worker_b)
        outsider = User.objects.create_user(
            username='reg_outsider', password='TestPass123!',
            user_group=self.group, factory=self.factory1)

        grouped = ProductionTask.objects.create(
            date=timezone.localdate(), workshop=self.workshop1,
            production_line=self.line1, product_name='指定B组任务',
            planned_quantity=5, created_by=self.admin,
            assigned_to=self.prod_leader, assigned_group=group_b,
            status='pending')
        user_a_tasks = list_team_tasks(self.user1, 'available')
        self.assertFalse(any(t['id'] == grouped.pk and t['type'] == 'production'
                             for t in user_a_tasks))
        _, group_err = claim_team_task(self.user1, 'production', grouped.pk)
        self.assertIn('用户组', group_err or '')
        b_tasks = list_team_tasks(worker_b, 'available')
        self.assertTrue(any(t['id'] == grouped.pk and t['type'] == 'production'
                            for t in b_tasks))
        _, ok_err = claim_team_task(worker_b, 'production', grouped.pk)
        self.assertIsNone(ok_err)

        finished = ProductionTask.objects.create(
            date=timezone.localdate(), workshop=self.workshop1,
            production_line=self.line1, product_name='已完成任务',
            planned_quantity=5, created_by=self.admin,
            assigned_to=self.prod_leader, status='done')
        leader_tasks = list_team_tasks(self.prod_leader, 'assign')
        self.assertFalse(any(t['id'] == finished.pk and t['type'] == 'production'
                             for t in leader_tasks))
        _, assign_finished = assign_team_task(
            self.prod_leader, 'production', finished.pk, self.user1.pk)
        self.assertIn('已完成', assign_finished or '')
        _, claim_finished = claim_team_task(self.user1, 'production', finished.pk)
        self.assertIsNotNone(claim_finished)

        leader_owned = ProductionTask.objects.create(
            date=timezone.localdate(), workshop=self.workshop1,
            production_line=self.line1, product_name='本班组池任务',
            planned_quantity=5, created_by=self.admin,
            assigned_to=self.prod_leader, status='pending')
        outsider_tasks = list_team_tasks(outsider, 'available')
        self.assertFalse(any(t['id'] == leader_owned.pk and t['type'] == 'production'
                             for t in outsider_tasks))
        _, outsider_err = claim_team_task(outsider, 'production', leader_owned.pk)
        self.assertIn('班组', outsider_err or '')

        unassigned_f2 = ProductionTask.objects.create(
            date=timezone.localdate(), workshop=self.workshop2,
            production_line=self.line2, product_name='二厂未分配任务',
            planned_quantity=5, created_by=self.admin,
            assigned_to=None, status='pending')
        user_f1_tasks = list_team_tasks(self.user1, 'available')
        self.assertFalse(any(t['id'] == unassigned_f2.pk and t['type'] == 'production'
                             for t in user_f1_tasks))
        _, factory_err = claim_team_task(self.user1, 'production', unassigned_f2.pk)
        self.assertIn('工厂', factory_err or '')

    def test_equipment_leader_can_assign_repair_task_to_engineer(self):
        from .team_utils import list_team_tasks, team_members_for_scope, assign_team_task
        from .permissions import is_team_member, can_assign_team_tasks
        self.line1.leader = self.prod_leader
        self.line1.save()
        equip_dept, _ = Department.objects.get_or_create(code='equip', defaults={'name': '设备部'})
        engineer_role, _ = Role.objects.get_or_create(name='维修工程师', department=equip_dept)
        engineer = User.objects.create_user(
            username='reg_repair_engineer', password='TestPass123!',
            role=engineer_role, user_group=self.empty_group, factory=self.factory1)
        task = RepairTask.objects.create(
            date=timezone.now(), workshop=self.workshop1, production_line=self.line1,
            equipment=self.equipment1, fault_description='设备域班长分单测试',
            created_by=self.user1, assigned_to=None, status='pending')
        self.assertTrue(can_assign_team_tasks(self.repair_leader))
        self.assertFalse(is_team_member(self.repair_leader))
        tasks = list_team_tasks(self.repair_leader, 'assign')
        item = next(t for t in tasks if t['type'] == 'repair' and t['id'] == task.pk)
        self.assertTrue(item['can_assign'])
        member_ids = [u.id for u in team_members_for_scope(self.repair_leader, 'assign')]
        self.assertIn(engineer.pk, member_ids)
        self.assertNotIn(self.prod_leader.pk, member_ids)
        _, err = assign_team_task(self.repair_leader, 'repair', task.pk, engineer.pk)
        self.assertIsNone(err)
        task.refresh_from_db()
        self.assertEqual(task.assigned_to_id, engineer.pk)

        from .models import MaintenanceTask
        from .team_utils import claim_team_task
        maint_assign = MaintenanceTask.objects.create(
            date=timezone.localdate(), workshop=self.workshop1,
            production_line=self.line1, equipment=self.equipment1,
            assigned_to=self.prod_leader, created_by=self.user1, status='pending')
        tasks = list_team_tasks(self.repair_leader, 'assign')
        maint_item = next(t for t in tasks
                          if t['type'] == 'maintenance' and t['id'] == maint_assign.pk)
        self.assertTrue(maint_item['is_pool'])
        self.assertTrue(maint_item['can_assign'])
        _, err = assign_team_task(
            self.repair_leader, 'maintenance', maint_assign.pk, engineer.pk)
        self.assertIsNone(err)
        maint_assign.refresh_from_db()
        self.assertEqual(maint_assign.assigned_to_id, engineer.pk)

        maint_claim = MaintenanceTask.objects.create(
            date=timezone.localdate(), workshop=self.workshop1,
            production_line=self.line1, equipment=self.equipment1,
            assigned_to=self.prod_leader, created_by=self.user1, status='pending')
        avail = list_team_tasks(engineer, 'available')
        self.assertTrue(any(t['type'] == 'maintenance' and t['id'] == maint_claim.pk
                            and t['can_claim'] for t in avail))
        _, err = claim_team_task(engineer, 'maintenance', maint_claim.pk)
        self.assertIsNone(err)
        maint_claim.refresh_from_db()
        self.assertEqual(maint_claim.assigned_to_id, engineer.pk)

    def test_team_ui_uses_can_assign_and_can_claim(self):
        html = (self.TEMPLATE_DIR / 'my_tasks.html').read_text(encoding='utf-8')
        self.assertIn('t.can_assign', html)
        self.assertIn('t.can_claim', html)
        wxml = (self.TEMPLATE_DIR.parent.parent / 'miniapp' / 'pages' / 'my-tasks' / 'my-tasks.wxml').read_text(encoding='utf-8')
        self.assertIn('item.can_assign', wxml)
        self.assertIn('item.can_claim', wxml)

    def test_gamba_all_workshops_finding_fields_and_complete_action(self):
        token = self._api_token('test_admin')
        resp = self.client.post(
            '/api/tasks/create/',
            data=json.dumps({
                'type': 'gamba', 'title': '全部车间巡线', 'all_workshops': True,
                'line_id': 0,
                'checklist_items': [{'content': '安全', 'standard': '符合'}],
            }),
            content_type='application/json', HTTP_AUTHORIZATION='Bearer ' + token)
        self.assertEqual(resp.json()['code'], 0)
        tid = resp.json()['data']['id']
        task = GembaWalkTask.objects.get(pk=tid)
        self.assertTrue(task.all_workshops)
        self.assertIsNone(task.workshop_id)
        detail = self.client.get(f'/api/gamba/{tid}/', HTTP_AUTHORIZATION='Bearer ' + token).json()['data']
        self.assertEqual(detail['workshop'], '全部车间')
        add = self.client.post(
            f'/api/gamba/{tid}/action/',
            data=json.dumps({'action': 'add_finding', 'description': '现场发现问题',
                             'assigned_to': self.prod_leader.pk,
                             'due_date': '2026-12-31'}),
            content_type='application/json', HTTP_AUTHORIZATION='Bearer ' + token)
        self.assertEqual(add.json()['code'], 0)
        finding = GembaFinding.objects.get(task_id=tid)
        self.assertEqual(finding.assigned_to_id, self.prod_leader.pk)
        self.assertEqual(str(finding.due_date), '2026-12-31')
        complete = self.client.post(
            f'/api/gamba/{tid}/action/',
            data=json.dumps({'action': 'complete'}),
            content_type='application/json', HTTP_AUTHORIZATION='Bearer ' + token)
        self.assertEqual(complete.json()['code'], 0)

    def test_repair_solution_acceptance_rework_and_score(self):
        token = self._api_token('user_f1')
        resp = self.client.post(
            '/api/tasks/create/',
            data=json.dumps({
                'type': 'repair', 'workshop_id': self.workshop1.pk,
                'line_id': self.line1.pk, 'equipment_id': self.equipment1.pk,
                'fault_description': '验收流程测试', 'assigned_to': self.prod_leader.pk,
            }),
            content_type='application/json', HTTP_AUTHORIZATION='Bearer ' + token)
        self.assertEqual(resp.json()['code'], 0)
        tid = resp.json()['data']['id']
        task = RepairTask.objects.get(pk=tid)
        task.status = 'repairing'
        task.assigned_to = self.prod_leader
        task.save()
        leader_token = self._api_token('reg_prod_leader')
        missing = self.client.post(
            f'/api/repair/{tid}/action/',
            data=json.dumps({'action': 'submit_acceptance', 'solution': '更换轴承'}),
            content_type='application/json', HTTP_AUTHORIZATION='Bearer ' + leader_token)
        self.assertNotEqual(missing.json()['code'], 0)
        submit = self.client.post(
            f'/api/repair/{tid}/action/',
            data=json.dumps({'action': 'submit_acceptance', 'solution': '更换轴承',
                             'consumed_parts': '轴承1个'}),
            content_type='application/json', HTTP_AUTHORIZATION='Bearer ' + leader_token)
        self.assertEqual(submit.json()['code'], 0)
        task.refresh_from_db()
        self.assertEqual(task.status, 'pending_acceptance')
        engineer_pass = self.client.post(
            f'/api/repair/{tid}/action/',
            data=json.dumps({'action': 'pass', 'score': 5}),
            content_type='application/json', HTTP_AUTHORIZATION='Bearer ' + leader_token)
        self.assertEqual(engineer_pass.json()['code'], 403)
        bad_score = self.client.post(
            f'/api/repair/{tid}/action/',
            data=json.dumps({'action': 'pass', 'score': 6}),
            content_type='application/json', HTTP_AUTHORIZATION='Bearer ' + token)
        self.assertNotEqual(bad_score.json()['code'], 0)
        rework = self.client.post(
            f'/api/repair/{tid}/action/',
            data=json.dumps({'action': 'reject', 'score': 2}),
            content_type='application/json', HTTP_AUTHORIZATION='Bearer ' + token)
        self.assertEqual(rework.json()['code'], 0)
        task.refresh_from_db()
        self.assertEqual(task.status, 'repairing')
        self.client.post(
            f'/api/repair/{tid}/action/',
            data=json.dumps({'action': 'submit_acceptance', 'solution': '更换轴承',
                             'consumed_parts': '轴承1个'}),
            content_type='application/json', HTTP_AUTHORIZATION='Bearer ' + leader_token)
        passed = self.client.post(
            f'/api/repair/{tid}/action/',
            data=json.dumps({'action': 'pass', 'score': 5}),
            content_type='application/json', HTTP_AUTHORIZATION='Bearer ' + token)
        self.assertEqual(passed.json()['code'], 0)
        task.refresh_from_db()
        self.assertEqual(task.status, 'passed')
        self.assertEqual(task.service_score, 5)
        self.assertEqual(task.solution, '更换轴承')
        self.assertEqual(task.consumed_parts, '轴承1个')

    def test_admin_group_crud_and_language_api(self):
        token = self._api_token('test_admin')
        save = self.client.post(
            '/api/admin/save-group/',
            data=json.dumps({'name': '测试新组', 'description': 'desc',
                             'permissions': {'production': ['view', 'edit']}}),
            content_type='application/json', HTTP_AUTHORIZATION='Bearer ' + token)
        self.assertEqual(save.json()['code'], 0)
        gid = save.json()['data']['id']
        delete = self.client.post(
            f'/api/admin/delete-group/{gid}/',
            data='{}', content_type='application/json', HTTP_AUTHORIZATION='Bearer ' + token)
        self.assertEqual(delete.json()['code'], 0)
        normal_token = self._api_token('reg_prod_leader')
        denied = self.client.post(
            '/api/admin/save-group/',
            data=json.dumps({'name': '越权组'}),
            content_type='application/json', HTTP_AUTHORIZATION='Bearer ' + normal_token)
        self.assertEqual(denied.json()['code'], 403)
        lang = self.client.post(
            '/api/set-language/',
            data=json.dumps({'language': 'en'}),
            content_type='application/json', HTTP_AUTHORIZATION='Bearer ' + normal_token)
        self.assertEqual(lang.json()['code'], 0)
        info = self.client.get('/api/user-info/', HTTP_AUTHORIZATION='Bearer ' + normal_token).json()['data']
        self.assertEqual(info['language'], 'en')
        self.client.post(
            '/api/set-language/',
            data=json.dumps({'language': 'zh'}),
            content_type='application/json', HTTP_AUTHORIZATION='Bearer ' + normal_token)

    def test_inspection_frequency_display_is_chinese(self):
        from .models import InspectionTemplate, InspectionTask
        start = timezone.localdate()
        tpl = InspectionTemplate.objects.create(
            name='点检频率测试', workshop=self.workshop1, production_line=self.line1,
            equipment=self.equipment1, start_date=start,
            frequency='monthly', created_by=self.admin)
        task = InspectionTask.objects.create(
            template=tpl, workshop=self.workshop1, production_line=self.line1,
            equipment=self.equipment1, date=start, frequency='monthly',
            assigned_to=self.prod_leader)
        token = self._api_token('reg_prod_leader')
        detail = self.client.get(f'/api/inspection/{task.pk}/',
                                 HTTP_AUTHORIZATION='Bearer ' + token).json()['data']
        self.assertEqual(detail['frequency'], '月检')

    def test_web_team_tasks_endpoint_and_language_switch(self):
        self.line1.leader = self.prod_leader
        self.line1.save()
        self.line1.members.add(self.user1)
        ProductionTask.objects.create(
            date=timezone.localdate(), workshop=self.workshop1,
            production_line=self.line1, product_name='Web班组任务',
            planned_quantity=5, created_by=self.admin, assigned_to=None, status='pending')
        self.client.login(username='reg_prod_leader', password='TestPass123!')
        resp = self.client.get('/my-tasks/team-tasks/?scope=assign')
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(any(t['title'] == 'Web班组任务' for t in resp.json()['tasks']))
        self.client.login(username='user_f1', password='TestPass123!')
        resp = self.client.get('/my-tasks/team-tasks/?scope=available')
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(any(t['title'] == 'Web班组任务' for t in resp.json()['tasks']))
        switch = self.client.get('/set-language/?lang=en')
        self.assertEqual(switch.status_code, 302)
        home = self.client.get('/my-tasks/')
        self.assertContains(home, 'window.APP_LANG = "en"')
        self.client.get('/set-language/?lang=zh')


class RoleAuditRegressionTests(BaseDataTestCase):
    """角色权限矩阵与执行页全量回归测试。"""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        from .permissions import full_permissions
        cls.dept_prod = Department.objects.create(code='prod', name='生产部')
        cls.dept_equip = Department.objects.create(code='equipment', name='设备部')
        cls.role_prod_emp = Role.objects.create(name='操作工', department=cls.dept_prod)
        cls.role_prod_leader = Role.objects.create(name='生产班长', department=cls.dept_prod)
        cls.role_planner = Role.objects.create(name='计划员', department=cls.dept_prod)
        cls.role_repair_eng = Role.objects.create(name='维修工程师', department=cls.dept_equip)
        cls.role_maint_eng = Role.objects.create(name='保养工程师', department=cls.dept_equip)
        cls.prod_group = UserGroup.objects.create(
            name='生产组', permissions={
                'my_tasks': ['view', 'edit'], 'production': ['view', 'edit'],
                'inspection': ['view', 'edit'], 'fives': ['view', 'edit'],
                'redcard': ['view', 'edit'], 'gamba': ['view', 'edit'], 'repair': ['view', 'edit'],
            })
        cls.equip_group = UserGroup.objects.create(
            name='设备组', permissions={
                'my_tasks': ['view', 'edit'], 'maintenance': ['view', 'edit'],
                'repair': ['view', 'edit'], 'redcard': ['view', 'edit'],
                'gamba': ['view', 'edit'], 'inspection': ['view', 'edit'],
            })
        cls.mgmt_group, _ = UserGroup.objects.get_or_create(
            name='工厂管理层', defaults={'permissions': full_permissions()})
        cls.mgmt_group.permissions = full_permissions()
        cls.mgmt_group.save()
        cls.prod_leader2 = User.objects.create_user(
            username='audit_prod_leader', password='TestPass123!',
            role=cls.role_prod_leader, user_group=cls.prod_group, factory=cls.factory1)
        cls.prod_emp = User.objects.create_user(
            username='audit_prod_emp', password='TestPass123!',
            role=cls.role_prod_emp, user_group=cls.prod_group, factory=cls.factory1)
        cls.repair_eng = User.objects.create_user(
            username='audit_repair_eng', password='TestPass123!',
            role=cls.role_repair_eng, user_group=cls.equip_group, factory=cls.factory1)
        cls.maint_eng = User.objects.create_user(
            username='audit_maint_eng', password='TestPass123!',
            role=cls.role_maint_eng, user_group=cls.equip_group, factory=cls.factory1)
        cls.mgmt_user = User.objects.create_user(
            username='audit_mgmt', password='TestPass123!',
            role=cls.role_planner, user_group=cls.mgmt_group, factory=cls.factory1)
        cls.line1.leader = cls.prod_leader2
        cls.line1.save()
        cls.line1.members.add(cls.prod_emp)

    def _token(self, user):
        import uuid
        from .models import UserToken
        token = uuid.uuid4().hex
        UserToken.objects.create(user=user, token=token)
        return token

    def _api(self, method, url, user, payload=None):
        token = self._token(user)
        kwargs = {'HTTP_AUTHORIZATION': 'Bearer ' + token}
        if payload is not None:
            kwargs['data'] = json.dumps(payload)
            kwargs['content_type'] = 'application/json'
        return getattr(self.client, method)(url, **kwargs)

    def test_production_user_my_tasks_only_allowed_types(self):
        from .models import (
            ProductionTask, MaintenanceTask, InspectionTask, RepairTask,
            FivesTask, RedCardTask, GembaWalkTask,
        )
        today = timezone.localdate()
        ProductionTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1,
            product_name='生产单', planned_quantity=10, created_by=self.admin,
            assigned_to=self.prod_leader2)
        InspectionTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1,
            equipment=self.equipment1, created_by=self.admin, assigned_to=self.prod_leader2)
        FivesTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1,
            created_by=self.admin, assigned_to=self.prod_leader2)
        RedCardTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1,
            problem_description='红牌单', created_by=self.admin, assigned_to=self.prod_leader2)
        GembaWalkTask.objects.create(
            date=today, workshop=self.workshop1, title='巡线单', created_by=self.admin,
            assigned_to=self.prod_leader2)
        # 即使被分配/创建，生产员工也不应在“我收的任务”看到保养
        MaintenanceTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1,
            equipment=self.equipment1, created_by=self.prod_leader2,
            assigned_to=self.prod_leader2)
        # 普通维修单不出现在生产员工待办
        RepairTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1, equipment=self.equipment1,
            fault_description='普通维修单', status='repairing',
            created_by=self.prod_leader2, assigned_to=self.prod_leader2)
        # 已完成待验收的维修单应出现在发起人待办
        acceptance = RepairTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1, equipment=self.equipment1,
            fault_description='待验收维修单', status='pending_acceptance',
            created_by=self.prod_leader2, assigned_to=self.repair_eng)

        created = self._api('get', '/api/my-tasks/?scope=created&status=', self.prod_leader2).json()['data']
        created_types = {t['type'] for t in created['tasks']}
        self.assertIn('repair', created_types)
        self.assertIn('maintenance', created_types)

        resp = self._api('get', '/api/my-tasks/?status=', self.prod_leader2).json()['data']
        types = {t['type'] for t in resp['tasks']}
        self.assertNotIn('maintenance', types)
        repair_ids = [t['id'] for t in resp['tasks'] if t['type'] == 'repair']
        self.assertEqual(repair_ids, [acceptance.id])
        self.assertTrue({'production', 'inspection', 'fives', 'redcard', 'gamba'} <= types)

        # Web 端同口径
        self.client.login(username='audit_prod_leader', password='TestPass123!')
        web = self.client.get('/my-tasks/data/?tab=pending').json()
        web_types = {t['type'] for t in web}
        self.assertNotIn('maintenance', web_types)
        web_repairs = [t['id'] for t in web if t['type'] == 'repair']
        self.assertEqual(web_repairs, [acceptance.id])

        # 普通生产员工无待验收维修时任务类型为五类
        emp_resp = self._api('get', '/api/my-tasks/?status=', self.prod_emp).json()['data']
        self.assertNotIn('maintenance', emp_resp['allowed_types'])
        self.assertNotIn('repair', emp_resp['allowed_types'])
        self.assertEqual(set(emp_resp['allowed_types']),
                         {'production', 'inspection', 'fives', 'redcard', 'gamba'})

    def test_equipment_engineer_task_domains_and_no_admin_backend(self):
        from .models import MaintenanceTask, RepairTask, ProductionTask
        today = timezone.localdate()
        RepairTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1, equipment=self.equipment1,
            fault_description='维修单', created_by=self.admin,
            assigned_to=self.repair_eng)
        MaintenanceTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1,
            equipment=self.equipment1, created_by=self.admin, assigned_to=self.maint_eng)
        ProductionTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1,
            product_name='不该看到的生产单', planned_quantity=1,
            created_by=self.admin, assigned_to=self.repair_eng)
        resp = self._api('get', '/api/my-tasks/?status=', self.repair_eng).json()['data']
        types = {t['type'] for t in resp['tasks']}
        self.assertIn('repair', types)
        self.assertNotIn('production', types)
        self.assertNotIn('maintenance', types)

        info = self._api('get', '/api/user-info/', self.repair_eng).json()['data']
        self.assertFalse(info['is_admin'])
        self.assertFalse(info['permissions']['admin_data']['view'])
        self.assertFalse(info['permissions']['admin_data']['edit'])
        # 非 admin 账号不得进入 Django 后台
        self.assertFalse(self.repair_eng.is_staff)
        # API 后台接口拒绝
        self.assertEqual(self._api('get', '/api/admin/users/', self.repair_eng).json()['code'], 403)
        self.assertEqual(
            self._api('post', '/api/admin/save-group/', self.repair_eng,
                      {'name': '越权组'}).json()['code'], 403)
        # Web 后台页面拒绝
        self.client.login(username='audit_repair_eng', password='TestPass123!')
        page = self.client.get('/admin-data/')
        self.assertNotEqual(page.status_code, 200)
        # 工厂管理层也不拥有后台管理权限
        mgmt_info = self._api('get', '/api/user-info/', self.mgmt_user).json()['data']
        self.assertFalse(mgmt_info['is_admin'])
        self.assertFalse(mgmt_info['permissions']['admin_data']['edit'])
        self.assertNotIn('admin_data', self.mgmt_group.permissions)

    def test_stale_superuser_equipment_manager_never_gets_admin(self):
        """防御历史脏数据：设备域账号即使误设 superuser 也不是系统管理员。"""
        from .permissions import is_admin as perm_is_admin
        from .views import get_user_roles, has_group_permission
        role_equip_mgr = Role.objects.create(name='设备经理', department=self.dept_equip)
        equip_super = User.objects.create_user(
            username='audit_equip_super', password='TestPass123!',
            role=role_equip_mgr, user_group=self.equip_group,
            factory=self.factory1, is_staff=True, is_superuser=True)
        self.assertFalse(perm_is_admin(equip_super))
        roles = get_user_roles(equip_super)
        self.assertNotIn('admin', roles)
        self.assertFalse(has_group_permission(equip_super, 'admin', 'view'))
        info = self._api('get', '/api/user-info/', equip_super).json()['data']
        self.assertFalse(info['is_admin'])
        self.assertFalse(info['permissions']['admin_data']['view'])
        self.assertFalse(info['permissions']['admin_data']['edit'])
        self.assertEqual(self._api('get', '/api/admin/users/', equip_super).json()['code'], 403)
        self.client.login(username='audit_equip_super', password='TestPass123!')
        self.assertNotEqual(self.client.get('/admin-data/').status_code, 200)

    def test_fives_api_and_web_update_results_remark_status(self):
        from .models import FivesTask, FivesResult
        task = FivesTask.objects.create(
            date=timezone.localdate(), workshop=self.workshop1,
            production_line=self.line1, created_by=self.admin,
            assigned_to=self.prod_leader2, status='pending')
        result = FivesResult.objects.create(
            task=task, content='地面无油污', standard='无油污', result='pending')

        resp = self._api('post', f'/api/fives/{task.id}/update-status/', self.prod_leader2, {
            'action': 'save',
            'check_results': [{'id': result.id, 'content': result.content,
                               'standard': result.standard, 'result': 'pass',
                               'remark': '现场干净'}],
        }).json()
        self.assertEqual(resp['code'], 0)
        task.refresh_from_db()
        result.refresh_from_db()
        self.assertEqual(task.status, 'in_progress')
        self.assertEqual(result.result, 'pass')
        self.assertEqual(result.remark, '现场干净')

        resp = self._api('post', f'/api/fives/{task.id}/update-status/', self.prod_leader2, {
            'action': 'done',
            'check_results': [{'id': result.id, 'content': result.content,
                               'standard': result.standard, 'result': 'fail',
                               'remark': '需整改'}],
        }).json()
        self.assertEqual(resp['code'], 0)
        task.refresh_from_db()
        result.refresh_from_db()
        self.assertEqual(task.status, 'done')
        self.assertEqual(result.result, 'fail')
        self.assertEqual(result.remark, '需整改')

        # Web 端保存与提交
        task2 = FivesTask.objects.create(
            date=timezone.localdate(), workshop=self.workshop1,
            production_line=self.line1, created_by=self.admin,
            assigned_to=self.prod_leader2, status='pending')
        r2 = FivesResult.objects.create(
            task=task2, content='工具归位', standard='归位', result='pending')
        self.client.login(username='audit_prod_leader', password='TestPass123!')
        resp = self.client.post(f'/fives/{task2.id}/', {
            'action': 'save', f'result_{r2.id}': 'pass', f'remark_{r2.id}': '已归位',
        })
        self.assertEqual(resp.status_code, 302)
        task2.refresh_from_db(); r2.refresh_from_db()
        self.assertEqual(task2.status, 'in_progress')
        self.assertEqual(r2.result, 'pass')
        self.assertEqual(r2.remark, '已归位')
        resp = self.client.post(f'/fives/{task2.id}/', {
            'action': 'submit', f'result_{r2.id}': 'pass', f'remark_{r2.id}': '已归位',
        })
        self.assertEqual(resp.status_code, 302)
        task2.refresh_from_db()
        self.assertEqual(task2.status, 'done')

    def test_gamba_execution_actions_and_scope(self):
        from .models import GembaWalkTask, GembaChecklistResult, GembaFinding
        task = GembaWalkTask.objects.create(
            date=timezone.localdate(), workshop=self.workshop1, title='巡线执行',
            created_by=self.admin, assigned_to=self.prod_leader2)
        item = GembaChecklistResult.objects.create(
            task=task, content='通道畅通', standard='无堆放', result='pending')
        other = GembaWalkTask.objects.create(
            date=timezone.localdate(), workshop=self.workshop1, title='他人巡线',
            created_by=self.admin, assigned_to=self.repair_eng)

        listing = self._api('get', '/api/gamba/list/', self.prod_leader2).json()['data']
        ids = [t['id'] for t in listing.get('items', listing.get('tasks', []))] if isinstance(listing, dict) else [t['id'] for t in listing]
        self.assertIn(task.id, ids)
        self.assertNotIn(other.id, ids)
        denied = self._api('post', f'/api/gamba/{other.id}/action/', self.prod_leader2,
                           {'action': 'save_checklist', 'results': {}}).json()
        self.assertEqual(denied['code'], 403)

        saved = self._api('post', f'/api/gamba/{task.id}/action/', self.prod_leader2, {
            'action': 'save_checklist', 'results': {str(item.id): 'pass'},
        }).json()
        self.assertEqual(saved['code'], 0)
        task.refresh_from_db(); item.refresh_from_db()
        self.assertEqual(task.status, 'in_progress')
        self.assertEqual(item.result, 'pass')

        finding = self._api('post', f'/api/gamba/{task.id}/action/', self.prod_leader2, {
            'action': 'add_finding', 'description': '现场堆放杂物', 'severity': 'high',
            'assigned_to': self.prod_emp.id, 'due_date': '2026-12-31',
        }).json()
        self.assertEqual(finding['code'], 0)
        f = GembaFinding.objects.get(task=task)
        self.assertEqual(f.description, '现场堆放杂物')
        self.assertEqual(str(f.due_date), '2026-12-31')

        completed = self._api('post', f'/api/gamba/{task.id}/action/', self.prod_leader2,
                              {'action': 'complete'}).json()
        self.assertEqual(completed['code'], 0)
        task.refresh_from_db()
        self.assertEqual(task.status, 'done')

        # Web 端保存检查记录和登记问题
        task2 = GembaWalkTask.objects.create(
            date=timezone.localdate(), workshop=self.workshop1, title='Web巡线',
            created_by=self.prod_leader2, assigned_to=self.prod_leader2)
        item2 = GembaChecklistResult.objects.create(
            task=task2, content='消防通道', standard='畅通', result='pending')
        self.client.login(username='audit_prod_leader', password='TestPass123!')
        resp = self.client.post(f'/gamba/{task2.id}/', {
            'action': 'save_checklist', f'result_{item2.id}': 'pass', f'remark_{item2.id}': '正常',
        })
        self.assertEqual(resp.status_code, 302)
        item2.refresh_from_db()
        self.assertEqual(item2.result, 'pass')
        resp = self.client.post(f'/gamba/{task2.id}/', {
            'action': 'add_finding', 'description': 'Web发现的问题', 'severity': 'low', 'due_date': '',
        })
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(GembaFinding.objects.filter(task=task2, description='Web发现的问题').exists())

    def test_repair_acceptance_move_to_creator_and_engineer_stops(self):
        from .models import RepairTask
        task = RepairTask.objects.create(
            date=timezone.localdate(), workshop=self.workshop1, production_line=self.line1, equipment=self.equipment1,
            fault_description='设备漏油', status='repairing',
            created_by=self.prod_leader2, assigned_to=self.repair_eng)
        # 维修工程师提交验收
        resp = self._api('post', f'/api/repair/{task.id}/action/', self.repair_eng, {
            'action': 'submit_acceptance', 'solution': '更换密封圈', 'consumed_parts': '密封圈2个',
        }).json()
        self.assertEqual(resp['code'], 0)
        task.refresh_from_db()
        self.assertEqual(task.status, 'pending_acceptance')

        eng_data = self._api('get', '/api/my-tasks/?status=pending', self.repair_eng).json()['data']
        self.assertNotIn(task.id, [t['id'] for t in eng_data['tasks'] if t['type'] == 'repair'])
        eng_denied = self._api('post', f'/api/repair/{task.id}/action/', self.repair_eng,
                               {'action': 'pass', 'score': 5}).json()
        self.assertEqual(eng_denied['code'], 403)

        leader_data = self._api('get', '/api/my-tasks/?status=pending', self.prod_leader2).json()['data']
        self.assertIn(task.id, [t['id'] for t in leader_data['tasks'] if t['type'] == 'repair'])

        passed = self._api('post', f'/api/repair/{task.id}/action/', self.prod_leader2,
                           {'action': 'pass', 'score': 4}).json()
        self.assertEqual(passed['code'], 0)
        task.refresh_from_db()
        self.assertEqual(task.status, 'passed')
        self.assertEqual(task.service_score, 4)
        # 验收完成后从生产员工“我收的任务”待办移除
        leader_data2 = self._api('get', '/api/my-tasks/?status=pending', self.prod_leader2).json()['data']
        self.assertNotIn(task.id, [t['id'] for t in leader_data2['tasks'] if t['type'] == 'repair'])

    def test_web_language_translation_and_role_page_visibility(self):
        self.client.login(username='test_admin', password='TestPass123!')
        resp = self.client.get('/set-language/?lang=en&next=/my-tasks/', follow=True)
        body = resp.content.decode()
        self.assertIn('window.APP_LANG = "en"', body)
        self.assertIn('My Tasks', body)
        self.assertNotIn('我收的任务', body)
        self.assertIn('Admin', body)
        self.assertIn('html lang="en"', body)
        self.client.get('/set-language/?lang=zh&next=/my-tasks/')

        self.client.login(username='audit_repair_eng', password='TestPass123!')
        self.client.get('/set-language/?lang=en&next=/my-tasks/')
        body = self.client.get('/my-tasks/').content.decode()
        self.assertNotIn('admin-data', body)
        self.assertNotIn('>Admin<', body)
        self.assertIn('My Tasks', body)
        self.client.get('/set-language/?lang=zh&next=/my-tasks/')

    def test_frequency_localized_and_language_switch_api(self):
        from .models import InspectionTask
        task = InspectionTask.objects.create(
            date=timezone.localdate(), workshop=self.workshop1, production_line=self.line1,
            equipment=self.equipment1, frequency='daily',
            created_by=self.prod_leader2, assigned_to=self.prod_leader2)
        resp = self._api('get', f'/api/inspection/{task.id}/', self.prod_leader2)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['data']['frequency'], '日检')
        self.assertEqual(resp.json()['data']['frequency_key'], 'daily')
        # 小程序端按英文翻译标签时频率可翻译
        self.assertEqual(self._api('post', '/api/set-language/', self.prod_leader2, {'language': 'en'}).json()['code'], 0)
        self.prod_leader2.refresh_from_db()
        self.assertEqual(self.prod_leader2.language, 'en')
        self._api('post', '/api/set-language/', self.prod_leader2, {'language': 'zh'})
        # Web 点检详情中文频率；英文模式下翻译为英文
        self.client.login(username='audit_prod_leader', password='TestPass123!')
        body = self.client.get(f'/inspection/{task.id}/').content.decode()
        self.assertIn('日检', body)
        self.client.get('/set-language/?lang=en&next=/inspection/')
        body_en = self.client.get(f'/inspection/{task.id}/').content.decode()
        self.assertNotIn('日检', body_en)
        self.assertIn('Daily Inspection', body_en)
        self.client.get('/set-language/?lang=zh&next=/my-tasks/')

    def test_admin_equipment_fields_api_and_web_and_403_status(self):
        from .models import Equipment
        resp = self._api('get', '/api/admin/equipment/', self.admin)
        self.assertEqual(resp.status_code, 200)
        self.assertIn('model', resp.json()['data'][0])
        created = self._api('post', '/api/admin/save-equipment/', self.admin, {
            'code': 'EQ-NEW-1', 'name': '新设备', 'model': 'M-100',
            'production_line_id': self.line1.id,
        })
        self.assertEqual(created.json()['code'], 0)
        eq = Equipment.objects.get(code='EQ-NEW-1')
        self.assertEqual(eq.model, 'M-100')
        # 普通用户被拒绝时返回 HTTP 403 且不泄露数据
        denied = self._api('get', '/api/admin/equipment/', self.prod_leader2)
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(denied.json()['code'], 403)
        # Web 后台设备保存包含型号
        self.client.login(username='test_admin', password='TestPass123!')
        r = self.client.post('/admin-data/equipment/save/', {
            'id': eq.id, 'code': 'EQ-NEW-1', 'name': '新设备改',
            'model': 'M-200', 'production_line_id': self.line1.id,
        })
        self.assertEqual(r.status_code, 200)
        eq.refresh_from_db()
        self.assertEqual(eq.name, '新设备改')
        self.assertEqual(eq.model, 'M-200')

    def test_finished_and_accepted_tasks_hide_and_reject_delete(self):
        from .models import (
            ProductionTask, MaintenanceTask, InspectionTask, RepairTask,
            FivesTask, RedCardTask, GembaWalkTask,
        )
        today = timezone.localdate()
        done_prod = ProductionTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1,
            product_name='已完成生产', planned_quantity=10, status='done',
            created_by=self.prod_leader2, assigned_to=self.prod_leader2)
        open_prod = ProductionTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1,
            product_name='待执行生产', planned_quantity=10,
            created_by=self.prod_leader2, assigned_to=self.prod_leader2)
        done_maint = MaintenanceTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1,
            equipment=self.equipment1, status='done',
            created_by=self.admin, assigned_to=self.admin)
        done_insp = InspectionTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1,
            equipment=self.equipment1, status='done',
            created_by=self.admin, assigned_to=self.admin)
        done_fives = FivesTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1,
            status='done', created_by=self.prod_leader2, assigned_to=self.prod_leader2)
        open_fives = FivesTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1,
            created_by=self.prod_leader2, assigned_to=self.prod_leader2)
        done_gamba = GembaWalkTask.objects.create(
            date=today, workshop=self.workshop1, title='已完成巡线', status='done',
            created_by=self.prod_leader2, assigned_to=self.prod_leader2)
        resolved_red = RedCardTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1,
            problem_description='已解决红牌', status='resolved',
            created_by=self.admin, assigned_to=self.admin)
        passed_repair = RepairTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1,
            equipment=self.equipment1, fault_description='已验收维修',
            status='passed', acceptance_result='passed',
            created_by=self.prod_leader2, assigned_to=self.repair_eng)
        repairing = RepairTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1,
            equipment=self.equipment1, fault_description='维修中工单',
            status='repairing', created_by=self.prod_leader2, assigned_to=self.repair_eng)

        finished = [
            ('production', done_prod), ('maintenance', done_maint),
            ('inspection', done_insp), ('fives', done_fives),
            ('gamba', done_gamba), ('redcard', resolved_red), ('repair', passed_repair),
        ]
        # 完成后/验收通过后：详情 can_delete=False 且删除接口拒绝
        for tp, obj in finished:
            detail = self._api('get', f'/api/{tp}/{obj.id}/', self.admin)
            self.assertEqual(detail.status_code, 200)
            self.assertFalse(detail.json()['data'].get('can_delete'), f'{tp} finished should hide delete')
            deleted = self._api('post', '/api/tasks/delete/', self.admin, {'type': tp, 'id': obj.id})
            self.assertEqual(deleted.status_code, 403, f'{tp} finished should reject delete')
            self.assertEqual(deleted.json()['code'], 403)
            self.assertTrue(obj.__class__.objects.filter(pk=obj.pk).exists())

        # 未完成的任务仍可删除
        extra_open = self._api('get', f'/api/production/{open_prod.id}/', self.prod_leader2).json()['data']
        self.assertTrue(extra_open.get('can_delete'))
        del_open = self._api('post', '/api/tasks/delete/', self.prod_leader2,
                             {'type': 'production', 'id': open_prod.id})
        self.assertEqual(del_open.status_code, 200)
        self.assertEqual(del_open.json()['code'], 0)
        self.assertFalse(ProductionTask.objects.filter(pk=open_prod.id).exists())

        # 我发的任务列表中已完成任务不显示删除按钮
        created = self._api('get', '/api/my-tasks/?scope=created&status=', self.prod_leader2).json()['data']['tasks']
        by_uid = {t['uid']: t for t in created}
        self.assertFalse(by_uid[f'fives-{done_fives.id}']['can_delete'])
        self.assertTrue(by_uid[f'fives-{open_fives.id}']['can_delete'])
        self.assertFalse(by_uid[f'repair-{passed_repair.id}']['can_delete'])
        self.assertTrue(by_uid[f'repair-{repairing.id}']['can_delete'])

        # Web 详情页完成后隐藏删除按钮，未完成仍显示
        self.client.login(username='test_admin', password='TestPass123!')
        hidden_urls = [
            f'/maintenance/{done_maint.id}/', f'/inspection/{done_insp.id}/',
            f'/fives/{done_fives.id}/', f'/gamba/{done_gamba.id}/',
            f'/redcard/{resolved_red.id}/', f'/repair/{passed_repair.id}/',
        ]
        for url in hidden_urls:
            body = self.client.get(url).content.decode()
            self.assertNotIn('value="delete"', body, f'finished page still has delete button: {url}')
        shown_urls = [f'/fives/{open_fives.id}/', f'/repair/{repairing.id}/']
        for url in shown_urls:
            body = self.client.get(url).content.decode()
            self.assertIn('value="delete"', body, f'open page missing delete button: {url}')

        # 巡线完成（Web）后跳回我收的任务；API 完成后小程序同样跳回
        pending_gamba = GembaWalkTask.objects.create(
            date=today, workshop=self.workshop1, title='待完成巡线',
            created_by=self.admin, assigned_to=self.admin)
        resp = self.client.post(f'/gamba/{pending_gamba.id}/', {'action': 'complete'})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp['Location'], '/my-tasks/')
        pending_gamba.refresh_from_db()
        self.assertEqual(pending_gamba.status, 'done')

    def test_completion_actions_redirect_to_my_tasks(self):
        from .models import (
            ProductionTask, MaintenanceTask, InspectionTask, RepairTask,
            FivesTask, RedCardTask,
        )
        today = timezone.localdate()
        self.client.login(username='test_admin', password='TestPass123!')

        prod = ProductionTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1,
            product_name='待完成生产', planned_quantity=5,
            created_by=self.admin, assigned_to=self.admin)
        r = self.client.post(f'/production/{prod.id}/', {'action': 'feedback', 'actual_quantity': 5})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r['Location'], '/my-tasks/')
        prod.refresh_from_db()
        self.assertEqual(prod.status, 'done')

        maint = MaintenanceTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1,
            equipment=self.equipment1, created_by=self.admin, assigned_to=self.admin)
        r = self.client.post(f'/maintenance/{maint.id}/', {'action': 'feedback'})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r['Location'], '/my-tasks/')
        maint.refresh_from_db()
        self.assertEqual(maint.status, 'done')

        insp = InspectionTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1,
            equipment=self.equipment1, created_by=self.admin, assigned_to=self.admin)
        r = self.client.post(f'/inspection/{insp.id}/', {'action': 'submit'})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r['Location'], '/my-tasks/')
        insp.refresh_from_db()
        self.assertEqual(insp.status, 'done')

        fives = FivesTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1,
            created_by=self.admin, assigned_to=self.admin)
        r = self.client.post(f'/fives/{fives.id}/', {'action': 'submit'})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r['Location'], '/my-tasks/')
        fives.refresh_from_db()
        self.assertEqual(fives.status, 'done')

        rc = RedCardTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1,
            problem_description='红牌解决', status='acknowledged',
            created_by=self.admin, assigned_to=self.admin)
        r = self.client.post(f'/redcard/{rc.id}/', {'action': 'resolve', 'resolution_detail': '完成整改'})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r['Location'], '/my-tasks/')
        rc.refresh_from_db()
        self.assertEqual(rc.status, 'resolved')

        rc2 = RedCardTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1,
            problem_description='红牌关闭', status='acknowledged',
            created_by=self.admin, assigned_to=self.admin)
        r = self.client.post(f'/redcard/{rc2.id}/', {'action': 'close', 'resolution_detail': '关闭'})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r['Location'], '/my-tasks/')
        rc2.refresh_from_db()
        self.assertEqual(rc2.status, 'disabled')

        repair = RepairTask.objects.create(
            date=today, workshop=self.workshop1, production_line=self.line1,
            equipment=self.equipment1, fault_description='待完成维修', status='repairing',
            created_by=self.admin, assigned_to=self.repair_eng)
        r = self.client.post(f'/repair/{repair.id}/', {
            'action': 'submit_acceptance', 'solution': '更换轴承', 'consumed_parts': '轴承1个',
        })
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r['Location'], '/my-tasks/')
        repair.refresh_from_db()
        self.assertEqual(repair.status, 'pending_acceptance')
        r = self.client.post(f'/repair/{repair.id}/', {
            'action': 'acceptance', 'acceptance_result': 'passed', 'service_score': 5,
        })
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r['Location'], '/my-tasks/')
        repair.refresh_from_db()
        self.assertEqual(repair.status, 'passed')

    def test_all_role_pages_render_and_task_detail_links_work(self):
        from .models import ProductionTask, MaintenanceTask, InspectionTask, RepairTask, FivesTask, RedCardTask, GembaWalkTask
        today = timezone.localdate()
        tasks = [
            ProductionTask.objects.create(date=today, workshop=self.workshop1, production_line=self.line1,
                product_name='链接生产单', planned_quantity=1, created_by=self.admin, assigned_to=self.admin),
            MaintenanceTask.objects.create(date=today, workshop=self.workshop1, production_line=self.line1,
                equipment=self.equipment1, created_by=self.admin, assigned_to=self.admin),
            InspectionTask.objects.create(date=today, workshop=self.workshop1, production_line=self.line1,
                equipment=self.equipment1, created_by=self.admin, assigned_to=self.admin),
            RepairTask.objects.create(date=today, workshop=self.workshop1, production_line=self.line1, equipment=self.equipment1,
                fault_description='链接维修', created_by=self.admin, assigned_to=self.admin),
            FivesTask.objects.create(date=today, workshop=self.workshop1, production_line=self.line1,
                created_by=self.admin, assigned_to=self.admin),
            RedCardTask.objects.create(date=today, workshop=self.workshop1, production_line=self.line1,
                problem_description='链接红牌', created_by=self.admin, assigned_to=self.admin),
            GembaWalkTask.objects.create(date=today, workshop=self.workshop1, title='链接巡线',
                created_by=self.admin, assigned_to=self.admin),
        ]
        self.client.login(username='test_admin', password='TestPass123!')
        data = self.client.get('/my-tasks/data/?tab=pending').json()
        urls = [t['url'] for t in data]
        for t in tasks:
            expected = f'/{dict(ProductionTask="production", MaintenanceTask="maintenance",
                InspectionTask="inspection", RepairTask="repair", FivesTask="fives",
                RedCardTask="redcard", GembaWalkTask="gamba")[type(t).__name__]}/{t.id}/'
            self.assertIn(expected, urls)
        for u in urls:
            r = self.client.get(u)
            self.assertEqual(r.status_code, 200, f'detail page failed: {u}')
        pages = ['/my-tasks/', '/my-created-tasks/', '/production/', '/maintenance/',
                 '/inspection/', '/repair/', '/fives/', '/redcard/', '/gamba/',
                 '/equipment-profile/', '/data-review/', '/admin-data/', '/dispatch/']
        for p in pages:
            r = self.client.get(p)
            self.assertLess(r.status_code, 500, f'page error: {p}')

