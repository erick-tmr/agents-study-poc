from typing import Protocol

from llm.types import Completion, CompletionRequest, JsonObject, ProviderName


class Provider(Protocol):
    name: ProviderName
    path: str

    def auth_headers(self, api_key: str) -> dict[str, str]: ...

    def build_body(self, request: CompletionRequest) -> JsonObject: ...

    def parse_response(self, body: JsonObject) -> Completion: ...
