"""Prism 配置层。

配置管理、环境变量。
Feature Flags 暂未实现，保留扩展点。
"""

from .settings import PrismSettings

# from .features import FeatureFlags  # 暂未实现

__all__ = [
    "PrismSettings",
]
