import pytest

from app.core.config import get_settings


@pytest.fixture(autouse=True)
def _long_jwt_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests sign tokens with a proper-length key (the default is a placeholder)."""
    monkeypatch.setattr(get_settings(), "jwt_secret", "test-secret-" * 4)
