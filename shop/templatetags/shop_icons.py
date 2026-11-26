"""Встраивание SVG-иконок из static/icons в шаблоны."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from django import template
from django.conf import settings
from django.utils.safestring import mark_safe

register = template.Library()

ICON_DIR = Path(settings.BASE_DIR) / "static" / "icons"
SAFE_NAME = re.compile(r"^[a-z0-9-]+$")


@lru_cache(maxsize=64)
def _read_icon(name: str) -> str:
    path = ICON_DIR / f"{name}.svg"
    if not path.is_file():
        path = ICON_DIR / "default.svg"
    return path.read_text(encoding="utf-8").strip()


@register.simple_tag
def svg_icon(name: str, css_class: str = "icon") -> str:
    """Возвращает inline-SVG, чтобы иконка наследовала currentColor.

    Имя проверяется по белому списку символов: шаблон не может выйти
    за пределы каталога static/icons.
    """
    clean_name = (name or "").strip().lower()
    if not SAFE_NAME.fullmatch(clean_name):
        clean_name = "default"

    svg = _read_icon(clean_name)
    if css_class:
        svg = svg.replace("<svg ", f'<svg class="{css_class}" ', 1)
    return mark_safe(svg)
