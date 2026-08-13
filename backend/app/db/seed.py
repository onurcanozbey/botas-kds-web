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
from ..core.enums import UserRole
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
    User,
)


def _seed_users(session: Session) -> None:
    """İki demo hesap: bir yönetici, bir görüntüleyici."""
    accounts = [
        ("admin", "Sistem Yöneticisi", settings.seed_admin_password, UserRole.ADMIN),
        ("izleyici", "Görüntüleyici Kullanıcı", settings.seed_viewer_password, UserRole.VIEWER),
    ]
    for username, full_name, password, role in accounts:
        session.add(
            User(
                username=username,
                full_name=full_name,
                password_hash=hash_password(password),
                role=role.value,
            )
        )


def _seed_sites(session: Session) -> dict[str, Site]:
    sites: dict[str, Site] = {}
    for entry in gen.generate_sites():
        site = Site(code=entry["code"], name=entry["name"], description=entry["description"])
        session.add(site)
        sites[entry["code"]] = site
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

    _seed_users(session)
    sites = _seed_sites(session)
    items = _seed_catalog(session)
    _seed_parameters(session)
    _seed_fleet_and_inventory(session, sites, items)
    _seed_demand_and_failures(session, sites, items)
    _seed_events(session, sites, items)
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

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    print(f"Veritabani hazir ({settings.database_url}) - {stamp}")
    for key, value in counts.items():
        print(f"  {key:<22} {value}")


if __name__ == "__main__":
    main()
