"""
Hesaplama motoru testleri (Aşama 1 + Aşama 2)
==============================================

Streamlit sürümündeki test paketinin web mimarisine taşınmış ve genişletilmiş
hali. Bu testler FastAPI'ye dokunmaz; yalnızca saf hesaplama katmanını
(app/core) doğrular.

Çalıştırmak için (backend/ klasöründen):
    pytest -q
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.core import eoq, weibull
from app.core.data_generator import (
    HARDWARE_PROFILES,
    generate_failure_history,
    generate_fleet_inventory,
)
from app.core.pipeline import run_kds_pipeline


@pytest.fixture(scope="module")
def sample_data() -> tuple[pd.DataFrame, pd.DataFrame]:
    return generate_failure_history(n_samples_per_type=300, seed=1), generate_fleet_inventory(seed=2)


# ---------------------------------------------------------------------------
# Aşama 1 - Weibull
# ---------------------------------------------------------------------------

def test_weibull_fit_recovers_true_parameters(sample_data):
    failure_history, _ = sample_data
    params = weibull.fit_weibull_by_group(failure_history)

    for _, row in params.iterrows():
        profile = HARDWARE_PROFILES[row["hardware_type"]]
        # 300 örnekle MLE tahmini gerçek parametreye %25 tolerans içinde olmalı.
        assert abs(row["weibull_shape_k"] - profile["shape"]) / profile["shape"] < 0.25
        assert abs(row["weibull_scale_lambda"] - profile["scale"]) / profile["scale"] < 0.25


def test_fit_rejects_insufficient_observations():
    tiny = pd.DataFrame(
        {"hardware_type": ["X"] * 3, "time_to_failure_months": [10.0, 20.0, 30.0]}
    )
    with pytest.raises(ValueError, match="Hiçbir donanım türü"):
        weibull.fit_weibull_by_group(tiny)


def test_conditional_probability_stays_within_bounds():
    p = weibull.conditional_failure_probability(
        np.array([0, 10, 50, 500]), horizon=12, shape=2.0, scale=40
    )
    assert np.all((p >= 0.0) & (p <= 1.0))


def test_conditional_probability_increases_with_age_when_shape_gt_one():
    # k > 1 (aşınma tipi): yaşlı cihazın koşullu arıza olasılığı daha yüksek olmalı.
    young = weibull.conditional_failure_probability(5.0, horizon=12, shape=2.5, scale=40)
    old = weibull.conditional_failure_probability(80.0, horizon=12, shape=2.5, scale=40)
    assert float(old) > float(young)


def test_exponential_case_is_memoryless():
    # k = 1 -> üstel dağılım -> koşullu olasılık yaştan bağımsız olmalı.
    a = weibull.conditional_failure_probability(5.0, horizon=12, shape=1.0, scale=40)
    b = weibull.conditional_failure_probability(80.0, horizon=12, shape=1.0, scale=40)
    assert float(a) == pytest.approx(float(b), abs=1e-9)


def test_hazard_rate_is_monotone_increasing_for_wear_out():
    ages = np.linspace(1, 120, 50)
    h = weibull.hazard_rate(ages, shape=2.5, scale=40)
    assert np.all(np.diff(h) > 0)


def test_expected_failures_matches_manual_cohort_sum():
    fleet = pd.DataFrame({"device_age_months": [10, 40], "quantity": [100, 50]})
    result = weibull.expected_failures_over_horizon(fleet, shape=2.0, scale=40, horizon=6)

    p = weibull.conditional_failure_probability(
        fleet["device_age_months"].to_numpy(), 6, 2.0, 40
    )
    manual = float((fleet["quantity"].to_numpy() * p).sum())
    assert result["expected_failures"] == pytest.approx(manual)
    # Binom toplamı varyansı: sum n_i p_i (1-p_i)
    assert result["variance"] == pytest.approx(float((fleet["quantity"].to_numpy() * p * (1 - p)).sum()))


def test_longer_horizon_yields_more_expected_failures():
    fleet = pd.DataFrame({"device_age_months": [24], "quantity": [100]})
    short = weibull.expected_failures_over_horizon(fleet, 2.0, 40, horizon=1)
    long = weibull.expected_failures_over_horizon(fleet, 2.0, 40, horizon=12)
    assert long["expected_failures"] > short["expected_failures"]


# ---------------------------------------------------------------------------
# Aşama 2 - EOQ
# ---------------------------------------------------------------------------

def test_eoq_is_positive_and_grows_with_demand():
    low = eoq.economic_order_quantity(annual_demand=10, order_cost=500, holding_cost=100)
    high = eoq.economic_order_quantity(annual_demand=100, order_cost=500, holding_cost=100)
    assert low > 0
    assert high > low


def test_eoq_minimizes_total_cost():
    # Q* gerçekten toplam maliyet eğrisinin minimumu mu? Sayısal olarak doğrula.
    d, s, h = 500.0, 800.0, 120.0
    q_star = eoq.economic_order_quantity(d, s, h)

    def total(q: float) -> float:
        return (d / q) * s + (q / 2.0) * h

    assert total(q_star) < total(q_star * 0.7)
    assert total(q_star) < total(q_star * 1.4)


def test_reorder_point_never_below_lead_time_demand():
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
    assert policy.reorder_point >= policy.lead_time_demand
    assert policy.safety_stock >= 0
    assert policy.economic_order_quantity > 0


def test_stock_status_classification():
    kwargs = dict(
        hardware_type="Test",
        annual_expected_failures=24,
        lead_time_expected_failures=10,
        lead_time_failure_std=0.0,  # SS = 0 -> ROP = 10, sınırlar net
        unit_cost=1000,
        holding_cost_rate=0.2,
        order_cost=300,
    )
    assert eoq.compute_eoq_policy(**kwargs, current_stock=8).stock_status is eoq.StockStatus.REORDER
    assert eoq.compute_eoq_policy(**kwargs, current_stock=11).stock_status is eoq.StockStatus.WARNING
    assert eoq.compute_eoq_policy(**kwargs, current_stock=50).stock_status is eoq.StockStatus.OK
    assert eoq.compute_eoq_policy(**kwargs).stock_status is eoq.StockStatus.UNKNOWN


def test_invalid_service_level_is_rejected():
    with pytest.raises(ValueError):
        eoq.z_from_service_level(1.0)
    with pytest.raises(ValueError):
        eoq.z_from_service_level(0.0)


def test_cost_curve_minimum_is_near_q_star():
    d, s, h = 500.0, 800.0, 120.0
    q_star = eoq.economic_order_quantity(d, s, h)
    points = eoq.cost_curve_points(d, s, h, q_star, n_points=400)

    cheapest = min(points, key=lambda p: p["total_cost"])
    assert cheapest["order_quantity"] == pytest.approx(q_star, rel=0.05)


# ---------------------------------------------------------------------------
# Uçtan uca pipeline
# ---------------------------------------------------------------------------

def test_pipeline_runs_end_to_end(sample_data):
    failure_history, fleet_inventory = sample_data
    output = run_kds_pipeline(failure_history, fleet_inventory)

    assert output.results
    assert {r["hardware_type"] for r in output.results} == set(HARDWARE_PROFILES)
    assert all(r["economic_order_quantity"] >= 0 for r in output.results)
    assert all(r["reorder_point"] >= 0 for r in output.results)
    assert all(r["safety_stock"] >= 0 for r in output.results)
    assert not output.warnings


def test_pipeline_produces_chart_series(sample_data):
    failure_history, fleet_inventory = sample_data
    output = run_kds_pipeline(failure_history, fleet_inventory)

    assert len(output.hazard_curves) == len(output.results)
    assert len(output.eoq_curves) == len(output.results)
    for curve in output.hazard_curves:
        assert len(curve["points"]) > 10
        assert {"age_months", "hazard_rate", "reliability"} <= set(curve["points"][0])
    for curve in output.eoq_curves:
        assert len(curve["points"]) > 10


def test_kpi_totals_match_row_sums(sample_data):
    failure_history, fleet_inventory = sample_data
    output = run_kds_pipeline(failure_history, fleet_inventory)

    assert output.kpi["total_expected_failures_annual"] == pytest.approx(
        sum(r["expected_failures_annual"] for r in output.results), abs=0.1
    )
    assert output.kpi["reorder_triggered_count"] == sum(
        1 for r in output.results if r["stock_status"] == "REORDER"
    )


def test_higher_service_level_increases_safety_stock(sample_data):
    failure_history, fleet_inventory = sample_data
    low = {r["hardware_type"]: r for r in run_kds_pipeline(failure_history, fleet_inventory, service_level=0.80).results}
    high = {r["hardware_type"]: r for r in run_kds_pipeline(failure_history, fleet_inventory, service_level=0.99).results}

    for hw, row in low.items():
        assert high[hw]["safety_stock"] >= row["safety_stock"]


def test_pipeline_warns_about_unmatched_hardware_types(sample_data):
    failure_history, fleet_inventory = sample_data
    # Filoda olup arıza geçmişinde olmayan bir tür ekle.
    orphan = fleet_inventory.iloc[[0]].copy()
    orphan["hardware_type"] = "Bilinmeyen_Cihaz"
    fleet_with_orphan = pd.concat([fleet_inventory, orphan], ignore_index=True)

    output = run_kds_pipeline(failure_history, fleet_with_orphan)
    messages = " ".join(w.message for w in output.warnings)
    assert "Bilinmeyen" in messages
