"""
Veritabanı Kurulumu ve Sentetik Veri Yükleme
==============================================

`core/data_generator.py`'nin ürettiği sentetik veriyi kalıcılık şemasına
yazar. Hesaplama motoru bu modülü tanımaz; bağımlılık yönü `db → core`.

Kullanım:
    python -m app.db.seed            # tablolar yoksa oluştur, boşsa doldur
    python -m app.db.seed --reset    # her şeyi sil, sıfırdan kur

KVKK notu: yüklenen verinin tamamı sentetiktir; gerçek BOTAŞ envanter,
arıza veya personel verisi içermez.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..core import data_generator as gen
from ..core.enums import CATEGORY_LABELS, UserRole, UserStatus, label_for
from ..core.policy_router import CATEGORY_POLICY, default_demand_model
from ..core.timeutil import utcnow
from ..security import hash_password
from .base import SessionLocal, create_all, drop_all
from .models import (
    CategoryParameter,
    DemandObservation,
    FailureRecord,
    FleetCohort,
    HardwareCatalog,
    InventorySnapshot,
    Site,
    StockoutEvent,
    Ticket,
    TicketMessage,
    User,
)



def _seed_users(session: Session, sites: dict[str, Site]) -> None:
    """Demo hesapları.

    Dört rolün her birinden en az bir örnek üretilir ki sistemin yetki
    kapsamı denenebilsin. Hesaplar artık yalnızca yönetici tarafından
    açıldığı için hepsi ETKİN başlar; durum yönetiminin denenebilmesi
    amacıyla yalnızca bir tane askıya alınmış hesap bırakılır.

    Şifreler ortam değişkeninden okunur; gerçek dağıtımda mutlaka
    değiştirilmelidir.
    """
    admin_password = hash_password(settings.seed_admin_password)
    user_password = hash_password(settings.seed_user_password)

    accounts: list[dict] = [
        # Sistem yöneticisi — Genel Müdürlük, tüm yerleşkeleri görür.
        {
            "username": "admin", "full_name": "Sistem Yöneticisi",
            "title": "Bilgi Teknolojileri Uzmanı",
            "email": "admin@ornek.botas.gov.tr",
            "role": UserRole.SUPER_ADMIN, "site": "GM",
            "password": admin_password, "status": UserStatus.ACTIVE,
        },
        {
            "username": "izleyici", "full_name": "Görüntüleyici Kullanıcı",
            "email": "izleyici@ornek.botas.gov.tr",
            "role": UserRole.VIEWER, "site": None,
            "password": hash_password(settings.seed_viewer_password),
            "status": UserStatus.ACTIVE,
        },
        # Yerleşke yöneticileri — yalnızca kendi birimlerini yönetirler.
        {
            "username": "ceyhan.admin", "full_name": "Ceyhan Yerleşke Yöneticisi",
            "title": "Malzeme Sorumlusu",
            "email": "ceyhan.admin@ornek.botas.gov.tr",
            "role": UserRole.SITE_ADMIN, "site": "PIBM",
            "password": admin_password, "status": UserStatus.ACTIVE,
        },
        {
            "username": "lng.admin", "full_name": "LNG Yerleşke Yöneticisi",
            "title": "İşletme Şefi",
            "email": "lng.admin@ornek.botas.gov.tr",
            "role": UserRole.SITE_ADMIN, "site": "LNG",
            "password": admin_password, "status": UserStatus.ACTIVE,
        },
        {
            "username": "dortyol.admin", "full_name": "Dörtyol Terminali Yöneticisi",
            "email": "dortyol.admin@ornek.botas.gov.tr",
            "role": UserRole.SITE_ADMIN, "site": "DORTYOL",
            "password": admin_password, "status": UserStatus.ACTIVE,
        },
        # Saha kullanıcıları — yalnızca talep açarlar.
        {
            "username": "ceyhan.kullanici", "full_name": "Ceyhan Saha Kullanıcısı",
            "title": "Bakım Teknisyeni",
            "email": "ceyhan.kullanici@ornek.botas.gov.tr",
            "role": UserRole.USER, "site": "PIBM",
            "password": user_password, "status": UserStatus.ACTIVE,
        },
        {
            "username": "dortyol.kullanici", "full_name": "Dörtyol Saha Kullanıcısı",
            "email": "dortyol.kullanici@ornek.botas.gov.tr",
            "role": UserRole.USER, "site": "DORTYOL",
            "password": user_password, "status": UserStatus.ACTIVE,
        },
        {
            "username": "lng.kullanici", "full_name": "LNG Saha Kullanıcısı",
            "email": "lng.kullanici@ornek.botas.gov.tr",
            "role": UserRole.USER, "site": "LNG",
            "password": user_password, "status": UserStatus.ACTIVE,
        },
        {
            "username": "ege.kullanici", "full_name": "Ege Saha Kullanıcısı",
            "email": "ege.kullanici@ornek.botas.gov.tr",
            "role": UserRole.USER, "site": "EGE",
            "password": user_password, "status": UserStatus.ACTIVE,
        },
        {
            "username": "trakya.admin", "full_name": "Trakya Yerleşke Yöneticisi",
            "email": "trakya.admin@ornek.botas.gov.tr",
            "role": UserRole.SITE_ADMIN, "site": "TRAKYA",
            "password": admin_password, "status": UserStatus.ACTIVE,
        },
        # Askıya alınmış bir hesap: durum yönetiminin arayüzde denenebilmesi
        # için. (Kayıt/onay akışı kaldırıldığından PENDING hesap bırakılmıyor.)
        {
            "username": "eski.personel", "full_name": "Ayrılmış Personel",
            "email": "eski.personel@ornek.botas.gov.tr",
            "role": UserRole.USER, "site": "SILIVRI",
            "password": user_password, "status": UserStatus.SUSPENDED,
        },
    ]

    for entry in accounts:
        site_code = entry["site"]
        session.add(
            User(
                username=entry["username"],
                email=entry["email"],
                full_name=entry["full_name"],
                title=entry.get("title"),
                password_hash=entry["password"],
                role=entry["role"].value,
                site_id=sites[site_code].id if site_code else None,
                status=entry["status"].value,
                reviewed_by="sistem",
                reviewed_at=utcnow(),
            )
        )


def _seed_sites(session: Session) -> dict[str, Site]:
    """Organizasyon birimlerini iki geçişte kurar.

    Önce tüm birimler eklenir, sonra üst birim bağları kurulur; tek geçişte
    yapılsaydı henüz eklenmemiş bir üst birime referans verilebilirdi
    (ör. Dörtyol Terminali, Petrol İşletmeleri BM'den önce gelseydi).
    """
    entries = gen.generate_sites()
    sites: dict[str, Site] = {}

    for entry in entries:
        site = Site(
            code=entry["code"],
            name=entry["name"],
            site_type=entry["site_type"],
            city=entry.get("city"),
            district=entry.get("district"),
            description=entry.get("description"),
        )
        session.add(site)
        sites[entry["code"]] = site
    session.flush()

    for entry in entries:
        parent_code = entry.get("parent")
        if parent_code:
            sites[entry["code"]].parent_id = sites[parent_code].id
    session.flush()

    return sites


def _seed_catalog(session: Session) -> dict[str, HardwareCatalog]:
    items: dict[str, HardwareCatalog] = {}
    for entry in gen.generate_catalog():
        shape, scale = entry.get("weibull", (None, None))
        item = HardwareCatalog(
            code=entry["code"],
            display_name=entry["display_name"],
            category=entry["category"],
            subcategory=entry.get("subcategory"),
            item=entry.get("item"),
            unit_cost_try=float(entry["unit_cost"]),
            holding_cost_rate=float(entry["holding_cost_rate"]),
            order_cost_try=float(entry["order_cost"]),
            lead_time_days=float(entry["lead_time_days"]),
            lead_time_std_days=float(entry["lead_time_std_days"]),
            demand_model_type=entry["demand_model_type"],
            shelf_life_days=entry.get("shelf_life_days"),
            criticality_class=entry["criticality"],
            weibull_shape_k=shape,
            weibull_scale_lambda=scale,
        )
        session.add(item)
        items[entry["code"]] = item
    session.flush()
    return items


def _seed_parameters(session: Session) -> None:
    """Kategori bazlı politika ve maliyet varsayılanları.

    Newsvendor maliyetleri, kategori varsayılanındaki çarpanlardan ve
    kategorinin ortalama birim maliyetinden türetilir; böylece gıda için
    underage (stoksuz kalma) maliyeti overage (elde kalma) maliyetinden
    yüksek olur ve kritik oran 0,5'in üzerine çıkar.
    """
    catalog = gen.generate_catalog()

    for category, defaults in gen.CATEGORY_DEFAULTS.items():
        members = [c for c in catalog if c["category"] == category]
        if not members:
            continue

        avg_unit_cost = sum(c["unit_cost"] for c in members) / len(members)
        avg_order_cost = sum(c["order_cost"] for c in members) / len(members)
        avg_holding_rate = sum(c["holding_cost_rate"] for c in members) / len(members)
        avg_lead = sum(c["lead_time_days"] for c in members) / len(members)
        avg_lead_std = sum(c["lead_time_std_days"] for c in members) / len(members)

        underage = defaults.get("underage_cost_multiplier")
        overage = defaults.get("overage_cost_multiplier")

        session.add(
            CategoryParameter(
                category=category,
                # Tanım alanları: kategoriler artık arayüzden yönetilebiliyor,
                # bu yüzden yerleşik olanların da etiketi ve motoru kayıtta
                # duruyor. Aksi halde yerleşikler arayüzde düzenlenemez,
                # sonradan eklenenlerden farklı davranan bir azınlık olurdu.
                label=label_for(category, CATEGORY_LABELS),
                policy=CATEGORY_POLICY[category].value,
                default_demand_model=default_demand_model(category),
                is_active=True,
                service_level=defaults["service_level"],
                review_policy=defaults["review_policy"],
                review_period_days=defaults["review_period_days"],
                default_order_cost_try=round(avg_order_cost, 2),
                default_holding_cost_rate=round(avg_holding_rate, 4),
                default_lead_time_days=round(avg_lead, 1),
                default_lead_time_std_days=round(avg_lead_std, 1),
                underage_cost_try=round(avg_unit_cost * underage, 2) if underage else None,
                overage_cost_try=round(avg_unit_cost * overage, 2) if overage else None,
            )
        )


def _seed_fleet_and_inventory(
    session: Session, sites: dict[str, Site], items: dict[str, HardwareCatalog]
) -> None:
    for row in gen.generate_multi_site_fleet():
        session.add(
            FleetCohort(
                site_id=sites[row["site_code"]].id,
                catalog_id=items[row["code"]].id,
                device_age_months=row["device_age_months"],
                quantity=row["quantity"],
            )
        )

    for row in gen.generate_multi_site_inventory():
        session.add(
            InventorySnapshot(
                site_id=sites[row["site_code"]].id,
                catalog_id=items[row["code"]].id,
                quantity_on_hand=row["quantity_on_hand"],
            )
        )


def _seed_demand_and_failures(
    session: Session, sites: dict[str, Site], items: dict[str, HardwareCatalog]
) -> None:
    for row in gen.generate_demand_observations():
        session.add(
            DemandObservation(
                site_id=sites[row["site_code"]].id,
                catalog_id=items[row["code"]].id,
                period_start=row["period_start"],
                quantity_consumed=row["quantity_consumed"],
            )
        )

    for row in gen.generate_failure_history_for_catalog():
        session.add(
            FailureRecord(
                catalog_id=items[row["code"]].id,
                time_to_failure_months=row["time_to_failure_months"],
            )
        )


def _seed_events(
    session: Session, sites: dict[str, Site], items: dict[str, HardwareCatalog]
) -> None:
    """Kök neden analizinin boş bir Pareto ile açılmaması için örnek olaylar."""
    for row in gen.generate_stockout_events():
        session.add(
            StockoutEvent(
                site_id=sites[row["site_code"]].id,
                catalog_id=items[row["code"]].id,
                category=row["category"],
                event_type=row["event_type"],
                root_cause=row["root_cause"],
                occurred_at=row["occurred_at"],
                reported_by="sistem",
            )
        )


def _seed_tickets(session: Session, sites: dict[str, Site], items: dict[str, HardwareCatalog]) -> None:
    """Örnek saha talepleri.

    Yönetici kuyruğunun boş açılmaması ve iki yanıt yolunun (sipariş üret /
    gerekçeyle kapat) arayüzde denenebilmesi için farklı durumlarda birkaç
    talep bırakılır.
    """
    from datetime import timedelta

    users = {u.username: u for u in session.scalars(select(User)).all()}
    now = utcnow()

    samples = [
        {
            "user": "ceyhan.kullanici", "site": "PIBM", "code": "Baret",
            "title": "Baret stoğu azaldı",
            "description": "Saha ekibi için elimizde 5 baret kaldı, yeni personel geliyor.",
            "type": "STOCK_SHORTAGE", "urgency": "HIGH", "quantity": 40,
            "age_hours": 26, "status": "OPEN",
        },
        {
            "user": "dortyol.kullanici", "site": "DORTYOL", "code": "Gaz_Maskesi_Filtre",
            "title": "Gaz maskesi filtresi acil ihtiyaç",
            "description": "Tank sahasında çalışma var, filtre kalmadı. İş durdu.",
            "type": "STOCK_SHORTAGE", "urgency": "CRITICAL", "quantity": 60,
            "age_hours": 5, "status": "OPEN",
        },
        {
            "user": "lng.kullanici", "site": "LNG", "code": "Kamera_CCTV",
            "title": "Güvenlik kamerası arızalandı",
            "description": "Kapı 3 kamerası görüntü vermiyor, yedek gerekiyor.",
            "type": "FAULT_REPORT", "urgency": "NORMAL", "quantity": 2,
            "age_hours": 50, "status": "IN_REVIEW", "responded": True,
        },
        {
            "user": "ceyhan.kullanici", "site": "PIBM", "code": "Kaynak_Elektrodu",
            "title": "Kaynak elektrodu talebi",
            "description": "Boru bakım çalışması için 200 kg elektrot gerekiyor.",
            "type": "NEW_REQUEST", "urgency": "NORMAL", "quantity": 200,
            "age_hours": 90, "status": "RESOLVED", "responded": True,
            "resolution": "Depoda 240 kg mevcut; ambar kaydı güncellendi, sipariş gerekmiyor.",
        },
        {
            "user": "dortyol.kullanici", "site": "DORTYOL", "code": "Yanmaz_Tulum",
            "title": "Yanmaz tulum bedenleri uyumsuz",
            "description": "Gelen partide bedenler yanlış; kullanılamıyor.",
            "type": "QUALITY_ISSUE", "urgency": "LOW", "quantity": 10,
            "age_hours": 140, "status": "OPEN",
        },
    ]

    for entry in samples:
        author = users.get(entry["user"])
        if author is None:
            continue

        created = now - timedelta(hours=entry["age_hours"])
        ticket = Ticket(
            site_id=sites[entry["site"]].id,
            catalog_id=items[entry["code"]].id,
            created_by_id=author.id,
            ticket_type=entry["type"],
            urgency=entry["urgency"],
            status=entry["status"],
            title=entry["title"],
            description=entry["description"],
            quantity_requested=entry["quantity"],
            created_at=created,
            updated_at=created,
            first_response_at=created + timedelta(hours=4) if entry.get("responded") else None,
            resolved_at=created + timedelta(hours=8) if entry.get("resolution") else None,
            resolution_note=entry.get("resolution"),
        )
        session.add(ticket)
        session.flush()

        session.add(
            TicketMessage(
                ticket_id=ticket.id,
                author_id=author.id,
                body=entry["description"],
                created_at=created,
            )
        )

def is_seeded(session: Session) -> bool:
    """Katalogda kayıt varsa veritabanı doldurulmuş sayılır."""
    return session.scalar(select(HardwareCatalog.id).limit(1)) is not None


def seed_database(session: Session, *, force: bool = False) -> dict[str, int]:
    """Sentetik veriyi yükler ve eklenen kayıt sayılarını döndürür.

    `force=False` iken zaten dolu bir veritabanına dokunmaz; bu, sunucunun
    her açılışında güvenle çağrılabilmesini sağlar.
    """
    if is_seeded(session) and not force:
        return {"skipped": 1}

    sites = _seed_sites(session)
    _seed_users(session, sites)
    items = _seed_catalog(session)
    _seed_parameters(session)
    _seed_fleet_and_inventory(session, sites, items)
    _seed_demand_and_failures(session, sites, items)
    _seed_events(session, sites, items)
    _seed_tickets(session, sites, items)
    session.commit()

    return {
        "sites": len(sites),
        "catalog_items": len(items),
        "fleet_cohorts": session.query(FleetCohort).count(),
        "inventory_rows": session.query(InventorySnapshot).count(),
        "demand_observations": session.query(DemandObservation).count(),
        "failure_records": session.query(FailureRecord).count(),
        "users": session.query(User).count(),
        "category_parameters": session.query(CategoryParameter).count(),
        "stockout_events": session.query(StockoutEvent).count(),
        "tickets": session.query(Ticket).count(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="KDS veritabanını kur ve sentetik veriyle doldur.")
    parser.add_argument(
        "--reset", action="store_true", help="Mevcut tabloları silip sıfırdan oluştur."
    )
    args = parser.parse_args()

    if args.reset:
        drop_all()
    create_all()

    with SessionLocal() as session:
        counts = seed_database(session, force=args.reset)

    stamp = utcnow().strftime("%Y-%m-%d %H:%M UTC")
    print(f"Veritabani hazir ({settings.database_url}) - {stamp}")
    for key, value in counts.items():
        print(f"  {key:<22} {value}")


if __name__ == "__main__":
    main()
