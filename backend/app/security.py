"""
Şifre Hash'leme ve JWT
========================

Kimlik doğrulamanın kriptografik tarafı. Rota katmanından ayrı tutulur ki
birim testleri bir HTTP istemcisi kurmadan çalışabilsin.

Kapsam notu: bu PoC düzeyinde bir kimlik doğrulamadır. Kurumsal dizin
(LDAP/SSO) bütünleşmesi, çok faktörlü doğrulama, oturum iptali (token
revocation) ve şifre politikası kapsam DIŞIDIR; bilinen sınırlamalarda
ileri iş olarak belgelenmiştir.

`passlib` yerine `bcrypt` doğrudan kullanılır: passlib'in bakımı durakladı ve
bcrypt 4.x ile sürüm tespiti konusunda uyumsuzluk uyarıları üretiyor.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt

from .config import settings
from .core.enums import UserRole

#: bcrypt girdiyi 72 bayta kırpar. Sessizce kırpmak yerine açıkça
#: reddetmek, "uzun şifrenin sonu yok sayıldı" sürprizini engeller.
MAX_PASSWORD_BYTES = 72


class AuthError(Exception):
    """Kimlik doğrulama/yetki hatası. API katmanı bunu 401/403'e çevirir."""


# ---------------------------------------------------------------------------
# Şifre
# ---------------------------------------------------------------------------

def hash_password(password: str) -> str:
    """Şifreyi bcrypt ile hash'ler ve metin olarak döndürür."""
    encoded = password.encode("utf-8")
    if len(encoded) > MAX_PASSWORD_BYTES:
        raise ValueError(
            f"Şifre en fazla {MAX_PASSWORD_BYTES} bayt olabilir "
            f"(girilen: {len(encoded)} bayt)."
        )
    return bcrypt.hashpw(encoded, bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Düz metin şifreyi hash ile karşılaştırır.

    Bozuk/eksik hash değerlerinde istisna fırlatmak yerine False döndürür;
    aksi halde veritabanındaki tek bir bozuk kayıt giriş uç noktasını
    500 ile düşürürdü.
    """
    encoded = password.encode("utf-8")
    if len(encoded) > MAX_PASSWORD_BYTES:
        return False
    try:
        return bcrypt.checkpw(encoded, password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


# ---------------------------------------------------------------------------
# JWT
# ---------------------------------------------------------------------------

def create_access_token(
    username: str,
    role: UserRole | str,
    expires_minutes: int | None = None,
) -> str:
    """Kullanıcı adı ve rolü taşıyan imzalı bir erişim jetonu üretir."""
    role_value = role.value if isinstance(role, UserRole) else str(role)
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=expires_minutes or settings.jwt_expire_minutes)

    payload: dict[str, Any] = {
        "sub": username,
        "role": role_value,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    """Jetonu doğrular ve içeriğini döndürür.

    Süresi dolmuş, imzası geçersiz veya biçimi bozuk jetonlar tek bir
    AuthError'a indirgenir; çağıran tarafın hangi hatanın olduğunu bilmesine
    gerek yok (ve saldırgana ayrıntı sızdırmamak daha iyi).
    """
    try:
        payload = jwt.decode(
            token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm]
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthError("Oturum süresi doldu, lütfen tekrar giriş yapın.") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthError("Geçersiz oturum jetonu.") from exc

    if not payload.get("sub"):
        raise AuthError("Geçersiz oturum jetonu.")
    return payload
