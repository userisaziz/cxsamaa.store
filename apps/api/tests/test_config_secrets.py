"""Non-development environments refuse to start on a guessable JWT secret."""

import pytest
from pydantic import ValidationError

from src.config import DEFAULT_JWT_SECRET, Settings


def test_production_with_default_secret_refuses_to_start():
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        Settings(app_env="production", jwt_secret=DEFAULT_JWT_SECRET, _env_file=None)


def test_production_with_short_secret_refuses_to_start():
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        Settings(app_env="production", jwt_secret="short", _env_file=None)


def test_production_with_strong_secret_starts():
    s = Settings(app_env="production", jwt_secret="x" * 48, _env_file=None)
    assert s.jwt_secret == "x" * 48


def test_development_allows_default_secret():
    assert Settings(app_env="development", _env_file=None).jwt_secret == DEFAULT_JWT_SECRET


def test_debug_is_off_by_default():
    assert Settings(_env_file=None).app_debug is False
