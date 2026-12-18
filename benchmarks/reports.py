from collections.abc import Iterable
from dataclasses import dataclass

from django.db.models import Count, Q, Sum

from benchmarks.models import BenchmarkAttempt, BenchmarkRun, Outcome


@dataclass(frozen=True)
class RunSummary:
    run: BenchmarkRun
    total: int
    correct: int
    judged_solvable: int
    unsolvable: int
    refused: int
    failed: int
    input_tokens: int
    output_tokens: int
    duration_ms: int

    @property
    def accuracy_percent(self) -> int:
        return _percent(self.correct, self.total)

    @property
    def judged_solvable_percent(self) -> int:
        return _percent(self.judged_solvable, self.total)


def summarize(runs: Iterable[BenchmarkRun]) -> list[RunSummary]:
    runs = list(runs)
    counts = {
        row["run_id"]: row
        for row in BenchmarkAttempt.objects.filter(run__in=runs)
        .values("run_id")
        .annotate(
            total=Count("id"),
            correct=Count("id", filter=Q(is_correct=True)),
            judged_solvable=Count("id", filter=Q(outcome=Outcome.ANSWERED)),
            unsolvable=Count("id", filter=Q(outcome=Outcome.UNSOLVABLE)),
            refused=Count("id", filter=Q(outcome=Outcome.REFUSED)),
            failed=Count("id", filter=Q(outcome=Outcome.FAILED)),
            input_tokens=Sum("llm_call__input_tokens"),
            output_tokens=Sum("llm_call__output_tokens"),
            duration_ms=Sum("llm_call__duration_ms"),
        )
    }
    summaries = []
    for run in runs:
        row = counts.get(run.pk)
        if row is None:
            summaries.append(RunSummary(run, 0, 0, 0, 0, 0, 0, 0, 0, 0))
            continue
        summaries.append(
            RunSummary(
                run=run,
                total=row["total"],
                correct=row["correct"],
                judged_solvable=row["judged_solvable"],
                unsolvable=row["unsolvable"],
                refused=row["refused"],
                failed=row["failed"],
                input_tokens=row["input_tokens"] or 0,
                output_tokens=row["output_tokens"] or 0,
                duration_ms=row["duration_ms"] or 0,
            )
        )
    return summaries


def _percent(part: int, whole: int) -> int:
    return round(100 * part / whole) if whole else 0
