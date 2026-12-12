import time

import pytest

from app.errors import BusinessRuleError, ConflictError
from app.security import (create_access_token, decode_access_token, hash_password,
                          verify_password)
from app.services import users
from tests.conftest import FAST_ITERATIONS

SECRET = "test-anahtari-en-az-otuz-iki-bayt-uzunlukta"


def test_password_hash_is_salted_and_verifiable():
    h1 = hash_password("gizli-parola", FAST_ITERATIONS)
    h2 = hash_password("gizli-parola", FAST_ITERATIONS)
    assert h1 != h2                     # farklı tuz -> farklı özet
    assert "gizli-parola" not in h1     # düz parola saklanmıyor
    assert verify_password("gizli-parola", h1)
    assert not verify_password("yanlis-parola", h1)
    assert not verify_password("gizli-parola", "bozuk-veri")


def test_token_roundtrip():
    token = create_access_token(7, "staff", SECRET, minutes=5)
    payload = decode_access_token(token, SECRET)
    assert payload["sub"] == "7"
    assert payload["role"] == "staff"


def test_token_with_wrong_key_or_tampering_is_rejected():
    token = create_access_token(7, "staff", SECRET, minutes=5)
    assert decode_access_token(token, "baska-anahtar-bu-da-otuz-iki-bayttan-uzun") is None
    header, payload, signature = token.split(".")
    tampered = ".".join([header, payload[:-2] + "AA", signature])
    assert decode_access_token(tampered, SECRET) is None


def test_expired_token_is_rejected():
    token = create_access_token(7, "staff", SECRET, minutes=-1)
    time.sleep(0.01)
    assert decode_access_token(token, SECRET) is None


def test_create_and_authenticate_user(conn):
    users.create_user(conn, "Mutfak", "parola123", "staff", FAST_ITERATIONS)
    assert users.authenticate(conn, "mutfak", "parola123")["role"] == "staff"
    assert users.authenticate(conn, "mutfak", "yanlis") is None
    assert users.authenticate(conn, "olmayan", "parola123") is None


def test_inactive_user_cannot_login(conn):
    u = users.create_user(conn, "eski", "parola123", "staff", FAST_ITERATIONS)
    users.set_user_active(conn, u["id"], False)
    assert users.authenticate(conn, "eski", "parola123") is None


def test_user_rules(conn):
    with pytest.raises(BusinessRuleError):
        users.create_user(conn, "kisa", "123", "staff", FAST_ITERATIONS)
    with pytest.raises(BusinessRuleError):
        users.create_user(conn, "rol", "parola123", "patron", FAST_ITERATIONS)
    users.create_user(conn, "ayni", "parola123", "staff", FAST_ITERATIONS)
    with pytest.raises(ConflictError):
        users.create_user(conn, "AYNI", "parola123", "staff", FAST_ITERATIONS)
