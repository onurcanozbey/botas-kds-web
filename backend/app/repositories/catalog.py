"""
Katalog ve Kategori Parametreleri Veri Erişimi
================================================

Kalem CRUD'u ve kategori bazlı politika ayarları.

Maliyet parametreleri iki düzeyde tutulur: kalem düzeyindeki değer doluysa
o kazanır, boşsa kategori varsayılanına düşülür. `effective_costs()` bu
çözümlemeyi tek yerde yapar; hesaplama katmanı bunu bilmek zorunda kalmaz.
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.enums import CATEGORY_LABELS, Category, label_for
from ..db.models import CategoryParameter, HardwareCatalog


# ---------------------------------------------------------------------------
# Katalog
# ---------------------------------------------------------------------------

def list_items(
    session: Session,
    *,
    category: str | None = None,
    include_inactive: bool = False,
) -> list[HardwareCatalog]:
    query = select(HardwareCatalog).order_by(
        HardwareCatalog.category, HardwareCatalog.display_name
    )
    if category:
        query = query.where(HardwareCatalog.category == category)
    if not include_inactive:
        query = query.where(HardwareCatalog.is_active.is_(True))
    return list(session.scalars(query).all())


def get_item(session: Session, catalog_id: int) -> HardwareCatalog | None:
    return session.get(HardwareCatalog, catalog_id)


def get_item_by_code(session: Session, code: str) -> HardwareCatalog | None:
    return session.scalar(select(HardwareCatalog).where(HardwareCatalog.code == code))


def create_item(session: Session, data: dict) -> HardwareCatalog:
    item = HardwareCatalog(**data)
    session.add(item)
    session.flush()
    return item


def update_item(session: Session, item: HardwareCatalog, changes: dict) -> dict:
    """Kalemi kısmen günceller ve DEĞİŞEN alanların önce/sonra dökümünü döndürür.

    Döküm denetim kaydına yazılır; "neyin neye çevrildiği" bilgisi olmadan
    audit log'un pratik değeri düşüktür.
    """
    diff: dict[str, dict] = {}
    for field, new_value in changes.items():
        if new_value is None or not hasattr(item, field):
            continue
        old_value = getattr(item, field)
        if old_value != new_value:
            diff[field] = {"onceki": old_value, "yeni": new_value}
            setattr(item, field, new_value)
    session.flush()
    return diff


def deactivate_item(session: Session, item: HardwareCatalog) -> None:
    """Kalemi siler DEĞİL, pasifleştirir.

    Geçmiş siparişler ve stok hareketleri bu kaleme referans verdiğinden
    fiziksel silme denetim izini kırardı.
    """
    item.is_active = False
    session.flush()


def count_by_category(session: Session) -> dict[str, int]:
    rows = session.execute(
        select(HardwareCatalog.category, func.count(HardwareCatalog.id))
        .where(HardwareCatalog.is_active.is_(True))
        .group_by(HardwareCatalog.category)
    ).all()
    return {category: count for category, count in rows}


# ---------------------------------------------------------------------------
# Kategori parametreleri
# ---------------------------------------------------------------------------

def list_parameters(session: Session) -> list[CategoryParameter]:
    return list(
        session.scalars(select(CategoryParameter).order_by(CategoryParameter.category)).all()
    )


def get_parameters(session: Session, category: str) -> CategoryParameter | None:
    return session.scalar(
        select(CategoryParameter).where(CategoryParameter.category == category)
    )


def get_or_create_parameters(session: Session, category: str) -> CategoryParameter:
    """Kategori parametresi yoksa makul varsayılanlarla oluşturur.

    Yeni bir kategori kataloga eklendiğinde parametre satırı olmadığı için
    hesabın çökmemesini sağlar.
    """
    existing = get_parameters(session, category)
    if existing:
        return existing

    created = CategoryParameter(category=category)
    session.add(created)
    session.flush()
    return created


def update_parameters(
    session: Session, parameters: CategoryParameter, changes: dict
) -> dict:
    diff: dict[str, dict] = {}
    for field, new_value in changes.items():
        if new_value is None or not hasattr(parameters, field):
            continue
        old_value = getattr(parameters, field)
        if old_value != new_value:
            diff[field] = {"onceki": old_value, "yeni": new_value}
            setattr(parameters, field, new_value)
    session.flush()
    return diff


def category_label(category: str, parameters: CategoryParameter | None = None) -> str:
    """Kategorinin görünen adı.

    Kayıtta bir etiket varsa o kazanır; yoksa yerleşik enum etiketine, o da
    yoksa kodun kendisine düşülür. Bu sıralama, yöneticinin eklediği yeni
    kategorilerin arayüzde ham kod olarak görünmesini engeller.
    """
    if parameters is not None and parameters.label:
        return parameters.label
    return label_for(category, CATEGORY_LABELS)


def create_category(session: Session, data: dict) -> CategoryParameter:
    """Yeni kategori tanımı oluşturur."""
    created = CategoryParameter(**data)
    session.add(created)
    session.flush()
    return created


def category_in_use(session: Session, category: str) -> int:
    """Bu kategoriye bağlı ETKİN kalem sayısı.

    Kategori pasifleştirilmeden önce sorulur: bağlı kalemi olan bir kategori
    kapatılırsa o kalemler politikasız kalır.
    """
    return int(
        session.scalar(
            select(func.count(HardwareCatalog.id)).where(
                HardwareCatalog.category == category,
                HardwareCatalog.is_active.is_(True),
            )
        )
        or 0
    )


def policy_by_category(session: Session) -> dict[str, str | None]:
    """Kategori → politika kodu eşlemesi.

    Hesaplama katmanı bu sözlüğü `resolve_policy(..., policy_override=...)`
    çağrısına taşır; böylece `core/policy_router.py` veritabanı tanımadan
    veritabanındaki kararı uygulayabilir.
    """
    return {p.category: p.policy for p in list_parameters(session)}


def effective_costs(item: HardwareCatalog, parameters: CategoryParameter | None) -> dict:
    """Kalem ve kategori değerlerini birleştirir; kalem düzeyi önceliklidir.

    Kalemde bir değer 0 veya None ise "girilmemiş" sayılır ve kategori
    varsayılanına düşülür.
    """
    def pick(item_value, default_value, fallback):
        if item_value:
            return float(item_value)
        if default_value:
            return float(default_value)
        return fallback

    return {
        "unit_cost": float(item.unit_cost_try),
        "holding_cost_rate": pick(
            item.holding_cost_rate,
            parameters.default_holding_cost_rate if parameters else None,
            0.20,
        ),
        "order_cost": pick(
            item.order_cost_try,
            parameters.default_order_cost_try if parameters else None,
            0.0,
        ),
        "lead_time_days": pick(
            item.lead_time_days,
            parameters.default_lead_time_days if parameters else None,
            0.0,
        ),
        "lead_time_std_days": pick(
            item.lead_time_std_days,
            parameters.default_lead_time_std_days if parameters else None,
            0.0,
        ),
    }


def supported_category_values(session: Session | None = None) -> list[str]:
    """Seçilebilir kategori kodları.

    Oturum verilirse veritabanındaki ETKİN kategoriler döner (yöneticinin
    eklediklerini de kapsar); verilmezse yerleşik enum listesine düşülür.
    Bu ikinci yol, oturum gerektirmeyen v1 CSV akışı için korunuyor.
    """
    if session is None:
        return [c.value for c in Category]

    active = [p.category for p in list_parameters(session) if p.is_active]
    # Kategori satırı hiç yoksa (boş veritabanı) yerleşik listeye düş;
    # aksi halde arayüzdeki kategori seçici bomboş açılırdı.
    return active or [c.value for c in Category]
