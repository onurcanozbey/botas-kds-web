"""
Aşama 2 - Stokastik Envanter Optimizasyonu (EOQ + Güvenlik Stoku)
==================================================================

Bu modül, Aşama 1'den (weibull) gelen "beklenen arıza sayısı" tahminlerini
klasik EOQ (Economic Order Quantity) modeline dinamik talep girdisi olarak
besler ve şu çıktıları üretir:

    * Optimum Sipariş Miktarı (Q*)
    * Güvenlik Stoku (Safety Stock, SS)
    * Yeniden Sipariş Noktası (Reorder Point, ROP)
    * Toplam yıllık envanter maliyeti (sipariş + elde tutma)

Formüller
---------
EOQ:            Q* = sqrt( 2 * D * S / H )
    D = yıllık talep (beklenen arıza sayısı, adet/yıl)
    S = sipariş verme maliyeti (sipariş başına TL)
    H = birim elde tutma (holding) maliyeti = holding_cost_rate * unit_cost

Güvenlik Stoku:  SS = z * sigma_L
    z       = istenen servis seviyesine karşılık gelen standart normal
              kritik değer (örn. %95 için z ≈ 1.645)
    sigma_L = tedarik süresi (lead time) boyunca beklenen arıza sayısının
              standart sapması

Yeniden Sipariş Noktası: ROP = d_L + SS
    d_L = tedarik süresi boyunca beklenen arıza sayısı (talep)

ÖNEMLİ METODOLOJİK NOT:
    Naif yaklaşımlarda güvenlik stoku genellikle "aylık talebin sabit bir
    sigma'sı" olarak kabaca varsayılır. Bu projede sigma_L DOĞRUDAN Weibull
    modelinden -tedarik süresi ufku için ayrıca hesaplanan- binom toplamı
    varyansından türetilir. Böylece Aşama 1 ve Aşama 2 arasında istatistiksel
    tutarlılık sağlanır: aynı model hem ortalamayı hem belirsizliği üretir.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

import numpy as np
from scipy import stats


class StockStatus(str, Enum):
    """Mevcut stokun yeniden sipariş noktasına göre durumu."""

    REORDER = "REORDER"        # stok <= ROP  -> sipariş tetiklenmeli
    WARNING = "WARNING"        # stok, ROP'un %25 üzerinde kalan dar bantta
    OK = "OK"                  # stok yeterli
    UNKNOWN = "UNKNOWN"        # mevcut stok bilgisi verilmemiş


@dataclass
class EOQResult:
    hardware_type: str
    annual_demand: float                 # D
    demand_std_lead_time: float          # sigma_L
    lead_time_demand: float              # d_L
    order_cost: float                    # S
    holding_cost_per_unit: float         # H
    service_level: float
    z_value: float
    economic_order_quantity: float       # Q*
    safety_stock: float                  # SS
    reorder_point: float                 # ROP
    annual_ordering_cost: float
    annual_holding_cost: float
    total_annual_cost: float
    orders_per_year: float
    current_stock: float | None = None
    stock_status: StockStatus = StockStatus.UNKNOWN
    stock_gap: float | None = None       # ROP - mevcut stok (pozitifse açık var)


def z_from_service_level(service_level: float) -> float:
    """Servis seviyesinden (örn. 0.95) standart normal z değeri döndürür."""
    if not (0.0 < service_level < 1.0):
        raise ValueError("service_level 0 ile 1 arasında olmalıdır (örn. 0.95).")
    return float(stats.norm.ppf(service_level))


def economic_order_quantity(
    annual_demand: float, order_cost: float, holding_cost: float
) -> float:
    """Klasik EOQ formülü: Q* = sqrt(2*D*S/H)."""
    if annual_demand <= 0:
        return 0.0
    if holding_cost <= 0:
        raise ValueError("holding_cost sıfırdan büyük olmalıdır.")
    return math.sqrt((2.0 * annual_demand * order_cost) / holding_cost)


def _classify_stock(current_stock: float | None, reorder_point: float) -> StockStatus:
    """Mevcut stoku ROP'a göre üç bantta sınıflandırır.

    Streamlit sürümünde yalnızca ikili (yeterli / tetiklenmeli) bir ayrım
    vardı. Web arayüzünde renk kodlu uyarı verebilmek için, ROP'un hemen
    üzerindeki dar bant ayrı bir "WARNING" durumu olarak işaretlenir.
    """
    if current_stock is None:
        return StockStatus.UNKNOWN
    if current_stock <= reorder_point:
        return StockStatus.REORDER
    if current_stock <= reorder_point * 1.25:
        return StockStatus.WARNING
    return StockStatus.OK


def compute_eoq_policy(
    hardware_type: str,
    annual_expected_failures: float,
    lead_time_expected_failures: float,
    lead_time_failure_std: float,
    unit_cost: float,
    holding_cost_rate: float,
    order_cost: float,
    service_level: float = 0.95,
    current_stock: float | None = None,
) -> EOQResult:
    """Tek bir donanım türü için tam envanter politikasını hesaplar.

    Parameters
    ----------
    annual_expected_failures : Aşama 1'den, yıllık ufuk için E[arıza]
    lead_time_expected_failures : Aşama 1'den, tedarik süresi ufku için E[arıza]
    lead_time_failure_std : Aşama 1'den, tedarik süresi ufku için Std[arıza]
    unit_cost : birim yedek parça maliyeti (TL)
    holding_cost_rate : yıllık elde tutma maliyeti oranı (örn. 0.20)
    order_cost : sipariş başına sabit maliyet (TL)
    service_level : istenen hizmet seviyesi (0-1), varsayılan 0.95
    current_stock : (opsiyonel) mevcut depo stok seviyesi, durum uyarısı için
    """
    if unit_cost <= 0:
        raise ValueError(f"'{hardware_type}': birim maliyet sıfırdan büyük olmalıdır.")
    if holding_cost_rate <= 0:
        raise ValueError(
            f"'{hardware_type}': elde tutma maliyeti oranı sıfırdan büyük olmalıdır."
        )

    holding_cost = holding_cost_rate * unit_cost
    z = z_from_service_level(service_level)

    q_star = economic_order_quantity(annual_expected_failures, order_cost, holding_cost)
    safety_stock = max(0.0, z * lead_time_failure_std)
    reorder_point = lead_time_expected_failures + safety_stock

    if q_star > 0:
        annual_ordering_cost = (annual_expected_failures / q_star) * order_cost
        annual_holding_cost = (q_star / 2.0 + safety_stock) * holding_cost
        orders_per_year = annual_expected_failures / q_star
    else:
        annual_ordering_cost = 0.0
        annual_holding_cost = safety_stock * holding_cost
        orders_per_year = 0.0

    status = _classify_stock(current_stock, reorder_point)
    stock_gap = None if current_stock is None else reorder_point - current_stock

    return EOQResult(
        hardware_type=hardware_type,
        annual_demand=annual_expected_failures,
        demand_std_lead_time=lead_time_failure_std,
        lead_time_demand=lead_time_expected_failures,
        order_cost=order_cost,
        holding_cost_per_unit=holding_cost,
        service_level=service_level,
        z_value=z,
        economic_order_quantity=q_star,
        safety_stock=safety_stock,
        reorder_point=reorder_point,
        annual_ordering_cost=annual_ordering_cost,
        annual_holding_cost=annual_holding_cost,
        total_annual_cost=annual_ordering_cost + annual_holding_cost,
        orders_per_year=orders_per_year,
        current_stock=current_stock,
        stock_status=status,
        stock_gap=stock_gap,
    )


def cost_curve_points(
    annual_demand: float,
    order_cost: float,
    holding_cost: float,
    q_star: float,
    n_points: int = 60,
) -> list[dict[str, float]]:
    """EOQ maliyet dengesi grafiği için (Q, sipariş, elde tutma, toplam)
    noktalarını üretir.

    Q ekseni Q*'ın 3 katına kadar taranır; böylece toplam maliyet eğrisinin
    minimumu (Q*) grafiğin ortasına yakın düşer ve denge görsel olarak
    okunabilir olur.
    """
    if q_star <= 0 or annual_demand <= 0 or holding_cost <= 0:
        return []

    q_max = max(q_star * 3.0, 10.0)
    q_values = np.linspace(max(q_max * 0.02, 1e-6), q_max, n_points)
    ordering = (annual_demand / q_values) * order_cost
    holding = (q_values / 2.0) * holding_cost
    total = ordering + holding

    return [
        {
            "order_quantity": round(float(q), 2),
            "ordering_cost": round(float(o), 2),
            "holding_cost": round(float(h), 2),
            "total_cost": round(float(t), 2),
        }
        for q, o, h, t in zip(q_values, ordering, holding, total)
    ]
