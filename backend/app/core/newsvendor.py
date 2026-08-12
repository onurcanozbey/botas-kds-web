"""
Newsvendor (Gazeteci Çocuk) Modeli + FEFO
===========================================

Bozulabilir kalemler (gıda) için EOQ YANLIŞ araçtır. EOQ, elde kalan stokun
sonsuza kadar bekleyebileceğini varsayar; oysa taze sebze bir hafta sonra
değersizdir. Burada soru "ne sıklıkla sipariş vereyim?" değil, "bu dönem için
ne kadar sipariş vereyim?" sorusudur — tek dönemlik bir karar.

Kritik oran
-----------
İki hata tipi arasında denge kurulur:

    Cu (underage) : az sipariş etmenin birim maliyeti — stoksuz kalma,
                    ikame satın alma, memnuniyetsizlik
    Co (overage)  : fazla sipariş etmenin birim maliyeti — bozulup atılan
                    ürün, depolama

Optimum hizmet seviyesi bu ikisinin oranıdır:

    kritik oran = Cu / (Cu + Co)
    Q* = F⁻¹(kritik oran)          [F: talep dağılımının CDF'i]

Cu > Co ise kritik oran 0,5'in üzerindedir ve ortalamadan FAZLA sipariş
edilir (stoksuz kalmak, atmaktan pahalıdır). Gıdada tersi de olabilir:
çabuk bozulan ve ucuz ikame bulunan bir üründe Co baskın olabilir.

FEFO (First-Expired-First-Out)
------------------------------
Bozulabilir stokta FIFO yetmez; giriş sırası değil SON KULLANMA sırası
belirleyicidir. `fefo_issue_plan()` eldeki partileri son kullanma tarihine
göre sıralayıp hangi partiden ne kadar çıkılacağını ve hangi partinin
kullanılamadan bozulacağını hesaplar.

"Just in Time" notu
-------------------
Gıda kategorisinde sık ve küçük sipariş politikası uygulanır. Bu, literal
bir JIT (tam zamanında üretim) sistemi kurulduğu anlamına GELMEZ; raf ömrü
kısıtının doğal sonucu olarak stok devir hızının yüksek tutulmasıdır.

Modül saftır: veritabanı veya web çatısı import etmez.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from scipy import stats


@dataclass
class NewsvendorResult:
    code: str
    critical_ratio: float
    z_value: float
    #: Bu dönem için önerilen sipariş miktarı.
    optimal_order_quantity: float
    expected_demand: float
    demand_std: float
    underage_cost: float
    overage_cost: float
    #: Beklenen bozulma/atık (talebi aşan kısmın beklenen değeri).
    expected_leftover: float
    #: Beklenen stoksuz kalma adedi.
    expected_shortage: float
    review_period_days: int


def critical_ratio(underage_cost: float, overage_cost: float) -> float:
    """Cu / (Cu + Co). Optimum hizmet seviyesini verir."""
    if underage_cost < 0 or overage_cost < 0:
        raise ValueError("Maliyetler negatif olamaz.")
    total = underage_cost + overage_cost
    if total <= 0:
        raise ValueError(
            "Underage ve overage maliyetlerinin ikisi birden sıfır olamaz; "
            "kritik oran tanımsız kalır."
        )
    return underage_cost / total


def _normal_loss(z: float) -> float:
    """Standart normal kayıp fonksiyonu L(z) = φ(z) − z·(1−Φ(z)).

    Sipariş miktarı Q iken beklenen stoksuz kalma adedi σ·L(z) ile bulunur.
    """
    return float(stats.norm.pdf(z) - z * stats.norm.sf(z))


def compute_newsvendor_policy(
    code: str,
    expected_demand: float,
    demand_std: float,
    underage_cost: float,
    overage_cost: float,
    review_period_days: int = 7,
) -> NewsvendorResult:
    """Tek dönemlik optimum sipariş miktarını hesaplar.

    Talep normal dağılımlı varsayılır. Bu, toplam tüketimin çok sayıda
    bağımsız küçük talebin toplamı olduğu durumlarda (yemekhane tüketimi
    gibi) merkezi limit teoremi gereği makuldür.
    """
    if expected_demand < 0:
        raise ValueError(f"'{code}': beklenen talep negatif olamaz.")

    ratio = critical_ratio(underage_cost, overage_cost)
    z = float(stats.norm.ppf(ratio))
    sigma = max(demand_std, 0.0)

    quantity = max(0.0, expected_demand + z * sigma)

    # Beklenen atık ve stoksuzluk: normal kayıp fonksiyonundan.
    shortage = sigma * _normal_loss(z) if sigma > 0 else 0.0
    leftover = quantity - expected_demand + shortage

    return NewsvendorResult(
        code=code,
        critical_ratio=ratio,
        z_value=z,
        optimal_order_quantity=quantity,
        expected_demand=expected_demand,
        demand_std=sigma,
        underage_cost=underage_cost,
        overage_cost=overage_cost,
        expected_leftover=max(0.0, leftover),
        expected_shortage=max(0.0, shortage),
        review_period_days=review_period_days,
    )


# ---------------------------------------------------------------------------
# FEFO
# ---------------------------------------------------------------------------

@dataclass
class Batch:
    """Eldeki bir stok partisi."""

    quantity: float
    expiry_date: date


@dataclass
class FefoPlan:
    """Son kullanma sırasına göre çıkış planı."""

    #: (parti, çıkılacak miktar) çiftleri, son kullanma tarihine göre sıralı.
    issues: list[tuple[Batch, float]] = field(default_factory=list)
    #: Talep karşılanamadıysa açık miktar.
    unmet_demand: float = 0.0
    #: Talep karşılandıktan sonra, ufuk içinde kullanılamadan bozulacak miktar.
    expiring_unused: float = 0.0


def fefo_issue_plan(
    batches: list[Batch],
    demand: float,
    as_of: date,
    horizon_days: int,
) -> FefoPlan:
    """Talebi FEFO sırasıyla karşılar ve bozulacak miktarı hesaplar.

    Zaten süresi geçmiş partiler kullanılamaz; doğrudan atık sayılır.
    """
    plan = FefoPlan()
    horizon_end = as_of + timedelta(days=horizon_days)

    usable = sorted(
        (b for b in batches if b.expiry_date >= as_of),
        key=lambda b: b.expiry_date,
    )
    already_expired = sum(b.quantity for b in batches if b.expiry_date < as_of)

    remaining = max(demand, 0.0)
    for batch in usable:
        if remaining <= 0:
            break
        issued = min(batch.quantity, remaining)
        plan.issues.append((batch, issued))
        remaining -= issued

    plan.unmet_demand = remaining

    # Talep karşılandıktan sonra elde kalan ve ufuk içinde süresi dolacak
    # partiler bozulacaktır.
    issued_by_batch = {id(batch): qty for batch, qty in plan.issues}
    leftover_expiring = sum(
        batch.quantity - issued_by_batch.get(id(batch), 0.0)
        for batch in usable
        if batch.expiry_date <= horizon_end
    )
    plan.expiring_unused = already_expired + max(0.0, leftover_expiring)

    return plan


def waste_ratio(plan: FefoPlan, total_stock: float) -> float:
    """Bozulan miktarın toplam stoğa oranı (0-1). Gıda KPI'ı."""
    if total_stock <= 0:
        return 0.0
    return min(1.0, plan.expiring_unused / total_stock)
