"""Yönetim paneli: sadece admin rolü.

Veri değiştiren her endpoint işini "with conn:" bloğu içinde yapar:
blok hatasız biterse kaydedilir (commit), hata olursa geri alınır (rollback).
"""

import sqlite3
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, Response, status

from app.api.deps import get_db, get_settings, require_admin
from app.config import Settings
from app.errors import BusinessRuleError
from app.models import (CategoryIn, CategoryUpdate, ImageUpload, MenuItemIn, MenuItemUpdate,
                        SiteInfoIn, TableIn, TableUpdate, UserCreate, UserUpdate)
from app.qrcode_svg import qr_svg
from app.services import images, memories, menu, orders, reports, site, tables, users

router = APIRouter(prefix="/api/admin", tags=["Yönetim"], dependencies=[Depends(require_admin)])


# --- Kategoriler ---------------------------------------------------------------

@router.get("/categories")
def list_categories(conn: sqlite3.Connection = Depends(get_db)):
    return menu.list_categories(conn)


@router.post("/categories", status_code=status.HTTP_201_CREATED)
def create_category(body: CategoryIn, conn: sqlite3.Connection = Depends(get_db)):
    with conn:
        return menu.create_category(conn, body.name, body.sort_order)


@router.patch("/categories/{category_id}")
def update_category(category_id: int, body: CategoryUpdate,
                    conn: sqlite3.Connection = Depends(get_db)):
    # exclude_unset: sadece istemcinin gerçekten gönderdiği alanlar.
    with conn:
        return menu.update_category(conn, category_id, **body.model_dump(exclude_unset=True))


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(category_id: int, conn: sqlite3.Connection = Depends(get_db)):
    with conn:
        menu.delete_category(conn, category_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Ürünler -------------------------------------------------------------------

@router.get("/items")
def list_items(conn: sqlite3.Connection = Depends(get_db)):
    return menu.list_items(conn)


@router.post("/items", status_code=status.HTTP_201_CREATED)
def create_item(body: MenuItemIn, conn: sqlite3.Connection = Depends(get_db)):
    with conn:
        return menu.create_item(conn, **body.model_dump())


@router.patch("/items/{item_id}")
def update_item(item_id: int, body: MenuItemUpdate, conn: sqlite3.Connection = Depends(get_db)):
    fields = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    with conn:
        return menu.update_item(conn, item_id, **fields)


@router.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item_id: int, conn: sqlite3.Connection = Depends(get_db),
                settings: Settings = Depends(get_settings)):
    with conn:
        image = menu.delete_item(conn, item_id)
    images.delete_image_file(image, Path(settings.upload_dir))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/items/{item_id}/image")
def upload_item_image(item_id: int, body: ImageUpload, conn: sqlite3.Connection = Depends(get_db),
                      settings: Settings = Depends(get_settings)):
    with conn:
        return images.save_item_image(conn, item_id, body.data_url, Path(settings.upload_dir))


@router.delete("/items/{item_id}/image")
def remove_item_image(item_id: int, conn: sqlite3.Connection = Depends(get_db),
                      settings: Settings = Depends(get_settings)):
    with conn:
        return images.remove_item_image(conn, item_id, Path(settings.upload_dir))


# --- Kafe bilgileri -------------------------------------------------------------

@router.get("/site")
def get_site(conn: sqlite3.Connection = Depends(get_db)):
    return site.get_info(conn)


@router.put("/site")
def put_site(body: SiteInfoIn, conn: sqlite3.Connection = Depends(get_db)):
    with conn:
        return site.set_info(conn, body.instagram, body.phone)


# --- Anı fotoğrafları ---------------------------------------------------------

@router.get("/memories")
def list_memories(conn: sqlite3.Connection = Depends(get_db)):
    return memories.list_memories(conn, limit=200)


@router.delete("/memories/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory(memory_id: int, conn: sqlite3.Connection = Depends(get_db),
                  settings: Settings = Depends(get_settings)):
    with conn:
        memories.delete_memory(conn, memory_id, Path(settings.upload_dir))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Masalar -------------------------------------------------------------------

def _with_url(table: dict, settings: Settings) -> dict:
    # QR kodun içine yazılacak link ve o linkin QR görüntüsü (SVG).
    # QR sunucuda üretildiği için internet olmadan da yazdırılabilir.
    url = f"{settings.public_base_url}/menu.html?t={table['qr_token']}"
    return {**table, "menu_url": url, "qr_svg": qr_svg(url)}


@router.get("/tables")
def list_tables(conn: sqlite3.Connection = Depends(get_db),
                settings: Settings = Depends(get_settings)):
    return [_with_url(t, settings) for t in tables.list_tables(conn)]


@router.post("/tables", status_code=status.HTTP_201_CREATED)
def create_table(body: TableIn, conn: sqlite3.Connection = Depends(get_db),
                 settings: Settings = Depends(get_settings)):
    with conn:
        return _with_url(tables.create_table(conn, body.name), settings)


@router.patch("/tables/{table_id}")
def update_table(table_id: int, body: TableUpdate, conn: sqlite3.Connection = Depends(get_db),
                 settings: Settings = Depends(get_settings)):
    with conn:
        return _with_url(tables.update_table(conn, table_id, body.name, body.is_active), settings)


@router.post("/tables/{table_id}/regenerate-token")
def regenerate_token(table_id: int, conn: sqlite3.Connection = Depends(get_db),
                     settings: Settings = Depends(get_settings)):
    with conn:
        return _with_url(tables.regenerate_token(conn, table_id), settings)


# --- Kullanıcılar --------------------------------------------------------------

@router.get("/users")
def list_users(conn: sqlite3.Connection = Depends(get_db)):
    return users.list_users(conn)


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, conn: sqlite3.Connection = Depends(get_db),
                settings: Settings = Depends(get_settings)):
    with conn:
        return users.create_user(conn, body.username, body.password, body.role,
                                 settings.password_iterations)


@router.patch("/users/{user_id}")
def update_user(user_id: int, body: UserUpdate, conn: sqlite3.Connection = Depends(get_db),
                admin: dict = Depends(require_admin),
                settings: Settings = Depends(get_settings)):
    if user_id == admin["id"] and body.is_active is False:
        raise BusinessRuleError("Kendi hesabınızı pasifleştiremezsiniz.")
    with conn:
        user = users.get_user(conn, user_id)
        if body.password is not None:
            user = users.set_password(conn, user_id, body.password, settings.password_iterations)
        if body.is_active is not None:
            user = users.set_user_active(conn, user_id, body.is_active)
        return user


# --- Sipariş geçmişi ve rapor --------------------------------------------------

@router.get("/orders")
def order_history(day: date | None = None, status: str | None = None,
                  conn: sqlite3.Connection = Depends(get_db),
                  settings: Settings = Depends(get_settings)):
    if status is not None and status not in orders.ALLOWED_TRANSITIONS:
        raise BusinessRuleError(f"Geçersiz durum: {status}")
    day = day or reports.today_local(settings.timezone)
    start, end = reports.local_day_range_utc(day, settings.timezone)
    return orders.list_orders_between(conn, start, end, status)


@router.get("/reports/daily")
def daily_report(day: date | None = None, conn: sqlite3.Connection = Depends(get_db),
                 settings: Settings = Depends(get_settings)):
    # Gün verilmezse kafenin yerel saatine göre "bugün".
    day = day or reports.today_local(settings.timezone)
    return reports.daily_summary(conn, day, settings.timezone)
