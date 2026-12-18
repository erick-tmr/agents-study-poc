import json
from collections.abc import Callable

import httpx
import pytest
from pytest_django.fixtures import Settings

from llm.client import LlmCallFailedError, LlmClient, RecordedCompletion
from llm.config import ProviderNotConfiguredError
from llm.models import LlmCall
from llm.tests.async_support import run_closing_connections
from llm.types import CompletionRequest, Message, ModelRef, ProviderName

API_KEY = "sk-test-never-stored"
REQUEST = CompletionRequest(
    model=ModelRef(ProviderName.ANTHROPIC, "claude-haiku-5-5"),
    system="Be brief.",
    messages=(Message("user", "Capital of France?"),),
    max_tokens=50,
)
SUCCESS_BODY = (
    '{"content": [{"type": "text", "text": "Paris"}], "stop_reason": "end_turn",'
    ' "usage": {"input_tokens": 9, "output_tokens": 1}}'
)

pytestmark = pytest.mark.django_db(transaction=True)

type Handler = Callable[[httpx.Request], httpx.Response]


@pytest.fixture(autouse=True)
def anthropic_settings(settings: Settings) -> None:
    settings.LLM_PROVIDERS = {
        "anthropic": {"base_url": "https://anthropic.test", "api_key": API_KEY}
    }


def complete(handler: Handler, sleeps: list[float] | None = None) -> RecordedCompletion:
    async def record_sleep(seconds: float) -> None:
        if sleeps is not None:
            sleeps.append(seconds)

    async def run() -> RecordedCompletion:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            return await LlmClient(http, sleep=record_sleep).complete(REQUEST)

    return run_closing_connections(run())


def test_success_records_exact_bodies_and_usage() -> None:
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, text=SUCCESS_BODY)

    recorded = complete(handler)

    call = LlmCall.objects.get(pk=recorded.call_id)
    assert recorded.completion.text == "Paris"
    assert str(sent[0].url) == "https://anthropic.test/v1/messages"
    assert sent[0].headers["x-api-key"] == API_KEY
    assert call.request_body == sent[0].content.decode()
    assert json.loads(call.request_body)["system"] == "Be brief."
    assert call.response_body == SUCCESS_BODY
    assert (call.status_code, call.error, call.attempt) == (200, "", 1)
    assert (call.input_tokens, call.output_tokens) == (9, 1)


def test_api_key_is_never_recorded() -> None:
    complete(lambda _request: httpx.Response(200, text=SUCCESS_BODY))

    stored = LlmCall.objects.values_list(
        "provider", "model", "request_body", "response_body", "error"
    ).get()
    assert all(API_KEY not in field for field in stored)


def test_overloaded_response_is_retried_and_each_attempt_recorded() -> None:
    responses = iter(
        [
            httpx.Response(529, text='{"type": "error"}', headers={"retry-after": "3"}),
            httpx.Response(200, text=SUCCESS_BODY),
        ]
    )
    sleeps: list[float] = []

    recorded = complete(lambda _request: next(responses), sleeps)

    calls = list(LlmCall.objects.order_by("attempt").values_list("attempt", "status_code", "error"))
    assert calls == [(1, 529, "HTTP 529"), (2, 200, "")]
    assert sleeps == [3.0]
    assert recorded.call_id == LlmCall.objects.get(attempt=2).pk


def test_client_error_fails_without_retrying() -> None:
    with pytest.raises(LlmCallFailedError) as failure:
        complete(lambda _request: httpx.Response(400, text='{"error": "bad"}'))

    call = LlmCall.objects.get()
    assert failure.value.call_id == call.pk
    assert (call.status_code, call.error, call.response_body) == (
        400,
        "HTTP 400",
        '{"error": "bad"}',
    )


def test_connection_errors_give_up_after_the_last_attempt() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        message = "connection refused"
        raise httpx.ConnectError(message, request=request)

    sleeps: list[float] = []
    with pytest.raises(LlmCallFailedError):
        complete(handler, sleeps)

    assert sleeps == [2.0, 4.0]
    assert LlmCall.objects.filter(status_code__isnull=True).count() == len(sleeps) + 1


def test_malformed_success_is_recorded_as_an_error() -> None:
    with pytest.raises(LlmCallFailedError):
        complete(lambda _request: httpx.Response(200, text='{"content": "oops"}'))

    assert LlmCall.objects.get().error.startswith("Malformed response")


def test_missing_api_key_fails_before_any_request(settings: Settings) -> None:
    settings.LLM_PROVIDERS = {"anthropic": {"base_url": "https://anthropic.test", "api_key": ""}}

    with pytest.raises(ProviderNotConfiguredError):
        complete(lambda _request: httpx.Response(200, text=SUCCESS_BODY))

    assert not LlmCall.objects.exists()
