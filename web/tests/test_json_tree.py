from web.json_tree import render_json

ROOT_MESSAGES_AND_MESSAGE = 3


def test_objects_and_arrays_become_collapsible_nodes() -> None:
    html = render_json('{"model": "claude", "messages": [{"role": "user"}], "n": 2}')

    assert html.count("<details open>") == ROOT_MESSAGES_AND_MESSAGE
    assert "3 keys" in html
    assert "1 item" in html
    assert '<span class="json-key">&quot;model&quot;</span>' in html
    assert '<span class="json-number">2</span>' in html


def test_keys_follow_the_recorded_order() -> None:
    html = render_json('{"z": 1, "a": 2}')

    assert html.index("&quot;z&quot;") < html.index("&quot;a&quot;")


def test_strings_from_the_model_are_escaped() -> None:
    html = render_json('{"text": "<script>alert(1)</script>"}')

    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_json_inside_a_string_is_expanded() -> None:
    html = render_json('{"text": "{\\"is_solvable\\": true}"}')

    assert "JSON in a string" in html
    assert '<span class="json-bool">true</span>' in html


def test_empty_containers_render_inline() -> None:
    html = render_json('{"content": [], "meta": {}}')

    assert '<span class="json-empty">[]</span>' in html
    assert '<span class="json-empty">{}</span>' in html


def test_text_that_is_not_json_is_shown_raw() -> None:
    html = render_json("<html>502 Bad Gateway</html>")

    assert html == '<pre class="json-raw">&lt;html&gt;502 Bad Gateway&lt;/html&gt;</pre>'


def test_long_opaque_strings_start_folded() -> None:
    signature = "A" * 200
    html = render_json(f'{{"signature": "{signature}", "text": "{"word " * 40}"}}')

    assert '<details class="json-opaque">' in html
    assert "200 chars" in html
    assert html.count("json-opaque") == 1
