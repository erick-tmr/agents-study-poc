import asyncio
from argparse import ArgumentParser, ArgumentTypeError
from collections.abc import Mapping
from dataclasses import dataclass

from django.core.management.base import BaseCommand, CommandError

from benchmarks.models import BenchmarkRun, GaiaTask
from benchmarks.reports import RunSummary, summarize
from benchmarks.runner import run_benchmark
from llm.client import LlmClient, new_http_client
from llm.config import ProviderNotConfiguredError, provider_config
from llm.types import InvalidModelRefError, ModelRef


@dataclass(frozen=True)
class RunOptions:
    models: list[ModelRef]
    level: int
    limit: int
    concurrency: int


def model_argument(value: str) -> ModelRef:
    try:
        return ModelRef.parse(value)
    except InvalidModelRefError as exc:
        raise ArgumentTypeError(str(exc)) from exc


def read_options(options: Mapping[str, object]) -> RunOptions:
    models, level, limit, concurrency = (
        options["model"],
        options["level"],
        options["limit"],
        options["concurrency"],
    )
    if not (
        isinstance(models, list)
        and all(isinstance(model, ModelRef) for model in models)
        and isinstance(level, int)
        and isinstance(limit, int)
        and isinstance(concurrency, int)
    ):
        message = f"Unexpected option types: {dict(options)!r}"
        raise CommandError(message)
    return RunOptions(models=list(models), level=level, limit=limit, concurrency=concurrency)


class Command(BaseCommand):
    help = "Ask each model the GAIA questions without tools and grade the answers."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument(
            "--model",
            type=model_argument,
            action="append",
            required=True,
            help="provider:model, for example anthropic:claude-haiku-5-5. Repeat for more.",
        )
        parser.add_argument("--level", type=int, choices=(1, 2, 3), default=1)
        parser.add_argument("--limit", type=int, default=20)
        parser.add_argument("--concurrency", type=int, default=5, help="Requests per provider.")

    def handle(self, *_args: object, **options: object) -> None:
        run_options = read_options(options)
        for model in run_options.models:
            try:
                provider_config(model.provider)
            except ProviderNotConfiguredError as exc:
                raise CommandError(str(exc)) from exc
        tasks = list(GaiaTask.objects.filter(level=run_options.level)[: run_options.limit])
        if not tasks:
            message = "No GAIA tasks in the database. Run `make gaia-load` first."
            raise CommandError(message)
        runs = asyncio.run(self._run(run_options, tasks))
        self._report(runs)

    async def _run(self, run_options: RunOptions, tasks: list[GaiaTask]) -> list[BenchmarkRun]:
        async with new_http_client() as http:
            return await run_benchmark(
                LlmClient(http), run_options.models, tasks, run_options.concurrency
            )

    def _report(self, runs: list[BenchmarkRun]) -> None:
        self.stdout.write(
            f"{'Model':<40} {'Accuracy':>14} {'Judged solvable':>16} {'Refused':>8} {'Failed':>7}"
        )
        for summary in summarize(runs):
            accuracy = f"{summary.correct}/{summary.total} ({_percent(summary)})"
            self.stdout.write(
                f"{summary.run.model_ref!s:<40} {accuracy:>14} "
                f"{summary.judged_solvable:>16} {summary.refused:>8} {summary.failed:>7}"
            )
        ids = ",".join(str(run.pk) for run in runs)
        self.stdout.write(f"Inspect: http://localhost:8000/benchmarks/?runs={ids}")


def _percent(summary: RunSummary) -> str:
    return f"{summary.correct / summary.total:.0%}" if summary.total else "n/a"
