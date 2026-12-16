"""车间助手 - URL路由"""
from django.urls import path
from . import views

from . import api_auth, api_views

urlpatterns = [
    # ---- 小程序 REST API ----
    path('api/login/', api_auth.api_login, name='api_login'),
    path('api/logout/', api_auth.api_logout, name='api_logout'),
    path('api/user-info/', api_auth.api_user_info, name='api_user_info'),
    path('api/set-language/', api_auth.api_set_language, name='api_set_language'),
    # 级联查询
    path('api/factories/', api_views.api_factories, name='api_factories'),
    path('api/workshops-by-factory/<int:factory_id>/', api_views.api_workshops_by_factory, name='api_workshops_by_factory'),
    path('api/lines-by-workshop/<int:workshop_id>/', api_views.api_lines_by_workshop, name='api_lines_by_workshop'),
    path('api/equipment-by-line/<int:line_id>/', api_views.api_equipment_by_line, name='api_equipment_by_line'),
    path('api/equipment-select-data/', api_views.api_equipment_select_data, name='api_equipment_select_data'),
    path('api/line-leader/<int:line_id>/', api_views.api_line_leader, name='api_line_leader'),
    path('api/assigned-users/<int:line_id>/', api_views.api_assigned_users, name='api_assigned_users'),
    path('api/templates-for-equipment/<int:equip_id>/', api_views.api_templates_for_equipment, name='api_templates_for_equipment'),
    # 我的任务
    path('api/my-tasks/', api_views.api_my_tasks, name='api_my_tasks'),
    # 生产任务
    path('api/production/list/', api_views.api_production_list, name='api_production_list'),
    path('api/production/<int:task_id>/', api_views.api_production_detail, name='api_production_detail'),
    path('api/production/<int:task_id>/update-status/', api_views.api_production_update_status, name='api_production_update_status'),
    # 保养任务
    path('api/maintenance/list/', api_views.api_maintenance_list, name='api_maintenance_list'),
    path('api/maintenance/<int:task_id>/', api_views.api_maintenance_detail, name='api_maintenance_detail'),
    path('api/maintenance/<int:task_id>/execute/', api_views.api_maintenance_execute, name='api_maintenance_execute'),
    # 点检任务
    path('api/inspection/list/', api_views.api_inspection_list, name='api_inspection_list'),
    path('api/inspection/<int:task_id>/', api_views.api_inspection_detail, name='api_inspection_detail'),
    path('api/inspection/<int:task_id>/execute/', api_views.api_inspection_execute, name='api_inspection_execute'),
    # 维修任务
    path('api/repair/list/', api_views.api_repair_list, name='api_repair_list'),
    path('api/repair/<int:task_id>/', api_views.api_repair_detail, name='api_repair_detail'),
    path('api/repair/<int:task_id>/action/', api_views.api_repair_action, name='api_repair_action'),
    # 5S 任务
    path('api/fives/list/', api_views.api_fives_list, name='api_fives_list'),
    path('api/fives/<int:task_id>/', api_views.api_fives_detail, name='api_fives_detail'),
    path('api/fives/<int:task_id>/update-status/', api_views.api_fives_update_status, name='api_fives_update_status'),
    # 红牌任务
    path('api/redcard/list/', api_views.api_redcard_list, name='api_redcard_list'),
    path('api/redcard/<int:task_id>/', api_views.api_redcard_detail, name='api_redcard_detail'),
    path('api/redcard/<int:task_id>/update-status/', api_views.api_redcard_update_status, name='api_redcard_update_status'),
    # 巡线任务 & 通知
    path('api/gamba/list/', api_views.api_gamba_list, name='api_gamba_list'),
    path('api/gamba/create/', api_views.api_gamba_create, name='api_gamba_create'),
    path('api/tasks/create/', api_views.api_task_create, name='api_task_create'),
    path('api/tasks/delete/', api_views.api_task_delete, name='api_task_delete'),
    path('api/tasks/attachments/', api_views.api_task_attachment_upload, name='api_task_attachment_upload'),
    path('api/tasks/extras/<str:task_type>/<int:task_id>/', api_views.api_task_extras, name='api_task_extras'),
    path('api/assignee-groups/', api_views.api_assignee_groups, name='api_assignee_groups'),
    path('api/assignee-users/', api_views.api_assignee_users, name='api_assignee_users'),
    path('api/gamba/<int:task_id>/', api_views.api_gamba_detail, name='api_gamba_detail'),
    path('api/gamba/<int:task_id>/action/', api_views.api_gamba_action, name='api_gamba_action'),
    path('api/notifications/', api_views.api_notifications, name='api_notifications'),
    path('api/notifications/read/', api_views.api_notification_read, name='api_notification_read'),
    # 数据复盘
    path('api/data-review/stats/', api_views.api_stats, name='api_stats'),
    path('api/data-review/fault-breakdown/', api_views.api_fault_breakdown, name='api_fault_breakdown'),
    # 后台管理
    path('api/admin/factories/', api_views.api_admin_factories, name='api_admin_factories'),
    path('api/admin/save-factory/', api_views.api_admin_save_factory, name='api_admin_save_factory'),
    path('api/admin/delete-factory/<int:fid>/', api_views.api_admin_delete_factory, name='api_admin_delete_factory'),
    path('api/admin/workshops/', api_views.api_admin_workshops, name='api_admin_workshops'),
    path('api/admin/save-workshop/', api_views.api_admin_save_workshop, name='api_admin_save_workshop'),
    path('api/admin/delete-workshop/<int:wid>/', api_views.api_admin_delete_workshop, name='api_admin_delete_workshop'),
    path('api/admin/lines/', api_views.api_admin_lines, name='api_admin_lines'),
    path('api/admin/save-line/', api_views.api_admin_save_line, name='api_admin_save_line'),
    path('api/admin/delete-line/<int:lid>/', api_views.api_admin_delete_line, name='api_admin_delete_line'),
    path('api/admin/equipment/', api_views.api_admin_equipment, name='api_admin_equipment'),
    path('api/admin/save-equipment/', api_views.api_admin_save_equipment, name='api_admin_save_equipment'),
    path('api/admin/delete-equipment/<int:eid>/', api_views.api_admin_delete_equipment, name='api_admin_delete_equipment'),
    path('api/admin/users/', api_views.api_admin_users, name='api_admin_users'),
    path('api/admin/save-user/', api_views.api_admin_save_user, name='api_admin_save_user'),
    path('api/admin/delete-user/<int:uid>/', api_views.api_admin_delete_user, name='api_admin_delete_user'),
    path('api/admin/roles/', api_views.api_admin_roles, name='api_admin_roles'),
    path('api/admin/departments/', api_views.api_admin_departments, name='api_admin_departments'),
    path('api/admin/groups/', api_views.api_admin_groups, name='api_admin_groups'),
    path('api/admin/save-group/', api_views.api_admin_save_group, name='api_admin_save_group'),
    path('api/admin/delete-group/<int:gid>/', api_views.api_admin_delete_group, name='api_admin_delete_group'),
    path('api/team/info/', api_views.api_team_info, name='api_team_info'),
    path('api/team/tasks/', api_views.api_team_tasks, name='api_team_tasks'),
    path('api/team/assign/', api_views.api_team_assign, name='api_team_assign'),
    path('api/team/claim/', api_views.api_team_claim, name='api_team_claim'),

    # 网页端级联查询（会话认证）
    path('web/lines-by-workshop/<int:workshop_id>/', views.get_lines_by_workshop, name='web_lines_by_workshop'),
    path('web/equipment-by-line/<int:line_id>/', views.get_equipment_by_line, name='web_equipment_by_line'),
    path('web/workshops-by-factory/<int:factory_id>/', views.get_workshops_by_factory, name='web_workshops_by_factory'),

    # 认证
    path('', views.login_view, name='root'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('set-language/', views.set_language_view, name='set_language'),

    # 我的任务
    path('my-tasks/', views.my_tasks, name='my_tasks'),
    path('my-tasks/data/', views.my_tasks_data, name='my_tasks_data'),
    path('my-tasks/team-tasks/', views.team_tasks_data, name='team_tasks_data'),
    path('my-tasks/team-assign/', views.team_assign_view, name='team_assign_view'),
    path('my-tasks/team-claim/', views.team_claim_view, name='team_claim_view'),
    path('my-tasks/calendar/', views.my_tasks_calendar, name='my_tasks_calendar'),
    path('my-tasks/export/', views.my_tasks_export, name='my_tasks_export'),

    # 生产任务
    path('production/', views.production_task_list, name='production_task_list'),
    path('production/tasks-data/', views.production_tasks_data, name='production_tasks_data'),
    path('production/create/', views.production_task_create, name='production_task_create'),
    path('production/import/', views.production_task_import, name='production_task_import'),
    path('production/template/download/', views.production_task_template_download, name='production_task_template_download'),
    path('production/<int:pk>/', views.production_task_detail, name='production_task_detail'),

    # 保养任务
    path('maintenance/', views.maintenance_task_list, name='maintenance_task_list'),
    path('maintenance/tasks-data/', views.maintenance_tasks_data, name='maintenance_tasks_data'),
    path('maintenance/template-create/', views.maintenance_template_create, name='maintenance_template_create'),
    path('maintenance/template/<int:pk>/edit/', views.maintenance_template_edit, name='maintenance_template_edit'),
    path('maintenance/template/<int:pk>/toggle/', views.maintenance_template_toggle, name='maintenance_template_toggle'),
    path('maintenance/template/<int:pk>/delete/', views.maintenance_template_delete, name='maintenance_template_delete'),
    path('maintenance/<int:pk>/', views.maintenance_task_detail, name='maintenance_task_detail'),

    # 点检任务
    path('inspection/', views.inspection_task_list, name='inspection_task_list'),
    path('inspection/tasks-data/', views.inspection_tasks_data, name='inspection_tasks_data'),
    path('inspection/template-create/', views.inspection_template_create, name='inspection_template_create'),
    path('inspection/template/<int:pk>/edit/', views.inspection_template_edit, name='inspection_template_edit'),
    path('inspection/template/<int:pk>/toggle/', views.inspection_template_toggle, name='inspection_template_toggle'),
    path('inspection/template/<int:pk>/delete/', views.inspection_template_delete, name='inspection_template_delete'),
    path('inspection/<int:pk>/', views.inspection_task_detail, name='inspection_task_detail'),

    # 维修任务
    path('repair/', views.repair_task_list, name='repair_task_list'),
    path('repair/tasks-data/', views.repair_tasks_data, name='repair_tasks_data'),
    path('repair/create/', views.repair_task_create, name='repair_task_create'),
    path('repair/<int:pk>/', views.repair_task_detail, name='repair_task_detail'),

    # 5S任务
    path('fives/', views.fives_task_list, name='fives_task_list'),
    path('fives/tasks-data/', views.fives_tasks_data, name='fives_tasks_data'),
    path('fives/template-create/', views.fives_template_create, name='fives_template_create'),
    path('fives/template/<int:pk>/edit/', views.fives_template_edit, name='fives_template_edit'),
    path('fives/template/<int:pk>/toggle/', views.fives_template_toggle, name='fives_template_toggle'),
    path('fives/template/<int:pk>/delete/', views.fives_template_delete, name='fives_template_delete'),
    path('fives/<int:pk>/', views.fives_task_detail, name='fives_task_detail'),

    # 红牌任务
    path('redcard/', views.redcard_task_list, name='redcard_task_list'),
    path('redcard/tasks-data/', views.redcard_tasks_data, name='redcard_tasks_data'),
    path('redcard/create/', views.redcard_task_create, name='redcard_task_create'),
    path('redcard/<int:pk>/', views.redcard_task_detail, name='redcard_task_detail'),

    # 附件
    path('attachment/<int:pk>/delete/', views.attachment_delete, name='attachment_delete'),

    # 数据复盘
    path('data-review/', views.data_review, name='data_review'),
    path('data-review/stats/', views.data_review_stats, name='data_review_stats'),
    path('data-review/fault-breakdown/', views.fault_breakdown, name='fault_breakdown'),
    path('equipment/<int:equipment_id>/profile/', views.equipment_profile, name='equipment_profile'),

    # 后台管理
    path('admin-data/', views.admin_base_data, name='admin_base_data'),
    path('admin-data/factory/save/', views.admin_save_factory, name='admin_save_factory'),
    path('admin-data/factory/<int:pk>/delete/', views.admin_delete_factory, name='admin_delete_factory'),
    path('admin-data/workshop/save/', views.admin_save_workshop, name='admin_save_workshop'),
    path('admin-data/workshop/<int:pk>/delete/', views.admin_delete_workshop, name='admin_delete_workshop'),
    path('admin-data/line/save/', views.admin_save_line, name='admin_save_line'),
    path('admin-data/line/<int:pk>/delete/', views.admin_delete_line, name='admin_delete_line'),
    path('admin-data/equipment/save/', views.admin_save_equipment, name='admin_save_equipment'),
    path('admin-data/equipment/<int:pk>/delete/', views.admin_delete_equipment, name='admin_delete_equipment'),
    path('admin-data/user/save/', views.admin_save_user, name='admin_save_user'),
    path('admin-data/user/<int:pk>/delete/', views.admin_delete_user, name='admin_delete_user'),
    path('admin-data/group/save/', views.admin_save_group, name='admin_save_group'),
    path('admin-data/group/<int:pk>/delete/', views.admin_delete_group, name='admin_delete_group'),

    # 巡线任务（Gemba Walk）
    path('gamba/', views.gamba_task_list, name='gamba_task_list'),
    path('gamba/tasks-data/', views.gamba_tasks_data, name='gamba_tasks_data'),
    path('gamba/create/', views.gamba_task_create, name='gamba_task_create'),
    path('gamba/<int:pk>/', views.gamba_task_detail, name='gamba_task_detail'),

    # 通知中心
    path('notifications/', views.notification_list, name='notification_list'),
    path('notifications/data/', views.notifications_data, name='notifications_data'),
    path('notifications/read/', views.notification_read, name='notification_read'),
]
