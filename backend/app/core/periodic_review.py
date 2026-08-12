"""
Periyodik Gözden Geçirme (P-Sistemi)
======================================

Sürekli gözden geçirmede (Q-sistemi) stok her an izlenir ve ROP'a düşünce
sabit miktar sipariş edilir. Periyodik gözden geçirmede ise stok SABİT
TAKVİMDE kontrol edilir ve hedef seviyeye tamamlanır:

    Sipariş miktarı = S − (eldeki stok + yoldaki stok)

Buradaki S "order-up-to-level" (hedef doldurma seviyesi)'dir.

Neden bazı kategorilerde P-sistemi?
-----------------------------------
Mobilya gibi yavaş devreden kalemlerde stoğu sürekli izlemenin idari
maliyeti, sağladığı faydadan yüksektir; üç ayda bir bakıp tamamlamak
yeterlidir. Ayrıca aynı tedarikçiden toplu alım yapılabildiğinde sipariş
maliyeti paylaşılır.

Kritik fark: risk ufku
----------------------
Q-sisteminde yalnızca TEDARİK SÜRESİ boyunca korumasızsınız (stok ROP'a
düşer düşmez sipariş verilir). P-sisteminde ise bir sonraki gözden geçirmeye
kadar bekleyip ondan sonra tedarik süresini beklersiniz. Dolayısıyla
korunması gereken ufuk:

    koruma ufku = gözden geçirme aralığı (R) + tedarik süresi (L)

Bu yüzden P-sistemi, aynı servis seviyesi için Q-sisteminden DAHA FAZLA
güvenlik stoku gerektirir. Aradaki fark, idari kolaylığın bedelidir.

Modül saftır: veritabanı veya web çatısı import etmez.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .eoq import z_from_service_level

DAYS_PER_MONTH = 30.0


@dataclass
class PeriodicReviewResult:
    code: str
    review_period_days: int
    lead_time_days: float
    #: Koruma ufku = R + L (ay).
    protection_horizon_months: float
    service_level: float
    z_value: float
    #: Koruma ufku boyunca beklenen talep.
    protection_demand: float
    protection_demand_std: float
    safety_stock: float
    #: S — hedef doldurma seviyesi.
    order_up_to_level: float
    #: Bu gözden geçirmede önerilen sipariş miktarı.
    suggested_order_quantity: float
    current_stock: float | None = None
    on_order: float = 0.0
    #: Basit görünüm karşılıkları.
    min_level: float = 0.0
    max_level: float = 0.0


def compute_periodic_policy(
    code: str,
    demand_rate_per_month: float,
    demand_std_per_month: float,
    review_period_days: int,
    lead_time_days: float,
    lead_time_std_days: float = 0.0,
    service_level: float = 0.95,
    current_stock: float | None = None,
    on_order: float = 0.0,
) -> PeriodicReviewResult:
    """P-sistemi için hedef seviyeyi ve sipariş miktarını hesaplar.

    Güvenlik stoku, Q-sistemindeki birleşik formülün aynısıyla ama koruma
    ufku R+L üzerinden hesaplanır:

        SS = z · sqrt( (R+L)·σ_D²  +  D²·σ_L² )
    """
    if review_period_days <= 0:
        raise ValueError(f"'{code}': gözden geçirme aralığı pozitif olmalıdır.")
    if lead_time_days < 0:
        raise ValueError(f"'{code}': tedarik süresi negatif olamaz.")

    review_months = review_period_days / DAYS_PER_MONTH
    lead_months = lead_time_days / DAYS_PER_MONTH
    lead_std_months = max(lead_time_std_days, 0.0) / DAYS_PER_MONTH

    protection_months = review_months + lead_months
    z = z_from_service_level(service_level)

    protection_demand = demand_rate_per_month * protection_months

    demand_term = protection_months * (demand_std_per_month ** 2)
    lead_term = (demand_rate_per_month ** 2) * (lead_std_months ** 2)
    protection_std = math.sqrt(max(demand_term + lead_term, 0.0))

    safety_stock = max(0.0, z * protection_std)
    order_up_to = protection_demand + safety_stock

    inventory_position = (current_stock or 0.0) + on_order
    suggested = max(0.0, order_up_to - inventory_position)

    return PeriodicReviewResult(
        code=code,
        review_period_days=review_period_days,
        lead_time_days=lead_time_days,
        protection_horizon_months=protection_months,
        service_level=service_level,
        z_value=z,
        protection_demand=protection_demand,
        protection_demand_std=protection_std,
        safety_stock=safety_stock,
        order_up_to_level=order_up_to,
        suggested_order_quantity=suggested,
        current_stock=current_stock,
        on_order=on_order,
        # P-sisteminde "min" pratikte güvenlik stoku seviyesidir; hedef
        # seviye ise max'a karşılık gelir.
        min_level=safety_stock,
        max_level=order_up_to,
    )


def compute_min_max_policy(
    code: str,
    demand_rate_per_month: float,
    demand_std_per_month: float,
    lead_time_days: float,
    lead_time_std_days: float = 0.0,
    service_level: float = 0.99,
    current_stock: float | None = None,
    #: Max seviyesi, min'in üzerine kaç aylık talep eklenerek bulunacak.
    coverage_months: float = 1.0,
) -> PeriodicReviewResult:
    """Min-Max politikası — kritik (VED: Vital) kalemler için.

    PPE gibi ucuz ama hayati kalemlerde EOQ'nun maliyet optimizasyonu
    ikincil kalır: birim maliyet düşük olduğundan fazladan stok tutmanın
    bedeli, stoksuz kalmanın bedeliyle kıyaslanamaz. Bu yüzden:

      * hedef servis seviyesi yüksek tutulur (varsayılan %99),
      * max seviyesi ekonomik sipariş miktarından değil, kapsama süresinden
        (kaç aylık tüketim elde bulunsun) türetilir.

    Sonuç yine bir P-sistemi çıktısı olarak döndürülür; böylece arayüz ve
    sipariş iş akışı tek bir sözleşmeyle çalışır.
    """
    lead_months = lead_time_days / DAYS_PER_MONTH
    lead_std_months = max(lead_time_std_days, 0.0) / DAYS_PER_MONTH
    z = z_from_service_level(service_level)

    demand_term = lead_months * (demand_std_per_month ** 2)
    lead_term = (demand_rate_per_month ** 2) * (lead_std_months ** 2)
    lead_demand_std = math.sqrt(max(demand_term + lead_term, 0.0))

    safety_stock = max(0.0, z * lead_demand_std)
    lead_demand = demand_rate_per_month * lead_months

    min_level = lead_demand + safety_stock
    max_level = min_level + demand_rate_per_month * coverage_months

    inventory_position = current_stock or 0.0
    suggested = max(0.0, max_level - inventory_position) if inventory_position <= min_level else 0.0

    return PeriodicReviewResult(
        code=code,
        review_period_days=0,  # sürekli izlenir, sabit takvim yok
        lead_time_days=lead_time_days,
        protection_horizon_months=lead_months,
        service_level=service_level,
        z_value=z,
        protection_demand=lead_demand,
        protection_demand_std=lead_demand_std,
        safety_stock=safety_stock,
        order_up_to_level=max_level,
        suggested_order_quantity=suggested,
        current_stock=current_stock,
        min_level=min_level,
        max_level=max_level,
    )
