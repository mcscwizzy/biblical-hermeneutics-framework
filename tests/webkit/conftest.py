from __future__ import annotations

import pytest

from tests.playwright.support import isolated_app_server


@pytest.fixture(scope="session")
def webkit_base_url():
    """Serve a production-like app with public research and the CSP middleware."""

    with isolated_app_server(
        prefix="webkit-research-",
        test_mode=False,
        explorer_enabled=True,
        editorial_preview_enabled=False,
        environment="local",
    ) as base_url:
        yield base_url
