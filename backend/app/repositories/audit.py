"""
Denetim İzi (Audit Log)
=========================

Her yönetici işlemi buraya yazılır. Yazma işlemi, asıl işlemle AYNI
işlemde (transaction) yapılır: kayıt commit edilmezse denetim satırı da
yazılmaz, böylece "yapılmamış bir değişiklik loglanmış" durumu oluşmaz.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import AuditLog


def record(
    session: Session,
    *,
    username: str,
    action: str,
    entity_type: str,
    entity_id: str | int | None = None,
    detail: dict[str, Any] | str | None = None,
) -> AuditLog:
    """Denetim kaydı ekler (commit ETMEZ — çağıran işlemin parçasıdır)."""
    if isinstance(detail, dict):
        # ensure_ascii=False: Türkçe karakterler okunabilir kalsın.
        serialized = json.dumps(detail, ensure_ascii=False, default=str)
    else:
        serialized = detail

    entry = AuditLog(
        username=username,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        detail=serialized,
    )
    session.add(entry)
    return entry


def list_recent(session: Session, limit: int = 100) -> list[AuditLog]:
    return list(
        session.scalars(select(AuditLog).order_by(AuditLog.at.desc()).limit(limit)).all()
    )
