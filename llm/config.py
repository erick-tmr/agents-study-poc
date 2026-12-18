from dataclasses import dataclass

from django.conf import settings

from llm.types import ProviderName


@dataclass(frozen=True)
class ProviderConfig:
    base_url: str
    api_key: str


class ProviderNotConfiguredError(RuntimeError):
    def __init__(self, provider: ProviderName) -> None:
        super().__init__(
            f"Provider {provider!r} has no API key. Set it in LLM_PROVIDERS through .env."
        )


def provider_config(provider: ProviderName) -> ProviderConfig:
    entry = settings.LLM_PROVIDERS.get(provider.value, {})
    if not entry.get("api_key"):
        raise ProviderNotConfiguredError(provider)
    return ProviderConfig(base_url=entry["base_url"], api_key=entry["api_key"])
