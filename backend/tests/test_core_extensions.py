"""
Faz 1 — Saf hesaplama modülü testleri
=======================================

Talep tahmin katmanı, birleşik güvenlik stoku, ABC/VED, Newsvendor+FEFO,
periyodik gözden geçirme ve MRP-lite.
"""

from __future__ import annotations

import math
from datetime import date

import pandas as pd
import pytest

from app.core import eoq, mrp_lite, newsvendor, periodic_review
from app.core.abc_classification import (
    classify_abc,
    class_distribution,
    combined_priority,
    pareto_curve,
)
from app.core.demand_estimators import (
    DemandEstimate,
    TimeSeriesDemandEstimator,
    WeibullDemandEstimator,
    build_estimator,
)
from app.core.enums import AbcClass, CriticalityClass, DemandModelType


# ---------------------------------------------------------------------------
# Talep tahmin katmanı
# ---------------------------------------------------------------------------

def test_weibull_estimator_matches_underlying_module():
    """Sarmalayıcı, weibull.py'nin sonucunu değiştirmemeli."""
    from app.core import weibull

    fleet = pd.DataFrame({"device_age_months": [10, 40], "quantity": [100, 50]})
    estimator = WeibullDemandEstimator(fleet, shape=2.0, scale=40)
    estimate = estimator.estimate(horizon_months=6)

    reference = weibull.expected_failures_over_horizon(fleet, 2.0, 40, horizon=6)
    assert estimate.expected == pytest.approx(reference["expected_failures"])
    assert estimate.variance == pytest.approx(reference["variance"])
    assert estimate.source == DemandModelType.WEIBULL_RELIABILITY.value


def test_weibull_estimator_recomputes_rather_than_scaling():
    """Artan arıza hızında 12 aylık talep, 1 aylığın 12 katı OLMAMALI."""
    fleet = pd.DataFrame({"device_age_months": [24], "quantity": [200]})
    estimator = WeibullDemandEstimator(fleet, shape=2.5, scale=40)

    one_month = estimator.estimate(1).expected
    twelve = estimator.estimate(12).expected

    assert twelve > one_month
    # Doğrusal ölçekleme yapılsaydı tam 12 kat olurdu; k>1'de daha fazla olmalı.
    assert twelve > one_month * 12


def test_moving_average_estimator():
    observations = [10, 12, 8, 10, 10, 10]
    estimator = TimeSeriesDemandEstimator(observations, method=DemandModelType.TIME_SERIES_MA.value)

    assert estimator.per_period_mean() == pytest.approx(10.0)
    estimate = estimator.estimate(horizon_months=3)
    assert estimate.expected == pytest.approx(30.0)
    # Bağımsız dönemler: varyans ufukla doğrusal büyür.
    assert estimate.variance == pytest.approx(estimator.per_period_variance() * 3)


def test_weighted_moving_average_tracks_trend_faster():
    """Talep yükseliyorsa WMA, düz ortalamadan daha yüksek tahmin vermeli."""
    rising = [5, 6, 8, 11, 15, 20]
    ma = TimeSeriesDemandEstimator(rising, method=DemandModelType.TIME_SERIES_MA.value)
    wma = TimeSeriesDemandEstimator(rising, method=DemandModelType.TIME_SERIES_WMA.value)

    assert wma.per_period_mean() > ma.per_period_mean()


def test_time_series_requires_minimum_observations():
    with pytest.raises(ValueError, match="en az"):
        TimeSeriesDemandEstimator([5, 6])


def test_single_observation_window_uses_conservative_variance():
    """Tek gözlemde varyans tanımsız; sıfır dönmemeli (stoksuzluk gizlenmesin)."""
    estimator = TimeSeriesDemandEstimator([10, 10, 10], window=1)
    assert estimator.per_period_variance() > 0


def test_demand_estimate_scaling():
    estimate = DemandEstimate(expected=10, variance=4, horizon_months=1, source="test")
    scaled = estimate.scaled_to(4)
    assert scaled.expected == pytest.approx(40)
    assert scaled.variance == pytest.approx(16)
    assert scaled.std == pytest.approx(4)


def test_build_estimator_selects_correct_engine():
    fleet = pd.DataFrame({"device_age_months": [12], "quantity": [50]})
    weibull_est = build_estimator(
        DemandModelType.WEIBULL_RELIABILITY.value, fleet=fleet, shape=2.0, scale=40
    )
    assert isinstance(weibull_est, WeibullDemandEstimator)

    ts_est = build_estimator(
        DemandModelType.TIME_SERIES_MA.value, observations=[5, 6, 7, 8]
    )
    assert isinstance(ts_est, TimeSeriesDemandEstimator)


def test_build_estimator_rejects_missing_inputs():
    with pytest.raises(ValueError, match="filo yaş kohortları"):
        build_estimator(DemandModelType.WEIBULL_RELIABILITY.value)
    with pytest.raises(ValueError, match="geçmiş tüketim"):
        build_estimator(DemandModelType.TIME_SERIES_MA.value)
    with pytest.raises(ValueError, match="Bilinmeyen talep modeli"):
        build_estimator("OLMAYAN_MODEL", observations=[1, 2, 3])


# ---------------------------------------------------------------------------
# Birleşik güvenlik stoku
# ---------------------------------------------------------------------------

def test_combined_safety_stock_matches_formula():
    z, L, sigma_d, D, sigma_L = 1.645, 2.0, 3.0, 20.0, 0.5
    total, from_demand, from_lead = eoq.combined_safety_stock(z, L, sigma_d, D, sigma_L)

    expected = z * math.sqrt(L * sigma_d**2 + D**2 * sigma_L**2)
    assert total == pytest.approx(expected)
    assert from_demand == pytest.approx(z * math.sqrt(L * sigma_d**2))
    assert from_lead == pytest.approx(z * math.sqrt(D**2 * sigma_L**2))


def test_combined_safety_stock_reduces_to_demand_only_when_lead_time_certain():
    """σ_L = 0 iken formül eski davranışa indirgenmeli."""
    z, L, sigma_d, D = 1.645, 2.0, 3.0, 20.0
    total, _, from_lead = eoq.combined_safety_stock(z, L, sigma_d, D, 0.0)

    assert total == pytest.approx(z * math.sqrt(L) * sigma_d)
    assert from_lead == pytest.approx(0.0)


def test_lead_time_variability_increases_safety_stock():
    base = eoq.combined_safety_stock(1.645, 2.0, 3.0, 20.0, 0.0)[0]
    variable = eoq.combined_safety_stock(1.645, 2.0, 3.0, 20.0, 0.5)[0]
    assert variable > base


def test_lead_time_term_dominates_when_demand_rate_is_high():
    """Talep hızı yüksekse tedarikçi gecikmesi baskın belirsizlik kaynağı olur."""
    _, from_demand, from_lead = eoq.combined_safety_stock(
        z=1.645, lead_time_months=1.0, demand_std_per_month=2.0,
        demand_rate_per_month=200.0, lead_time_std_months=0.3,
    )
    assert from_lead > from_demand


def test_policy_preserves_legacy_behaviour_without_lead_time_distribution():
    """Tedarik süresi dağılımı verilmezse eski SS = z·σ_L hesabı korunmalı."""
    policy = eoq.compute_eoq_policy(
        hardware_type="Test",
        annual_expected_failures=24,
        lead_time_expected_failures=2,
        lead_time_failure_std=0.8,
        unit_cost=1000,
        holding_cost_rate=0.2,
        order_cost=300,
        service_level=0.95,
    )
    assert policy.safety_stock == pytest.approx(policy.z_value * 0.8)
    assert policy.safety_stock_from_lead_time == pytest.approx(0.0)


def test_policy_uses_combined_formula_when_distribution_given():
    common = dict(
        hardware_type="Test",
        annual_expected_failures=240,
        lead_time_expected_failures=20,
        lead_time_failure_std=4.0,
        unit_cost=1000,
        holding_cost_rate=0.2,
        order_cost=300,
        service_level=0.95,
    )
    fixed = eoq.compute_eoq_policy(**common)
    variable = eoq.compute_eoq_policy(**common, lead_time_months=1.0, lead_time_std_months=0.4)

    assert variable.safety_stock > fixed.safety_stock
    assert variable.safety_stock_from_lead_time > 0
    assert variable.reorder_point > fixed.reorder_point


def test_min_max_levels_derive_from_rop_and_q():
    policy = eoq.compute_eoq_policy(
        hardware_type="Test",
        annual_expected_failures=100,
        lead_time_expected_failures=8,
        lead_time_failure_std=2.0,
        unit_cost=500,
        holding_cost_rate=0.2,
        order_cost=250,
    )
    assert policy.min_level == pytest.approx(policy.reorder_point)
    assert policy.max_level == pytest.approx(policy.reorder_point + policy.economic_order_quantity)
    assert policy.max_level > policy.min_level


# ---------------------------------------------------------------------------
# ABC + VED
# ---------------------------------------------------------------------------

def _items(*pairs: tuple[str, float, float]) -> list[dict]:
    return [{"code": c, "annual_demand": d, "unit_cost": u} for c, d, u in pairs]


def test_abc_thresholds():
    """Değerin %80'ini oluşturan kalemler A, sonraki %15 B, kalan C olmalı."""
    items = _items(
        ("baskin", 100, 800),   # 80.000
        ("orta", 100, 150),     # 15.000
        ("kucuk", 100, 30),     # 3.000
        ("cok_kucuk", 100, 20),  # 2.000
    )  # toplam 100.000
    results = {r.code: r for r in classify_abc(items)}

    assert results["baskin"].abc_class == AbcClass.A.value
    assert results["orta"].abc_class == AbcClass.B.value
    assert results["kucuk"].abc_class == AbcClass.C.value
    assert results["cok_kucuk"].abc_class == AbcClass.C.value


def test_abc_is_sorted_by_value_descending():
    results = classify_abc(_items(("a", 1, 10), ("b", 1, 100), ("c", 1, 50)))
    assert [r.code for r in results] == ["b", "c", "a"]
    assert [r.rank for r in results] == [1, 2, 3]


def test_abc_cumulative_share_reaches_one():
    results = classify_abc(_items(("a", 2, 100), ("b", 3, 40), ("c", 1, 10)))
    assert results[-1].cumulative_share == pytest.approx(1.0)


def test_single_dominant_item_is_still_class_a():
    """Tek kalem tüm değeri oluşturuyorsa A olmalı; eşiği aşması onu C yapmamalı."""
    results = classify_abc(_items(("tek", 10, 1000)))
    assert results[0].abc_class == AbcClass.A.value


def test_abc_handles_zero_value_items():
    results = classify_abc(_items(("a", 0, 0), ("b", 0, 0)))
    assert all(r.abc_class == AbcClass.C.value for r in results)


def test_abc_rejects_invalid_thresholds():
    with pytest.raises(ValueError, match="Eşikler"):
        classify_abc(_items(("a", 1, 1)), a_threshold=0.9, b_threshold=0.8)


def test_cheap_but_vital_item_gets_top_priority():
    """PPE senaryosu: C sınıfı (ucuz) ama Vital olan kalem sıkı kontrole girmeli."""
    assert combined_priority(AbcClass.C.value, CriticalityClass.VITAL.value) == 1
    assert combined_priority(AbcClass.C.value, CriticalityClass.DESIRABLE.value) == 3
    assert combined_priority(AbcClass.A.value, CriticalityClass.VITAL.value) == 1


def test_class_distribution_sums_to_one():
    results = classify_abc(_items(("a", 10, 100), ("b", 5, 40), ("c", 1, 5)))
    distribution = class_distribution(results)

    assert sum(d["item_count"] for d in distribution.values()) == 3
    assert sum(d["value_share"] for d in distribution.values()) == pytest.approx(1.0, abs=1e-4)


def test_pareto_curve_is_monotone_increasing():
    results = classify_abc(_items(("a", 10, 100), ("b", 5, 40), ("c", 1, 5)))
    shares = [p["cumulative_share"] for p in pareto_curve(results)]
    assert shares == sorted(shares)


# ---------------------------------------------------------------------------
# Newsvendor + FEFO
# ---------------------------------------------------------------------------

def test_critical_ratio():
    assert newsvendor.critical_ratio(60, 40) == pytest.approx(0.6)
    with pytest.raises(ValueError):
        newsvendor.critical_ratio(0, 0)


def test_newsvendor_orders_above_mean_when_shortage_is_costlier():
    result = newsvendor.compute_newsvendor_policy(
        "Gida", expected_demand=100, demand_std=20,
        underage_cost=80, overage_cost=20,
    )
    assert result.critical_ratio == pytest.approx(0.8)
    assert result.optimal_order_quantity > 100


def test_newsvendor_orders_below_mean_when_waste_is_costlier():
    result = newsvendor.compute_newsvendor_policy(
        "Taze", expected_demand=100, demand_std=20,
        underage_cost=20, overage_cost=80,
    )
    assert result.optimal_order_quantity < 100


def test_newsvendor_shortage_decreases_as_service_rises():
    low = newsvendor.compute_newsvendor_policy("x", 100, 25, underage_cost=30, overage_cost=70)
    high = newsvendor.compute_newsvendor_policy("x", 100, 25, underage_cost=90, overage_cost=10)
    assert high.expected_shortage < low.expected_shortage
    assert high.expected_leftover > low.expected_leftover


def test_fefo_issues_earliest_expiring_first():
    batches = [
        newsvendor.Batch(quantity=10, expiry_date=date(2026, 9, 10)),
        newsvendor.Batch(quantity=10, expiry_date=date(2026, 8, 20)),  # daha erken
    ]
    plan = newsvendor.fefo_issue_plan(batches, demand=8, as_of=date(2026, 8, 12), horizon_days=30)

    first_batch, issued = plan.issues[0]
    assert first_batch.expiry_date == date(2026, 8, 20)
    assert issued == 8
    assert plan.unmet_demand == 0


def test_fefo_reports_unmet_demand():
    batches = [newsvendor.Batch(quantity=5, expiry_date=date(2026, 9, 1))]
    plan = newsvendor.fefo_issue_plan(batches, demand=12, as_of=date(2026, 8, 12), horizon_days=30)
    assert plan.unmet_demand == pytest.approx(7)


def test_fefo_counts_already_expired_stock_as_waste():
    batches = [
        newsvendor.Batch(quantity=4, expiry_date=date(2026, 8, 1)),   # geçmiş
        newsvendor.Batch(quantity=10, expiry_date=date(2026, 12, 1)),
    ]
    plan = newsvendor.fefo_issue_plan(batches, demand=3, as_of=date(2026, 8, 12), horizon_days=15)
    assert plan.expiring_unused >= 4
    assert newsvendor.waste_ratio(plan, total_stock=14) > 0


# ---------------------------------------------------------------------------
# Periyodik gözden geçirme ve Min-Max
# ---------------------------------------------------------------------------

def test_periodic_protection_horizon_includes_review_period():
    """P-sistemi R+L boyunca korumasızdır; Q-sisteminden fazla SS gerektirir."""
    result = periodic_review.compute_periodic_policy(
        "Mobilya", demand_rate_per_month=10, demand_std_per_month=3,
        review_period_days=90, lead_time_days=30, service_level=0.95,
    )
    assert result.protection_horizon_months == pytest.approx(4.0)

    q_system_ss = 1.645 * math.sqrt(1.0) * 3
    assert result.safety_stock > q_system_ss


def test_periodic_order_quantity_tops_up_to_level():
    result = periodic_review.compute_periodic_policy(
        "Mobilya", demand_rate_per_month=10, demand_std_per_month=3,
        review_period_days=30, lead_time_days=30,
        current_stock=12, on_order=3,
    )
    assert result.suggested_order_quantity == pytest.approx(
        max(0.0, result.order_up_to_level - 15)
    )


def test_periodic_never_suggests_negative_quantity():
    result = periodic_review.compute_periodic_policy(
        "Mobilya", demand_rate_per_month=10, demand_std_per_month=3,
        review_period_days=30, lead_time_days=30, current_stock=10_000,
    )
    assert result.suggested_order_quantity == 0.0


def test_periodic_rejects_invalid_period():
    with pytest.raises(ValueError, match="gözden geçirme aralığı"):
        periodic_review.compute_periodic_policy(
            "x", demand_rate_per_month=1, demand_std_per_month=1,
            review_period_days=0, lead_time_days=10,
        )


def test_min_max_uses_high_service_level_for_vital_items():
    result = periodic_review.compute_min_max_policy(
        "Baret", demand_rate_per_month=46, demand_std_per_month=11,
        lead_time_days=12, lead_time_std_days=4, service_level=0.99,
    )
    assert result.max_level > result.min_level
    assert result.safety_stock > 0
    # %99 servis seviyesi z ≈ 2.33
    assert result.z_value == pytest.approx(2.326, abs=0.01)


def test_min_max_suggests_order_only_below_min():
    kwargs = dict(
        code="Baret", demand_rate_per_month=46, demand_std_per_month=11,
        lead_time_days=12, lead_time_std_days=4,
    )
    below = periodic_review.compute_min_max_policy(**kwargs, current_stock=1)
    above = periodic_review.compute_min_max_policy(**kwargs, current_stock=10_000)

    assert below.suggested_order_quantity > 0
    assert above.suggested_order_quantity == 0.0


# ---------------------------------------------------------------------------
# MRP-lite
# ---------------------------------------------------------------------------

def _req(code: str, day: int, qty: float) -> mrp_lite.ProjectRequirement:
    return mrp_lite.ProjectRequirement(code, date(2026, 10, day), qty)


def test_mrp_covers_requirement_from_stock_without_ordering():
    result = mrp_lite.plan_requirements(
        "Celik_Boru", [_req("P1", 15, 30)],
        opening_stock=50, lead_time_days=75, as_of=date(2026, 8, 12),
    )
    assert result.planned_orders == []
    assert result.total_net_requirement == 0


def test_mrp_creates_planned_order_offset_by_lead_time():
    result = mrp_lite.plan_requirements(
        "Vana", [_req("P1", 20, 10)],
        opening_stock=0, lead_time_days=90, as_of=date(2026, 8, 12),
    )
    assert len(result.planned_orders) == 1
    order = result.planned_orders[0]
    assert order.quantity == pytest.approx(10)
    assert (order.required_on - order.release_date).days == 90


def test_mrp_flags_late_orders():
    """Sipariş tarihi geçmişte kalıyorsa plan gecikmiştir."""
    result = mrp_lite.plan_requirements(
        "Vana", [_req("P1", 1, 10)],
        opening_stock=0, lead_time_days=120, as_of=date(2026, 8, 12),
    )
    assert result.planned_orders[0].is_late is True
    assert result.late_order_count == 1


def test_mrp_consumes_stock_chronologically():
    result = mrp_lite.plan_requirements(
        "Elektrot", [_req("P1", 5, 60), _req("P2", 25, 60)],
        opening_stock=80, lead_time_days=21, as_of=date(2026, 8, 12),
    )
    # İlk ihtiyaç tamamen stoktan, ikincisi kısmen.
    assert result.planned_orders[0].project_code == "P2"
    assert result.planned_orders[0].quantity == pytest.approx(40)


def test_mrp_respects_safety_stock():
    result = mrp_lite.plan_requirements(
        "Elektrot", [_req("P1", 10, 50)],
        opening_stock=60, lead_time_days=21, as_of=date(2026, 8, 12),
        safety_stock=20,
    )
    # Kullanılabilir stok 60-20=40; 10 adet açık kalır.
    assert result.total_net_requirement == pytest.approx(10)


def test_fallback_forecast_uses_peak_not_mean():
    """Patlamalı seride tampon, ortalamadan değil yüksek dilimden gelmeli."""
    lumpy = [0, 0, 0, 100, 0, 0, 120, 0, 0, 0]
    stats = mrp_lite.fallback_forecast(lumpy, lead_time_months=2.0)

    assert stats["peak_period_demand"] > sum(lumpy) / len(lumpy)
    assert stats["coefficient_of_variation"] > 1.0
    assert stats["zero_period_share"] > 0.5


def test_is_lumpy_distinguishes_demand_patterns():
    assert mrp_lite.is_lumpy([0, 0, 90, 0, 0, 110, 0, 0]) is True
    assert mrp_lite.is_lumpy([10, 11, 9, 10, 10, 11, 9, 10]) is False


def test_fallback_forecast_handles_empty_series():
    stats = mrp_lite.fallback_forecast([], lead_time_months=1.0)
    assert stats["peak_period_demand"] == 0.0
