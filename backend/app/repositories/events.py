"""
Stoksuz Kalma / Gecikme Olayları ve Pareto Analizi
====================================================

Ishikawa (balık kılçığı) kök neden kategorilerine göre loglanan olaylar ve
bunlardan üretilen Pareto dağılımı.

Pareto grafiği SUNUCUDA ÇİZİLMEZ; yalnızca sayısal seri döndürülür, çizimi
frontend recharts ile yapar — mevcut grafik deseniyle tutarlı.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.enums import (
    EVENT_TYPE_LABELS,
    ROOT_CAUSE_LABELS,
    RootCauseCategory,
    label_for,
)
from ..db.models import HardwareCatalog, Site, StockoutEvent

#: Pareto'da "hayati azınlık" sınırı: kümülatif payı bu eşiğe kadar olan
#: kök nedenler, olayların çoğunluğunu açıklayanlardır.
VITAL_FEW_THRESHOLD = 0.80


def list_events(
    session: Session,
    *,
    site_id: int | None = None,
    days: int | None = None,
    limit: int = 200,
) -> list[tuple[StockoutEvent, Site, HardwareCatalog | None]]:
    query = (
        select(StockoutEvent, Site, HardwareCatalog)
        .join(Site, Site.id == StockoutEvent.site_id)
        .outerjoin(HardwareCatalog, HardwareCatalog.id == StockoutEvent.catalog_id)
        .order_by(StockoutEvent.occurred_at.desc())
        .limit(limit)
    )
    if site_id is not None:
        query = query.where(StockoutEvent.site_id == site_id)
    if days is not None:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        query = query.where(StockoutEvent.occurred_at >= cutoff)
    return list(session.execute(query).all())


def create_event(
    session: Session,
    *,
    site_id: int,
    category: str,
    root_cause: str,
    event_type: str,
    catalog_id: int | None = None,
    occurred_at: datetime | None = None,
    note: str | None = None,
    reported_by: str | None = None,
) -> StockoutEvent:
    event = StockoutEvent(
        site_id=site_id,
        catalog_id=catalog_id,
        category=category,
        event_type=event_type,
        root_cause=root_cause,
        occurred_at=occurred_at or datetime.now(timezone.utc),
        note=note,
        reported_by=reported_by,
    )
    session.add(event)
    session.flush()
    return event


def pareto(
    session: Session,
    *,
    site_id: int | None = None,
    days: int | None = None,
) -> dict:
    """Kök nedenlere göre Pareto dağılımı.

    Çubuklar frekansa göre AZALAN sırada döner; kümülatif pay sırayla
    birikir. Hiç olay yoksa boş ama geçerli bir yapı döner — arayüzün
    özel durum işlemesine gerek kalmaz.
    """
    query = select(StockoutEvent.root_cause, func.count(StockoutEvent.id)).group_by(
        StockoutEvent.root_cause
    )
    if site_id is not None:
        query = query.where(StockoutEvent.site_id == site_id)
    if days is not None:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        query = query.where(StockoutEvent.occurred_at >= cutoff)

    counts = dict(session.execute(query).all())
    total = sum(counts.values())

    if total == 0:
        return {"bars": [], "total_events": 0, "vital_few": [], "by_event_type": {}}

    ordered = sorted(counts.items(), key=lambda pair: pair[1], reverse=True)

    bars: list[dict] = []
    cumulative = 0.0
    vital_few: list[str] = []

    for root_cause, count in ordered:
        share = count / total
        # "Hayati azınlık" tespiti, kalem EKLENMEDEN önceki kümülatif paya
        # göre yapılır; eşiği aşmaya sebep olan kök neden hâlâ dahildir.
        if cumulative < VITAL_FEW_THRESHOLD:
            vital_few.append(root_cause)
        cumulative += share

        bars.append(
            {
                "root_cause": root_cause,
                "label": label_for(root_cause, ROOT_CAUSE_LABELS),
                "count": count,
                "share": round(share, 4),
                "cumulative_share": round(min(cumulative, 1.0), 4),
            }
        )

    type_query = select(StockoutEvent.event_type, func.count(StockoutEvent.id)).group_by(
        StockoutEvent.event_type
    )
    if site_id is not None:
        type_query = type_query.where(StockoutEvent.site_id == site_id)
    by_type = {
        label_for(event_type, EVENT_TYPE_LABELS): count
        for event_type, count in session.execute(type_query).all()
    }

    return {
        "bars": bars,
        "total_events": total,
        "vital_few": vital_few,
        "by_event_type": by_type,
    }


def supported_root_causes() -> list[str]:
    return [c.value for c in RootCauseCategory]
