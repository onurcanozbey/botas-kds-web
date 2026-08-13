"""
Stok, Katalog Analizi, Genel Özet ve Olay Uç Noktaları
========================================================

Ağır hesaplar (katalog analizi, ABC) `anyio.to_thread.run_sync` ile worker
thread'e devredilir — mevcut desenle tutarlı.
"""

from __future__ import annotations

import anyio
from fastapi import APIRouter, HTTPException, Query, status

from ..core.catalog_pipeline import run_catalog_analysis
from ..core.enums import (
    CRITICALITY_LABELS,
    EVENT_TYPE_LABELS,
    INVENTORY_POLICY_LABELS,
    ROOT_CAUSE_LABELS,
    InventoryPolicy,
    label_for,
)
from ..core.abc_classification import PRIORITY_LABELS
from ..core.order_workflow import InvalidTransitionError
from ..repositories import audit, catalog as catalog_repo
from ..repositories import events as events_repo
from ..repositories import inventory as inventory_repo
from ..repositories import orders as orders_repo
from ..schemas import (
    AuditLogOut,
    CatalogAnalysisResponse,
    InventoryRow,
    OverviewResponse,
    ParetoResponse,
    SiteSummary,
    StockEntryRequest,
    StockEntryResponse,
    StockoutEventCreate,
    StockoutEventOut,
)
from .deps import (
    AdminUser,
    CurrentUser,
    DbSession,
    ScopedSiteId,
    SuperAdminUser,
    assert_site_access,
    resolve_site_scope,
)

router = APIRouter(prefix="/api", tags=["envanter"])


# ---------------------------------------------------------------------------
# Stok listesi
# ---------------------------------------------------------------------------

@router.get("/inventory", response_model=list[InventoryRow])
async def list_inventory(
    session: DbSession,
    _user: CurrentUser,
    site_id: ScopedSiteId = None,
) -> list[InventoryRow]:
    rows = inventory_repo.list_inventory(session, site_id=site_id)
    return [
        InventoryRow(
            site_id=site.id,
            site_code=site.code,
            site_name=site.name,
            catalog_id=item.id,
            code=item.code,
            display_name=item.display_name,
            category=item.category,
            quantity_on_hand=snapshot.quantity_on_hand,
            unit_cost_try=item.unit_cost_try,
            stock_value_try=round(snapshot.quantity_on_hand * item.unit_cost_try, 2),
        )
        for snapshot, item, site in rows
    ]


# ---------------------------------------------------------------------------
# Katalog analizi
# ---------------------------------------------------------------------------

def _to_decision_out(decision) -> dict:
    policy = InventoryPolicy(decision.policy)
    return {
        **decision.__dict__,
        "policy_label": INVENTORY_POLICY_LABELS[policy],
        "criticality_label": label_for(decision.criticality_class, CRITICALITY_LABELS),
        "priority_label": PRIORITY_LABELS.get(decision.priority) if decision.priority else None,
    }


@router.get("/analysis/catalog", response_model=CatalogAnalysisResponse)
async def analyze_catalog(
    session: DbSession,
    _user: CurrentUser,
    site_id: ScopedSiteId = None,
) -> CatalogAnalysisResponse:
    """Çok kategorili KDS analizi.

    Her kalem kendi kategorisinin politika motoruyla hesaplanır; çıktı tek
    bir sözleşmeye indirgenir. ABC sınıflandırması portföy genelinde yapılır.
    """
    contexts = await anyio.to_thread.run_sync(
        lambda: inventory_repo.build_item_contexts(session, site_id=site_id)
    )
    if not contexts:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analiz edilecek kalem bulunamadı. Veritabanı boş olabilir.",
        )

    analysis = await anyio.to_thread.run_sync(run_catalog_analysis, contexts)

    site = inventory_repo.get_site(session, site_id) if site_id else None
    return CatalogAnalysisResponse(
        site_code=site.code if site else None,
        decisions=[_to_decision_out(d) for d in analysis.decisions],
        kpi=analysis.kpi,
        abc_distribution=analysis.abc_distribution,
        abc_curve=analysis.abc_curve,
        warnings=analysis.warnings,
    )


@router.get("/analysis/overview", response_model=OverviewResponse)
async def overview(session: DbSession, user: CurrentUser) -> OverviewResponse:
    """Genel Özet — yerleşkelerin birleşik görünümü.

    Kapsamı sınırlı kullanıcı (yerleşke yöneticisi, saha kullanıcısı) yalnızca
    KENDİ yerleşkesini görür. Bu daraltma diğer uç noktalardaki `site_id`
    kapsam çözümüyle aynı kuralı uygular; burada ayrıca yapılması gerekti
    çünkü genel özet tanımı gereği yerleşke filtresi almıyor — sonuç olarak
    yerleşke yöneticisi tüm kurumun stok değerini görebiliyordu.
    """
    scoped_site = resolve_site_scope(user, None)

    contexts = await anyio.to_thread.run_sync(
        lambda: inventory_repo.build_item_contexts(session, site_id=scoped_site)
    )
    analysis = await anyio.to_thread.run_sync(run_catalog_analysis, contexts)

    by_site: dict[str, list] = {}
    for decision in analysis.decisions:
        by_site.setdefault(decision.site_code or "-", []).append(decision)

    visible_sites = [
        site
        for site in inventory_repo.list_sites(session)
        if scoped_site is None or site.id == scoped_site
    ]

    summaries: list[SiteSummary] = []
    for site in visible_sites:
        decisions = by_site.get(site.code, [])
        summaries.append(
            SiteSummary(
                site_code=site.code,
                site_name=site.name,
                item_count=len(decisions),
                stock_value_try=round(
                    sum((d.current_stock or 0.0) * d.unit_cost_try for d in decisions), 0
                ),
                reorder_triggered_count=sum(
                    1 for d in decisions if d.stock_status == "REORDER"
                ),
                vital_at_risk_count=sum(
                    1
                    for d in decisions
                    if d.stock_status == "REORDER" and d.criticality_class == "VITAL"
                ),
                open_order_count=orders_repo.count_open(session, site_id=site.id),
            )
        )

    return OverviewResponse(
        kpi=analysis.kpi,
        abc_distribution=analysis.abc_distribution,
        sites=summaries,
        open_order_count=orders_repo.count_open(session, site_id=scoped_site),
        total_open_order_value_try=round(
            orders_repo.open_order_value(session, site_id=scoped_site), 2
        ),
    )


# ---------------------------------------------------------------------------
# Yeni stok girişi
# ---------------------------------------------------------------------------

@router.post("/stock-entries", response_model=StockEntryResponse)
async def create_stock_entry(
    payload: StockEntryRequest, session: DbSession, admin: AdminUser
) -> StockEntryResponse:
    """Depoya fiziksel stok girişi kaydeder.

    Yan etkiler:
      * ilgili yerleşkenin stok seviyesi artar,
      * bir sipariş ilişkilendirildiyse o sipariş 'Teslim Alındı'ya çekilir,
      * denetim kaydı yazılır.

    Sipariş kapatma, stok artışını KENDİSİ yaptığından çift sayım olmaması
    için burada ayrıca stok eklenmez.
    """
    # Kapsamı sınırlı yönetici başka yerleşkeye stok giremez.
    assert_site_access(admin, payload.site_id)

    site = inventory_repo.get_site(session, payload.site_id)
    if site is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Yerleşke bulunamadı (id={payload.site_id}).",
        )

    item = catalog_repo.get_item(session, payload.catalog_id)
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Kalem bulunamadı (id={payload.catalog_id}).",
        )
    if not item.is_active:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"'{item.display_name}' pasif durumda; stok girişi yapılamaz.",
        )

    closed_order_id: int | None = None
    order = None

    if payload.order_id is not None:
        order = orders_repo.get_order(session, payload.order_id)
        if order is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Sipariş bulunamadı (id={payload.order_id}).",
            )
        if order.catalog_id != item.id or order.site_id != site.id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    "Seçilen sipariş, girilen kalem veya yerleşkeyle eşleşmiyor. "
                    "Doğru siparişi seçtiğinizden emin olun."
                ),
            )

    snapshot = inventory_repo.get_snapshot(session, site.id, item.id)
    previous = float(snapshot.quantity_on_hand) if snapshot else 0.0

    if order is not None:
        # Sipariş kapanışı stoğu kendisi artırır.
        try:
            orders_repo.apply_transition(
                session, order, "RECEIVED", username=admin.username, note=payload.note
            )
        except InvalidTransitionError as exc:
            session.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

        closed_order_id = order.id
        new_snapshot = inventory_repo.get_snapshot(session, site.id, item.id)
        new_quantity = float(new_snapshot.quantity_on_hand) if new_snapshot else previous
        added = new_quantity - previous
    else:
        previous, new_quantity = inventory_repo.adjust_stock(
            session, site.id, item.id, payload.quantity
        )
        added = payload.quantity

    if payload.unit_cost_try:
        item.unit_cost_try = payload.unit_cost_try

    audit.record(
        session,
        username=admin.username,
        action="stock.entry",
        entity_type="inventory",
        entity_id=f"{site.code}/{item.code}",
        detail={
            "onceki": previous,
            "eklenen": added,
            "yeni": new_quantity,
            "siparis_id": closed_order_id,
            "not": payload.note,
        },
    )
    session.commit()

    message = f"{added:.1f} adet giriş yapıldı; yeni stok {new_quantity:.1f}."
    if closed_order_id:
        message += f" {closed_order_id} numaralı sipariş 'Teslim Alındı' olarak kapatıldı."

    return StockEntryResponse(
        site_code=site.code,
        code=item.code,
        display_name=item.display_name,
        previous_quantity=round(previous, 1),
        added_quantity=round(added, 1),
        new_quantity=round(new_quantity, 1),
        closed_order_id=closed_order_id,
        message=message,
    )


# ---------------------------------------------------------------------------
# Kök neden olayları
# ---------------------------------------------------------------------------

@router.get("/events", response_model=list[StockoutEventOut])
async def list_events(
    session: DbSession,
    _user: CurrentUser,
    days: int | None = Query(None, ge=1, le=3650),
    site_id: ScopedSiteId = None,
) -> list[StockoutEventOut]:
    rows = events_repo.list_events(session, site_id=site_id, days=days)
    return [
        StockoutEventOut(
            id=event.id,
            site_id=event.site_id,
            site_code=site.code,
            catalog_id=event.catalog_id,
            code=item.code if item else None,
            display_name=item.display_name if item else None,
            category=event.category,
            event_type=event.event_type,
            event_type_label=label_for(event.event_type, EVENT_TYPE_LABELS),
            root_cause=event.root_cause,
            root_cause_label=label_for(event.root_cause, ROOT_CAUSE_LABELS),
            occurred_at=event.occurred_at,
            note=event.note,
            reported_by=event.reported_by,
        )
        for event, site, item in rows
    ]


@router.post("/events", response_model=StockoutEventOut, status_code=status.HTTP_201_CREATED)
async def create_event(
    payload: StockoutEventCreate, session: DbSession, admin: AdminUser
) -> StockoutEventOut:
    """Stoksuz kalma / gecikme olayı kaydeder ve kök nedene atar."""
    assert_site_access(admin, payload.site_id)

    site = inventory_repo.get_site(session, payload.site_id)
    if site is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Yerleşke bulunamadı (id={payload.site_id}).",
        )

    item = None
    if payload.catalog_id is not None:
        item = catalog_repo.get_item(session, payload.catalog_id)
        if item is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Kalem bulunamadı (id={payload.catalog_id}).",
            )

    event = events_repo.create_event(
        session,
        site_id=site.id,
        catalog_id=item.id if item else None,
        category=item.category if item else payload.category,
        root_cause=payload.root_cause,
        event_type=payload.event_type,
        occurred_at=payload.occurred_at,
        note=payload.note,
        reported_by=admin.username,
    )
    audit.record(
        session,
        username=admin.username,
        action="event.create",
        entity_type="stockout_event",
        entity_id=event.id,
        detail={"kok_neden": event.root_cause, "tip": event.event_type},
    )
    session.commit()

    return StockoutEventOut(
        id=event.id,
        site_id=event.site_id,
        site_code=site.code,
        catalog_id=event.catalog_id,
        code=item.code if item else None,
        display_name=item.display_name if item else None,
        category=event.category,
        event_type=event.event_type,
        event_type_label=label_for(event.event_type, EVENT_TYPE_LABELS),
        root_cause=event.root_cause,
        root_cause_label=label_for(event.root_cause, ROOT_CAUSE_LABELS),
        occurred_at=event.occurred_at,
        note=event.note,
        reported_by=event.reported_by,
    )


@router.get("/events/pareto", response_model=ParetoResponse)
async def event_pareto(
    session: DbSession,
    _user: CurrentUser,
    days: int | None = Query(None, ge=1, le=3650),
    site_id: ScopedSiteId = None,
) -> ParetoResponse:
    """Kök neden Pareto dağılımı — sayısal seri; çizim frontend'de."""
    return ParetoResponse(**events_repo.pareto(session, site_id=site_id, days=days))


# ---------------------------------------------------------------------------
# Denetim izi
# ---------------------------------------------------------------------------

@router.get("/audit", response_model=list[AuditLogOut])
async def list_audit(
    session: DbSession,
    _admin: SuperAdminUser,
    limit: int = Query(100, ge=1, le=1000),
) -> list[AuditLogOut]:
    """Denetim kayıtları (yalnızca Yönetici)."""
    return [
        AuditLogOut(
            id=entry.id,
            at=entry.at,
            username=entry.username,
            action=entry.action,
            entity_type=entry.entity_type,
            entity_id=entry.entity_id,
            detail=entry.detail,
        )
        for entry in audit.list_recent(session, limit=limit)
    ]
