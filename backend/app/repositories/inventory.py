"""
Yerleşke, Stok ve Talep Verisi Erişimi
========================================

Ayrıca `build_item_contexts()`: veritabanı satırlarını hesaplama motorunun
anlayacağı saf `ItemContext` nesnelerine çevirir. Bu dönüşüm burada yapılır
ki `app/core` katmanı ORM'i hiç görmesin.
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.catalog_pipeline import ItemContext
from ..db.models import (
    CategoryParameter,
    DemandObservation,
    FleetCohort,
    HardwareCatalog,
    InventorySnapshot,
    Order,
    Site,
    User,
)
from ..core.enums import OrderStatus, UserStatus
from . import catalog as catalog_repo


# ---------------------------------------------------------------------------
# Yerleşkeler
# ---------------------------------------------------------------------------

def list_sites(session: Session, *, include_inactive: bool = False) -> list[Site]:
    query = select(Site).order_by(Site.id)
    if not include_inactive:
        query = query.where(Site.is_active.is_(True))
    return list(session.scalars(query).all())


def get_site(session: Session, site_id: int) -> Site | None:
    return session.get(Site, site_id)


def get_site_by_code(session: Session, code: str) -> Site | None:
    return session.scalar(select(Site).where(Site.code == code))


def count_active_users(session: Session, site_id: int) -> int:
    """Bu birime bağlı etkin kullanıcı sayısı.

    Birim pasifleştirilmeden önce sorulur: kullanıcısı olan bir birimi
    kapatmak, o kullanıcıları erişemedikleri bir kapsama hapsederdi.
    """
    return int(
        session.scalar(
            select(func.count(User.id)).where(
                User.site_id == site_id,
                User.status == UserStatus.ACTIVE.value,
            )
        )
        or 0
    )


# ---------------------------------------------------------------------------
# Stok
# ---------------------------------------------------------------------------

def list_inventory(session: Session, *, site_id: int | None = None) -> list[tuple]:
    """(snapshot, katalog kalemi, yerleşke) üçlülerini döndürür."""
    query = (
        select(InventorySnapshot, HardwareCatalog, Site)
        .join(HardwareCatalog, HardwareCatalog.id == InventorySnapshot.catalog_id)
        .join(Site, Site.id == InventorySnapshot.site_id)
        .where(HardwareCatalog.is_active.is_(True))
        .order_by(Site.code, HardwareCatalog.category, HardwareCatalog.display_name)
    )
    if site_id is not None:
        query = query.where(InventorySnapshot.site_id == site_id)
    return list(session.execute(query).all())


def get_snapshot(
    session: Session, site_id: int, catalog_id: int
) -> InventorySnapshot | None:
    return session.scalar(
        select(InventorySnapshot).where(
            InventorySnapshot.site_id == site_id,
            InventorySnapshot.catalog_id == catalog_id,
        )
    )


def adjust_stock(
    session: Session, site_id: int, catalog_id: int, delta: float
) -> tuple[float, float]:
    """Stok seviyesini `delta` kadar değiştirir.

    Kayıt yoksa sıfırdan oluşturulur (bir kalem ilk kez o yerleşkeye
    girebilir). Stok negatife düşürülmez; çıkış talebi eldekinden fazlaysa
    sıfırda durur — negatif fiziksel stok anlamsızdır.

    Returns
    -------
    (önceki_miktar, yeni_miktar)
    """
    snapshot = get_snapshot(session, site_id, catalog_id)
    if snapshot is None:
        snapshot = InventorySnapshot(
            site_id=site_id, catalog_id=catalog_id, quantity_on_hand=0.0
        )
        session.add(snapshot)
        session.flush()

    previous = float(snapshot.quantity_on_hand)
    snapshot.quantity_on_hand = max(0.0, previous + delta)
    session.flush()
    return previous, float(snapshot.quantity_on_hand)


def total_stock_value(session: Session, *, site_id: int | None = None) -> float:
    query = (
        select(func.sum(InventorySnapshot.quantity_on_hand * HardwareCatalog.unit_cost_try))
        .join(HardwareCatalog, HardwareCatalog.id == InventorySnapshot.catalog_id)
        .where(HardwareCatalog.is_active.is_(True))
    )
    if site_id is not None:
        query = query.where(InventorySnapshot.site_id == site_id)
    return float(session.scalar(query) or 0.0)


# ---------------------------------------------------------------------------
# Hesaplama girdisi hazırlama
# ---------------------------------------------------------------------------

def _fleet_by_item(session: Session, site_id: int | None) -> dict[int, list[dict]]:
    query = select(FleetCohort)
    if site_id is not None:
        query = query.where(FleetCohort.site_id == site_id)

    grouped: dict[int, list[dict]] = {}
    for cohort in session.scalars(query).all():
        grouped.setdefault(cohort.catalog_id, []).append(
            {"device_age_months": cohort.device_age_months, "quantity": cohort.quantity}
        )
    return grouped


def _demand_by_item(session: Session, site_id: int | None) -> dict[int, list[float]]:
    """Kalem başına, döneme göre SIRALI tüketim serisi.

    Sıralama kritik: ağırlıklı hareketli ortalama son döneme en yüksek
    ağırlığı verir, dolayısıyla serinin eskiden yeniye sıralı olması şart.
    """
    query = select(DemandObservation).order_by(DemandObservation.period_start)
    if site_id is not None:
        query = query.where(DemandObservation.site_id == site_id)

    grouped: dict[int, list[float]] = {}
    for observation in session.scalars(query).all():
        grouped.setdefault(observation.catalog_id, []).append(
            float(observation.quantity_consumed)
        )
    return grouped


def _open_order_quantities(session: Session, site_id: int | None) -> dict[int, float]:
    """Yoldaki (verilmiş ama teslim alınmamış) miktarlar.

    Periyodik gözden geçirmede sipariş miktarı hesaplanırken eldeki stoğa
    yoldaki miktar da eklenir; aksi halde aynı ihtiyaç için ikinci kez
    sipariş açılır.
    """
    query = select(Order.catalog_id, func.sum(Order.quantity)).where(
        Order.status == OrderStatus.PLACED.value
    )
    if site_id is not None:
        query = query.where(Order.site_id == site_id)
    query = query.group_by(Order.catalog_id)

    return {catalog_id: float(total or 0.0) for catalog_id, total in session.execute(query).all()}


def build_item_contexts(
    session: Session, *, site_id: int | None = None
) -> list[ItemContext]:
    """Veritabanından hesaplama motorunun girdisini üretir.

    `site_id` verilirse yalnızca o yerleşke; verilmezse tüm yerleşkeler için
    kalem × yerleşke bağlamları döndürülür.
    """
    sites = list_sites(session)
    if site_id is not None:
        sites = [s for s in sites if s.id == site_id]

    items = catalog_repo.list_items(session)
    parameters = {p.category: p for p in catalog_repo.list_parameters(session)}

    contexts: list[ItemContext] = []

    for site in sites:
        fleet = _fleet_by_item(session, site.id)
        demand = _demand_by_item(session, site.id)
        on_order = _open_order_quantities(session, site.id)

        snapshots = {
            snapshot.catalog_id: snapshot
            for snapshot in session.scalars(
                select(InventorySnapshot).where(InventorySnapshot.site_id == site.id)
            ).all()
        }

        for item in items:
            snapshot = snapshots.get(item.id)

            # Her yerleşkede her kalem taşınmaz: bir terminalde ofis mobilyası,
            # bir genel müdürlükte kaynak elektrodu bulunmaz. Stok kaydının
            # VARLIĞI, o birimin bu kalemi taşıdığının işaretidir; kayıt yoksa
            # kalem o yerleşkenin kapsamı dışındadır.
            #
            # Bu kontrol olmasaydı taşınmayan kalemler "stok 0" sayılıp
            # yanlışlıkla sipariş eşiğini aşmış görünürdü.
            if snapshot is None:
                continue

            params: CategoryParameter | None = parameters.get(item.category)
            costs = catalog_repo.effective_costs(item, params)

            contexts.append(
                ItemContext(
                    code=item.code,
                    display_name=item.display_name,
                    category=item.category,
                    subcategory=item.subcategory,
                    unit_cost=costs["unit_cost"],
                    holding_cost_rate=costs["holding_cost_rate"],
                    order_cost=costs["order_cost"],
                    lead_time_days=costs["lead_time_days"],
                    lead_time_std_days=costs["lead_time_std_days"],
                    site_code=site.code,
                    site_name=site.name,
                    demand_model_type=item.demand_model_type,
                    criticality_class=item.criticality_class,
                    shelf_life_days=item.shelf_life_days,
                    service_level=params.service_level if params else 0.95,
                    # Kategorinin motoru artık kayıttan gelir; hesaplama
                    # çekirdeği veritabanı tanımadığı için veri olarak taşınır.
                    policy_override=params.policy if params else None,
                    review_policy_override=params.review_policy if params else None,
                    review_period_days=params.review_period_days if params else None,
                    annual_horizon_months=params.annual_horizon_months if params else 12.0,
                    underage_cost=params.underage_cost_try if params else None,
                    overage_cost=params.overage_cost_try if params else None,
                    current_stock=float(snapshot.quantity_on_hand) if snapshot else 0.0,
                    on_order=on_order.get(item.id, 0.0),
                    fleet_cohorts=fleet.get(item.id, []),
                    weibull_shape_k=item.weibull_shape_k,
                    weibull_scale_lambda=item.weibull_scale_lambda,
                    demand_observations=demand.get(item.id, []),
                )
            )

    return contexts
