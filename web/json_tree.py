import json

from django.utils.html import format_html, format_html_join
from django.utils.safestring import SafeString

OPEN_DEPTH = 3
OPAQUE_MIN_LENGTH = 120
OPAQUE_PREVIEW_LENGTH = 48


def render_json(text: str) -> SafeString:
    try:
        value = json.loads(text)
    except ValueError:
        return format_html('<pre class="json-raw">{}</pre>', text)
    return format_html('<div class="json-tree">{}</div>', _node(value, 0))


def _node(value: object, depth: int) -> SafeString:
    if isinstance(value, dict):
        entries = [_entry(json.dumps(key), item, depth) for key, item in value.items()]
        return _container("{", "}", _plural(len(value), "key"), entries, depth)
    if isinstance(value, list):
        entries = [_entry(None, item, depth) for item in value]
        return _container("[", "]", _plural(len(value), "item"), entries, depth)
    if isinstance(value, str):
        return _string(value)
    return format_html('<span class="json-{}">{}</span>', _scalar_kind(value), json.dumps(value))


def _entry(key: str | None, item: object, depth: int) -> SafeString:
    if key is None:
        return format_html("<li>{}</li>", _node(item, depth + 1))
    return format_html('<li><span class="json-key">{}</span>: {}</li>', key, _node(item, depth + 1))


def _container(
    opening: str, closing: str, size: str, entries: list[SafeString], depth: int
) -> SafeString:
    if not entries:
        return format_html('<span class="json-empty">{}{}</span>', opening, closing)
    items = format_html_join("", "{}", ((entry,) for entry in entries))
    return format_html(
        '<details{}><summary>{}<span class="json-size">{}</span></summary>'
        '<ul>{}</ul><span class="json-close">{}</span></details>',
        " open" if depth < OPEN_DEPTH else "",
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
                '<span class="json-embedded">JSON in a string</span>{}', _node(nested, 0)
            )
    if len(value) >= OPAQUE_MIN_LENGTH and not any(char.isspace() for char in value):
        return format_html(
            '<details class="json-opaque"><summary><span class="json-string">"{}…"</span>'
            '<span class="json-size">{} chars</span></summary>'
            '<span class="json-string">"{}"</span></details>',
            value[:OPAQUE_PREVIEW_LENGTH],
            len(value),
            value,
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
