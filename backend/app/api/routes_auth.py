"""
Kimlik Doğrulama ve Kullanıcı Yönetimi Uç Noktaları
=====================================================

OAuth2 "password flow": kullanıcı adı + şifre karşılığında imzalı bir JWT
verilir; sonraki isteklerde `Authorization: Bearer <token>` başlığıyla
gönderilir.

**Hesaplar yalnızca yönetici tarafından açılır.** Kendi kaydını oluşturma
(self-service register) akışı kaldırıldı. Gerekçe: açık bir kayıt formunda
"bu kişi gerçekten bu birimde çalışıyor mu?" sorusunun tek güvencesi
onaylayan yöneticinin bilgisiydi; hesabı doğrudan o yöneticiye açtırmak
aynı güvenceyi bir adım eksiltmeden sağlar ve onay-bekleme durumunu
tamamen ortadan kaldırır. Şifre kullanıcıya yönetici tarafından iletilir.

Yetki sınırı: yerleşke yöneticisi yalnızca kendi biriminde ve yalnızca saha
kullanıcısı açabilir; yönetici hesaplarını yalnızca sistem yöneticisi
açar. Aksi halde bir yerleşke yöneticisi kendine ikinci bir yönetici hesabı
açıp yetki sınırını kendi eliyle genişletirdi.

Kapsam notu: kurumsal dizin (LDAP/SSO), çok faktörlü doğrulama ve jeton
iptali kapsam dışıdır.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..core.enums import (
    USER_ROLE_LABELS,
    USER_STATUS_LABELS,
    UserRole,
    UserStatus,
    label_for,
)
from ..core.timeutil import utcnow
from ..db.models import Site, Ticket, TicketMessage, User
from ..repositories import audit, users as users_repo
from ..schemas import (
    TokenResponse,
    UserCreateRequest,
    UserOut,
    UserProfile,
    UserUpdateRequest,
)
from ..security import create_access_token, hash_password, verify_password
from .deps import AdminUser, CurrentUser, DbSession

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


def _to_user_out(user: User) -> UserOut:
    return UserOut(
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
        last_login_at=user.last_login_at,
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

    # Hesap durumu, şifre doğrulandıktan SONRA denetlenir; aksi halde
    # "bu kullanıcı var ama devre dışı" bilgisi şifresiz sızardı.
    if not user.can_login:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Bu hesap etkin değil. Yöneticinizle iletişime geçin."
            ),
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
# Kullanıcı yönetimi
# ---------------------------------------------------------------------------

def _assert_can_manage(admin: User, target_role: str, target_site_id: int | None) -> None:
    """Bu yöneticinin verilen rol/yerleşke birleşimini yönetip yönetemediği.

    Yerleşke yöneticisi yalnızca KENDİ yerleşkesinde ve yalnızca saha
    kullanıcısı açabilir. Bu kural olmasaydı bir yerleşke yöneticisi kendine
    ikinci bir yönetici hesabı açıp yetki sınırını kendi eliyle genişletirdi.
    """
    if admin.role == UserRole.SUPER_ADMIN.value:
        return

    if target_role != UserRole.USER.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Yalnızca sistem yöneticisi yönetici hesabı açabilir.",
        )
    if target_site_id != admin.site_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Yalnızca kendi yerleşkeniz için hesap açabilirsiniz.",
        )


#: Yerleşke ataması zorunlu OLMAYAN roller. Sistem yöneticisi ve
#: görüntüleyici kurum genelinde çalışır; bir birime bağlanmaları anlamsız.
_SITE_OPTIONAL_ROLES = {UserRole.SUPER_ADMIN.value, UserRole.VIEWER.value}


@router.get("/users", response_model=list[UserOut])
async def list_users(
    session: DbSession,
    admin: AdminUser,
    user_status: str | None = Query(None, alias="status", description="Duruma göre filtrele"),
) -> list[UserOut]:
    """Yönetilebilir kullanıcı hesapları.

    Yerleşke yöneticisi yalnızca KENDİ yerleşkesinin saha kullanıcılarını
    görür; sistem yöneticisi hepsini görür.
    """
    # Kapsam koşulu repository'de: navigasyondaki bildirim rozeti de aynı
    # sorgudan sayıyor, böylece rozetteki sayı ile listedeki satır sayısı
    # ayrışamaz.
    query = users_repo.manageable_query(admin).order_by(User.created_at.desc())

    if user_status:
        query = query.where(User.status == user_status)

    return [_to_user_out(u) for u in session.scalars(query).all()]


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: UserCreateRequest, session: DbSession, admin: AdminUser
) -> UserOut:
    """Yönetici bir kullanıcı hesabı açar ve şifresini belirler.

    Hesap doğrudan ETKİN açılır: kaydı zaten yetkili biri oluşturduğu için
    ayrıca bir onay adımı, hiçbir soruyu yanıtlamayan bir ara durum olurdu.
    Şifreyi kullanıcıya iletmek yöneticinin sorumluluğundadır.
    """
    role = payload.role
    site_id = payload.site_id

    if role not in _SITE_OPTIONAL_ROLES and site_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "Saha kullanıcısı ve yerleşke yöneticisi için bir birim "
                "seçilmelidir."
            ),
        )

    _assert_can_manage(admin, role, site_id)

    if site_id is not None:
        site = session.get(Site, site_id)
        if site is None or not site.is_active:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Geçerli bir birim seçilmelidir.",
            )

    conflict_filters = [User.username == payload.username]
    if payload.email:
        conflict_filters.append(User.email == payload.email)
    if session.scalar(select(User).where(or_(*conflict_filters))) is not None:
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
        role=role,
        site_id=site_id,
        status=UserStatus.ACTIVE.value,
        reviewed_by=admin.username,
        reviewed_at=utcnow(),
    )
    session.add(user)
    session.flush()

    audit.record(
        session,
        username=admin.username,
        action="user.create",
        entity_type="user",
        entity_id=user.id,
        detail={"kullanici": user.username, "rol": role, "yerleske_id": site_id},
    )
    session.commit()
    session.refresh(user)
    return _to_user_out(user)


@router.patch("/users/{user_id}", response_model=UserOut)
async def update_user(
    user_id: int,
    payload: UserUpdateRequest,
    session: DbSession,
    admin: AdminUser,
) -> UserOut:
    """Hesabı günceller: bilgiler, rol, birim, durum veya şifre sıfırlama."""
    target = session.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı.")

    # Hem mevcut hem hedeflenen rol/birim için yetki denetlenir; aksi halde
    # bir yerleşke yöneticisi başka birimdeki hesabı kendi birimine çekebilirdi.
    _assert_can_manage(admin, target.role, target.site_id)
    new_role = payload.role or target.role
    new_site = payload.site_id if payload.site_id is not None else target.site_id
    _assert_can_manage(admin, new_role, new_site)

    if new_role not in _SITE_OPTIONAL_ROLES and new_site is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Bu rol için bir birim seçilmelidir.",
        )

    # Yönetici kendi rolünü düşüremez ya da hesabını kapatamaz: son
    # yöneticinin kendini kilitlemesi sistemi yönetilemez hale getirirdi.
    if target.id == admin.id and payload.role and payload.role != target.role:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Kendi rolünüzü değiştiremezsiniz.",
        )
    if (
        target.id == admin.id
        and payload.status
        and payload.status != UserStatus.ACTIVE.value
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Kendi hesabınızı devre dışı bırakamazsınız.",
        )

    changes: dict[str, object] = {}
    for field in ("full_name", "email", "title", "phone", "status"):
        value = getattr(payload, field)
        if value is not None and value != getattr(target, field):
            changes[field] = value
            setattr(target, field, value)

    if payload.role and payload.role != target.role:
        changes["role"] = payload.role
        target.role = payload.role
    if payload.site_id is not None and payload.site_id != target.site_id:
        changes["site_id"] = payload.site_id
        target.site_id = payload.site_id
    if payload.password:
        # Şifrenin kendisi ASLA denetim kaydına yazılmaz; yalnızca
        # sıfırlandığı bilgisi tutulur.
        target.password_hash = hash_password(payload.password)
        changes["password"] = "sıfırlandı"

    target.reviewed_by = admin.username
    target.reviewed_at = utcnow()

    audit.record(
        session,
        username=admin.username,
        action="user.update",
        entity_type="user",
        entity_id=target.id,
        detail={"kullanici": target.username, "degisiklikler": changes},
    )
    session.commit()
    session.refresh(target)
    return _to_user_out(target)


@router.delete("/users/{user_id}", response_model=UserOut)
async def deactivate_user(user_id: int, session: DbSession, admin: AdminUser) -> UserOut:
    """Hesabı askıya alır.

    Fiziksel silme YAPILMAZ: kullanıcı talep, sipariş ve denetim kayıtlarına
    referans verir; kaydı silmek bu geçmişi sahipsiz bırakırdı.
    """
    target = session.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı.")

    _assert_can_manage(admin, target.role, target.site_id)

    if target.id == admin.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Kendi hesabınızı askıya alamazsınız.",
        )

    target.status = UserStatus.SUSPENDED.value
    target.reviewed_by = admin.username
    target.reviewed_at = utcnow()

    audit.record(
        session,
        username=admin.username,
        action="user.suspend",
        entity_type="user",
        entity_id=target.id,
        detail={"kullanici": target.username},
    )
    session.commit()
    session.refresh(target)
    return _to_user_out(target)


def _history_refs(session: Session, user_id: int) -> dict[str, int]:
    """Kullanıcıya bağlı geçmiş kayıtlarını sayar (silme engeli için)."""
    return {
        "talep": session.scalar(
            select(func.count(Ticket.id)).where(Ticket.created_by_id == user_id)
        )
        or 0,
        "mesaj": session.scalar(
            select(func.count(TicketMessage.id)).where(
                TicketMessage.author_id == user_id
            )
        )
        or 0,
        "atanan talep": session.scalar(
            select(func.count(Ticket.id)).where(Ticket.assigned_to_id == user_id)
        )
        or 0,
    }


@router.delete(
    "/users/{user_id}/permanent",
    status_code=status.HTTP_204_NO_CONTENT,
    # 204 gövdesiz bir yanıttır. `response_model=None` şart: FastAPI aksi
    # halde `-> None` dönüş imzasını bir yanıt modeli sanıyor ve gövdesiz
    # durum koduyla çelişince açılışta hata veriyor.
    response_model=None,
    response_class=Response,
)
async def delete_user(user_id: int, session: DbSession, admin: AdminUser) -> None:
    """Hesabı kalıcı olarak siler.

    Askıya alma (`DELETE /users/{id}`) hesabı kapatır ama kaydı bırakır;
    geçmişi olan kullanıcılar için doğru davranış budur. Bu uç nokta ise
    kaydı gerçekten kaldırır ve yalnızca **hiç geçmişi olmayan** hesaplar
    için çalışır: yanlış açılmış, adı hatalı yazılmış, hiç kullanılmamış
    hesaplar. Yönetici panelinde askıya alma yanında silme de istendi;
    ikisinin farkı budur.

    Geçmişi olan hesap silinmiyor, çünkü `Ticket.created_by_id` üzerindeki
    ilişki CASCADE: kaydı silmek kullanıcının açtığı talepleri de sessizce
    silerdi. Bir hesabı temizlemek için talep geçmişinin yok olması kabul
    edilemez, o yüzden bu durumda 409 dönüp askıya almaya yönlendiriyoruz.
    """
    target = session.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı.")

    _assert_can_manage(admin, target.role, target.site_id)

    if target.id == admin.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Kendi hesabınızı silemezsiniz.",
        )

    # Son sistem yöneticisi silinemez; sistem yönetilemez hale gelirdi.
    if target.role == UserRole.SUPER_ADMIN.value:
        kalan = session.scalar(
            select(func.count(User.id)).where(
                User.role == UserRole.SUPER_ADMIN.value, User.id != target.id
            )
        )
        if not kalan:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Sistemdeki son sistem yöneticisi silinemez.",
            )

    refs = {ad: n for ad, n in _history_refs(session, target.id).items() if n}
    if refs:
        ozet = ", ".join(f"{n} {ad}" for ad, n in refs.items())
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Bu hesabın geçmişi var ({ozet}). Silmek bu kayıtları da "
                "götürürdü; hesabı askıya alın."
            ),
        )

    # Denetim kaydı kullanıcıyı ada göre tutuyor (yabancı anahtar değil),
    # bu yüzden silinen hesabın izi kayıtta kalıyor.
    audit.record(
        session,
        username=admin.username,
        action="user.delete",
        entity_type="user",
        entity_id=target.id,
        detail={"kullanici": target.username, "rol": target.role},
    )
    session.delete(target)
    session.commit()
