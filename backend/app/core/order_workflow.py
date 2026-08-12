"""
Sipariş Durum Makinesi
========================

Siparişin yaşam döngüsü ve hangi geçişlerin geçerli olduğu. Saf mantık
olarak tutulur; veritabanı veya HTTP bilmez, dolayısıyla doğrudan birim
testiyle doğrulanabilir.

    ÖNERİLDİ ──▶ VERİLDİ ──▶ TESLİM ALINDI   (uç durum)
        │           │
        └─────┬─────┘
              ▼
          İPTAL EDİLDİ                        (uç durum)

Kurallar:

* **ÖNERİLDİ** durumundaki kayıtlar sistem tarafından, stok yeniden sipariş
  noktasının altına düştüğünde otomatik üretilir. Henüz bir taahhüt değildir.
* **TESLİM ALINDI** geri alınamaz: malzeme fiziksel olarak depoya girmiş ve
  stok seviyesi güncellenmiştir. Bir hata varsa düzeltme, ters yönde bir stok
  hareketiyle yapılmalıdır — durumu geri almakla değil. Bu, denetim izinin
  (audit trail) tutarlı kalmasını sağlar.
* **İPTAL EDİLDİ** de uç durumdur; iptal edilen bir sipariş yeniden
  canlandırılmaz, yerine yeni bir öneri üretilir.
* Aynı duruma geçiş (no-op) geçersiz sayılır; sessizce yutulursa arayüzde
  çift tıklama fark edilmeden denetim kaydı üretirdi.
"""

from __future__ import annotations

from dataclasses import dataclass

from .enums import ORDER_STATUS_LABELS, OrderStatus

#: Geçerli geçişler: kaynak durum -> izin verilen hedef durumlar.
ALLOWED_TRANSITIONS: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.SUGGESTED: frozenset({OrderStatus.PLACED, OrderStatus.CANCELLED}),
    OrderStatus.PLACED: frozenset({OrderStatus.RECEIVED, OrderStatus.CANCELLED}),
    OrderStatus.RECEIVED: frozenset(),
    OrderStatus.CANCELLED: frozenset(),
}

#: Uç (terminal) durumlar — daha fazla geçiş kabul etmez.
TERMINAL_STATUSES: frozenset[OrderStatus] = frozenset(
    {OrderStatus.RECEIVED, OrderStatus.CANCELLED}
)


class InvalidTransitionError(ValueError):
    """Geçersiz durum geçişi. API katmanı bunu 409/422'ye çevirir."""


@dataclass(frozen=True)
class TransitionEffect:
    """Bir geçişin yan etkileri.

    Durum makinesi bu etkiyi yalnızca TARİF eder; uygulamak repository
    katmanının işidir. Böylece iş kuralı ile veritabanı yazımı ayrışır.
    """

    from_status: OrderStatus
    to_status: OrderStatus
    #: Stok seviyesine eklenecek miktar (yalnızca teslim alımda pozitif).
    stock_delta: float = 0.0
    #: Denetim kaydına yazılacak eylem adı.
    audit_action: str = "order.transition"


def parse_status(value: str | OrderStatus) -> OrderStatus:
    """Metni OrderStatus'a çevirir; bilinmeyen değerde okunabilir hata verir."""
    if isinstance(value, OrderStatus):
        return value
    try:
        return OrderStatus(value)
    except ValueError as exc:
        valid = ", ".join(s.value for s in OrderStatus)
        raise InvalidTransitionError(
            f"Bilinmeyen sipariş durumu: '{value}'. Geçerli değerler: {valid}."
        ) from exc


def can_transition(current: str | OrderStatus, target: str | OrderStatus) -> bool:
    """Geçiş geçerli mi?"""
    current_status = parse_status(current)
    target_status = parse_status(target)
    return target_status in ALLOWED_TRANSITIONS[current_status]


def allowed_next(current: str | OrderStatus) -> list[str]:
    """Bu durumdan gidilebilecek durumlar. Arayüz düğmeleri bunu kullanır."""
    return sorted(status.value for status in ALLOWED_TRANSITIONS[parse_status(current)])


def is_terminal(status: str | OrderStatus) -> bool:
    return parse_status(status) in TERMINAL_STATUSES


def transition(
    current: str | OrderStatus,
    target: str | OrderStatus,
    quantity: float,
) -> TransitionEffect:
    """Geçişi doğrular ve yan etkilerini tarif eder.

    Raises
    ------
    InvalidTransitionError : Geçiş kurallara aykırıysa; mesaj kullanıcıya
        doğrudan gösterilebilecek Türkçe bir açıklamadır.
    """
    current_status = parse_status(current)
    target_status = parse_status(target)

    if current_status == target_status:
        raise InvalidTransitionError(
            f"Sipariş zaten '{ORDER_STATUS_LABELS[current_status]}' durumunda."
        )

    if is_terminal(current_status):
        raise InvalidTransitionError(
            f"'{ORDER_STATUS_LABELS[current_status]}' durumundaki bir sipariş "
            "değiştirilemez; düzeltme için yeni bir kayıt oluşturun."
        )

    if target_status not in ALLOWED_TRANSITIONS[current_status]:
        allowed = ", ".join(
            ORDER_STATUS_LABELS[s] for s in sorted(ALLOWED_TRANSITIONS[current_status], key=lambda x: x.value)
        )
        raise InvalidTransitionError(
            f"'{ORDER_STATUS_LABELS[current_status]}' durumundan "
            f"'{ORDER_STATUS_LABELS[target_status]}' durumuna geçilemez. "
            f"İzin verilen geçişler: {allowed}."
        )

    # Yalnızca teslim alım stok seviyesini artırır.
    stock_delta = quantity if target_status is OrderStatus.RECEIVED else 0.0

    return TransitionEffect(
        from_status=current_status,
        to_status=target_status,
        stock_delta=stock_delta,
        audit_action=f"order.{target_status.value.lower()}",
    )


# ---------------------------------------------------------------------------
# Otomatik öneri üretimi
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class OrderSuggestion:
    """ROP tetiklendiğinde üretilecek sipariş önerisi."""

    code: str
    site_code: str | None
    quantity: float
    reorder_point: float
    current_stock: float
    criticality_class: str
    priority: int | None = None


def build_suggestions(
    decisions: list,
    *,
    existing_open_keys: set[tuple[str, str | None]] | None = None,
    minimum_quantity: float = 1.0,
) -> list[OrderSuggestion]:
    """Karar çıktısından sipariş önerileri türetir.

    Parameters
    ----------
    decisions : `catalog_pipeline.ItemDecision` listesi
    existing_open_keys : (kalem kodu, yerleşke kodu) çiftlerinden oluşan küme.
        Bu kalem/yerleşke için zaten AÇIK (ÖNERİLDİ veya VERİLDİ) bir sipariş
        varsa yenisi üretilmez — aksi halde her analiz çalıştırmasında
        yinelenen öneriler birikirdi.
    minimum_quantity : Bu miktarın altındaki öneriler atlanır; 0,3 adetlik
        bir sipariş önerisi operasyonel olarak anlamsızdır.

    Öneriler önceliğe göre sıralanır (ABC×VED matrisinden gelen 1-3), sonra
    stok açığının büyüklüğüne göre.
    """
    existing_open_keys = existing_open_keys or set()
    suggestions: list[OrderSuggestion] = []

    for decision in decisions:
        if decision.stock_status != "REORDER":
            continue

        key = (decision.code, decision.site_code)
        if key in existing_open_keys:
            continue

        quantity = decision.suggested_order_quantity
        if quantity < minimum_quantity:
            continue

        suggestions.append(
            OrderSuggestion(
                code=decision.code,
                site_code=decision.site_code,
                quantity=round(quantity, 1),
                reorder_point=decision.min_level,
                current_stock=decision.current_stock or 0.0,
                criticality_class=decision.criticality_class,
                priority=decision.priority,
            )
        )

    suggestions.sort(
        key=lambda s: (s.priority or 9, -(s.reorder_point - s.current_stock))
    )
    return suggestions
