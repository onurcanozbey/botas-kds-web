"""
Kimlik Doğrulama, Kayıt ve Onay Uç Noktaları
==============================================

OAuth2 "password flow": kullanıcı adı + şifre karşılığında imzalı bir JWT
verilir; sonraki isteklerde `Authorization: Bearer <token>` başlığıyla
gönderilir.

**Kayıt akışı.** Kullanıcı kendi hesabını oluşturur ama doğrudan erişim
ALMAZ; kaydı `PENDING` durumunda bekler:

* **Kullanıcı (USER)** kayıtlarını, kendi yerleşkesinin yöneticisi onaylar.
* **Yerleşke yöneticisi (SITE_ADMIN)** kayıtlarını yalnızca sistem
  yöneticisi onaylar — aksi halde herkes kendini yönetici ilan edip sipariş
  yürütebilirdi.

Kapsam notu: kurumsal dizin (LDAP/SSO), çok faktörlü doğrulama ve jeton
iptali kapsam dışıdır.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import or_, select

from ..core.enums import (
    USER_ROLE_LABELS,
    USER_STATUS_LABELS,
    UserRole,
    UserStatus,
    label_for,
)
from ..core.timeutil import utcnow
from ..db.models import Site, User
from ..repositories import audit
from ..schemas import (
    PendingUserOut,
    RegisterRequest,
    RegisterResponse,
    SiteOut,
    TokenResponse,
    UserProfile,
    UserReviewRequest,
)
from ..security import create_access_token, hash_password, verify_password
from .deps import AdminUser, CurrentUser, DbSession
from .site_view import build_site_list

router = APIRouter(prefix="/api/auth", tags=["kimlik"])


def to_profile(user: User) -> UserProfile:
    site = user.site
    return UserProfile(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        email=user.email,
        title=user.title,
        role=user.role,
        role_label=label_for(user.role, USER_ROLE_LABELS),
        status=user.status,
        site_id=user.site_id,
        site_code=site.code if site else None,
        site_name=site.name if site else None,
        is_admin=user.role in {UserRole.SUPER_ADMIN.value, UserRole.SITE_ADMIN.value},
        is_super_admin=user.role == UserRole.SUPER_ADMIN.value,
        is_site_scoped=user.role in {UserRole.SITE_ADMIN.value, UserRole.USER.value},
    )


def _to_pending_out(user: User) -> PendingUserOut:
    return PendingUserOut(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        email=user.email,
        title=user.title,
        phone=user.phone,
        role=user.role,
        role_label=label_for(user.role, USER_ROLE_LABELS),
        status=user.status,
        status_label=label_for(user.status, USER_STATUS_LABELS),
        site_id=user.site_id,
        site_name=user.site.name if user.site else None,
        created_at=user.created_at,
        reviewed_by=user.reviewed_by,
        reviewed_at=user.reviewed_at,
        review_note=user.review_note,
    )


# ---------------------------------------------------------------------------
# Giriş
# ---------------------------------------------------------------------------

@router.post("/token", response_model=TokenResponse)
async def login(
    session: DbSession,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
) -> TokenResponse:
    """Kullanıcı adı/şifre ile giriş yapar ve erişim jetonu döndürür."""
    user = session.scalar(select(User).where(User.username == form.username))

    # Kullanıcı yok ile şifre yanlış AYNI mesajı döndürür: hangi kullanıcı
    # adlarının var olduğunu sızdırmamak için.
    if user is None or not verify_password(form.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Kullanıcı adı veya şifre hatalı.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Onay durumu, şifre doğrulandıktan SONRA denetlenir; aksi halde
    # "bu kullanıcı var ama onaysız" bilgisi şifresiz sızardı.
    if user.status == UserStatus.PENDING.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Kaydınız henüz onaylanmadı. Yerleşke yöneticinizin onayından "
                "sonra giriş yapabilirsiniz."
            ),
        )
    if user.status == UserStatus.REJECTED.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Kayıt talebiniz reddedilmiştir.",
        )
    if not user.can_login:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu hesap askıya alınmış.",
        )

    user.last_login_at = utcnow()
    session.commit()

    token = create_access_token(user.username, user.role)
    return TokenResponse(access_token=token, token_type="bearer", user=to_profile(user))


@router.get("/me", response_model=UserProfile)
async def read_current_user(user: CurrentUser) -> UserProfile:
    """Oturumdaki kullanıcının profili ve kapsamı."""
    return to_profile(user)


# ---------------------------------------------------------------------------
# Kayıt
# ---------------------------------------------------------------------------

@router.get("/sites", response_model=list[SiteOut])
async def list_sites_for_registration(session: DbSession) -> list[SiteOut]:
    """Kayıt formunun yerleşke seçicisi için açık liste.

    Kimlik doğrulaması gerektirmez — kayıt olmadan önce kullanıcı kendi
    yerleşkesini seçebilmeli. Sızan tek bilgi kurumun zaten kamuya açık
    olan birim listesidir; envanter, kullanıcı veya talep verisi içermez.
    """
    return build_site_list(session)


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, session: DbSession) -> RegisterResponse:
    """Yeni kayıt oluşturur. Hesap ONAY BEKLER, doğrudan erişim vermez.

    Kimlik doğrulama gerektirmez — bu, sisteme giriş noktasıdır.
    """
    site = session.get(Site, payload.site_id)
    if site is None or not site.is_active:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Geçerli bir yerleşke seçmelisiniz.",
        )

    existing = session.scalar(
        select(User).where(
            or_(User.username == payload.username, User.email == payload.email)
        )
    )
    if existing is not None:
        # Hangi alanın çakıştığını söylemiyoruz: kayıtlı kullanıcı adı veya
        # e-posta keşfine izin vermemek için.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bu kullanıcı adı veya e-posta adresi zaten kayıtlı.",
        )

    user = User(
        username=payload.username,
        email=payload.email,
        full_name=payload.full_name,
        title=payload.title,
        phone=payload.phone,
        password_hash=hash_password(payload.password),
        role=payload.requested_role,
        site_id=site.id,
        status=UserStatus.PENDING.value,
    )
    session.add(user)
    session.flush()

    audit.record(
        session,
        username=payload.username,
        action="user.register",
        entity_type="user",
        entity_id=user.id,
        detail={"yerleske": site.name, "talep_edilen_rol": payload.requested_role},
    )
    session.commit()

    approver = (
        "sistem yöneticisi"
        if payload.requested_role == UserRole.SITE_ADMIN.value
        else "yerleşke yöneticiniz"
    )
    return RegisterResponse(
        username=user.username,
        full_name=user.full_name,
        site_name=site.name,
        requested_role=payload.requested_role,
        status=UserStatus.PENDING.value,
        message=(
            f"Kaydınız alındı. {site.name} için {approver} onayladıktan sonra "
            "giriş yapabilirsiniz."
        ),
    )


# ---------------------------------------------------------------------------
# Onay yönetimi
# ---------------------------------------------------------------------------

@router.get("/users", response_model=list[PendingUserOut])
async def list_users(
    session: DbSession,
    admin: AdminUser,
    user_status: str | None = Query(None, alias="status", description="Duruma göre filtrele"),
) -> list[PendingUserOut]:
    """Yönetilebilir kullanıcı kayıtları.

    Yerleşke yöneticisi yalnızca KENDİ yerleşkesinin kullanıcılarını görür;
    sistem yöneticisi hepsini görür.
    """
    query = select(User).order_by(User.created_at.desc())

    if admin.role == UserRole.SITE_ADMIN.value:
        query = query.where(
            User.site_id == admin.site_id,
            # Yerleşke yöneticisi başka bir yöneticiyi yönetemez.
            User.role == UserRole.USER.value,
        )
    if user_status:
        query = query.where(User.status == user_status)

    return [_to_pending_out(u) for u in session.scalars(query).all()]


@router.post("/users/{user_id}/review", response_model=PendingUserOut)
async def review_user(
    user_id: int,
    payload: UserReviewRequest,
    session: DbSession,
    admin: AdminUser,
) -> PendingUserOut:
    """Bekleyen bir kaydı onaylar veya reddeder.

    Yetki kuralı: yerleşke yöneticisi yalnızca kendi yerleşkesindeki
    KULLANICI kayıtlarını; yerleşke yöneticisi kayıtlarını yalnızca sistem
    yöneticisi karara bağlar.
    """
    target = session.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı.")

    if target.status != UserStatus.PENDING.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Bu kayıt zaten '{label_for(target.status, USER_STATUS_LABELS)}' "
                "durumunda; tekrar karara bağlanamaz."
            ),
        )

    if admin.role == UserRole.SITE_ADMIN.value:
        if target.site_id != admin.site_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Yalnızca kendi yerleşkenizdeki kayıtları onaylayabilirsiniz.",
            )
        if target.role != UserRole.USER.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Yerleşke yöneticisi kayıtlarını yalnızca sistem yöneticisi "
                    "onaylayabilir."
                ),
            )

    if payload.override_role:
        target.role = payload.override_role

    target.status = (
        UserStatus.ACTIVE.value if payload.approve else UserStatus.REJECTED.value
    )
    target.reviewed_by = admin.username
    target.reviewed_at = utcnow()
    target.review_note = payload.note

    audit.record(
        session,
        username=admin.username,
        action="user.approve" if payload.approve else "user.reject",
        entity_type="user",
        entity_id=target.id,
        detail={
            "kullanici": target.username,
            "rol": target.role,
            "yerleske_id": target.site_id,
            "not": payload.note,
        },
    )
    session.commit()
    return _to_pending_out(target)
