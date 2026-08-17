"""
Sipariş Takip Uç Noktaları (Kanban)
=====================================

Sipariş listesi, Kanban panosu, otomatik öneri üretimi ve durum geçişleri.
Durum makinesi kuralları `core/order_workflow.py`'de; burada yalnızca HTTP
katmanı var.
"""

from __future__ import annotations

import anyio
from fastapi import APIRouter, HTTPException, Query, status

from ..core.catalog_pipeline import run_catalog_analysis
from ..core.enums import ORDER_BOARD_COLUMNS, ORDER_STATUS_LABELS, OrderStatus, label_for
from ..core.order_workflow import InvalidTransitionError, allowed_next, build_suggestions
from ..repositories import catalog as catalog_repo
from ..repositories import inventory as inventory_repo
from ..repositories import orders as orders_repo
from ..schemas import (
    OrderBoard,
    OrderBoardColumn,
    OrderCreate,
    OrderGenerateResponse,
    OrderOut,
    OrderResetResponse,
    OrderTransitionRequest,
)
from .deps import AdminUser, CurrentUser, DbSession, ScopedSiteId, assert_site_access

router = APIRouter(prefix="/api/orders", tags=["siparişler"])


def _to_order_out(order, item, site) -> OrderOut:
    unit_cost = order.unit_cost_try if order.unit_cost_try else item.unit_cost_try
    return OrderOut(
        id=order.id,
        site_id=order.site_id,
        site_code=site.code,
        catalog_id=order.catalog_id,
        code=item.code,
        display_name=item.display_name,
        category=item.category,
        criticality_class=item.criticality_class,
        status=order.status,
        status_label=label_for(order.status, ORDER_STATUS_LABELS),
        allowed_transitions=allowed_next(order.status),
        quantity=order.quantity,
        unit_cost_try=unit_cost,
        total_value_try=round(order.quantity * unit_cost, 2) if unit_cost else None,
        reorder_point_at_creation=order.reorder_point_at_creation,
        stock_at_creation=order.stock_at_creation,
        suggested_at=order.suggested_at,
        placed_at=order.placed_at,
        received_at=order.received_at,
        cancelled_at=order.cancelled_at,
        note=order.note,
        created_by=order.created_by,
    )


@router.get("", response_model=list[OrderOut])
async def list_orders(
    session: DbSession,
    _user: CurrentUser,
    order_status: list[str] | None = Query(
        None,
        alias="status",
        description=(
            "Duruma göre filtrele. Tekrarlanabilir (?status=RECEIVED&status=CANCELLED) "
            "— Sipariş Geçmişi sayfası kapanmış iki durumu birlikte bu şekilde ister."
        ),
    ),
    site_id: ScopedSiteId = None,
) -> list[OrderOut]:
    statuses = tuple(order_status) if order_status else None
    rows = orders_repo.list_orders(session, site_id=site_id, statuses=statuses)
    return [_to_order_out(order, item, site) for order, item, site in rows]


@router.get("/board", response_model=OrderBoard)
async def order_board(
    session: DbSession,
    _user: CurrentUser,
    site_id: ScopedSiteId = None,
) -> OrderBoard:
    """Kanban panosu: siparişler durum sütunlarına ayrılmış halde.

    Yalnızca eylem bekleyen durumlar gösterilir (bkz. `ORDER_BOARD_COLUMNS`).
    TESLİM ALINDI ve İPTAL EDİLDİ pano üzerinde birikmesin diye sorgunun
    kendisinde dışlanır — yalnızca son adımda süzülselerdi, sistem yaşlandıkça
    büyüyen bir geçmişi her pano yüklemesinde gereksiz yere çekerdik. Sütun
    sırası `ORDER_BOARD_COLUMNS` ile sabitlenir, böylece arayüz sıralamayı
    kendi kurgulamak zorunda kalmaz.
    """
    rows = orders_repo.list_orders(
        session, site_id=site_id, statuses=tuple(s.value for s in ORDER_BOARD_COLUMNS)
    )
    grouped: dict[str, list[OrderOut]] = {s.value: [] for s in ORDER_BOARD_COLUMNS}

    for order, item, site in rows:
        if order.status in grouped:
            grouped[order.status].append(_to_order_out(order, item, site))

    columns = [
        OrderBoardColumn(
            status=column.value,
            label=ORDER_STATUS_LABELS[column],
            orders=grouped[column.value],
            total_value_try=round(
                sum(o.total_value_try or 0.0 for o in grouped[column.value]), 2
            ),
        )
        for column in ORDER_BOARD_COLUMNS
    ]

    return OrderBoard(
        columns=columns,
        open_order_count=orders_repo.count_open(session, site_id=site_id),
        total_open_value_try=round(orders_repo.open_order_value(session, site_id=site_id), 2),
    )


@router.post("/generate", response_model=OrderGenerateResponse)
async def generate_suggestions(
    session: DbSession,
    admin: AdminUser,
    site_id: ScopedSiteId = None,
) -> OrderGenerateResponse:
    """Stok durumu REORDER olan kalemler için sipariş önerisi üretir.

    Aynı kalem/yerleşke için zaten AÇIK bir sipariş varsa yenisi
    üretilmez; aksi halde her çalıştırmada yinelenen öneriler birikirdi.
    """
    contexts = await anyio.to_thread.run_sync(
        lambda: inventory_repo.build_item_contexts(session, site_id=site_id)
    )
    analysis = await anyio.to_thread.run_sync(run_catalog_analysis, contexts)

    existing = orders_repo.open_order_keys(session, site_id=site_id)
    suggestions = build_suggestions(analysis.decisions, existing_open_keys=existing)

    triggered = sum(1 for d in analysis.decisions if d.stock_status == "REORDER")
    created: list[OrderOut] = []

    for suggestion in suggestions:
        item = catalog_repo.get_item_by_code(session, suggestion.code)
        site = inventory_repo.get_site_by_code(session, suggestion.site_code or "")
        if item is None or site is None:
            continue

        order = orders_repo.create_order(
            session,
            site_id=site.id,
            catalog_id=item.id,
            quantity=suggestion.quantity,
            username=admin.username,
            unit_cost=item.unit_cost_try,
            reorder_point=suggestion.reorder_point,
            stock_at_creation=suggestion.current_stock,
            note="Yeniden sipariş noktası aşıldığı için sistem tarafından önerildi.",
        )
        created.append(_to_order_out(order, item, site))

    session.commit()

    skipped = max(0, triggered - len(created))
    return OrderGenerateResponse(
        created=created,
        skipped_existing=skipped,
        message=(
            f"{len(created)} yeni sipariş önerisi oluşturuldu."
            + (f" {skipped} kalem için zaten açık sipariş vardı." if skipped else "")
        ),
    )


@router.post("/reset-suggestions", response_model=OrderResetResponse)
async def reset_suggestions(
    session: DbSession,
    admin: AdminUser,
    site_id: ScopedSiteId = None,
) -> OrderResetResponse:
    """Henüz VERİLDİ'ye geçmemiş (ÖNERİLDİ) siparişleri toplu iptal eder.

    Öneri üretimi aynı kalem/yerleşke için zaten AÇIK bir sipariş varsa
    yenisini üretmez (bkz. `generate_suggestions`). Parametreler ya da stok
    durumu değiştiğinde eski öneriler bu yüzden birikip yeniden üretimi
    engelleyebilir; bu uç nokta o birikimi temizler ki bir sonraki
    "Öneri Üret" çalıştırması sıfırdan, güncel verilerle başlasın.

    Yalnızca ÖNERİLDİ durumundakiler etkilenir. VERİLDİ bir sipariş zaten
    tedarikçiye iletilmiş bir taahhüttür — "sıfırlama" bunu iptal etmemeli;
    o siparişin kendi "İptal et" düğmesi var.
    """
    rows = orders_repo.list_orders(
        session, site_id=site_id, statuses=(OrderStatus.SUGGESTED.value,)
    )

    for order, _item, _site in rows:
        orders_repo.apply_transition(
            session,
            order,
            OrderStatus.CANCELLED.value,
            username=admin.username,
            note="Toplu sıfırlama: öneri yeniden üretilecek.",
        )

    session.commit()

    count = len(rows)
    return OrderResetResponse(
        cancelled_count=count,
        message=(
            f"{count} öneri sıfırlandı."
            if count
            else "Sıfırlanacak öneri yok."
        ),
    )


@router.post("", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
async def create_manual_order(
    payload: OrderCreate, session: DbSession, admin: AdminUser
) -> OrderOut:
    """Elle sipariş kaydı açar (sistem önerisi beklemeden)."""
    assert_site_access(admin, payload.site_id)

    item = catalog_repo.get_item(session, payload.catalog_id)
    site = inventory_repo.get_site(session, payload.site_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Kalem bulunamadı.")
    if site is None:
        raise HTTPException(status_code=404, detail="Yerleşke bulunamadı.")

    snapshot = inventory_repo.get_snapshot(session, site.id, item.id)
    order = orders_repo.create_order(
        session,
        site_id=site.id,
        catalog_id=item.id,
        quantity=payload.quantity,
        username=admin.username,
        unit_cost=item.unit_cost_try,
        stock_at_creation=float(snapshot.quantity_on_hand) if snapshot else 0.0,
        note=payload.note,
    )
    session.commit()
    return _to_order_out(order, item, site)


@router.post("/{order_id}/transition", response_model=OrderOut)
async def transition_order(
    order_id: int,
    payload: OrderTransitionRequest,
    session: DbSession,
    admin: AdminUser,
) -> OrderOut:
    """Siparişi bir sonraki duruma taşır.

    'Teslim Alındı' işaretlendiğinde ilgili yerleşkenin stok seviyesi
    otomatik artar ve denetim kaydı yazılır.
    """
    order = orders_repo.get_order(session, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Sipariş bulunamadı.")

    assert_site_access(admin, order.site_id)

    try:
        orders_repo.apply_transition(
            session, order, payload.to_status, username=admin.username, note=payload.note
        )
    except InvalidTransitionError as exc:
        session.rollback()
        # 409: istek geçerli ama kaynağın mevcut durumuyla çelişiyor.
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    session.commit()

    item = catalog_repo.get_item(session, order.catalog_id)
    site = inventory_repo.get_site(session, order.site_id)
    return _to_order_out(order, item, site)


@router.get("/statuses", response_model=dict)
async def list_statuses(_user: CurrentUser) -> dict:
    """Durum kodları ve Türkçe etiketleri — arayüz etiketleri buradan alır."""
    return {
        "statuses": [
            {"value": s.value, "label": ORDER_STATUS_LABELS[s], "next": allowed_next(s)}
            for s in OrderStatus
        ],
        "board_columns": [s.value for s in ORDER_BOARD_COLUMNS],
    }
