"""
Talep Tahmin Katmanı
======================

Farklı kategoriler talebi farklı şekilde üretir:

* **Yedek parça** talebi bir ARIZA sürecidir. Kaç adet lazım olacağı, sahadaki
  cihazların yaşına ve güvenilirlik dağılımına bağlıdır — geçmiş tüketim
  rakamı yanıltıcı olabilir (filo büyümüş olabilir, kohortlar yaşlanmıştır).
* **Sarf malzemesi** talebi (gıda, PPE, mobilya) bir TÜKETİM sürecidir.
  Burada "arıza" kavramı anlamsızdır; talep doğrudan geçmiş tüketimden
  kestirilir.

Bu modül ikisini ortak bir sözleşme altında toplar: her tahminci, verilen bir
ufuk için **beklenen talep** ve **talep varyansı** üretir. EOQ/güvenlik
stoku/ROP hesabı, talebin nereden geldiğini bilmek zorunda kalmaz.

Modül saftır: veritabanı veya web çatısı import etmez.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

import numpy as np
import pandas as pd

from . import weibull
from .enums import DemandModelType

#: Ağırlıklı hareketli ortalamada kaç dönem geriye bakılır.
DEFAULT_WINDOW = 6

#: Zaman serisi kestiriminde kullanılacak en az gözlem sayısı.
MIN_OBSERVATIONS = 3


@dataclass(frozen=True)
class DemandEstimate:
    """Bir ufuk için talep tahmini.

    Attributes
    ----------
    expected : Ufuk boyunca beklenen toplam talep (adet).
    variance : Bu talebin varyansı.
    std      : Standart sapma (varyansın karekökü; kolaylık için).
    horizon_months : Tahminin kapsadığı ufuk (ay).
    source   : Hangi motorun ürettiği (izlenebilirlik için).
    """

    expected: float
    variance: float
    horizon_months: float
    source: str

    @property
    def std(self) -> float:
        return math.sqrt(max(self.variance, 0.0))

    def scaled_to(self, horizon_months: float) -> "DemandEstimate":
        """Tahmini başka bir ufka doğrusal olarak ölçekler.

        Bağımsız artışlar varsayımı altında ortalama ufukla doğru orantılı,
        varyans da doğru orantılı büyür (standart sapma karekökle). Bu,
        zaman serisi motorları için geçerli bir yaklaşımdır.

        Weibull motorunda bu ölçekleme KULLANILMAZ; orada her ufuk için
        koşullu olasılık yeniden hesaplanır, çünkü arıza hızı yaşla
        değiştiğinden talep ufka doğrusal bağlı değildir.
        """
        if self.horizon_months <= 0:
            return self
        factor = horizon_months / self.horizon_months
        return DemandEstimate(
            expected=self.expected * factor,
            variance=self.variance * factor,
            horizon_months=horizon_months,
            source=self.source,
        )


class DemandEstimator(Protocol):
    """Tüm talep tahmincilerinin uyduğu sözleşme."""

    name: str

    def estimate(self, horizon_months: float) -> DemandEstimate:
        """Verilen ufuk için beklenen talebi ve varyansını döndürür."""
        ...


# ---------------------------------------------------------------------------
# Weibull güvenilirlik tabanlı tahminci
# ---------------------------------------------------------------------------

class WeibullDemandEstimator:
    """Filo yaş kohortlarından koşullu arıza olasılığıyla talep kestirir.

    Mevcut `weibull.py` mantığını sarar; yeni bir matematik getirmez.
    Ufuk değiştiğinde tahmini ölçeklemez, YENİDEN HESAPLAR — çünkü artan
    arıza hızında (k>1) 12 aylık talep, 1 aylık talebin 12 katı değildir.
    """

    name = DemandModelType.WEIBULL_RELIABILITY.value

    def __init__(
        self,
        fleet: pd.DataFrame,
        shape: float,
        scale: float,
        age_col: str = "device_age_months",
        qty_col: str = "quantity",
    ) -> None:
        self.fleet = fleet
        self.shape = shape
        self.scale = scale
        self.age_col = age_col
        self.qty_col = qty_col

    def estimate(self, horizon_months: float) -> DemandEstimate:
        result = weibull.expected_failures_over_horizon(
            self.fleet,
            self.shape,
            self.scale,
            horizon=horizon_months,
            age_col=self.age_col,
            qty_col=self.qty_col,
        )
        return DemandEstimate(
            expected=result["expected_failures"],
            variance=result["variance"],
            horizon_months=horizon_months,
            source=self.name,
        )

    def cohort_detail(self, horizon_months: float) -> pd.DataFrame:
        """Kohort bazlı ayrıntı (arayüzdeki yaş dağılımı grafiği için)."""
        return weibull.expected_failures_over_horizon(
            self.fleet, self.shape, self.scale, horizon=horizon_months,
            age_col=self.age_col, qty_col=self.qty_col,
        )["detail"]


# ---------------------------------------------------------------------------
# Zaman serisi tabanlı tahminci
# ---------------------------------------------------------------------------

class TimeSeriesDemandEstimator:
    """Geçmiş aylık tüketimden hareketli ortalama ile talep kestirir.

    İki yöntem destekler:

    * **MA** (hareketli ortalama): son `window` dönemin düz ortalaması.
      Durağan talep için uygundur.
    * **WMA** (ağırlıklı hareketli ortalama): son döneme en yüksek ağırlık
      verilir (ağırlıklar 1..window doğrusal). Talep seviyesi kayıyorsa
      (trend) düz ortalamadan daha hızlı tepki verir.

    Varyans her iki yöntemde de **örneklem talep varyansı** olarak, pencere
    içindeki gözlemlerden hesaplanır. Bu, güvenlik stokunun aynı veriden
    türetilmesini sağlar — Weibull tarafındaki "model hem ortalamayı hem
    belirsizliği üretir" ilkesinin zaman serisi karşılığıdır.
    """

    def __init__(
        self,
        observations: Sequence[float],
        method: str = DemandModelType.TIME_SERIES_MA.value,
        window: int = DEFAULT_WINDOW,
        period_months: float = 1.0,
    ) -> None:
        values = np.asarray(list(observations), dtype=float)
        values = values[np.isfinite(values)]
        if len(values) < MIN_OBSERVATIONS:
            raise ValueError(
                "Zaman serisi talep tahmini için en az "
                f"{MIN_OBSERVATIONS} dönem gözlemi gereklidir (bulunan: {len(values)})."
            )

        self.values = values
        self.method = method
        self.window = max(1, min(window, len(values)))
        self.period_months = period_months
        self.name = method

    # -- iç hesaplar --------------------------------------------------------

    def _window_values(self) -> np.ndarray:
        return self.values[-self.window :]

    def per_period_mean(self) -> float:
        """Bir dönem (varsayılan: bir ay) için beklenen talep."""
        window = self._window_values()
        if self.method == DemandModelType.TIME_SERIES_WMA.value:
            # Ağırlıklar 1..n; en yeni gözlem en ağır.
            weights = np.arange(1, len(window) + 1, dtype=float)
            return float(np.dot(window, weights) / weights.sum())
        return float(window.mean())

    def per_period_variance(self) -> float:
        """Örneklem talep varyansı (dönem başına).

        Tek gözlem varsa varyans tanımsızdır; bu durumda talebin kendisinin
        %25'i standart sapma olarak varsayılır (muhafazakâr bir taban;
        sıfır varyans güvenlik stokunu sıfırlar ve stoksuzluk riskini
        gizlerdi).
        """
        window = self._window_values()
        if len(window) < 2:
            return float((window.mean() * 0.25) ** 2)
        return float(np.var(window, ddof=1))

    # -- sözleşme -----------------------------------------------------------

    def estimate(self, horizon_months: float) -> DemandEstimate:
        periods = horizon_months / self.period_months
        return DemandEstimate(
            expected=self.per_period_mean() * periods,
            # Bağımsız dönemler varsayımı: varyanslar toplanır.
            variance=self.per_period_variance() * periods,
            horizon_months=horizon_months,
            source=self.name,
        )


# ---------------------------------------------------------------------------
# Fabrika
# ---------------------------------------------------------------------------

def build_estimator(
    demand_model_type: str,
    *,
    fleet: pd.DataFrame | None = None,
    shape: float | None = None,
    scale: float | None = None,
    observations: Sequence[float] | None = None,
    window: int = DEFAULT_WINDOW,
) -> DemandEstimator:
    """Kalemin `demand_model_type` alanına göre doğru tahminciyi kurar.

    Raises
    ------
    ValueError : Seçilen model için gerekli girdi eksikse.
    """
    if demand_model_type == DemandModelType.WEIBULL_RELIABILITY.value:
        if fleet is None or shape is None or scale is None:
            raise ValueError(
                "Weibull talep tahmini için filo yaş kohortları ve "
                "kestirilmiş (k, λ) parametreleri gereklidir."
            )
        return WeibullDemandEstimator(fleet, shape, scale)

    if demand_model_type in (
        DemandModelType.TIME_SERIES_MA.value,
        DemandModelType.TIME_SERIES_WMA.value,
    ):
        if observations is None:
            raise ValueError(
                "Zaman serisi talep tahmini için geçmiş tüketim kayıtları gereklidir."
            )
        return TimeSeriesDemandEstimator(observations, method=demand_model_type, window=window)

    raise ValueError(f"Bilinmeyen talep modeli: '{demand_model_type}'.")
