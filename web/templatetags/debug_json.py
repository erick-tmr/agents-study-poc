from django import template
from django.utils.safestring import SafeString

from web.json_tree import render_json

register = template.Library()


@register.filter
def json_tree(text: str) -> SafeString:
    return render_json(text)
