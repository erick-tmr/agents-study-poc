from http import HTTPStatus

import pytest
from django.test import Client
from django.urls import reverse

from benchmarks.models import BenchmarkAttempt, BenchmarkRun, GaiaTask, Outcome
from llm.models import LlmCall

pytestmark = pytest.mark.django_db


@pytest.fixture
def attempt() -> BenchmarkAttempt:
    run = BenchmarkRun.objects.create(
        provider="anthropic", model="claude-haiku-5-5", system_prompt="Answer."
    )
    task = GaiaTask.objects.create(
        task_id="kipchoge",
        level=1,
        question="How many thousand hours?",
        final_answer="17",
        annotator_metadata={},
    )
    call = LlmCall.objects.create(
        provider="anthropic",
        model="claude-haiku-5-5",
        attempt=1,
        request_body='{"model": "claude-haiku-5-5"}',
        status_code=200,
        response_body='{"stop_reason": "end_turn"}',
        input_tokens=10,
        output_tokens=4,
        duration_ms=120,
    )
    return BenchmarkAttempt.objects.create(
        run=run,
        task=task,
        llm_call=call,
        outcome=Outcome.ANSWERED,
        prediction="17",
        is_correct=True,
    )


@pytest.mark.usefixtures("attempt")
def test_runs_page_shows_accuracy(client: Client) -> None:
    response = client.get(reverse("web:benchmark_runs"))

    assert response.status_code == HTTPStatus.OK
    assert b"anthropic:claude-haiku-5-5" in response.content
    assert b"1/1 \xc2\xb7 100%" in response.content


def test_runs_page_filters_by_run_ids(client: Client, attempt: BenchmarkAttempt) -> None:
    response = client.get(reverse("web:benchmark_runs"), {"runs": f"{attempt.run_id + 1}"})

    assert b"anthropic:claude-haiku-5-5" not in response.content


def test_run_page_shows_each_attempt_with_its_call(
    client: Client, attempt: BenchmarkAttempt
) -> None:
    response = client.get(reverse("web:benchmark_run", args=[attempt.run_id]))

    assert response.status_code == HTTPStatus.OK
    assert b"How many thousand hours?" in response.content
    assert b"&quot;stop_reason&quot;" in response.content
    assert b"data-toggle-all" in response.content


def test_llm_calls_page_lists_calls(client: Client, attempt: BenchmarkAttempt) -> None:
    response = client.get(reverse("web:llm_calls"))

    assert response.status_code == HTTPStatus.OK
    assert f"#{attempt.llm_call_id}".encode() in response.content
