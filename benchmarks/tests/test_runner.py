import json

import httpx
import pytest
from pytest_django.fixtures import Settings

from benchmarks.gaia import SYSTEM_PROMPT
from benchmarks.models import BenchmarkRun, GaiaTask, Outcome
from benchmarks.reports import summarize
from benchmarks.runner import run_benchmark
from llm.client import LlmClient
from llm.models import LlmCall
from llm.tests.async_support import run_closing_connections
from llm.types import ModelRef, ProviderName

pytestmark = pytest.mark.django_db(transaction=True)

HAIKU = ModelRef(ProviderName.ANTHROPIC, "claude-haiku-5-5")


def message(text: str, stop_reason: str = "end_turn") -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "content": [{"type": "text", "text": text}],
            "stop_reason": stop_reason,
            "usage": {"input_tokens": 10, "output_tokens": 5},
        },
    )


def gaia_answer(*, is_solvable: bool, final_answer: str = "", reason: str = "") -> str:
    return json.dumps(
        {"is_solvable": is_solvable, "final_answer": final_answer, "unsolvable_reason": reason}
    )


REPLIES = {
    "right": message(gaia_answer(is_solvable=True, final_answer="Right")),
    "wrong": message(gaia_answer(is_solvable=True, final_answer="Left")),
    "web": message(gaia_answer(is_solvable=False, reason="I need the web.")),
    "refuse": message("No.", stop_reason="refusal"),
    "broken": httpx.Response(400, json={"error": "bad request"}),
}


def reply(request: httpx.Request) -> httpx.Response:
    question = json.loads(request.content)["messages"][0]["content"]
    return REPLIES[question]


def test_each_task_gets_one_graded_attempt(settings: Settings) -> None:
    settings.LLM_PROVIDERS = {"anthropic": {"base_url": "https://anthropic.test", "api_key": "k"}}
    tasks = [
        GaiaTask.objects.create(
            task_id=question,
            level=1,
            question=question,
            final_answer="right",
            annotator_metadata={},
        )
        for question in REPLIES
    ]

    async def benchmark() -> list[BenchmarkRun]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as http:
            return await run_benchmark(LlmClient(http), [HAIKU], tasks, concurrency_per_provider=2)

    [run] = run_closing_connections(benchmark())

    outcomes = dict(run.attempts.values_list("task__task_id", "outcome"))
    assert outcomes == {
        "right": Outcome.ANSWERED,
        "wrong": Outcome.ANSWERED,
        "web": Outcome.UNSOLVABLE,
        "refuse": Outcome.REFUSED,
        "broken": Outcome.FAILED,
    }
    assert run.system_prompt == SYSTEM_PROMPT
    assert set(run.attempts.values_list("llm_call_id", flat=True)) == set(
        LlmCall.objects.values_list("id", flat=True)
    )
    [summary] = summarize([run])
    assert (summary.total, summary.correct, summary.judged_solvable) == (5, 1, 2)
    assert (summary.unsolvable, summary.refused, summary.failed) == (1, 1, 1)
