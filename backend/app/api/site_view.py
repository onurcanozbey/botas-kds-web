"""
Yerleşke Görünümü Üretimi
===========================

``GET /api/sites`` ve bölge yönetimi uç noktaları (ekleme/güncelleme) aynı
hiyerarşik yapıyı döndürür; bu modül ortak dönüşümü tek bir yerde tutar.
Aksi halde derinlik hesabı birden çok kopya halinde yaşar ve biri
düzeltilirken diğeri unutulurdu.

Tarihsel not: bir dönem kayıt formu için kimlik doğrulaması gerektirmeyen
ikinci bir uç nokta (``/api/auth/sites``) vardı. Kendi kaydını oluşturma
akışı kaldırılınca o uç nokta da kaldırıldı — gerekçesi kalmamış bir açık
uç, kurumun birim yapısını gereksiz yere dışarı sunardı.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from ..core.enums import SITE_TYPE_LABELS, label_for
from ..repositories import inventory as inventory_repo
from ..schemas import SiteOut

#: Bozuk bir parent zincirinin sonsuz döngü üretmesini engelleyen üst sınır.
#: Gerçek hiyerarşi en fazla 3 seviye (Genel Müdürlük → Bölge → İşletme).
_MAX_DEPTH_GUARD = 10


def build_site_list(session: Session, *, include_inactive: bool = False) -> list[SiteOut]:
    """Yerleşkeleri, hiyerarşik derinlikleriyle birlikte döndürür.

    ``depth`` yalnızca sunum içindir: arayüz açılır listede girintileme
    yapar. Yetki kapsamıyla ilgisi yoktur.

    ``include_inactive`` bölge yönetim ekranı için: yönetici pasifleştirdiği
    birimi listede görmeye ve yeniden etkinleştirmeye devam edebilmeli.
    """
    sites = inventory_repo.list_sites(session, include_inactive=include_inactive)
    by_id = {s.id: s for s in sites}

    def depth_of(site) -> int:
        depth, current, guard = 0, site, 0
        while current.parent_id and guard < _MAX_DEPTH_GUARD:
            current = by_id.get(current.parent_id)
            if current is None:
                # Üst birim listede yoksa (pasifleştirilmiş olabilir) zincir
                # burada kesilir; kalan derinlik korunur.
                break
            depth += 1
            guard += 1
        return depth

    return [
        SiteOut(
            id=site.id,
            code=site.code,
            name=site.name,
            site_type=site.site_type,
            site_type_label=label_for(site.site_type, SITE_TYPE_LABELS),
            parent_id=site.parent_id,
            parent_name=by_id[site.parent_id].name if site.parent_id in by_id else None,
            city=site.city,
            district=site.district,
            location=site.display_location,
            description=site.description,
            is_active=site.is_active,
            depth=depth_of(site),
        )
        for site in sites
    ]
