import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import get_current_user, get_db, get_settings
from app.config import Settings
from app.models import LoginIn
from app.security import create_access_token
from app.services import users

router = APIRouter(prefix="/api/auth", tags=["Giriş"])


@router.post("/login")
def login(body: LoginIn, request: Request, conn: sqlite3.Connection = Depends(get_db),
          settings: Settings = Depends(get_settings)):
    limiter = request.app.state.login_limiter
    client_ip = request.client.host if request.client else "?"
    key = f"{client_ip}:{body.username.strip().lower()}"
    if limiter.is_blocked(key):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                            detail="Çok fazla hatalı deneme. Birkaç dakika sonra tekrar deneyin.")

    user = users.authenticate(conn, body.username, body.password)
    if user is None:
        limiter.record_failure(key)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Kullanıcı adı veya parola hatalı.")
    limiter.reset(key)
    token = create_access_token(user["id"], user["role"], settings.secret_key,
                                settings.token_minutes)
    return {"access_token": token, "token_type": "bearer", "user": user}


@router.get("/me")
def me(user: dict = Depends(get_current_user)):
    return user
