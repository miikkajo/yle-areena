"""
Enable the server's test fixture and give the tests a provider instance.

`mass` gives a started server in dev mode with this repository as its local provider folder.
"""

import asyncio
from unittest.mock import AsyncMock, Mock

import pytest

from music_assistant.helpers.throttle_retry import ThrottlerManager
from yle_areena import SUPPORTED_FEATURES, YleAreenaProvider
from yle_areena.constants import CONF_LANGUAGE, DOMAIN

pytest_plugins = ["music_assistant.testing"]


@pytest.fixture
def provider() -> YleAreenaProvider:
    """Create a real provider instance with its network and cache dependencies mocked."""
    mass = Mock()
    mass.cache = AsyncMock()
    manifest = Mock()
    manifest.domain = DOMAIN
    config = Mock()
    config.instance_id = DOMAIN
    config.get_value.side_effect = lambda key, default=None: {
        "log_level": "GLOBAL",
        CONF_LANGUAGE: "fi",
    }.get(key, default)
    instance = YleAreenaProvider(mass, manifest, config, SUPPORTED_FEATURES)
    instance.language = "fi"
    instance.throttler = ThrottlerManager(rate_limit=20, period=60)
    instance._credentials = None
    instance._credentials_fetched_at = 0.0
    instance._credentials_lock = asyncio.Lock()
    return instance
