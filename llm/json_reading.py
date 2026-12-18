from llm.types import JsonObject, JsonValue


class MalformedResponseError(ValueError):
    def __init__(self, value: JsonValue, expected: type) -> None:
        super().__init__(f"Expected {expected.__name__}, got {type(value).__name__}")


def as_object(value: JsonValue) -> JsonObject:
    if not isinstance(value, dict):
        raise MalformedResponseError(value, dict)
    return value


def as_list(value: JsonValue) -> list[JsonValue]:
    if not isinstance(value, list):
        raise MalformedResponseError(value, list)
    return value


def as_str(value: JsonValue) -> str:
    if not isinstance(value, str):
        raise MalformedResponseError(value, str)
    return value


def as_int(value: JsonValue) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise MalformedResponseError(value, int)
    return value


def as_bool(value: JsonValue) -> bool:
    if not isinstance(value, bool):
        raise MalformedResponseError(value, bool)
    return value
