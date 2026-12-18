import json
from dataclasses import dataclass

from llm.json_reading import as_bool, as_object, as_str
from llm.types import Completion, OutputSchema, StopReason

SYSTEM_PROMPT = """\
You answer questions from a benchmark for general AI assistants. You have no tools: \
no web access, no attached files and no code execution.

First decide whether you can answer reliably from your own knowledge and reasoning.
- If you can, set is_solvable to true and put the answer in final_answer.
- If you cannot, set is_solvable to false, leave final_answer empty and explain in \
unsolvable_reason what you would need.

final_answer is graded by exact match, so format it like this:
- A number: digits only, with no thousands separators and no units or symbols such as $ \
or %, unless the question asks for them.
- A string: as few words as possible, with no articles and no abbreviations.
- A list: comma-separated, with each element following the rules above."""

ANSWER_SCHEMA = OutputSchema(
    name="gaia_answer",
    schema={
        "type": "object",
        "properties": {
            "is_solvable": {"type": "boolean"},
            "final_answer": {"type": "string"},
            "unsolvable_reason": {"type": "string"},
        },
        "required": ["is_solvable", "final_answer", "unsolvable_reason"],
        "additionalProperties": False,
    },
)

MAX_TOKENS = 16000


@dataclass(frozen=True)
class Answered:
    prediction: str


@dataclass(frozen=True)
class Unsolvable:
    reason: str


@dataclass(frozen=True)
class Refused:
    reason: str


@dataclass(frozen=True)
class Unusable:
    reason: str


type Verdict = Answered | Unsolvable | Refused | Unusable


def read_verdict(completion: Completion) -> Verdict:
    if completion.stop_reason is StopReason.REFUSAL:
        return Refused(completion.text or "The model refused without text.")
    if completion.stop_reason is not StopReason.COMPLETE:
        return Unusable(f"The model stopped with {completion.stop_reason}.")
    try:
        answer = as_object(json.loads(completion.text))
        if as_bool(answer["is_solvable"]):
            return Answered(as_str(answer["final_answer"]))
        return Unsolvable(as_str(answer["unsolvable_reason"]))
    except (ValueError, KeyError) as exc:
        return Unusable(f"The answer does not match the schema: {type(exc).__name__}: {exc}")


def is_correct(prediction: str, final_answer: str) -> bool:
    return prediction.strip().casefold() == final_answer.strip().casefold()
