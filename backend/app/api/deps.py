"""
FastAPI Bağımlılıkları
========================

Veritabanı oturumu, kimlik doğrulama ve **kapsam denetimi**.

Yetki kontrolü rota gövdesinde `if` ile değil, bağımlılık enjeksiyonuyla
yapılır: bir rotanın hangi yetkiyi gerektirdiği imzasına bakınca görülür ve
unutulması zorlaşır.

Kapsam kuralı
-------------
`SITE_ADMIN` ve `USER` rolleri **yalnızca kendi yerleşkelerinde** işlem
yapabilir. Bu kısıt arayüzde menü gizleyerek değil, burada zorlanır —
arayüzde gizlemek bir güvenlik önlemi değildir, yalnızca kolaylıktır.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Query, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.enums import ADMIN_ROLES, SITE_SCOPED_ROLES, UserRole, UserStatus
from ..db.base import SessionLocal
from ..db.models import User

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

    Jeton geçerli olsa bile kullanıcının hâlâ var, etkin ve ONAYLI olduğu
    her istekte denetlenir: askıya alınan bir hesabın elindeki jeton süresi
    dolana kadar geçerli kalmamalıdır.
    """
    from ..security import AuthError, decode_access_token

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

    if user.status != UserStatus.ACTIVE.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Hesabınız henüz onaylanmadı veya askıya alındı.",
        )

    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


# ---------------------------------------------------------------------------
# Rol denetimi
# ---------------------------------------------------------------------------

def require_admin(user: CurrentUser) -> User:
    """Yönetim işlemi yapabilen roller (sistem veya yerleşke yöneticisi).

    401 (kimliğini doğrula) ile 403 (kimliğin doğru ama yetkin yok) ayrımı
    korunur; arayüz bu ikisine farklı tepki verir.
    """
    if user.role not in ADMIN_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu işlem için yönetici yetkisi gereklidir.",
        )
    return user


def require_super_admin(user: CurrentUser) -> User:
    """Yalnızca sistem yöneticisi: katalog, kategori parametreleri, yerleşke
    yöneticisi onayı gibi sistem geneli işlemler."""
    if user.role != UserRole.SUPER_ADMIN.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu işlem için sistem yöneticisi yetkisi gereklidir.",
        )
    return user


AdminUser = Annotated[User, Depends(require_admin)]
SuperAdminUser = Annotated[User, Depends(require_super_admin)]


# ---------------------------------------------------------------------------
# Kapsam denetimi
# ---------------------------------------------------------------------------

def is_site_scoped(user: User) -> bool:
    return user.role in SITE_SCOPED_ROLES


def assert_site_access(user: User, site_id: int | None) -> None:
    """Kullanıcının bu yerleşkede işlem yapma yetkisi var mı?

    Kapsamı sınırlı bir kullanıcı başka bir yerleşkeye dokunmaya çalışırsa
    403 döner. Yerleşkesi atanmamış (ama kapsamı sınırlı) bir hesap hiçbir
    yerleşkede işlem yapamaz — bu bir veri hatasıdır ve sessizce geçilmemeli.
    """
    if not is_site_scoped(user):
        return

    if user.site_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Hesabınıza bir yerleşke atanmamış. Lütfen sistem yöneticisiyle "
                "iletişime geçin."
            ),
        )

    if site_id is not None and site_id != user.site_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Yalnızca kendi yerleşkeniz için işlem yapabilirsiniz.",
        )


def resolve_site_scope(user: User, requested_site_id: int | None) -> int | None:
    """Sorgudaki yerleşke filtresini kullanıcının kapsamına göre çözer.

    * Kapsamı sınırlı kullanıcı: her zaman KENDİ yerleşkesi. İstediği filtre
      farklıysa 403; hiç filtre vermediyse sessizce kendi yerleşkesine
      daraltılır (böylece arayüz her istekte site_id göndermek zorunda kalmaz).
    * Sistem yöneticisi / görüntüleyici: istediği yerleşke, ya da tümü (None).
    """
    if not is_site_scoped(user):
        return requested_site_id

    assert_site_access(user, requested_site_id)
    return user.site_id


def scoped_site_id(
    user: CurrentUser,
    site_id: int | None = Query(None, description="Yerleşke filtresi"),
) -> int | None:
    """Rota imzasında doğrudan kullanılabilen kapsam çözücü bağımlılık."""
    return resolve_site_scope(user, site_id)


ScopedSiteId = Annotated[int | None, Depends(scoped_site_id)]
