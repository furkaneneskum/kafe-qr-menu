"""Uygulama ayarları.

Ayarlar ortam değişkenlerinden (environment variables) okunur. Böylece gizli
anahtar gibi bilgiler koda yazılmaz ve aynı kod hem geliştirme hem canlı
ortamda farklı ayarlarla çalışır.

KAFE_ENV=production olduğunda güvenlik açısından kritik ayarlar ZORUNLUDUR:
eksikse uygulama hiç açılmaz. Yanlış ayarla canlıya çıkmaktansa açılmaması iyidir.
"""

import os
from dataclasses import dataclass

DEV_SECRET_KEY = "gelistirme-anahtari-canlida-mutlaka-degistir"


class ConfigError(RuntimeError):
    """Canlı ortamda eksik ya da güvensiz ayar."""


@dataclass(frozen=True)
class Settings:
    cafe_name: str
    db_path: str
    secret_key: str
    token_minutes: int
    timezone: str
    public_base_url: str
    password_iterations: int
    env: str = "development"
    upload_dir: str = "uploads"
    # Canlıda ilk yönetici hesabını açarken sorulan kod (yalnızca hesap yokken kullanılır).
    setup_code: str = ""

    @property
    def is_production(self) -> bool:
        return self.env == "production"


def load_settings() -> Settings:
    db_path = os.environ.get("KAFE_DB_PATH", "kafe.db")
    settings = Settings(
        env=os.environ.get("KAFE_ENV", "development"),
        cafe_name=os.environ.get("KAFE_NAME", "Kafe"),
        db_path=db_path,
        # Fotoğraflar veritabanıyla aynı (kalıcı) diskte, "uploads" klasöründe durur.
        upload_dir=os.environ.get("KAFE_UPLOAD_DIR", os.path.join(os.path.dirname(db_path), "uploads")),
        secret_key=os.environ.get("KAFE_SECRET_KEY", DEV_SECRET_KEY),
        token_minutes=int(os.environ.get("KAFE_TOKEN_MINUTES", "480")),  # bir vardiya
        timezone=os.environ.get("KAFE_TIMEZONE", "Europe/Nicosia"),
        public_base_url=os.environ.get("KAFE_PUBLIC_BASE_URL", "http://localhost:8000").rstrip("/"),
        password_iterations=int(os.environ.get("KAFE_PASSWORD_ITERATIONS", "240000")),
        setup_code=os.environ.get("KAFE_SETUP_CODE", ""),
    )
    if settings.is_production:
        check_production(settings)
    return settings


def check_production(settings: Settings) -> None:
    problems = []
    if settings.secret_key == DEV_SECRET_KEY or len(settings.secret_key) < 32:
        problems.append("KAFE_SECRET_KEY en az 32 karakterlik rastgele bir değer olmalı.")
    if not settings.public_base_url.startswith("https://"):
        problems.append("KAFE_PUBLIC_BASE_URL canlıda https:// ile başlayan gerçek adres olmalı.")
    if settings.password_iterations < 100_000:
        problems.append("KAFE_PASSWORD_ITERATIONS canlıda en az 100000 olmalı.")
    if problems:
        raise ConfigError("Canlı ortam ayarları eksik:\n- " + "\n- ".join(problems))
