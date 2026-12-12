import hmac
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import get_current_user, get_db, get_settings
from app.config import Settings
from app.errors import BusinessRuleError
from app.models import LoginIn, PasswordChangeIn, SetupIn
from app.security import create_access_token
from app.services import users

router = APIRouter(prefix="/api/auth", tags=["Giriş"])

TOO_MANY = "Çok fazla hatalı deneme. Birkaç dakika sonra tekrar deneyin."


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "?"


def _token_response(user: dict, settings: Settings) -> dict:
    token = create_access_token(user["id"], user["role"], settings.secret_key,
                                settings.token_minutes)
    return {"access_token": token, "token_type": "bearer", "user": user}


@router.post("/login")
def login(body: LoginIn, request: Request, conn: sqlite3.Connection = Depends(get_db),
          settings: Settings = Depends(get_settings)):
    limiter = request.app.state.login_limiter
    key = f"{_client_ip(request)}:{body.username.strip().lower()}"
    if limiter.is_blocked(key):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=TOO_MANY)

    user = users.authenticate(conn, body.username, body.password)
    if user is None:
        limiter.record_failure(key)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Kullanıcı adı veya parola hatalı.")
    limiter.reset(key)
    return _token_response(user, settings)


@router.get("/me")
def me(user: dict = Depends(get_current_user)):
    return user


@router.get("/setup")
def setup_status(conn: sqlite3.Connection = Depends(get_db),
                 settings: Settings = Depends(get_settings)):
    """Panel açılırken sorulur: hiç hesap yoksa giriş yerine kurulum formu gösterilir."""
    needed = users.count_users(conn) == 0
    return {"needed": needed, "enabled": needed and bool(settings.setup_code)}


@router.post("/setup")
def setup(body: SetupIn, request: Request, conn: sqlite3.Connection = Depends(get_db),
          settings: Settings = Depends(get_settings)):
    """İlk yöneticiyi oluşturur. Yalnızca hiç hesap yokken ve doğru kurulum koduyla çalışır."""
    if users.count_users(conn) > 0:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Kurulum zaten yapılmış.")
    if len(settings.setup_code) < 8:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Kurulum kapalı: sunucuda KAFE_SETUP_CODE (en az 8 karakter) ayarlanmamış.")
    limiter = request.app.state.login_limiter
    key = f"setup:{_client_ip(request)}"
    if limiter.is_blocked(key):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=TOO_MANY)
    # compare_digest: karşılaştırma süresi koddan bir şey sızdırmasın.
    if not hmac.compare_digest(body.setup_code.encode(), settings.setup_code.encode()):
        limiter.record_failure(key)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Kurulum kodu hatalı.")
    with conn:
        user = users.create_first_admin(conn, body.username, body.password,
                                        settings.password_iterations)
    limiter.reset(key)
    return _token_response(user, settings)


@router.post("/password")
def change_own_password(body: PasswordChangeIn, request: Request,
                        user: dict = Depends(get_current_user),
                        conn: sqlite3.Connection = Depends(get_db),
                        settings: Settings = Depends(get_settings)):
    """Her kullanıcı kendi parolasını, mevcut parolasını bilerek değiştirir."""
    limiter = request.app.state.login_limiter
    key = f"pw:{user['id']}"
    if limiter.is_blocked(key):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=TOO_MANY)
    if users.authenticate(conn, user["username"], body.current_password) is None:
        limiter.record_failure(key)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Mevcut parola hatalı.")
    if body.new_password == body.current_password:
        raise BusinessRuleError("Yeni parola eskisiyle aynı olamaz.")
    with conn:
        users.set_password(conn, user["id"], body.new_password, settings.password_iterations)
    limiter.reset(key)
    return {"ok": True}
