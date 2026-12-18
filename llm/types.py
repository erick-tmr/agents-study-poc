from dataclasses import dataclass
from enum import StrEnum
from typing import Literal, Self

type JsonValue = bool | int | float | str | list[JsonValue] | dict[str, JsonValue] | None
type JsonObject = dict[str, JsonValue]


class ProviderName(StrEnum):
    ANTHROPIC = "anthropic"


class InvalidModelRefError(ValueError):
    def __init__(self, value: str) -> None:
        super().__init__(f"Expected 'provider:model' with a known provider, got {value!r}")


@dataclass(frozen=True)
class ModelRef:
    provider: ProviderName
    name: str

    @classmethod
    def parse(cls, value: str) -> Self:
        provider, separator, name = value.partition(":")
        if not separator or not name or provider not in ProviderName:
            raise InvalidModelRefError(value)
        return cls(ProviderName(provider), name)

    def __str__(self) -> str:
        return f"{self.provider}:{self.name}"


@dataclass(frozen=True)
class Message:
    role: Literal["user", "assistant"]
    text: str


@dataclass(frozen=True)
class OutputSchema:
    name: str
    schema: JsonObject


@dataclass(frozen=True)
class CompletionRequest:
    model: ModelRef
    system: str
    messages: tuple[Message, ...]
    max_tokens: int
    output_schema: OutputSchema | None = None


class StopReason(StrEnum):
    COMPLETE = "complete"
    MAX_TOKENS = "max_tokens"
    REFUSAL = "refusal"
    OTHER = "other"


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class Completion:
    text: str
    stop_reason: StopReason
    usage: Usage
