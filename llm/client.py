import asyncio
import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from http import HTTPStatus

import httpx

from llm.config import ProviderConfig, provider_config
from llm.json_reading import as_object
from llm.models import LlmCall
from llm.providers import PROVIDERS
from llm.providers.base import Provider
from llm.types import Completion, CompletionRequest

REQUEST_TIMEOUT = httpx.Timeout(600.0, connect=10.0)


def new_http_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=REQUEST_TIMEOUT)


@dataclass(frozen=True)
class RecordedCompletion:
    call_id: int
    completion: Completion


class LlmCallFailedError(Exception):
    def __init__(self, call_id: int, reason: str) -> None:
        super().__init__(f"LLM call {call_id} failed: {reason}")
        self.call_id = call_id
        self.reason = reason


@dataclass(frozen=True)
class _AttemptResult:
    call: LlmCall
    completion: Completion | None
    retry_after: float | None


class LlmClient:
    def __init__(
        self,
        http: httpx.AsyncClient,
        *,
        max_attempts: int = 3,
        backoff_seconds: float = 2.0,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._http = http
        self._max_attempts = max_attempts
        self._backoff_seconds = backoff_seconds
        self._sleep = sleep

    async def complete(self, request: CompletionRequest) -> RecordedCompletion:
        provider = PROVIDERS[request.model.provider]
        config = provider_config(request.model.provider)
        request_body = json.dumps(provider.build_body(request), ensure_ascii=False)
        attempt = 1
        while True:
            call = LlmCall(
                provider=request.model.provider.value,
                model=request.model.name,
                attempt=attempt,
                request_body=request_body,
            )
            result = await self._attempt(provider, config, call)
            if result.completion is not None:
                return RecordedCompletion(call_id=result.call.pk, completion=result.completion)
            if result.retry_after is None or attempt >= self._max_attempts:
                raise LlmCallFailedError(result.call.pk, result.call.error)
            await self._sleep(result.retry_after)
            attempt += 1

    async def _attempt(
        self, provider: Provider, config: ProviderConfig, call: LlmCall
    ) -> _AttemptResult:
        started = time.perf_counter()
        completion: Completion | None = None
        retry_after: float | None = None
        try:
            response = await self._http.post(
                config.base_url + provider.path,
                content=call.request_body.encode(),
                headers={
                    "content-type": "application/json",
                    **provider.auth_headers(config.api_key),
                },
            )
        except httpx.HTTPError as exc:
            call.error = f"{type(exc).__name__}: {exc}"
            retry_after = self._backoff(call.attempt)
        else:
            call.status_code = response.status_code
            call.response_body = response.text
            if _is_retryable(response.status_code):
                call.error = f"HTTP {response.status_code}"
                retry_after = _retry_after_header(response) or self._backoff(call.attempt)
            elif not response.is_success:
                call.error = f"HTTP {response.status_code}"
            else:
                try:
                    completion = provider.parse_response(as_object(json.loads(response.text)))
                except (ValueError, KeyError) as exc:
                    call.error = f"Malformed response: {type(exc).__name__}: {exc}"
        if completion is not None:
            call.input_tokens = completion.usage.input_tokens
            call.output_tokens = completion.usage.output_tokens
        call.duration_ms = round((time.perf_counter() - started) * 1000)
        await call.asave()
        return _AttemptResult(call=call, completion=completion, retry_after=retry_after)

    def _backoff(self, attempt: int) -> float:
        return float(self._backoff_seconds * 2 ** (attempt - 1))


def _is_retryable(status_code: int) -> bool:
    return (
        status_code == HTTPStatus.TOO_MANY_REQUESTS
        or status_code >= HTTPStatus.INTERNAL_SERVER_ERROR
    )


def _retry_after_header(response: httpx.Response) -> float | None:
    try:
        return float(response.headers.get("retry-after", ""))
    except ValueError:
        return None
