import pytest

from factory.run_lock import LOCK_ENV


@pytest.fixture(autouse=True)
def _no_inherited_run_lock(monkeypatch):
    """A test's run lock never leaks into the next test through os.environ."""
    monkeypatch.setenv(LOCK_ENV, "")


@pytest.fixture(autouse=True)
def _network_is_ready(monkeypatch):
    """Never probe the real network from a CLI test; tests opt into fakes."""
    import factory.main as main_module

    monkeypatch.setattr(main_module, "wait_for_network", lambda: None)
