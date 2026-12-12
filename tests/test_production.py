"""Canlı ortam güvenlik ayarları ve giriş deneme sınırı."""

import pytest

from app.config import DEV_SECRET_KEY, ConfigError, load_settings
from app.rate_limit import LoginLimiter

GOOD = {
    "KAFE_ENV": "production",
    "KAFE_SECRET_KEY": "x" * 48,
    "KAFE_PUBLIC_BASE_URL": "https://menu.ornekkafe.com/",
}


def _env(monkeypatch, values):
    for key in ("KAFE_ENV", "KAFE_SECRET_KEY", "KAFE_PUBLIC_BASE_URL", "KAFE_PASSWORD_ITERATIONS"):
        monkeypatch.delenv(key, raising=False)
    for key, value in values.items():
        monkeypatch.setenv(key, value)


def test_development_defaults_are_allowed(monkeypatch):
    _env(monkeypatch, {})
    settings = load_settings()
    assert not settings.is_production
    assert settings.secret_key == DEV_SECRET_KEY


def test_production_with_good_settings(monkeypatch):
    _env(monkeypatch, GOOD)
    settings = load_settings()
    assert settings.is_production
    assert settings.public_base_url == "https://menu.ornekkafe.com"  # sondaki / atılır


@pytest.mark.parametrize("override", [
    {"KAFE_SECRET_KEY": DEV_SECRET_KEY},
    {"KAFE_SECRET_KEY": "kisa"},
    {"KAFE_PUBLIC_BASE_URL": "http://localhost:8000"},
    {"KAFE_PASSWORD_ITERATIONS": "1000"},
])
def test_production_refuses_unsafe_settings(monkeypatch, override):
    _env(monkeypatch, {**GOOD, **override})
    with pytest.raises(ConfigError):
        load_settings()


def test_production_seed_requires_real_passwords(monkeypatch, tmp_path):
    from app import seed
    _env(monkeypatch, GOOD)
    monkeypatch.setenv("KAFE_DB_PATH", str(tmp_path / "canli" / "kafe.db"))
    monkeypatch.delenv("KAFE_ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("KAFE_STAFF_PASSWORD", raising=False)
    with pytest.raises(ConfigError):
        seed.seed()
    monkeypatch.setenv("KAFE_ADMIN_PASSWORD", "guclu-admin-parolasi")
    monkeypatch.setenv("KAFE_STAFF_PASSWORD", "guclu-mutfak-parolasi")
    monkeypatch.setenv("KAFE_PASSWORD_ITERATIONS", "100000")
    seed.seed()  # klasör yoksa da oluşturulmalı
    assert (tmp_path / "canli" / "kafe.db").exists()
    seed.seed()  # ikinci çalıştırma hiçbir şeyi bozmaz


def test_login_limiter():
    limiter = LoginLimiter(max_failures=3, window_seconds=60)
    for t in (0, 1, 2):
        assert not limiter.is_blocked("ip:admin", now=t)
        limiter.record_failure("ip:admin", now=t)
    assert limiter.is_blocked("ip:admin", now=3)
    assert not limiter.is_blocked("ip:mutfak", now=3)   # başka hesap etkilenmez
    assert not limiter.is_blocked("ip:admin", now=100)  # süre dolunca açılır
    limiter.record_failure("ip:admin", now=100)
    limiter.reset("ip:admin")                           # başarılı giriş sıfırlar
    assert not limiter.is_blocked("ip:admin", now=101)
