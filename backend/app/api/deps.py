"""
FastAPI Bağımlılıkları
========================

Veritabanı oturumu ve kimlik/yetki denetimi. Rotalar bu bağımlılıkları
imzalarında bildirir; yetki kontrolü rota gövdesinde `if` ile değil,
bağımlılık enjeksiyonuyla yapılır. Böylece bir rotanın admin gerektirdiği
imzasına bakınca görülür ve unutulması zorlaşır.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.enums import UserRole
from ..db.base import SessionLocal
from ..db.models import User
from ..security import AuthError, decode_access_token

#: tokenUrl, Swagger arayüzündeki "Authorize" düğmesinin hangi uç noktaya
#: gideceğini belirler.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/token", auto_error=False)


def get_db() -> Iterator[Session]:
    """İstek başına bir veritabanı oturumu."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(
    session: DbSession,
    token: Annotated[str | None, Depends(oauth2_scheme)] = None,
) -> User:
    """Jetonu doğrular ve kullanıcıyı döndürür.

    Jeton geçerli olsa bile kullanıcının hâlâ var ve etkin olduğu her
    istekte denetlenir; devre dışı bırakılan bir hesabın elindeki jeton
    süresi dolana kadar geçerli kalmasın.
    """
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Bu işlem için giriş yapmalısınız.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if not token:
        raise unauthorized

    try:
        payload = decode_access_token(token)
    except AuthError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = session.scalar(select(User).where(User.username == payload["sub"]))
    if user is None or not user.is_active:
        raise unauthorized

    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_admin(user: CurrentUser) -> User:
    """Yalnızca Yönetici rolüne izin verir.

    401 (kimliğini doğrula) ile 403 (kimliğin doğru ama yetkin yok)
    ayrımı korunur; arayüz bu ikisine farklı tepki verir — birincisinde
    giriş ekranına yönlendirir, ikincisinde hata gösterir.
    """
    if user.role != UserRole.ADMIN.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu işlem için yönetici yetkisi gereklidir.",
        )
    return user


AdminUser = Annotated[User, Depends(require_admin)]
