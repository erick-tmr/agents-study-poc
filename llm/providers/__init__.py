from collections.abc import Mapping

from llm.providers.anthropic import AnthropicProvider
from llm.providers.base import Provider
from llm.types import ProviderName

PROVIDERS: Mapping[ProviderName, Provider] = {
    ProviderName.ANTHROPIC: AnthropicProvider(),
}
