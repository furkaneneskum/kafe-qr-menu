"""Kafe bilgileri: menüde görünen Instagram ve telefon."""

import re
import sqlite3

KEYS = ("instagram", "phone")


def get_info(conn: sqlite3.Connection) -> dict:
    info = {k: "" for k in KEYS}
    for row in conn.execute("SELECT key, value FROM site_settings"):
        if row["key"] in info:
            info[row["key"]] = row["value"]
    return info


def set_info(conn: sqlite3.Connection, instagram: str, phone: str) -> dict:
    # Instagram: kullanıcı adı ya da tam adres yazılabilir; sadece kullanıcı adı saklanır.
    handle = instagram.strip().rstrip("/").split("/")[-1].lstrip("@")
    handle = re.sub(r"[^A-Za-z0-9_.]", "", handle)
    values = {"instagram": handle, "phone": phone.strip()}
    for key, value in values.items():
        conn.execute(
            "INSERT INTO site_settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))
    return values
