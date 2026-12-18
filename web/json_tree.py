import json

from django.utils.html import format_html, format_html_join
from django.utils.safestring import SafeString


def render_json(text: str) -> SafeString:
    try:
        value = json.loads(text)
    except ValueError:
        return format_html('<pre class="json-raw">{}</pre>', text)
    return format_html('<div class="json-tree">{}</div>', _node(value))


def _node(value: object) -> SafeString:
    if isinstance(value, dict):
        return _container(
            "{",
            "}",
            _plural(len(value), "key"),
            [_entry(json.dumps(key), item) for key, item in value.items()],
        )
    if isinstance(value, list):
        return _container(
            "[", "]", _plural(len(value), "item"), [_entry(None, item) for item in value]
        )
    if isinstance(value, str):
        return _string(value)
    return format_html('<span class="json-{}">{}</span>', _scalar_kind(value), json.dumps(value))


def _entry(key: str | None, item: object) -> SafeString:
    if key is None:
        return format_html("<li>{}</li>", _node(item))
    return format_html('<li><span class="json-key">{}</span>: {}</li>', key, _node(item))


def _container(opening: str, closing: str, size: str, entries: list[SafeString]) -> SafeString:
    if not entries:
        return format_html('<span class="json-empty">{}{}</span>', opening, closing)
    items = format_html_join("", "{}", ((entry,) for entry in entries))
    return format_html(
        '<details open><summary>{} <span class="json-size">{}</span></summary>'
        "<ul>{}</ul>{}</details>",
        opening,
        size,
        items,
        closing,
    )


def _string(value: str) -> SafeString:
    stripped = value.strip()
    if stripped.startswith(("{", "[")):
        try:
            nested = json.loads(stripped)
        except ValueError:
            nested = None
        if isinstance(nested, dict | list):
            return format_html(
                '<span class="json-embedded">JSON in a string</span> {}', _node(nested)
            )
    return format_html('<span class="json-string">"{}"</span>', value)


def _scalar_kind(value: object) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    return "number"


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"
