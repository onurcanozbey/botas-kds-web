"""
Aşama 1 - İstatistiksel Tahminleme (Weibull Dağılımı)
======================================================

Bu modül, donanım arıza (failure) davranışını Weibull dağılımı ile modeller ve
filodaki (fleet) mevcut cihazların YAŞINA bağlı olarak, tanımlanan bir ufuk
(horizon) içinde kaç tanesinin arızalanmasının beklendiğini hesaplar.

Neden koşullu (conditional) olasılık kullanıyoruz?
----------------------------------------------------
Bir cihaz zaten `age` ay hayatta kaldıysa, önümüzdeki `horizon` ay içinde
arızalanma olasılığı, dağılımın *koşulsuz* F(horizon) değeri DEĞİLDİR.
Zaten `age` ayı sağ kalmış bir cihazın kalan ömrü üzerindeki koşullu
dağılım kullanılmalıdır (Weibull, k > 1 iken arıza hızı yaşla artan bir
"yaşlanma hafızası" olan dağılımdır):

    P(T <= age + h | T > age) = [F(age + h) - F(age)] / S(age)

Burada:
    F(x) = Weibull CDF (kümülatif dağılım fonksiyonu)
    S(x) = 1 - F(x) = Güvenilirlik / sağkalım fonksiyonu (reliability)
    h    = ufuk (horizon), ay cinsinden

Bu modül saf hesaplama katmanıdır: FastAPI, pandas I/O veya görselleştirme
ile ilgili hiçbir bağımlılığı yoktur; böylece bağımsız olarak test edilebilir.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

# Weibull parametrelerinin MLE ile güvenilir şekilde kestirilebilmesi için
# donanım türü başına gereken minimum gözlem sayısı.
MIN_OBSERVATIONS_FOR_FIT = 5


def fit_weibull(time_to_failure: np.ndarray) -> tuple[float, float]:
    """Geçmiş arıza verisinden (time-to-failure, ay) Weibull şekil (k) ve
    ölçek (lambda) parametrelerini Maksimum Olabilirlik (MLE) ile tahmin eder.

    loc=0 olarak sabitlenir (cihazlar t=0'da hizmete başlar; negatif ömür
    fiziksel olarak anlamsızdır).

    Returns
    -------
    (shape, scale) : tuple[float, float]
    """
    values = np.asarray(time_to_failure, dtype=float)
    values = values[np.isfinite(values) & (values > 0)]
    if len(values) < MIN_OBSERVATIONS_FOR_FIT:
        raise ValueError(
            "Weibull parametrelerini güvenilir şekilde kestirmek için en az "
            f"{MIN_OBSERVATIONS_FOR_FIT} pozitif arıza gözlemi gereklidir "
            f"(bulunan: {len(values)})."
        )
    shape, _loc, scale = stats.weibull_min.fit(values, floc=0)
    return float(shape), float(scale)


def fit_weibull_by_group(
    failure_history: pd.DataFrame,
    group_col: str = "hardware_type",
    value_col: str = "time_to_failure_months",
) -> pd.DataFrame:
    """Her donanım türü için ayrı Weibull(k, lambda) parametreleri tahmin eder.

    Yetersiz gözlemi olan donanım türleri sessizce atlanmaz; hangi türlerin
    neden atlandığı `skipped` sütunu yerine ValueError ile üst katmana
    bildirilir (bkz. pipeline.run_kds_pipeline).
    """
    records: list[dict] = []
    problems: list[str] = []

    for hw_type, group in failure_history.groupby(group_col, sort=True):
        try:
            shape, scale = fit_weibull(group[value_col].to_numpy())
        except ValueError as exc:
            problems.append(f"'{hw_type}': {exc}")
            continue
        records.append(
            {
                "hardware_type": str(hw_type),
                "weibull_shape_k": shape,
                "weibull_scale_lambda": scale,
                "n_observations": int(len(group)),
                "mean_time_to_failure_months": float(group[value_col].mean()),
            }
        )

    if not records:
        detail = " | ".join(problems) if problems else "arıza geçmişi verisi boş."
        raise ValueError(f"Hiçbir donanım türü için Weibull uyumu yapılamadı: {detail}")

    return pd.DataFrame(records)


def survival(age: np.ndarray | float, shape: float, scale: float) -> np.ndarray:
    """Güvenilirlik fonksiyonu S(age) = P(T > age)."""
    return stats.weibull_min.sf(age, shape, loc=0, scale=scale)


def cdf(age: np.ndarray | float, shape: float, scale: float) -> np.ndarray:
    """Kümülatif dağılım fonksiyonu F(age) = P(T <= age)."""
    return stats.weibull_min.cdf(age, shape, loc=0, scale=scale)


def hazard_rate(age: np.ndarray | float, shape: float, scale: float) -> np.ndarray:
    """Anlık arıza hızı (instantaneous hazard) h(age).

    Weibull için hazard'ın kapalı formu h(age) = (k/λ) * (age/λ)^(k-1) 'dir.
    Bu matematiksel olarak f(age)/S(age)'e eşittir; ancak büyük yaşlarda
    f(age) ve S(age) her ikisi de sayısal olarak sıfıra yakınsadığından
    (float underflow) oran hesabı gürültülü sonuç verebilir. Kapalı form bu
    kararsızlığı ortadan kaldırır ve k>1 için beklenen monoton artan eğriyi
    doğru üretir.
    """
    ages = np.asarray(age, dtype=float)
    ages = np.where(ages <= 0, 1e-9, ages)
    return (shape / scale) * (ages / scale) ** (shape - 1.0)


def conditional_failure_probability(
    age: np.ndarray | float, horizon: float, shape: float, scale: float
) -> np.ndarray:
    """P(age ay yaşındaki bir cihaz önümüzdeki `horizon` ay içinde arızalanır
    | şu ana kadar sağ kaldı).

    Sağkalım olasılığı sayısal olarak sıfıra çok yakınsa (çok yaşlı cihaz),
    koşullu olasılık 1.0 kabul edilir (arıza kaçınılmaz sayılır).
    """
    ages = np.asarray(age, dtype=float)
    s_age = survival(ages, shape, scale)
    s_age_h = survival(ages + horizon, shape, scale)
    with np.errstate(divide="ignore", invalid="ignore"):
        p = np.where(s_age > 1e-12, (s_age - s_age_h) / s_age, 1.0)
    return np.clip(p, 0.0, 1.0)


def expected_failures_over_horizon(
    fleet: pd.DataFrame,
    shape: float,
    scale: float,
    horizon: float,
    age_col: str = "device_age_months",
    qty_col: str = "quantity",
) -> dict:
    """Tek bir donanım türüne ait filo yaş dağılımı için, `horizon` ay
    içindeki TOPLAM beklenen arıza sayısını ve varyansını hesaplar.

    Her yaş kohortu (n_i adet, age_i yaşında) bağımsız Bernoulli(p_i)
    denemelerinin toplamı olarak modellenir:

        E[arıza]   = sum_i n_i * p_i
        Var[arıza] = sum_i n_i * p_i * (1 - p_i)      (binom toplamı)

    Bu, tek bir "ortalama yaş" ile yaklaşık hesap yapmaktan daha doğrudur;
    çünkü filodaki yaş dağılımı genellikle çok modludur (farklı satın alma
    dönemlerinden gelen cihaz grupları).

    Returns
    -------
    dict: {"expected_failures", "variance", "std", "detail" (DataFrame)}
    """
    ages = fleet[age_col].to_numpy(dtype=float)
    quantities = fleet[qty_col].to_numpy(dtype=float)
    p = conditional_failure_probability(ages, horizon, shape, scale)

    expected_per_cohort = quantities * p
    variance_per_cohort = quantities * p * (1.0 - p)

    detail = fleet.copy()
    detail["failure_probability"] = p
    detail["expected_failures"] = expected_per_cohort
    detail["failure_variance"] = variance_per_cohort

    return {
        "expected_failures": float(expected_per_cohort.sum()),
        "variance": float(variance_per_cohort.sum()),
        "std": float(np.sqrt(variance_per_cohort.sum())),
        "detail": detail,
    }


def hazard_curve_points(
    shape: float, scale: float, max_age: float = 120.0, n_points: int = 120
) -> list[dict[str, float]]:
    """Frontend'in (recharts) doğrudan çizebileceği hazard eğrisi noktaları.

    Streamlit/matplotlib sürümünde bu eğri sunucuda PNG olarak çizilirdi;
    web mimarisinde sunucu yalnızca sayısal seriyi üretir, çizimi tarayıcı
    yapar.
    """
    ages = np.linspace(0.5, max_age, n_points)
    hazards = hazard_rate(ages, shape, scale)
    reliability = survival(ages, shape, scale)
    return [
        {
            "age_months": round(float(a), 2),
            "hazard_rate": round(float(h), 6),
            "reliability": round(float(r), 6),
        }
        for a, h, r in zip(ages, hazards, reliability)
    ]
