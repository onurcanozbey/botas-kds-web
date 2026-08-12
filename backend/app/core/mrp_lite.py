"""
MRP-Lite — Proje Bazlı Malzeme İhtiyaç Planlaması
===================================================

İnşaat malzemesi talebi diğer kategorilerden yapısal olarak farklıdır:
**düzensiz ve patlamalı (lumpy)**. Ayların çoğunda talep sıfıra yakındır,
bir proje başladığında ise aniden yüksek miktar gerekir.

Bu desende EOQ ve ortalama-tabanlı güvenlik stoku yanıltıcıdır:

* Ortalama aylık talep, hiçbir ayda gerçekleşmeyen bir sayıdır (ayların
  %70'i sıfır, %30'u yüksek → ortalama ikisine de benzemez).
* Ortalamaya göre tutulan güvenlik stoku, proje aylarında yetersiz;
  proje olmayan aylarda gereksiz sermaye bağlar.

Doğru yaklaşım talebi TAHMİN etmek değil, **bilinen proje planından
TÜRETMEK**tir. MRP mantığı budur:

    brüt ihtiyaç  →  eldeki stok ve yoldaki siparişler düşülür
                  →  net ihtiyaç
                  →  tedarik süresi kadar geriye kaydırılır (offset)
                  →  sipariş verilmesi gereken tarih

Bu modül tam bir MRP değildir (ürün ağacı/BOM patlatma, kapasite planlama
yok); tek seviyeli, proje takvimine dayalı sadeleştirilmiş bir sürümdür —
adındaki "lite" bunu belirtir.

Bilinen proje yoksa `fallback_forecast()` ile talep serisinden muhafazakâr
bir tampon hesaplanır (ortalama değil, yüksek yüzdelik dilim kullanılır).

Modül saftır: veritabanı veya web çatısı import etmez.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy as np


@dataclass(frozen=True)
class ProjectRequirement:
    """Bir projenin belirli bir kalemden, belirli bir tarihteki ihtiyacı."""

    project_code: str
    required_on: date
    quantity: float


@dataclass
class PlannedOrder:
    """MRP'nin ürettiği planlı sipariş."""

    #: Siparişin verilmesi gereken tarih (ihtiyaç tarihi − tedarik süresi).
    release_date: date
    #: Malzemenin sahada olması gereken tarih.
    required_on: date
    quantity: float
    project_code: str
    #: Sipariş tarihi bugünden önceyse plan gecikmiştir.
    is_late: bool = False


@dataclass
class MrpResult:
    code: str
    lead_time_days: float
    opening_stock: float
    scheduled_receipts: float
    total_gross_requirement: float
    total_net_requirement: float
    planned_orders: list[PlannedOrder] = field(default_factory=list)
    #: Zaman kovası bazlı döküm (frontend grafiği için sayısal seri).
    timeline: list[dict] = field(default_factory=list)

    @property
    def late_order_count(self) -> int:
        return sum(1 for order in self.planned_orders if order.is_late)


def plan_requirements(
    code: str,
    requirements: list[ProjectRequirement],
    opening_stock: float,
    lead_time_days: float,
    as_of: date,
    scheduled_receipts: float = 0.0,
    safety_stock: float = 0.0,
) -> MrpResult:
    """Proje ihtiyaçlarından planlı siparişleri türetir.

    İhtiyaçlar tarihe göre sıralanır ve eldeki stok kronolojik olarak
    tüketilir; bir ihtiyacı karşılamaya yetmediği anda net ihtiyaç doğar ve
    tedarik süresi kadar geriye kaydırılarak sipariş tarihi bulunur.

    `safety_stock` verilirse, stoğun bu seviyenin altına inmesine izin
    verilmez (kritik projelerde tampon).
    """
    if lead_time_days < 0:
        raise ValueError(f"'{code}': tedarik süresi negatif olamaz.")

    ordered = sorted(requirements, key=lambda r: r.required_on)
    available = opening_stock + scheduled_receipts

    result = MrpResult(
        code=code,
        lead_time_days=lead_time_days,
        opening_stock=opening_stock,
        scheduled_receipts=scheduled_receipts,
        total_gross_requirement=sum(r.quantity for r in ordered),
        total_net_requirement=0.0,
    )

    for requirement in ordered:
        usable = max(0.0, available - safety_stock)
        covered = min(usable, requirement.quantity)
        net = requirement.quantity - covered
        available -= covered

        if net > 0:
            release = requirement.required_on - timedelta(days=round(lead_time_days))
            result.planned_orders.append(
                PlannedOrder(
                    release_date=release,
                    required_on=requirement.required_on,
                    quantity=round(net, 2),
                    project_code=requirement.project_code,
                    is_late=release < as_of,
                )
            )
            result.total_net_requirement += net

        result.timeline.append(
            {
                "required_on": requirement.required_on.isoformat(),
                "project_code": requirement.project_code,
                "gross_requirement": round(requirement.quantity, 2),
                "covered_from_stock": round(covered, 2),
                "net_requirement": round(net, 2),
                "projected_on_hand": round(max(available, 0.0), 2),
            }
        )

    result.total_net_requirement = round(result.total_net_requirement, 2)
    return result


def fallback_forecast(
    observations: list[float],
    lead_time_months: float,
    percentile: float = 90.0,
) -> dict[str, float]:
    """Bilinen proje planı yokken kullanılacak muhafazakâr tampon.

    Patlamalı talepte ortalama yanıltıcıdır. Bunun yerine geçmiş dönemlerin
    yüksek yüzdelik dilimi (varsayılan %90) alınır: "kötü bir ayda ne kadar
    tüketiliyor?" sorusunun cevabı. Tedarik süresi boyunca bu seviyenin
    sürebileceği varsayılır.

    Ayrıca talebin ne kadar patlamalı olduğunu ölçen değişim katsayısı
    (CV) döndürülür; CV > 1 ise talep yüksek düzeyde düzensizdir ve proje
    planına dayalı planlama şiddetle önerilir.
    """
    values = np.asarray([v for v in observations if np.isfinite(v)], dtype=float)
    if len(values) == 0:
        return {
            "peak_period_demand": 0.0,
            "lead_time_buffer": 0.0,
            "coefficient_of_variation": 0.0,
            "zero_period_share": 0.0,
        }

    mean = float(values.mean())
    std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
    peak = float(np.percentile(values, percentile))

    return {
        "peak_period_demand": round(peak, 2),
        "lead_time_buffer": round(peak * max(lead_time_months, 0.0), 2),
        "coefficient_of_variation": round(std / mean, 3) if mean > 0 else 0.0,
        # Talebin sıfıra yakın olduğu dönemlerin payı — patlamalılığın
        # ikinci göstergesi.
        "zero_period_share": round(float((values <= mean * 0.1).mean()), 3),
    }


def is_lumpy(observations: list[float], cv_threshold: float = 0.8) -> bool:
    """Talep serisinin patlamalı olup olmadığını söyler.

    Eşik olarak CV > 0,8 kullanılır; literatürde düzensiz talep sınıflaması
    için yaygın bir başlangıç değeridir. Bu bayrak, arayüzde "bu kalem için
    ortalama-tabanlı tahmin güvenilir değil" uyarısı göstermek için
    kullanılır.
    """
    stats = fallback_forecast(observations, lead_time_months=1.0)
    return stats["coefficient_of_variation"] > cv_threshold
