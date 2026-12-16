from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'core'
    verbose_name = '车间助手核心'

    def ready(self):
        from . import signals  # noqa: F401
