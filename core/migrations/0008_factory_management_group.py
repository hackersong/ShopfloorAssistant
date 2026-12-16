from django.db import migrations

MODULE_KEYS = (
    'my_tasks', 'production', 'maintenance', 'inspection', 'repair',
    'fives', 'redcard', 'gamba', 'data_review', 'admin', 'admin_data',
)


def create_management_group(apps, schema_editor):
    UserGroup = apps.get_model('core', 'UserGroup')
    perms = {module: ['view', 'edit'] for module in MODULE_KEYS}
    group, created = UserGroup.objects.get_or_create(
        name='工厂管理层',
        defaults={'description': '厂长与各部门经理，拥有系统全部权限', 'permissions': perms},
    )
    if not created and not group.permissions:
        group.permissions = perms
        group.save()


def remove_management_group(apps, schema_editor):
    UserGroup = apps.get_model('core', 'UserGroup')
    UserGroup.objects.filter(name='工厂管理层').delete()


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0007_fiveschecklistitem_result_and_more'),
    ]

    operations = [
        migrations.RunPython(create_management_group, remove_management_group),
    ]
