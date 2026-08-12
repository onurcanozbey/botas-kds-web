"""
Kimlik Doğrulama Uç Noktaları
===============================

OAuth2 "password flow": kullanıcı adı + şifre karşılığında imzalı bir JWT
verilir; sonraki isteklerde `Authorization: Bearer <token>` başlığıyla
gönderilir.

Kapsam notu: kurumsal dizin (LDAP/SSO) bütünleşmesi, çok faktörlü doğrulama
ve jeton iptali (revocation) kapsam dışıdır — bilinen sınırlamalarda ileri
iş olarak belgelenmiştir.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select

from ..core.enums import USER_ROLE_LABELS, UserRole
from ..db.models import User
from ..schemas import TokenResponse, UserProfile
from ..security import create_access_token, verify_password
from .deps import CurrentUser, DbSession

router = APIRouter(prefix="/api/auth", tags=["kimlik"])


def _to_profile(user: User) -> UserProfile:
    return UserProfile(
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        role_label=USER_ROLE_LABELS.get(UserRole(user.role), user.role),
        is_admin=user.role == UserRole.ADMIN.value,
    )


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

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu hesap devre dışı bırakılmış.",
        )

    token = create_access_token(user.username, user.role)
    return TokenResponse(access_token=token, token_type="bearer", user=_to_profile(user))


@router.get("/me", response_model=UserProfile)
async def read_current_user(user: CurrentUser) -> UserProfile:
    """Oturumdaki kullanıcının profilini döndürür.

    Arayüz, sayfa yenilendiğinde jetonun hâlâ geçerli olup olmadığını ve
    kullanıcının rolünü bu uç noktadan öğrenir.
    """
    return _to_profile(user)
