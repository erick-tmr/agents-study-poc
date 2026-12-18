from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render

from benchmarks.models import BenchmarkRun
from benchmarks.reports import summarize
from llm.models import LlmCall

RECENT_CALLS = 100


def home(request: HttpRequest) -> HttpResponse:
    return render(request, "web/home.html")


def benchmark_runs(request: HttpRequest) -> HttpResponse:
    runs = BenchmarkRun.objects.all()
    selected = [part for part in request.GET.get("runs", "").split(",") if part.isdigit()]
    if selected:
        runs = runs.filter(pk__in=selected)
    return render(request, "web/benchmark_runs.html", {"summaries": summarize(runs)})


def benchmark_run(request: HttpRequest, run_id: int) -> HttpResponse:
    run = get_object_or_404(BenchmarkRun, pk=run_id)
    attempts = run.attempts.select_related("task", "llm_call")
    return render(
        request,
        "web/benchmark_run.html",
        {"summary": summarize([run])[0], "attempts": attempts},
    )


def llm_calls(request: HttpRequest) -> HttpResponse:
    calls = LlmCall.objects.all()[:RECENT_CALLS]
    return render(request, "web/llm_calls.html", {"calls": calls})
