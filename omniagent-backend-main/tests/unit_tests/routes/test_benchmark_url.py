import asyncio
import importlib
import sys
from types import ModuleType, SimpleNamespace


def test_get_benchmark_url(monkeypatch) -> None:
    fake_config = ModuleType("app.core.config")
    fake_config.app_config = SimpleNamespace(
        benchmark_url="https://example.com/grab-bench",
        environment="stg",
    )

    monkeypatch.setitem(sys.modules, "app.core.config", fake_config)
    sys.modules.pop("app.routes.benchmark_url", None)

    route_module = importlib.import_module("app.routes.benchmark_url")
    response = asyncio.run(route_module.get_benchmark_url())

    assert response.url == "https://example.com/grab-bench"
    assert response.environment == "stg"
