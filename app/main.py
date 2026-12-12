"""Uygulamanın giriş noktası.

Çalıştırmak için:  uvicorn app.main:app --reload
API belgeleri:     http://localhost:8000/docs  (FastAPI otomatik üretir)
"""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import admin, auth, public, staff
from app.config import DEV_SECRET_KEY, Settings, load_settings
from app.database import connect, init_db
from app.errors import AppError, BusinessRuleError, ConflictError, NotFoundError
from app.rate_limit import LoginLimiter

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
logger = logging.getLogger("kafe")

# Hata türü -> HTTP durum kodu. Servis katmanı HTTP bilmez; çeviri burada yapılır.
ERROR_STATUS = {NotFoundError: 404, BusinessRuleError: 400, ConflictError: 409}


def create_app(settings: Settings | None = None) -> FastAPI:
    """Uygulama fabrikası: testler kendi ayarlarıyla (ör. geçici veritabanı) yeni bir
    uygulama oluşturabilsin diye app'i doğrudan değil bir fonksiyonla kuruyoruz."""
    settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Uygulama açılırken bir kez çalışır: tablolar yoksa oluşturulur.
        conn = connect(settings.db_path)
        init_db(conn)
        conn.close()
        if settings.secret_key == DEV_SECRET_KEY:
            logger.warning("KAFE_SECRET_KEY ayarlanmadı; geliştirme anahtarı kullanılıyor.")
        yield

    app = FastAPI(title="Kafe QR Menü ve Sipariş API", version="1.0.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.login_limiter = LoginLimiter(max_failures=5, window_seconds=300)

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError):
        return JSONResponse(status_code=ERROR_STATUS.get(type(exc), 400),
                            content={"detail": exc.message})

    @app.get("/api/health", tags=["Sistem"])
    def health():
        return {"status": "ok"}

    app.include_router(public.router)
    app.include_router(auth.router)
    app.include_router(staff.router)
    app.include_router(admin.router)

    # Yüklenen ürün fotoğrafları (kalıcı diskte).
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/uploads", StaticFiles(directory=upload_dir), name="uploads")

    # Arayüz dosyaları (HTML/CSS/JS). En sona eklenir: önce API yolları eşleşsin.
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
    return app


app = create_app()
