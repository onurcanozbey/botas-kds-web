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

import numpy as np
from scipy import stats

# StockStatus, kalıcılık ve API katmanlarıyla paylaşıldığı için ortak enum
# modülüne taşındı. Buradan yeniden dışa aktarılır; `eoq.StockStatus`
# kullanan mevcut kod ve testler çalışmaya devam eder.
from .enums import StockStatus

__all__ = [
    "StockStatus",
    "EOQResult",
    "z_from_service_level",
    "economic_order_quantity",
    "combined_safety_stock",
    "compute_eoq_policy",
    "cost_curve_points",
]


@dataclass
class EOQResult:
    hardware_type: str
    annual_demand: float                 # D
    demand_std_lead_time: float          # sigma_L (birleşik)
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

    #: Basit görünüm (teknik olmayan kullanıcılar için): min = ROP,
    #: max = ROP + Q*. "Şu seviyeye düşünce şu seviyeye kadar doldur."
    min_level: float = 0.0
    max_level: float = 0.0

    #: Güvenlik stokunun hangi belirsizlik kaynağından geldiğinin dökümü.
    #: Tedarik süresi belirsizliği baskınsa, çözüm daha fazla stok değil
    #: tedarikçi performansını iyileştirmek olabilir.
    safety_stock_from_demand: float = 0.0
    safety_stock_from_lead_time: float = 0.0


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


def combined_safety_stock(
    z: float,
    lead_time_months: float,
    demand_std_per_month: float,
    demand_rate_per_month: float,
    lead_time_std_months: float,
) -> tuple[float, float, float]:
    """Talep VE tedarik süresi belirsizliğini birlikte içeren güvenlik stoku.

        SS = z · sqrt( L·σ_D²  +  D²·σ_L² )

    Terimlerin anlamı:
      * ``L·σ_D²``  — tedarik süresi boyunca talebin dalgalanması. Tedarik
        süresi uzadıkça maruz kalınan talep belirsizliği doğrusal büyür.
      * ``D²·σ_L²`` — tedarik süresinin kendisinin dalgalanması. Talep hızı
        yüksekse, tedarikçinin bir hafta gecikmesi çok daha fazla adete
        karşılık gelir; bu yüzden D'nin KARESİ ile ölçeklenir.

    Önceki sürümde yalnızca birinci terim vardı (σ_L doğrudan Weibull'dan
    tedarik süresi ufku için hesaplanıyordu) ve tedarik süresi sabit
    varsayılıyordu. Gerçekte tedarik süresi de rastgeledir; özellikle uzun
    ve değişken tedarik süreli kalemlerde (ör. 90±30 gün) ikinci terim
    birinciyi baskılar.

    Birimler AY cinsindendir; çağıranın gün→ay çevrimini yapmış olması
    beklenir.

    Returns
    -------
    (toplam_ss, talepten_gelen_pay, tedarik_suresinden_gelen_pay)
        Paylar, ilgili terim tek başına olsaydı üretilecek güvenlik
        stokudur; bu ikisinin toplamı toplam SS'e eşit DEĞİLDİR (karekök
        içinde toplanırlar). Amaç hangi kaynağın baskın olduğunu göstermek.
    """
    lead_time_months = max(lead_time_months, 0.0)
    demand_variance_term = lead_time_months * (demand_std_per_month ** 2)
    lead_time_variance_term = (demand_rate_per_month ** 2) * (lead_time_std_months ** 2)

    total = z * math.sqrt(max(demand_variance_term + lead_time_variance_term, 0.0))
    from_demand = z * math.sqrt(max(demand_variance_term, 0.0))
    from_lead_time = z * math.sqrt(max(lead_time_variance_term, 0.0))

    return max(total, 0.0), max(from_demand, 0.0), max(from_lead_time, 0.0)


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
    lead_time_months: float | None = None,
    lead_time_std_months: float = 0.0,
) -> EOQResult:
    """Tek bir donanım türü için tam envanter politikasını hesaplar.

    Parameters
    ----------
    annual_expected_failures : Aşama 1'den, yıllık ufuk için E[talep]
    lead_time_expected_failures : Aşama 1'den, tedarik süresi ufku için E[talep]
    lead_time_failure_std : Aşama 1'den, tedarik süresi ufku için Std[talep]
    unit_cost : birim yedek parça maliyeti (TL)
    holding_cost_rate : yıllık elde tutma maliyeti oranı (örn. 0.20)
    order_cost : sipariş başına sabit maliyet (TL)
    service_level : istenen hizmet seviyesi (0-1), varsayılan 0.95
    current_stock : (opsiyonel) mevcut depo stok seviyesi, durum uyarısı için
    lead_time_months : (opsiyonel) tedarik süresi ortalaması, ay
    lead_time_std_months : tedarik süresi standart sapması, ay

    Güvenlik stoku hesabı iki moddan birinde çalışır:

    * ``lead_time_months`` verilmemişse veya ``lead_time_std_months`` sıfırsa
      **eski davranış** korunur: SS = z · σ_L. Burada σ_L doğrudan talep
      modelinden tedarik süresi ufku için gelir ve tedarik süresi sabit
      varsayılır. Mevcut testler ve CSV akışı bu yolu kullanır.
    * Tedarik süresi dağılımı verilmişse **birleşik formül** kullanılır:
      SS = z · sqrt(L·σ_D² + D²·σ_L²). Bu, tedarikçi değişkenliğini de
      hesaba katar.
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

    if lead_time_months and lead_time_std_months > 0:
        # σ_L (tedarik süresi ufku için talep std'si) aylık talep std'sine
        # çevrilir: σ_D = σ_L / sqrt(L), çünkü bağımsız dönemlerde varyans
        # ufukla doğrusal büyür.
        demand_std_per_month = lead_time_failure_std / math.sqrt(lead_time_months)
        demand_rate_per_month = lead_time_expected_failures / lead_time_months

        safety_stock, ss_demand, ss_lead = combined_safety_stock(
            z=z,
            lead_time_months=lead_time_months,
            demand_std_per_month=demand_std_per_month,
            demand_rate_per_month=demand_rate_per_month,
            lead_time_std_months=lead_time_std_months,
        )
    else:
        safety_stock = max(0.0, z * lead_time_failure_std)
        ss_demand, ss_lead = safety_stock, 0.0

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
        # Basit görünüm: "ROP'a düşünce ROP+Q*'a kadar doldur".
        min_level=reorder_point,
        max_level=reorder_point + q_star,
        safety_stock_from_demand=ss_demand,
        safety_stock_from_lead_time=ss_lead,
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
