"""
Yerleşke Görünümü Üretimi
===========================

``GET /api/sites`` ve bölge yönetimi uç noktaları (ekleme/güncelleme) aynı
yapıyı döndürür; bu modül ortak dönüşümü tek bir yerde tutar.

**Liste düzdür, ağaç değil.** Birimler birbirine bağlanmaz; kurum
şemasındaki gruplama birimin TÜRÜNDEN türetilir. Bir dönem `parent_id` ile
kurulan hiyerarşi vardı — kaldırıldı, çünkü yetki kapsamı zaten tek birimle
çalışıyor ve hiyerarşi yalnızca gösterimde bir girinti üretirken karşılığında
döngü denetimi ve derinlik hesabı yükü getiriyordu.

Tarihsel not: bir dönem kayıt formu için kimlik doğrulaması gerektirmeyen
ikinci bir uç nokta (``/api/auth/sites``) vardı. Kendi kaydını oluşturma
akışı kaldırılınca o uç nokta da kaldırıldı — gerekçesi kalmamış bir açık
uç, kurumun birim yapısını gereksiz yere dışarı sunardı.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from ..core.enums import (
    ORG_GROUP_LABELS,
    ORG_GROUP_ORDER,
    SITE_TYPE_LABELS,
    group_for_site_type,
    label_for,
)
from ..repositories import inventory as inventory_repo
from ..schemas import SiteOut


def build_site_list(session: Session, *, include_inactive: bool = False) -> list[SiteOut]:
    """Birimleri kurum şemasındaki sırayla döndürür.

    Sıra: önce merkez birimler, sonra saha müdürlükleri, en sonda bağlı
    ortaklıklar. Arayüz grup başlığını sıradaki DEĞİŞİM noktasından ürettiği
    için bu sıralama şart — karışırsa aynı başlık birden çok kez basılır.

    ``include_inactive`` bölge yönetim ekranı için: yönetici pasifleştirdiği
    birimi listede görmeye ve yeniden etkinleştirmeye devam edebilmeli.
    Aksi halde kapatılan birim arayüzden tamamen kaybolur ve geri açmanın
    hiçbir yolu kalmaz.
    """
    sites = inventory_repo.list_sites(session, include_inactive=include_inactive)

    def to_out(site) -> SiteOut:
        group = group_for_site_type(site.site_type)
        return SiteOut(
            id=site.id,
            code=site.code,
            name=site.name,
            site_type=site.site_type,
            site_type_label=label_for(site.site_type, SITE_TYPE_LABELS),
            city=site.city,
            district=site.district,
            location=site.display_location,
            description=site.description,
            is_active=site.is_active,
            org_group=group,
            org_group_label=label_for(group, ORG_GROUP_LABELS),
        )

    order = {group: index for index, group in enumerate(ORG_GROUP_ORDER)}
    rows = [to_out(site) for site in sites]

    # Grup içinde kayıt sırası (id) korunur: seed'deki sıra kurum şemasının
    # kendi sırasıdır, alfabetik sıralamak onu bozardı.
    rows.sort(key=lambda row: (order.get(row.org_group, 99), row.id))
    return rows
