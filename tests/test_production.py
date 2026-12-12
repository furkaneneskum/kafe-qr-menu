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


def _clean_seed_env(monkeypatch, tmp_path):
    _env(monkeypatch, GOOD)
    monkeypatch.setenv("KAFE_DB_PATH", str(tmp_path / "canli" / "kafe.db"))
    monkeypatch.setenv("KAFE_PASSWORD_ITERATIONS", "100000")
    for key in ("KAFE_ADMIN_PASSWORD", "KAFE_STAFF_PASSWORD", "KAFE_SETUP_CODE",
                "KAFE_RESET_USER", "KAFE_RESET_PASSWORD"):
        monkeypatch.delenv(key, raising=False)


def test_production_seed_needs_setup_code_or_passwords(monkeypatch, tmp_path):
    from app import seed
    _clean_seed_env(monkeypatch, tmp_path)
    with pytest.raises(ConfigError):       # ne kurulum kodu ne parola: hesap açılamaz
        seed.seed()
    monkeypatch.setenv("KAFE_ADMIN_PASSWORD", "kisa")
    monkeypatch.setenv("KAFE_STAFF_PASSWORD", "guclu-mutfak-parolasi")
    with pytest.raises(ConfigError):       # kısa parola kabul edilmez
        seed.seed()


def test_production_seed_with_passwords(monkeypatch, tmp_path):
    from app import seed
    _clean_seed_env(monkeypatch, tmp_path)
    monkeypatch.setenv("KAFE_ADMIN_PASSWORD", "guclu-admin-parolasi")
    monkeypatch.setenv("KAFE_STAFF_PASSWORD", "guclu-mutfak-parolasi")
    seed.seed()  # klasör yoksa da oluşturulmalı
    assert (tmp_path / "canli" / "kafe.db").exists()
    seed.seed()  # ikinci çalıştırma hiçbir şeyi bozmaz


def test_production_seed_with_setup_code_creates_menu_but_no_users(monkeypatch, tmp_path):
    from app import seed
    from app.database import connect
    _clean_seed_env(monkeypatch, tmp_path)
    monkeypatch.setenv("KAFE_SETUP_CODE", "kurulum-kodu-123")
    seed.seed()
    seed.seed()  # tekrar çalışınca menü ikilenmez
    conn = connect(str(tmp_path / "canli" / "kafe.db"))
    assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0] == 4


def test_password_reset_recovery(monkeypatch, tmp_path):
    from app import seed
    from app.database import connect
    from app.security import verify_password
    _clean_seed_env(monkeypatch, tmp_path)
    monkeypatch.setenv("KAFE_ADMIN_PASSWORD", "guclu-admin-parolasi")
    monkeypatch.setenv("KAFE_STAFF_PASSWORD", "guclu-mutfak-parolasi")
    seed.seed()
    monkeypatch.setenv("KAFE_RESET_USER", "Admin")
    monkeypatch.setenv("KAFE_RESET_PASSWORD", "yepyeni-parola-99")
    seed.seed()
    conn = connect(str(tmp_path / "canli" / "kafe.db"))
    h = conn.execute("SELECT password_hash FROM users WHERE username='admin'").fetchone()[0]
    assert verify_password("yepyeni-parola-99", h)
    assert not verify_password("guclu-admin-parolasi", h)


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
