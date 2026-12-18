from llm.json_reading import as_int, as_list, as_object, as_str
from llm.types import (
    Completion,
    CompletionRequest,
    JsonObject,
    JsonValue,
    ProviderName,
    StopReason,
    Usage,
)

API_VERSION = "2026-10-21"

STOP_REASONS = {
    "end_turn": StopReason.COMPLETE,
    "stop_sequence": StopReason.COMPLETE,
    "max_tokens": StopReason.MAX_TOKENS,
    "refusal": StopReason.REFUSAL,
}


class AnthropicProvider:
    name = ProviderName.ANTHROPIC
    path = "/v1/messages"

    def auth_headers(self, api_key: str) -> dict[str, str]:
        return {"x-api-key": api_key, "anthropic-version": API_VERSION}

    def build_body(self, request: CompletionRequest) -> JsonObject:
        messages: list[JsonValue] = [
            {"role": message.role, "content": message.text} for message in request.messages
        ]
        body: JsonObject = {
            "model": request.model.name,
            "max_tokens": request.max_tokens,
            "messages": messages,
        }
        if request.system:
            body["system"] = request.system
        if request.output_schema is not None:
            body["output_config"] = {
                "format": {"type": "json_schema", "schema": request.output_schema.schema}
            }
        return body

    def parse_response(self, body: JsonObject) -> Completion:
        blocks = [as_object(block) for block in as_list(body["content"])]
        text = "".join(as_str(block["text"]) for block in blocks if block.get("type") == "text")
        usage = as_object(body["usage"])
        return Completion(
            text=text,
            stop_reason=STOP_REASONS.get(as_str(body["stop_reason"]), StopReason.OTHER),
            usage=Usage(
                input_tokens=as_int(usage["input_tokens"]),
                output_tokens=as_int(usage["output_tokens"]),
            ),
        )
