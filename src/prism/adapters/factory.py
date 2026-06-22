"""适配器工厂。

根据配置创建对应的模型适配器实例。
"""

from prism.config.settings import PrismSettings

from .anthropic_adapter import AnthropicCompatibleAdapter
from .base import BaseModelAdapter
from .openai_adapter import OpenAICompatibleAdapter


class AdapterFactory:
    """适配器工厂。

    根据配置创建对应的模型适配器。
    """

    @classmethod
    def create(cls, settings: PrismSettings) -> BaseModelAdapter:
        """根据配置创建适配器。

        Args:
            settings: 应用配置

        Returns:
            BaseModelAdapter: 配置对应的适配器实例
        """
        provider = settings.model_provider.lower()
        model = settings.model_name
        base_url = settings.base_url or ""
        api_key = settings.api_key
        temperature = settings.temperature

        if provider == "openai":
            return OpenAICompatibleAdapter(
                model=model,
                base_url=base_url or "https://api.openai.com",
                api_key=api_key,
                temperature=temperature,
            )
        elif provider == "anthropic":
            return AnthropicCompatibleAdapter(
                model=model,
                base_url=base_url or "https://api.anthropic.com",
                api_key=api_key,
                temperature=temperature,
            )
        else:
            return OpenAICompatibleAdapter(
                model=model,
                base_url=base_url or "https://api.openai.com",
                api_key=api_key,
                temperature=temperature,
            )
