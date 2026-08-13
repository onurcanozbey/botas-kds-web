"""
Talep (Ticket) Uç Noktaları
=============================

Sahadaki kullanıcının açtığı malzeme taleplerinin yaşam döngüsü.

Bu, sistemin **aşağıdan yukarı** akan girdisidir: hesaplama motoru stok
seviyelerinden otomatik sipariş önerisi üretirken, talep akışı sahadaki
kişinin gözlemini ("UPS bataryası bitmek üzere", "vana aktüatörü arızalandı")
sisteme sokar. İkisi aynı sipariş kuyruğunda buluşur.

Kapsam kuralı:
  * `USER` yalnızca kendi yerleşkesine talep açar ve yalnızca KENDİ
    taleplerini görür.
  * `SITE_ADMIN` kendi yerleşkesinin tüm taleplerini görür ve sonuçlandırır.
  * `SUPER_ADMIN` hepsini görür.
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query, status

from ..core.enums import (
    TICKET_STATUS_LABELS,
    TICKET_TYPE_LABELS,
    TICKET_URGENCY_LABELS,
    TicketStatus,
    TicketUrgency,
    UserRole,
    label_for,
)
from ..core.ticket_workflow import (
    InvalidTicketTransitionError,
    allowed_next,
    open_age_hours,
    response_hours,
)
from ..core.timeutil import utcnow
from ..db.models import Ticket
from ..repositories import catalog as catalog_repo
from ..repositories import inventory as inventory_repo
from ..repositories import orders as orders_repo
from ..repositories import tickets as tickets_repo
from ..schemas import (
    TicketCreate,
    TicketDetail,
    TicketMessageCreate,
    TicketMessageOut,
    TicketOut,
    TicketQueueSummary,
    TicketResolveRequest,
)
from .deps import AdminUser, CurrentUser, DbSession, ScopedSiteId

router = APIRouter(prefix="/api/tickets", tags=["talepler"])

ADMIN_ROLE_VALUES = {UserRole.SUPER_ADMIN.value, UserRole.SITE_ADMIN.value}



def _to_message_out(message) -> TicketMessageOut:
    return TicketMessageOut(
        id=message.id,
        author_username=message.author.username,
        author_name=message.author.full_name,
        author_is_admin=message.author.role in ADMIN_ROLE_VALUES,
        body=message.body,
        is_internal=message.is_internal,
        is_system=message.is_system,
        created_at=message.created_at,
    )


def _to_out(ticket: Ticket) -> dict:
    item = ticket.catalog_item
    return {
        "id": ticket.id,
        "site_id": ticket.site_id,
        "site_code": ticket.site.code,
        "site_name": ticket.site.name,
        "catalog_id": ticket.catalog_id,
        "item_code": item.code if item else None,
        "item_name": item.display_name if item else None,
        "item_description": ticket.item_description,
        "category": item.category if item else None,
        "created_by_username": ticket.created_by.username,
        "created_by_name": ticket.created_by.full_name,
        "assigned_to_name": ticket.assigned_to.full_name if ticket.assigned_to else None,
        "ticket_type": ticket.ticket_type,
        "ticket_type_label": label_for(ticket.ticket_type, TICKET_TYPE_LABELS),
        "urgency": ticket.urgency,
        "urgency_label": label_for(ticket.urgency, TICKET_URGENCY_LABELS),
        "status": ticket.status,
        "status_label": label_for(ticket.status, TICKET_STATUS_LABELS),
        "allowed_transitions": allowed_next(ticket.status),
        "title": ticket.title,
        "description": ticket.description,
        "quantity_requested": ticket.quantity_requested,
        "order_id": ticket.order_id,
        "resolution_note": ticket.resolution_note,
        "created_at": ticket.created_at,
        "first_response_at": ticket.first_response_at,
        "resolved_at": ticket.resolved_at,
        "response_hours": response_hours(ticket),
        "age_hours": open_age_hours(ticket, utcnow()),
        "message_count": len(ticket.messages),
    }


def _load_or_404(session, ticket_id: int, user) -> Ticket:
    ticket = tickets_repo.get(session, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Talep bulunamadı.")
    if not tickets_repo.can_view(user, ticket):
        # 404 değil 403: kaynağın varlığını gizlemek yerine yetkisizliği
        # açıkça söylüyoruz, çünkü talep kimliği zaten tahmin edilebilir
        # değil ve kullanıcı yanlış bağlantıya tıklamış olabilir.
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu talebi görüntüleme yetkiniz yok.",
        )
    return ticket


# ---------------------------------------------------------------------------
# Listeleme
# ---------------------------------------------------------------------------

@router.get("", response_model=list[TicketOut])
async def list_tickets(
    session: DbSession,
    user: CurrentUser,
    ticket_status: str | None = Query(None, alias="status"),
    only_mine: bool = Query(False, description="Yalnızca kendi açtıklarım"),
    site_id: ScopedSiteId = None,
) -> list[TicketOut]:
    """Kullanıcının görebileceği talepler, kuyruk sırasına göre.

    Sıralama: önce hiç yanıtlanmamışlar, sonra aciliyet, sonra eskilik.
    """
    rows = tickets_repo.list_for_user(
        session, user, site_id=site_id, status=ticket_status, only_mine=only_mine
    )
    return [_to_out(t) for t in rows]


@router.get("/summary", response_model=TicketQueueSummary)
async def queue_summary(
    session: DbSession,
    user: CurrentUser,
    site_id: ScopedSiteId = None,
) -> TicketQueueSummary:
    """Kuyruk sağlığı: açık, yanıtlanmamış, kritik ve ortalama yanıt süresi."""
    rows = tickets_repo.list_for_user(session, user, site_id=site_id)
    open_rows = [t for t in rows if t.status in {TicketStatus.OPEN.value, TicketStatus.IN_REVIEW.value}]

    oldest = None
    if open_rows:
        now = utcnow()
        oldest = max(open_age_hours(t, now) for t in open_rows)

    return TicketQueueSummary(
        open_count=len(open_rows),
        unanswered_count=sum(1 for t in open_rows if t.first_response_at is None),
        critical_count=sum(
            1 for t in open_rows if t.urgency == TicketUrgency.CRITICAL.value
        ),
        average_response_hours=tickets_repo.average_response_hours(
            session, site_id=site_id
        ),
        oldest_open_hours=oldest,
    )


@router.get("/{ticket_id}", response_model=TicketDetail)
async def get_ticket(ticket_id: int, session: DbSession, user: CurrentUser) -> TicketDetail:
    ticket = _load_or_404(session, ticket_id, user)
    messages = tickets_repo.visible_messages(ticket, user)
    return TicketDetail(**_to_out(ticket), messages=[_to_message_out(m) for m in messages])


# ---------------------------------------------------------------------------
# Oluşturma
# ---------------------------------------------------------------------------

@router.post("", response_model=TicketDetail, status_code=status.HTTP_201_CREATED)
async def create_ticket(
    payload: TicketCreate, session: DbSession, user: CurrentUser
) -> TicketDetail:
    """Yeni talep açar.

    Talep her zaman kullanıcının KENDİ yerleşkesine açılır; yerleşke
    istemciden alınmaz, oturumdan belirlenir.
    """
    if user.site_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "Hesabınıza bir yerleşke atanmamış; talep açamazsınız. "
                "Sistem yöneticisiyle iletişime geçin."
            ),
        )

    if payload.catalog_id is None and not (payload.item_description or "").strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "Katalogdan bir kalem seçin ya da ihtiyacınız olan malzemenin "
                "adını yazın."
            ),
        )

    if payload.catalog_id is not None:
        item = catalog_repo.get_item(session, payload.catalog_id)
        if item is None or not item.is_active:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Seçilen kalem bulunamadı.",
            )

    ticket = tickets_repo.create(
        session,
        user=user,
        site_id=user.site_id,
        title=payload.title,
        ticket_type=payload.ticket_type,
        urgency=payload.urgency,
        description=payload.description,
        catalog_id=payload.catalog_id,
        item_description=payload.item_description,
        quantity_requested=payload.quantity_requested,
    )
    session.commit()
    session.refresh(ticket)

    return TicketDetail(**_to_out(ticket), messages=[])


# ---------------------------------------------------------------------------
# Mesajlaşma
# ---------------------------------------------------------------------------

@router.post("/{ticket_id}/messages", response_model=TicketDetail)
async def add_message(
    ticket_id: int,
    payload: TicketMessageCreate,
    session: DbSession,
    user: CurrentUser,
) -> TicketDetail:
    """Talebe mesaj ekler (kullanıcı veya yönetici)."""
    ticket = _load_or_404(session, ticket_id, user)

    if ticket.status == TicketStatus.CLOSED.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Kapanmış bir talebe mesaj eklenemez.",
        )

    is_admin = user.role in ADMIN_ROLE_VALUES
    if payload.is_internal and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="İç not yalnızca yöneticiler tarafından yazılabilir.",
        )

    tickets_repo.add_message(
        session, ticket, author=user, body=payload.body, is_internal=payload.is_internal
    )
    session.commit()
    session.refresh(ticket)

    messages = tickets_repo.visible_messages(ticket, user)
    return TicketDetail(**_to_out(ticket), messages=[_to_message_out(m) for m in messages])


# ---------------------------------------------------------------------------
# Sonuçlandırma — yöneticinin iki yanıt yolu
# ---------------------------------------------------------------------------

@router.post("/{ticket_id}/resolve", response_model=TicketDetail)
async def resolve_ticket(
    ticket_id: int,
    payload: TicketResolveRequest,
    session: DbSession,
    admin: AdminUser,
) -> TicketDetail:
    """Talebi sonuçlandırır.

    İki yol vardır:

    * **Sipariş üret** (`ORDERED`): talepten bir sipariş kaydı doğar ve
      Kanban panosuna düşer. Sipariş miktarı verilmezse talep edilen miktar,
      o da yoksa 1 kullanılır.
    * **Sipariş gerekmediğini açıkla** (`RESOLVED` / `REJECTED`): açıklama
      zorunludur; kullanıcı kararın gerekçesini görmelidir.
    """
    ticket = tickets_repo.get(session, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Talep bulunamadı.")

    if not tickets_repo.can_manage(admin, ticket):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Yalnızca kendi yerleşkenizin taleplerini sonuçlandırabilirsiniz.",
        )

    order = None
    if payload.to_status == TicketStatus.ORDERED.value:
        if ticket.catalog_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    "Sipariş oluşturmak için talebin bir katalog kalemine bağlı "
                    "olması gerekir. Önce kalemi katalogla eşleştirin."
                ),
            )

        quantity = payload.order_quantity or ticket.quantity_requested or 1.0
        item = catalog_repo.get_item(session, ticket.catalog_id)
        snapshot = inventory_repo.get_snapshot(session, ticket.site_id, ticket.catalog_id)

        order = orders_repo.create_order(
            session,
            site_id=ticket.site_id,
            catalog_id=ticket.catalog_id,
            quantity=quantity,
            username=admin.username,
            unit_cost=item.unit_cost_try if item else None,
            stock_at_creation=float(snapshot.quantity_on_hand) if snapshot else 0.0,
            note=f"#{ticket.id} numaralı saha talebinden oluşturuldu.",
        )

    try:
        effect = tickets_repo.apply_transition(
            session, ticket, payload.to_status, actor=admin, note=payload.note, order=order
        )
    except InvalidTicketTransitionError as exc:
        session.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ValueError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    # Kararı talebin akışına sistem mesajı olarak da düşür ki kullanıcı
    # ne olduğunu tek yerden okuyabilsin.
    summary = f"Talep '{label_for(effect.to_status.value, TICKET_STATUS_LABELS)}' olarak işaretlendi."
    if order is not None:
        summary += f" {order.quantity:g} adet için #{order.id} numaralı sipariş oluşturuldu."
    if payload.note:
        summary += f" Açıklama: {payload.note}"

    tickets_repo.add_message(session, ticket, author=admin, body=summary, is_system=True)
    session.commit()
    session.refresh(ticket)

    messages = tickets_repo.visible_messages(ticket, admin)
    return TicketDetail(**_to_out(ticket), messages=[_to_message_out(m) for m in messages])


@router.post("/{ticket_id}/close", response_model=TicketDetail)
async def close_ticket(
    ticket_id: int, session: DbSession, user: CurrentUser
) -> TicketDetail:
    """Sonuçlanmış bir talebi kapatır.

    Hem talebi açan kullanıcı hem de yönetici kapatabilir; kullanıcının
    kendi talebini kapatabilmesi, "sorun giderildi" onayının sahadan
    gelmesini sağlar.
    """
    ticket = _load_or_404(session, ticket_id, user)

    is_owner = ticket.created_by_id == user.id
    if not (is_owner or tickets_repo.can_manage(user, ticket)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu talebi kapatma yetkiniz yok.",
        )

    try:
        tickets_repo.apply_transition(
            session, ticket, TicketStatus.CLOSED.value, actor=user
        )
    except InvalidTicketTransitionError as exc:
        session.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    session.commit()
    session.refresh(ticket)

    messages = tickets_repo.visible_messages(ticket, user)
    return TicketDetail(**_to_out(ticket), messages=[_to_message_out(m) for m in messages])


@router.get("/meta/options", response_model=dict)
async def ticket_options(_user: CurrentUser) -> dict:
    """Talep formunun seçenekleri ve Türkçe etiketleri."""
    return {
        "types": [
            {"value": t.value, "label": TICKET_TYPE_LABELS[t]}
            for t in TICKET_TYPE_LABELS
        ],
        "urgencies": [
            {"value": u.value, "label": TICKET_URGENCY_LABELS[u]}
            for u in TICKET_URGENCY_LABELS
        ],
        "statuses": [
            {"value": s.value, "label": TICKET_STATUS_LABELS[s], "next": allowed_next(s)}
            for s in TicketStatus
        ],
    }
