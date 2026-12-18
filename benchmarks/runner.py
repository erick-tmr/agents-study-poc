import asyncio
from collections.abc import Sequence
from typing import assert_never

from benchmarks.gaia import (
    ANSWER_SCHEMA,
    MAX_TOKENS,
    SYSTEM_PROMPT,
    Answered,
    Refused,
    Unsolvable,
    Unusable,
    Verdict,
    is_correct,
    read_verdict,
)
from benchmarks.models import BenchmarkAttempt, BenchmarkRun, GaiaTask, Outcome
from llm.client import LlmCallFailedError, LlmClient
from llm.types import CompletionRequest, Message, ModelRef


async def run_benchmark(
    client: LlmClient,
    models: Sequence[ModelRef],
    tasks: Sequence[GaiaTask],
    concurrency_per_provider: int,
) -> list[BenchmarkRun]:
    semaphores = {
        provider: asyncio.Semaphore(concurrency_per_provider)
        for provider in {model.provider for model in models}
    }
    return list(
        await asyncio.gather(
            *(_run_model(client, model, tasks, semaphores[model.provider]) for model in models)
        )
    )


async def _run_model(
    client: LlmClient, model: ModelRef, tasks: Sequence[GaiaTask], semaphore: asyncio.Semaphore
) -> BenchmarkRun:
    run = await BenchmarkRun.objects.acreate(
        provider=model.provider.value, model=model.name, system_prompt=SYSTEM_PROMPT
    )
    await asyncio.gather(*(_attempt(client, run, task, semaphore) for task in tasks))
    return run


async def _attempt(
    client: LlmClient, run: BenchmarkRun, task: GaiaTask, semaphore: asyncio.Semaphore
) -> None:
    request = CompletionRequest(
        model=run.model_ref,
        system=run.system_prompt,
        messages=(Message(role="user", text=task.question),),
        max_tokens=MAX_TOKENS,
        output_schema=ANSWER_SCHEMA,
    )
    async with semaphore:
        try:
            recorded = await client.complete(request)
        except LlmCallFailedError as exc:
            await BenchmarkAttempt.objects.acreate(
                run=run,
                task=task,
                llm_call_id=exc.call_id,
                outcome=Outcome.FAILED,
                reason=exc.reason,
                is_correct=False,
            )
            return
    await BenchmarkAttempt.objects.acreate(
        run=run,
        task=task,
        llm_call_id=recorded.call_id,
        **_attempt_fields(read_verdict(recorded.completion), task.final_answer),
    )


def _attempt_fields(verdict: Verdict, final_answer: str) -> dict[str, str | bool]:
    match verdict:
        case Answered(prediction):
            return {
                "outcome": Outcome.ANSWERED,
                "prediction": prediction,
                "is_correct": is_correct(prediction, final_answer),
            }
        case Unsolvable(reason):
            return {"outcome": Outcome.UNSOLVABLE, "reason": reason, "is_correct": False}
        case Refused(reason):
            return {"outcome": Outcome.REFUSED, "reason": reason, "is_correct": False}
        case Unusable(reason):
            return {"outcome": Outcome.FAILED, "reason": reason, "is_correct": False}
        case _:
            assert_never(verdict)
