
"""Context processor - 为所有模板提供公共上下文"""
from .models import Notification
from .views import get_user_roles, has_group_permission

ALL_MODULES = [
    'my_tasks', 'production', 'maintenance', 'inspection',
    'repair', 'fives', 'redcard', 'gamba', 'data_review', 'admin',
]


def role_context(request):
    """注入用户角色、权限与未读通知到模板上下文"""
    if request.user.is_authenticated:
        perms = {}
        for mod in ALL_MODULES:
            perms[mod] = {
                'view': has_group_permission(request.user, mod, 'view'),
                'edit': has_group_permission(request.user, mod, 'edit'),
            }
        lang = request.session.get('lang') or getattr(request.user, 'language', 'zh') or 'zh'
        return {
            'roles': get_user_roles(request.user),
            'module_perms': perms,
            'unread_count': Notification.objects.filter(user=request.user, is_read=False).count(),
            'user_factory': getattr(request.user, 'factory', None),
            'current_lang': lang,
            'html_lang': 'en' if lang == 'en' else 'zh-CN',
        }
    langs = request.session.get('lang', 'zh')
    return {'roles': [], 'module_perms': {}, 'unread_count': 0, 'user_factory': None,
            'current_lang': langs, 'html_lang': 'en' if langs == 'en' else 'zh-CN'}
