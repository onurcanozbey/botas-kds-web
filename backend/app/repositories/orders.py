"""
Sipariş Veri Erişimi ve İş Akışı Uygulaması
=============================================

Durum makinesinin kuralları `core/order_workflow.py`'de; burada yalnızca
o kuralların veritabanına UYGULANMASI var. Bu ayrım sayesinde geçiş
mantığı bir HTTP istemcisi veya veritabanı olmadan test edilebiliyor.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.enums import OrderStatus
from ..core.order_workflow import TransitionEffect, transition
from ..core.timeutil import utcnow
from ..db.models import HardwareCatalog, Order, Site
from . import audit, inventory as inventory_repo

#: Henüz kapanmamış (stoğa dönüşmemiş) durumlar.
OPEN_STATUSES: tuple[str, ...] = (OrderStatus.SUGGESTED.value, OrderStatus.PLACED.value)



def list_orders(
    session: Session,
    *,
    site_id: int | None = None,
    statuses: tuple[str, ...] | None = None,
) -> list[tuple[Order, HardwareCatalog, Site]]:
    query = (
        select(Order, HardwareCatalog, Site)
        .join(HardwareCatalog, HardwareCatalog.id == Order.catalog_id)
        .join(Site, Site.id == Order.site_id)
        .order_by(Order.suggested_at.desc())
    )
    if site_id is not None:
        query = query.where(Order.site_id == site_id)
    if statuses:
        query = query.where(Order.status.in_(statuses))
    return list(session.execute(query).all())


def get_order(session: Session, order_id: int) -> Order | None:
    return session.get(Order, order_id)


def open_order_keys(session: Session, *, site_id: int | None = None) -> set[tuple[str, str | None]]:
    """Açık siparişi olan (kalem kodu, yerleşke kodu) çiftleri.

    Öneri üretirken yinelenen kayıt oluşmasını engellemek için kullanılır.
    """
    query = (
        select(HardwareCatalog.code, Site.code)
        .select_from(Order)
        .join(HardwareCatalog, HardwareCatalog.id == Order.catalog_id)
        .join(Site, Site.id == Order.site_id)
        .where(Order.status.in_(OPEN_STATUSES))
    )
    if site_id is not None:
        query = query.where(Order.site_id == site_id)
    return {(code, site_code) for code, site_code in session.execute(query).all()}


def count_open(session: Session, *, site_id: int | None = None) -> int:
    query = select(func.count(Order.id)).where(Order.status.in_(OPEN_STATUSES))
    if site_id is not None:
        query = query.where(Order.site_id == site_id)
    return int(session.scalar(query) or 0)


def count_awaiting_action(session: Session, *, site_id: int | None = None) -> int:
    """Yöneticinin KARAR VERMESİ gereken siparişler — navigasyon rozeti.

    Yalnızca ÖNERİLDİ sayılır; VERİLDİ durumundaki sipariş tedarikçide
    bekliyordur ve yöneticinin yapacağı bir şey yoktur. Rozet "senden bir
    eylem bekleniyor" demektir, "açık iş var" değil — ikisini karıştırmak,
    kullanıcı hiçbir şey yapamazken sürekli yanan bir rozet üretirdi.
    """
    query = select(func.count(Order.id)).where(
        Order.status == OrderStatus.SUGGESTED.value
    )
    if site_id is not None:
        query = query.where(Order.site_id == site_id)
    return int(session.scalar(query) or 0)


def open_order_value(session: Session, *, site_id: int | None = None) -> float:
    query = (
        select(func.sum(Order.quantity * HardwareCatalog.unit_cost_try))
        .select_from(Order)
        .join(HardwareCatalog, HardwareCatalog.id == Order.catalog_id)
        .where(Order.status.in_(OPEN_STATUSES))
    )
    if site_id is not None:
        query = query.where(Order.site_id == site_id)
    return float(session.scalar(query) or 0.0)


def create_order(
    session: Session,
    *,
    site_id: int,
    catalog_id: int,
    quantity: float,
    username: str,
    unit_cost: float | None = None,
    reorder_point: float | None = None,
    stock_at_creation: float | None = None,
    note: str | None = None,
    status: OrderStatus = OrderStatus.SUGGESTED,
) -> Order:
    order = Order(
        site_id=site_id,
        catalog_id=catalog_id,
        quantity=quantity,
        unit_cost_try=unit_cost,
        reorder_point_at_creation=reorder_point,
        stock_at_creation=stock_at_creation,
        note=note,
        created_by=username,
        status=status.value,
    )
    session.add(order)
    session.flush()

    audit.record(
        session,
        username=username,
        action="order.create",
        entity_type="order",
        entity_id=order.id,
        detail={
            "miktar": quantity,
            "durum": order.status,
            "yerleske_id": site_id,
            "kalem_id": catalog_id,
        },
    )
    return order


def apply_transition(
    session: Session,
    order: Order,
    to_status: str,
    *,
    username: str,
    note: str | None = None,
) -> TransitionEffect:
    """Durum geçişini doğrular, uygular ve yan etkilerini işler.

    Teslim alım stok seviyesini artırır; bu, durum makinesinin tarif ettiği
    `stock_delta` üzerinden yapılır — kural burada tekrar yazılmaz.
    """
    effect = transition(order.status, to_status, order.quantity)

    order.status = effect.to_status.value
    now = utcnow()

    if effect.to_status is OrderStatus.PLACED:
        order.placed_at = now
    elif effect.to_status is OrderStatus.RECEIVED:
        order.received_at = now
    elif effect.to_status is OrderStatus.CANCELLED:
        order.cancelled_at = now

    if note:
        order.note = note

    detail = {
        "onceki_durum": effect.from_status.value,
        "yeni_durum": effect.to_status.value,
        "miktar": order.quantity,
    }

    if effect.stock_delta:
        previous, new_quantity = inventory_repo.adjust_stock(
            session, order.site_id, order.catalog_id, effect.stock_delta
        )
        detail["stok_onceki"] = previous
        detail["stok_yeni"] = new_quantity

    session.flush()
    audit.record(
        session,
        username=username,
        action=effect.audit_action,
        entity_type="order",
        entity_id=order.id,
        detail=detail,
    )
    return effect
