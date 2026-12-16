# -*- coding: utf-8 -*-
"""服务端 HTML 英文翻译兜底中间件。

当用户语言为 en 时，将页面 DOM 文本与常用属性按词库翻译为英文，
即使静态脚本未加载/较慢，也能保证切换语言后界面立即变为英文。
"""
import re

from .i18n_map import ZH_EN

SCRIPT_STYLE_RE = re.compile(r'(<(script|style)\b[^>]*>[\s\S]*?</\2>)', re.IGNORECASE)
COMMENT_RE = re.compile(r'(<!--[\s\S]*?-->)')
TEXT_RE = re.compile(r'>([^<>]+)<')
ATTR_RE = re.compile(r'\b(placeholder|title|aria-label)="([^"]*)"')
CJK_RE = re.compile(r'[\u4e00-\u9fff]')


def _translate_phrase(text):
    if not text or not CJK_RE.search(text):
        return text
    stripped = text.strip()
    if stripped in ZH_EN:
        return text.replace(stripped, ZH_EN[stripped], 1)
    # 剥离前后符号/空白（如 emoji、箭头、冒号）后再查词库
    m = re.match(r'^([^\u4e00-\u9fff]*)([\u4e00-\u9fff].*?)([^\u4e00-\u9fff]*)$', stripped)
    if m:
        prefix, core, suffix = m.groups()
        if core in ZH_EN:
            return text.replace(stripped, prefix + ZH_EN[core] + suffix, 1)
    return text


def translate_html(html, lang='en'):
    if lang != 'en' or not html:
        return html
    parts = SCRIPT_STYLE_RE.split(html)
    out = []
    # re.split 带捕获组会同时返回分隔符和内部捕获组
    i = 0
    while i < len(parts):
        part = parts[i]
        if SCRIPT_STYLE_RE.fullmatch(part or ''):
            out.append(part)
            i += 1
            # 跳过内部捕获组（script/style 名称）
            if i < len(parts) and parts[i] in ('script', 'style', 'SCRIPT', 'STYLE'):
                i += 1
            continue
        if part:
            out.append(_translate_segment(part))
        i += 1
    return ''.join(out)


def _translate_segment(seg):
    # 保护 HTML 注释
    chunks = COMMENT_RE.split(seg)
    res = []
    for idx, chunk in enumerate(chunks):
        if COMMENT_RE.fullmatch(chunk or ''):
            res.append(chunk)
            continue
        if not chunk:
            continue
        chunk = TEXT_RE.sub(lambda m: '>' + _translate_phrase(m.group(1)) + '<', chunk)
        chunk = ATTR_RE.sub(
            lambda m: f'{m.group(1)}="{_translate_phrase(m.group(2))}"',
            chunk,
        )
        res.append(chunk)
    return ''.join(res)


class I18nMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        try:
            lang = request.session.get('lang')
            if not lang and getattr(request, 'user', None) and request.user.is_authenticated:
                lang = getattr(request.user, 'language', '') or 'zh'
            if lang != 'en':
                return response
            content_type = response.get('Content-Type', '') or ''
            if 'text/html' not in content_type or getattr(response, 'streaming', False):
                return response
            charset = getattr(response, 'charset', None) or 'utf-8'
            content = response.content.decode(charset, errors='ignore')
            translated = translate_html(content, 'en')
            response.content = translated.encode(charset)
            if response.has_header('Content-Length'):
                response['Content-Length'] = str(len(response.content))
        except Exception:
            # 翻译兜底失败不应影响页面返回
            return response
        return response
