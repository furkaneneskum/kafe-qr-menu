"""İstek (request) şemaları.

Pydantic, gelen JSON'u bu sınıflara göre doğrular. Örneğin "quantity" alanına
"iki" yazılırsa FastAPI isteği daha bizim koda ulaşmadan 422 hatasıyla reddeder.
Böylece servis fonksiyonları her zaman doğru tipte veri alır.
"""

from typing import Literal

from pydantic import BaseModel, Field


# --- Kimlik doğrulama ---------------------------------------------------------

class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=200)


class SetupIn(BaseModel):
    """İlk kurulum: hesap yokken ilk yöneticiyi oluşturur."""
    setup_code: str = Field(min_length=1, max_length=200)
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=200)


class PasswordChangeIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=8, max_length=200)


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=200)
    role: Literal["admin", "staff"] = "staff"


class UserUpdate(BaseModel):
    # İkisi de isteğe bağlı: hesabı açıp kapatmak ya da parolayı sıfırlamak için.
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=8, max_length=200)


# --- Menü ----------------------------------------------------------------------

class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    sort_order: int = 0


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    sort_order: int | None = None


class MenuItemIn(BaseModel):
    category_id: int
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=300)
    price_cents: int = Field(ge=0, le=10_000_000)
    is_available: bool = True
    sort_order: int = 0


class MenuItemUpdate(BaseModel):
    # Hepsi isteğe bağlı: PATCH ile sadece değişen alan gönderilir.
    category_id: int | None = None
    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=300)
    price_cents: int | None = Field(default=None, ge=0, le=10_000_000)
    is_available: bool | None = None
    sort_order: int | None = None


class ImageUpload(BaseModel):
    # Tarayıcının ürettiği "data:image/jpeg;base64,..." metni (~2 MB'a kadar).
    data_url: str = Field(min_length=20, max_length=2_800_000)


# --- Masalar -------------------------------------------------------------------

class TableIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)


class TableUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=40)
    is_active: bool | None = None


# --- Siparişler ----------------------------------------------------------------

class OrderLineIn(BaseModel):
    menu_item_id: int
    quantity: int = Field(ge=1, le=20)
    note: str = Field(default="", max_length=120)


class OrderIn(BaseModel):
    # Dikkat: burada fiyat alanı YOK. Fiyatı sunucu belirler.
    items: list[OrderLineIn] = Field(min_length=1, max_length=30)
    note: str = Field(default="", max_length=200)


class StatusUpdate(BaseModel):
    status: Literal["preparing", "ready", "served", "paid", "cancelled"]


class SiteInfoIn(BaseModel):
    instagram: str = Field(default="", max_length=120)
    phone: str = Field(default="", max_length=30, pattern=r"^[0-9+()\s-]*$")


class MemoryIn(BaseModel):
    data_url: str = Field(min_length=20, max_length=2_800_000)
    caption: str = Field(default="", max_length=80)


class ServiceRequestIn(BaseModel):
    kind: Literal["waiter", "bill"]
