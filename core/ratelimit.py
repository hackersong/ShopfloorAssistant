"""登录失败限流（基于 Django cache；生产建议切换 Redis/Memcached）。"""
from django.core.cache import cache

MAX_ATTEMPTS = 5
LOCK_SECONDS = 900


def client_ip(request):
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', '')


def _key(scope, username, ip):
    return f'login_fail:{scope}:{(username or "").lower()}:{ip}'


def is_locked(scope, username, ip):
    return int(cache.get(_key(scope, username, ip), 0) or 0) >= MAX_ATTEMPTS


def record_failure(scope, username, ip):
    key = _key(scope, username, ip)
    if cache.add(key, 1, LOCK_SECONDS):
        return 1
    try:
        return cache.incr(key)
    except ValueError:
        cache.set(key, 1, LOCK_SECONDS)
        return 1


def clear_failures(scope, username, ip):
    cache.delete(_key(scope, username, ip))
