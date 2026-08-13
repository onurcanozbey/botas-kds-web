"""
Talep (Ticket) Durum Makinesi
===============================

Sahadaki kullanıcının açtığı malzeme talebinin yaşam döngüsü. Saf mantık
olarak tutulur; veritabanı veya HTTP bilmez.

    AÇIK ──▶ İNCELEMEDE ──┬──▶ SİPARİŞ VERİLDİ ──▶ KAPANDI
        │                 ├──▶ ÇÖZÜLDÜ ──────────▶ KAPANDI
        └─────────────────┴──▶ REDDEDİLDİ ────────▶ KAPANDI

Yöneticinin **iki yanıt yolu** vardır — sistemin can alıcı noktası budur:

1. **Sipariş üret** (`ORDERED`): talep haklı, stok gerçekten yetersiz.
   Talepten bir sipariş kaydı doğar ve mevcut sipariş iş akışına (Kanban)
   girer. Böylece sahadan gelen gözlem ile hesaplama motorunun ürettiği
   otomatik öneri aynı kuyrukta buluşur.
2. **Sipariş gerekmediğini açıkla** (`RESOLVED` / `REJECTED`): stok aslında
   yeterli, kalem başka bir birimden karşılanacak, ya da talep uygun
   bulunmadı. Her iki durumda da bir açıklama ZORUNLUDUR — kullanıcı
   "neden hayır?" sorusunun cevabını görmelidir.

`CLOSED` uç durumdur. Kapanmış bir talep yeniden açılmaz; yeni bir talep
oluşturulur. Bu, talep geçmişinin (ve yanıt süresi ölçümünün) tutarlı
kalmasını sağlar.
"""

from __future__ import annotations

from dataclasses import dataclass

from .enums import TICKET_STATUS_LABELS, TICKET_URGENCY_ORDER, TicketStatus

#: Geçerli geçişler: kaynak durum -> izin verilen hedef durumlar.
ALLOWED_TRANSITIONS: dict[TicketStatus, frozenset[TicketStatus]] = {
    TicketStatus.OPEN: frozenset(
        {
            TicketStatus.IN_REVIEW,
            TicketStatus.ORDERED,
            TicketStatus.RESOLVED,
            TicketStatus.REJECTED,
        }
    ),
    TicketStatus.IN_REVIEW: frozenset(
        {TicketStatus.ORDERED, TicketStatus.RESOLVED, TicketStatus.REJECTED}
    ),
    TicketStatus.ORDERED: frozenset({TicketStatus.CLOSED}),
    TicketStatus.RESOLVED: frozenset({TicketStatus.CLOSED}),
    TicketStatus.REJECTED: frozenset({TicketStatus.CLOSED}),
    TicketStatus.CLOSED: frozenset(),
}

#: Talebi sonuçlandıran (yöneticinin karar verdiği) durumlar.
RESOLUTION_STATUSES: frozenset[TicketStatus] = frozenset(
    {TicketStatus.ORDERED, TicketStatus.RESOLVED, TicketStatus.REJECTED}
)

#: Açıklama zorunlu olan durumlar. Sipariş üretilirken siparişin kendisi
#: zaten bir cevaptır; ama "hayır" demek gerekçe ister.
NOTE_REQUIRED_STATUSES: frozenset[TicketStatus] = frozenset(
    {TicketStatus.RESOLVED, TicketStatus.REJECTED}
)


class InvalidTicketTransitionError(ValueError):
    """Geçersiz talep durumu geçişi. API katmanı 409'a çevirir."""


def parse_status(value: str | TicketStatus) -> TicketStatus:
    if isinstance(value, TicketStatus):
        return value
    try:
        return TicketStatus(value)
    except ValueError as exc:
        valid = ", ".join(s.value for s in TicketStatus)
        raise InvalidTicketTransitionError(
            f"Bilinmeyen talep durumu: '{value}'. Geçerli değerler: {valid}."
        ) from exc


def can_transition(current: str | TicketStatus, target: str | TicketStatus) -> bool:
    return parse_status(target) in ALLOWED_TRANSITIONS[parse_status(current)]


def allowed_next(current: str | TicketStatus) -> list[str]:
    """Bu durumdan gidilebilecek durumlar. Arayüz düğmelerini bundan üretir."""
    return sorted(s.value for s in ALLOWED_TRANSITIONS[parse_status(current)])


def is_terminal(status: str | TicketStatus) -> bool:
    return parse_status(status) is TicketStatus.CLOSED


def is_resolution(status: str | TicketStatus) -> bool:
    return parse_status(status) in RESOLUTION_STATUSES


@dataclass(frozen=True)
class TicketTransitionEffect:
    """Bir geçişin sonuçları.

    Durum makinesi etkiyi yalnızca TARİF eder; uygulamak repository
    katmanının işidir (sipariş oluşturma, zaman damgası yazma).
    """

    from_status: TicketStatus
    to_status: TicketStatus
    #: Bu geçiş bir sipariş üretilmesini gerektiriyor mu?
    requires_order: bool
    #: Talep sonuçlandı mı (resolved_at damgalanmalı mı)?
    is_resolution: bool
    audit_action: str


def transition(
    current: str | TicketStatus,
    target: str | TicketStatus,
    *,
    note: str | None = None,
) -> TicketTransitionEffect:
    """Geçişi doğrular ve etkilerini tarif eder.

    Raises
    ------
    InvalidTicketTransitionError : Geçiş kurallara aykırıysa ya da gerekçe
        zorunlu olduğu halde verilmediyse. Mesajlar kullanıcıya doğrudan
        gösterilebilecek Türkçe açıklamalardır.
    """
    current_status = parse_status(current)
    target_status = parse_status(target)

    if current_status == target_status:
        raise InvalidTicketTransitionError(
            f"Talep zaten '{TICKET_STATUS_LABELS[current_status]}' durumunda."
        )

    if is_terminal(current_status):
        raise InvalidTicketTransitionError(
            "Kapanmış bir talep yeniden açılamaz; yeni bir talep oluşturun."
        )

    if target_status not in ALLOWED_TRANSITIONS[current_status]:
        allowed = ", ".join(
            TICKET_STATUS_LABELS[s]
            for s in sorted(ALLOWED_TRANSITIONS[current_status], key=lambda x: x.value)
        )
        raise InvalidTicketTransitionError(
            f"'{TICKET_STATUS_LABELS[current_status]}' durumundaki bir talep "
            f"'{TICKET_STATUS_LABELS[target_status]}' durumuna geçirilemez. "
            f"İzin verilen geçişler: {allowed}."
        )

    # "Hayır" demek gerekçe ister: kullanıcı kararın nedenini görmeli.
    if target_status in NOTE_REQUIRED_STATUSES and not (note or "").strip():
        raise InvalidTicketTransitionError(
            f"'{TICKET_STATUS_LABELS[target_status]}' durumuna geçerken bir "
            "açıklama yazmalısınız; talebi açan kişi kararın gerekçesini görmelidir."
        )

    return TicketTransitionEffect(
        from_status=current_status,
        to_status=target_status,
        requires_order=target_status is TicketStatus.ORDERED,
        is_resolution=target_status in RESOLUTION_STATUSES,
        audit_action=f"ticket.{target_status.value.lower()}",
    )


# ---------------------------------------------------------------------------
# Kuyruk sıralaması
# ---------------------------------------------------------------------------

def queue_sort_key(ticket) -> tuple:
    """Yönetici kuyruğunun sıralama anahtarı.

    Öncelik sırası: aciliyet, sonra yanıt bekleme süresi (eski talepler
    önce). Henüz yanıtlanmamış talepler, yanıtlanmışların önüne geçer —
    aksi halde bir talep gözden kaçıp kuyruğun dibinde kalabilirdi.
    """
    urgency_rank = TICKET_URGENCY_ORDER.get(ticket.urgency, 9)
    unanswered = 0 if ticket.first_response_at is None else 1
    return (unanswered, urgency_rank, ticket.created_at)


def response_hours(ticket) -> float | None:
    """İlk yanıta kadar geçen süre (saat). Henüz yanıtlanmadıysa None."""
    if ticket.first_response_at is None:
        return None
    delta = ticket.first_response_at - ticket.created_at
    return round(delta.total_seconds() / 3600.0, 1)


def open_age_hours(ticket, now) -> float:
    """Talebin açık kalma süresi (saat). Kuyrukta bekleme göstergesi."""
    reference = ticket.resolved_at or now
    return round((reference - ticket.created_at).total_seconds() / 3600.0, 1)
