import json

import pytest
from django.db import IntegrityError

from benchmarks.gaia import (
    Answered,
    Refused,
    Unsolvable,
    Unusable,
    Verdict,
    is_correct,
    read_verdict,
)
from benchmarks.gaia_source import parse_row
from benchmarks.models import BenchmarkAttempt, BenchmarkRun, GaiaTask, Outcome
from llm.models import LlmCall
from llm.types import Completion, StopReason, Usage

USAGE = Usage(input_tokens=1, output_tokens=1)


def answer(*, is_solvable: bool, final_answer: str = "", reason: str = "") -> str:
    return json.dumps(
        {"is_solvable": is_solvable, "final_answer": final_answer, "unsolvable_reason": reason}
    )


@pytest.mark.parametrize(
    ("text", "stop_reason", "expected"),
    [
        (answer(is_solvable=True, final_answer="17"), StopReason.COMPLETE, Answered("17")),
        (
            answer(is_solvable=False, reason="needs the web"),
            StopReason.COMPLETE,
            Unsolvable("needs the web"),
        ),
        ("I can't help with that.", StopReason.REFUSAL, Refused("I can't help with that.")),
        ("", StopReason.MAX_TOKENS, Unusable("The model stopped with max_tokens.")),
    ],
)
def test_read_verdict(text: str, stop_reason: StopReason, expected: Verdict) -> None:
    assert read_verdict(Completion(text, stop_reason, USAGE)) == expected


def test_read_verdict_reports_answers_outside_the_schema() -> None:
    verdict = read_verdict(Completion('{"final_answer": 17}', StopReason.COMPLETE, USAGE))

    assert isinstance(verdict, Unusable)


@pytest.mark.parametrize(
    ("prediction", "final_answer"), [(" Right ", "right"), ("PARIS", "Paris"), ("17", " 17")]
)
def test_is_correct_ignores_case_and_outer_whitespace(prediction: str, final_answer: str) -> None:
    assert is_correct(prediction, final_answer)


@pytest.mark.parametrize(
    ("prediction", "final_answer"), [("17 hours", "17"), ("", "17"), ("1,000", "1000")]
)
def test_is_correct_needs_an_exact_match(prediction: str, final_answer: str) -> None:
    assert not is_correct(prediction, final_answer)


def test_parse_row_reads_the_datasets_server_shape() -> None:
    row = parse_row(
        {
            "task_id": "e1fc63a2",
            "Question": "How far?",
            "Level": "1",
            "Final answer": "17",
            "file_name": "",
            "file_path": "",
            "Annotator Metadata": {"Tools": "1. A web browser."},
        }
    )

    assert (row.task_id, row.level, row.final_answer) == ("e1fc63a2", 1, "17")
    assert row.annotator_metadata == {"Tools": "1. A web browser."}


@pytest.mark.django_db
def test_database_refuses_a_correct_attempt_that_was_not_answered() -> None:
    run = BenchmarkRun.objects.create(provider="anthropic", model="m", system_prompt="p")
    task = GaiaTask.objects.create(
        task_id="t", level=1, question="q", final_answer="a", annotator_metadata={}
    )
    call = LlmCall.objects.create(
        provider="anthropic",
        model="m",
        attempt=1,
        request_body="{}",
        status_code=200,
        duration_ms=1,
    )

    with pytest.raises(IntegrityError):
        BenchmarkAttempt.objects.create(
            run=run, task=task, llm_call=call, outcome=Outcome.UNSOLVABLE, is_correct=True
        )
