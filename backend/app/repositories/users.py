"""
Kullanıcı Kayıtlarına Erişim
==============================

Bir yöneticinin hangi kullanıcı kayıtlarını yönetebildiği tek bir yerde
tanımlanır (`manageable_query`). Hem onay listesi hem navigasyondaki bildirim
rozeti bu sorgudan beslenir.

Bu paylaşım şart: kapsam koşulu iki yere kopyalansaydı, biri değiştiğinde
rozet "3 bekleyen kayıt" derken sayfada 2 kayıt görünebilirdi. Kullanıcı
hangisine güveneceğini bilemez ve tıkladığı rozet onu boş bir listeye
götürebilirdi.
"""

from __future__ import annotations

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from ..core.enums import UserRole, UserStatus
from ..db.models import User


def manageable_query(admin: User) -> Select:
    """Bu yöneticinin karara bağlayabileceği kullanıcı kayıtları.

    * Yerleşke yöneticisi: yalnızca KENDİ yerleşkesindeki saha kullanıcıları.
      Başka bir yöneticiyi (kendisi dahil) yönetemez.
    * Sistem yöneticisi: herkes — yerleşke yöneticisi adayları da dahil.
    """
    query = select(User)

    if admin.role == UserRole.SITE_ADMIN.value:
        query = query.where(
            User.site_id == admin.site_id,
            User.role == UserRole.USER.value,
        )

    return query


def count_pending(session: Session, admin: User) -> int:
    """Onay bekleyen kayıt sayısı — navigasyon rozetinin kaynağı."""
    query = manageable_query(admin).where(User.status == UserStatus.PENDING.value)

    # `manageable_query` bir satır sorgusu döndürdüğü için sayıma çeviriyoruz;
    # böylece kapsam koşulu tekrar yazılmıyor.
    return int(
        session.scalar(select(func.count()).select_from(query.subquery())) or 0
    )
