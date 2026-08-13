"""
Talep (Ticket) Veri Erişimi
=============================

Durum makinesi kuralları `core/ticket_workflow.py`'de; burada yalnızca
o kuralların veritabanına UYGULANMASI ve kapsam filtreleri var.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from ..core.enums import OPEN_TICKET_STATUSES, TicketStatus, UserRole
from ..core.ticket_workflow import (
    TicketTransitionEffect,
    queue_sort_key,
    transition,
)
from ..core.timeutil import utcnow
from ..db.models import HardwareCatalog, Order, Site, Ticket, TicketMessage, User
from . import audit



# ---------------------------------------------------------------------------
# Sorgular
# ---------------------------------------------------------------------------

def _base_query():
    return select(Ticket).options(
        joinedload(Ticket.site),
        joinedload(Ticket.catalog_item),
        joinedload(Ticket.created_by),
        joinedload(Ticket.assigned_to),
    )


def list_for_user(
    session: Session,
    user: User,
    *,
    site_id: int | None = None,
    status: str | None = None,
    only_mine: bool = False,
) -> list[Ticket]:
    """Kullanıcının görebileceği talepler.

    Kapsam kuralı:
      * `USER` yalnızca KENDİ açtığı talepleri görür — aynı yerleşkedeki
        başkasının talebini bile görmez (talepler kişisel iş kaydıdır).
      * `SITE_ADMIN` kendi yerleşkesinin tüm taleplerini görür.
      * `SUPER_ADMIN` / `VIEWER` hepsini görür.
    """
    query = _base_query()

    if user.role == UserRole.USER.value:
        query = query.where(Ticket.created_by_id == user.id)
    elif user.role == UserRole.SITE_ADMIN.value:
        query = query.where(Ticket.site_id == user.site_id)

    if site_id is not None:
        query = query.where(Ticket.site_id == site_id)
    if status:
        query = query.where(Ticket.status == status)
    if only_mine:
        query = query.where(Ticket.created_by_id == user.id)

    tickets = list(session.scalars(query).unique().all())
    tickets.sort(key=queue_sort_key)
    return tickets


def get(session: Session, ticket_id: int) -> Ticket | None:
    return session.scalar(_base_query().where(Ticket.id == ticket_id))


def can_view(user: User, ticket: Ticket) -> bool:
    """Bu kullanıcı bu talebi görebilir mi?"""
    if user.role in {UserRole.SUPER_ADMIN.value, UserRole.VIEWER.value}:
        return True
    if user.role == UserRole.SITE_ADMIN.value:
        return ticket.site_id == user.site_id
    return ticket.created_by_id == user.id


def can_manage(user: User, ticket: Ticket) -> bool:
    """Bu kullanıcı talebi sonuçlandırabilir mi?"""
    if user.role == UserRole.SUPER_ADMIN.value:
        return True
    if user.role == UserRole.SITE_ADMIN.value:
        return ticket.site_id == user.site_id
    return False


def count_open(session: Session, *, site_id: int | None = None) -> int:
    query = select(func.count(Ticket.id)).where(Ticket.status.in_(OPEN_TICKET_STATUSES))
    if site_id is not None:
        query = query.where(Ticket.site_id == site_id)
    return int(session.scalar(query) or 0)


def count_unanswered(session: Session, *, site_id: int | None = None) -> int:
    """Henüz hiç yanıt almamış talepler — kuyruk sağlığının ana göstergesi."""
    query = select(func.count(Ticket.id)).where(
        Ticket.status.in_(OPEN_TICKET_STATUSES), Ticket.first_response_at.is_(None)
    )
    if site_id is not None:
        query = query.where(Ticket.site_id == site_id)
    return int(session.scalar(query) or 0)


def average_response_hours(session: Session, *, site_id: int | None = None) -> float | None:
    """Ortalama ilk yanıt süresi (saat). Yanıtlanmış talep yoksa None."""
    query = select(Ticket.created_at, Ticket.first_response_at).where(
        Ticket.first_response_at.is_not(None)
    )
    if site_id is not None:
        query = query.where(Ticket.site_id == site_id)

    rows = session.execute(query).all()
    if not rows:
        return None

    total = sum((responded - created).total_seconds() for created, responded in rows)
    return round(total / len(rows) / 3600.0, 1)


# ---------------------------------------------------------------------------
# Oluşturma
# ---------------------------------------------------------------------------

def create(
    session: Session,
    *,
    user: User,
    site_id: int,
    title: str,
    ticket_type: str,
    urgency: str,
    description: str | None = None,
    catalog_id: int | None = None,
    item_description: str | None = None,
    quantity_requested: float | None = None,
) -> Ticket:
    ticket = Ticket(
        site_id=site_id,
        catalog_id=catalog_id,
        item_description=item_description,
        created_by_id=user.id,
        ticket_type=ticket_type,
        urgency=urgency,
        status=TicketStatus.OPEN.value,
        title=title,
        description=description,
        quantity_requested=quantity_requested,
    )
    session.add(ticket)
    session.flush()

    audit.record(
        session,
        username=user.username,
        action="ticket.create",
        entity_type="ticket",
        entity_id=ticket.id,
        detail={
            "yerleske_id": site_id,
            "tip": ticket_type,
            "aciliyet": urgency,
            "baslik": title,
        },
    )
    return ticket


def add_message(
    session: Session,
    ticket: Ticket,
    *,
    author: User,
    body: str,
    is_internal: bool = False,
    is_system: bool = False,
) -> TicketMessage:
    """Talebe mesaj ekler.

    Yönetici tarafından yazılan ilk (iç not olmayan) mesaj, yanıt süresi
    ölçümünü başlatır. İç notlar sayılmaz — kullanıcı onları görmez,
    dolayısıyla bir yanıt sayılmazlar.
    """
    message = TicketMessage(
        ticket_id=ticket.id,
        author_id=author.id,
        body=body,
        is_internal=is_internal,
        is_system=is_system,
    )
    session.add(message)

    is_admin = author.role in {UserRole.SUPER_ADMIN.value, UserRole.SITE_ADMIN.value}
    if is_admin and not is_internal and ticket.first_response_at is None:
        ticket.first_response_at = utcnow()

    ticket.updated_at = utcnow()
    session.flush()
    return message


def visible_messages(ticket: Ticket, user: User) -> list[TicketMessage]:
    """Bu kullanıcıya gösterilecek mesajlar (iç notlar filtrelenir)."""
    is_admin = user.role in {UserRole.SUPER_ADMIN.value, UserRole.SITE_ADMIN.value}
    if is_admin:
        return list(ticket.messages)
    return [m for m in ticket.messages if not m.is_internal]


# ---------------------------------------------------------------------------
# Durum geçişi
# ---------------------------------------------------------------------------

def apply_transition(
    session: Session,
    ticket: Ticket,
    to_status: str,
    *,
    actor: User,
    note: str | None = None,
    order: Order | None = None,
) -> TicketTransitionEffect:
    """Durum geçişini doğrular ve uygular.

    `ORDERED` durumuna geçiliyorsa bir sipariş nesnesi verilmelidir; bağlantı
    olmadan "sipariş verildi" demek kullanıcıyı yanıltırdı.
    """
    effect = transition(ticket.status, to_status, note=note)

    if effect.requires_order and order is None:
        raise ValueError(
            "Sipariş verildi durumuna geçmek için bir sipariş kaydı oluşturulmalıdır."
        )

    ticket.status = effect.to_status.value
    ticket.assigned_to_id = actor.id
    ticket.updated_at = utcnow()

    if effect.is_resolution:
        ticket.resolved_at = utcnow()
        if note:
            ticket.resolution_note = note
    if order is not None:
        ticket.order_id = order.id

    # Yönetici müdahalesi de bir yanıttır: durum değişikliği, mesaj
    # yazılmamış olsa bile yanıt süresini başlatır.
    if ticket.first_response_at is None and actor.role in {
        UserRole.SUPER_ADMIN.value,
        UserRole.SITE_ADMIN.value,
    }:
        ticket.first_response_at = utcnow()

    session.flush()

    audit.record(
        session,
        username=actor.username,
        action=effect.audit_action,
        entity_type="ticket",
        entity_id=ticket.id,
        detail={
            "onceki_durum": effect.from_status.value,
            "yeni_durum": effect.to_status.value,
            "siparis_id": order.id if order else None,
            "not": note,
        },
    )
    return effect


def search(session: Session, user: User, term: str) -> list[Ticket]:
    """Başlık ve açıklamada arama (kapsam korunarak)."""
    pattern = f"%{term.strip()}%"
    tickets = list_for_user(session, user)
    return [
        t
        for t in tickets
        if term.lower() in (t.title or "").lower()
        or term.lower() in (t.description or "").lower()
    ] if term.strip() else tickets


def site_of(session: Session, site_id: int) -> Site | None:
    return session.get(Site, site_id)


def catalog_item(session: Session, catalog_id: int) -> HardwareCatalog | None:
    return session.get(HardwareCatalog, catalog_id)
