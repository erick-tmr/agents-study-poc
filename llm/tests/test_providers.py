import pytest

from llm.providers import PROVIDERS
from llm.providers.anthropic import AnthropicProvider
from llm.types import (
    CompletionRequest,
    InvalidModelRefError,
    Message,
    ModelRef,
    OutputSchema,
    ProviderName,
    StopReason,
)

HAIKU = ModelRef(ProviderName.ANTHROPIC, "claude-haiku-5-5")


def test_every_provider_name_has_an_adapter() -> None:
    assert set(PROVIDERS) == set(ProviderName)
    assert all(PROVIDERS[name].name is name for name in ProviderName)


def test_model_ref_round_trips_through_its_string_form() -> None:
    assert ModelRef.parse("anthropic:claude-haiku-5-5") == HAIKU
    assert str(HAIKU) == "anthropic:claude-haiku-5-5"


@pytest.mark.parametrize("value", ["claude-haiku-5-5", "anthropic:", "nobody:model"])
def test_model_ref_rejects_unknown_shapes(value: str) -> None:
    with pytest.raises(InvalidModelRefError):
        ModelRef.parse(value)


def test_anthropic_body_maps_system_messages_and_schema() -> None:
    schema = OutputSchema(name="answer", schema={"type": "object"})
    request = CompletionRequest(
        model=HAIKU,
        system="Be brief.",
        messages=(Message("user", "Hi"), Message("assistant", "Hello"), Message("user", "Bye")),
        max_tokens=100,
        output_schema=schema,
    )

    assert AnthropicProvider().build_body(request) == {
        "model": "claude-haiku-5-5",
        "max_tokens": 100,
        "messages": [
            {"role": "user", "content": "Hi"},
            {"role": "assistant", "content": "Hello"},
            {"role": "user", "content": "Bye"},
        ],
        "system": "Be brief.",
        "output_config": {"format": {"type": "json_schema", "schema": {"type": "object"}}},
    }


def test_anthropic_body_leaves_out_empty_system_and_schema() -> None:
    request = CompletionRequest(
        model=HAIKU, system="", messages=(Message("user", "Hi"),), max_tokens=10
    )

    body = AnthropicProvider().build_body(request)

    assert "system" not in body
    assert "output_config" not in body


def test_anthropic_response_keeps_only_text_blocks() -> None:
    completion = AnthropicProvider().parse_response(
        {
            "content": [
                {"type": "thinking", "thinking": "", "signature": "x"},
                {"type": "text", "text": "Paris"},
            ],
            "stop_reason": "end_turn",
            "usage": {"input_tokens": 12, "output_tokens": 3},
        }
    )

    assert completion.text == "Paris"
    assert completion.stop_reason is StopReason.COMPLETE
    assert (completion.usage.input_tokens, completion.usage.output_tokens) == (12, 3)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("refusal", StopReason.REFUSAL),
        ("max_tokens", StopReason.MAX_TOKENS),
        ("pause_turn", StopReason.OTHER),
    ],
)
def test_anthropic_stop_reasons_map_to_neutral_ones(raw: str, expected: StopReason) -> None:
    completion = AnthropicProvider().parse_response(
        {"content": [], "stop_reason": raw, "usage": {"input_tokens": 1, "output_tokens": 0}}
    )

    assert completion.stop_reason is expected
