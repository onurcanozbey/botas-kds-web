"""
Kullanıcı Kayıtlarına Erişim
==============================

Bir yöneticinin hangi kullanıcı hesaplarını yönetebildiği tek bir yerde
tanımlanır (`manageable_query`). Kullanıcı listesi bu sorgudan beslenir.

Kapsam koşulunun tek yerde durması şart: iki yere kopyalansaydı, biri
değiştiğinde listeleme ile yetki denetimi ayrışır ve bir yönetici görebildiği
ama düzenleyemediği (ya da tersi) kayıtlarla karşılaşırdı.
"""

from __future__ import annotations

from sqlalchemy import Select, select

from ..core.enums import UserRole
from ..db.models import User


def manageable_query(admin: User) -> Select:
    """Bu yöneticinin yönetebileceği kullanıcı hesapları.

    * Yerleşke yöneticisi: yalnızca KENDİ yerleşkesindeki saha kullanıcıları.
      Başka bir yöneticiyi (kendisi dahil) yönetemez — aksi halde kendine
      ikinci bir yönetici hesabı açıp yetki sınırını genişletebilirdi.
    * Sistem yöneticisi: herkes.
    """
    query = select(User)

    if admin.role == UserRole.SITE_ADMIN.value:
        query = query.where(
            User.site_id == admin.site_id,
            User.role == UserRole.USER.value,
        )

    return query
