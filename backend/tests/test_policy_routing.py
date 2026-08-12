"""
Faz 2 — Politika yönlendirme ve katalog zinciri testleri
==========================================================

Kategoriye göre doğru motorun seçilmesi, ortak çıktı sözleşmesi ve
mevcut CSV akışının geriye uyumluluğu.
"""

from __future__ import annotations

from datetime import date

import pytest

from app.core import policy_router
from app.core.catalog_pipeline import ItemContext, evaluate_item, run_catalog_analysis
from app.core.enums import (
    Category,
    CriticalityClass,
    DemandModelType,
    InventoryPolicy,
    ReviewPolicy,
    StockStatus,
)


# ---------------------------------------------------------------------------
# Politika yönlendirici
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("category", "expected"),
    [
        (Category.IT_DONANIM.value, InventoryPolicy.WEIBULL_EOQ),
        (Category.PC_PARCALARI.value, InventoryPolicy.WEIBULL_EOQ),
        (Category.ELEKTRONIK.value, InventoryPolicy.WEIBULL_EOQ),
        (Category.GIDA.value, InventoryPolicy.NEWSVENDOR_FEFO),
        (Category.MOBILYA.value, InventoryPolicy.EOQ_PERIODIC),
        (Category.PPE.value, InventoryPolicy.MINMAX_CRITICAL),
        (Category.INSAAT_MALZEMELERI.value, InventoryPolicy.MRP_LITE),
    ],
)
def test_category_selects_expected_engine(category, expected):
    decision = policy_router.resolve_policy(category, criticality_class=CriticalityClass.ESSENTIAL.value)
    assert decision.policy is expected


def test_vital_item_is_upgraded_to_min_max():
    """Hayati bir IT kalemi, maliyet optimizasyonundan bulunabilirliğe geçmeli."""
    decision = policy_router.resolve_policy(
        Category.IT_DONANIM.value, criticality_class=CriticalityClass.VITAL.value
    )
    assert decision.policy is InventoryPolicy.MINMAX_CRITICAL
    assert decision.overridden_by_criticality is True


def test_vital_does_not_override_perishable_or_project_policies():
    """Gıdada kısıt maliyet değil raf ömrü; inşaatta proje takvimi.

    Bu kategorilerde 'hayati' etiketi motoru değiştirmemeli.
    """
    food = policy_router.resolve_policy(
        Category.GIDA.value, criticality_class=CriticalityClass.VITAL.value
    )
    assert food.policy is InventoryPolicy.NEWSVENDOR_FEFO
    assert food.overridden_by_criticality is False

    construction = policy_router.resolve_policy(
        Category.INSAAT_MALZEMELERI.value, criticality_class=CriticalityClass.VITAL.value
    )
    assert construction.policy is InventoryPolicy.MRP_LITE


def test_review_policy_override_wins():
    decision = policy_router.resolve_policy(
        Category.IT_DONANIM.value,
        criticality_class=CriticalityClass.ESSENTIAL.value,
        review_policy_override=ReviewPolicy.PERIODIC.value,
    )
    assert decision.review_policy is ReviewPolicy.PERIODIC


def test_unknown_category_falls_back_gracefully():
    """Yeni bir kategori eklendiğinde sistem çökmemeli."""
    decision = policy_router.resolve_policy("Tanimsiz_Kategori")
    assert decision.policy is InventoryPolicy.WEIBULL_EOQ
    assert decision.rationale


def test_default_demand_model_per_category():
    assert (
        policy_router.default_demand_model(Category.IT_DONANIM.value)
        == DemandModelType.WEIBULL_RELIABILITY.value
    )
    assert (
        policy_router.default_demand_model(Category.INSAAT_MALZEMELERI.value)
        == DemandModelType.TIME_SERIES_WMA.value
    )
    assert (
        policy_router.default_demand_model(Category.MOBILYA.value)
        == DemandModelType.TIME_SERIES_MA.value
    )


def test_every_policy_has_a_rationale():
    """Arayüz her politika için 'neden böyle hesaplandı?' açıklaması gösterir."""
    for policy in InventoryPolicy:
        assert policy_router.POLICY_RATIONALE[policy].strip()


# ---------------------------------------------------------------------------
# Katalog zinciri — ortak çıktı sözleşmesi
# ---------------------------------------------------------------------------

def _weibull_item(**overrides) -> ItemContext:
    base = dict(
        code="Sunucu_HDD",
        display_name="Sunucu HDD",
        category=Category.IT_DONANIM.value,
        unit_cost=6500,
        holding_cost_rate=0.22,
        order_cost=1200,
        lead_time_days=21,
        lead_time_std_days=5,
        criticality_class=CriticalityClass.ESSENTIAL.value,
        current_stock=8,
        fleet_cohorts=[
            {"device_age_months": 6, "quantity": 40},
            {"device_age_months": 24, "quantity": 35},
            {"device_age_months": 48, "quantity": 20},
        ],
        weibull_shape_k=2.0,
        weibull_scale_lambda=42.0,
    )
    base.update(overrides)
    return ItemContext(**base)


def _consumable_item(category: str, **overrides) -> ItemContext:
    base = dict(
        code="Test_Kalem",
        display_name="Test Kalemi",
        category=category,
        unit_cost=300,
        holding_cost_rate=0.2,
        order_cost=400,
        lead_time_days=14,
        lead_time_std_days=4,
        criticality_class=CriticalityClass.ESSENTIAL.value,
        current_stock=50,
        demand_observations=[100, 110, 95, 105, 100, 98, 102, 99],
    )
    base.update(overrides)
    return ItemContext(**base)


def test_weibull_item_produces_common_contract():
    decision = evaluate_item(_weibull_item())

    assert decision.policy == InventoryPolicy.WEIBULL_EOQ.value
    assert decision.demand_model_type == DemandModelType.WEIBULL_RELIABILITY.value
    assert decision.expected_demand_annual > 0
    assert decision.max_level > decision.min_level
    assert decision.stock_status in {s.value for s in StockStatus}
    # Politikaya özgü alanlar extras'ta.
    assert "economic_order_quantity" in decision.extras


def test_food_item_uses_newsvendor_and_reports_critical_ratio():
    item = _consumable_item(
        Category.GIDA.value,
        shelf_life_days=7,
        review_period_days=7,
        underage_cost=480,
        overage_cost=270,
    )
    decision = evaluate_item(item)

    assert decision.policy == InventoryPolicy.NEWSVENDOR_FEFO.value
    assert 0 < decision.extras["critical_ratio"] < 1
    # Stoksuz kalma maliyeti daha yüksek → kritik oran 0,5 üstü.
    assert decision.extras["critical_ratio"] > 0.5
    assert decision.extras["max_shelf_life_quantity"] is not None


def test_furniture_uses_periodic_review():
    item = _consumable_item(
        Category.MOBILYA.value,
        criticality_class=CriticalityClass.DESIRABLE.value,
        review_period_days=90,
        lead_time_days=45,
    )
    decision = evaluate_item(item)

    assert decision.policy == InventoryPolicy.EOQ_PERIODIC.value
    assert decision.review_policy == ReviewPolicy.PERIODIC.value
    assert decision.extras["order_up_to_level"] > 0
    assert decision.extras["protection_horizon_months"] > 1.0


def test_ppe_uses_min_max_with_high_service_level():
    item = _consumable_item(
        Category.PPE.value,
        criticality_class=CriticalityClass.VITAL.value,
        service_level=0.99,
    )
    decision = evaluate_item(item)

    assert decision.policy == InventoryPolicy.MINMAX_CRITICAL.value
    assert decision.z_value == pytest.approx(2.326, abs=0.01)
    assert decision.extras["criticality_driven"] is True


def test_construction_uses_mrp_and_flags_lumpiness():
    lumpy = [0, 0, 0, 180, 0, 0, 210, 0, 0, 0, 160, 0]
    item = _consumable_item(
        Category.INSAAT_MALZEMELERI.value,
        lead_time_days=75,
        lead_time_std_days=25,
        demand_observations=lumpy,
        current_stock=20,
    )
    decision = evaluate_item(item)

    assert decision.policy == InventoryPolicy.MRP_LITE.value
    assert decision.extras["is_lumpy"] is True
    assert decision.extras["source"] == "fallback_forecast"


def test_mrp_uses_project_plan_when_available():
    from app.core.mrp_lite import ProjectRequirement

    item = _consumable_item(
        Category.INSAAT_MALZEMELERI.value,
        lead_time_days=75,
        current_stock=0,
        project_requirements=[ProjectRequirement("PRJ-1", date(2026, 12, 1), 40)],
    )
    decision = evaluate_item(item, as_of=date(2026, 8, 12))

    assert decision.extras["source"] == "project_plan"
    assert decision.extras["planned_order_count"] == 1
    assert decision.suggested_order_quantity == pytest.approx(40)


def test_zero_lead_time_produces_warning_not_crash():
    decision = evaluate_item(_weibull_item(lead_time_days=0, lead_time_std_days=0))
    assert decision.warnings
    assert "tedarik süresi sıfır" in decision.warnings[0].lower()


def test_low_stock_triggers_reorder_status():
    decision = evaluate_item(_weibull_item(current_stock=0))
    assert decision.stock_status == StockStatus.REORDER.value
    assert decision.stock_gap > 0


def test_high_stock_is_ok():
    decision = evaluate_item(_weibull_item(current_stock=100_000))
    assert decision.stock_status == StockStatus.OK.value


# ---------------------------------------------------------------------------
# Portföy analizi
# ---------------------------------------------------------------------------

def _portfolio() -> list[ItemContext]:
    return [
        _weibull_item(site_code="MERKEZ", site_name="Merkez Ofis"),
        _weibull_item(
            code="Ag_Anahtari_Switch", display_name="Ağ Anahtarı", unit_cost=45000,
            site_code="MERKEZ", site_name="Merkez Ofis",
        ),
        _consumable_item(
            Category.PPE.value, code="Baret", display_name="Baret", unit_cost=380,
            criticality_class=CriticalityClass.VITAL.value, service_level=0.99,
            current_stock=0, site_code="ISTASYON", site_name="Boru Hattı İstasyonu",
        ),
        _consumable_item(
            Category.GIDA.value, code="Su", display_name="Damacana Su", unit_cost=85,
            shelf_life_days=180, review_period_days=7,
            site_code="TERMINAL", site_name="Terminal Tesisi",
        ),
    ]


def test_catalog_analysis_assigns_abc_across_portfolio():
    analysis = run_catalog_analysis(_portfolio())

    assert len(analysis.decisions) == 4
    assert all(d.abc_class in {"A", "B", "C"} for d in analysis.decisions)
    assert all(d.priority in {1, 2, 3} for d in analysis.decisions)


def test_cheap_vital_item_gets_top_priority_in_portfolio():
    """Baret ucuzdur (muhtemelen C sınıfı) ama Hayati olduğu için öncelik 1."""
    analysis = run_catalog_analysis(_portfolio())
    baret = next(d for d in analysis.decisions if d.code == "Baret")

    assert baret.criticality_class == CriticalityClass.VITAL.value
    assert baret.priority == 1


def test_kpi_counts_sites_and_categories():
    analysis = run_catalog_analysis(_portfolio())

    assert analysis.kpi["item_count"] == 4
    assert analysis.kpi["site_count"] == 3
    assert analysis.kpi["category_count"] == 3


def test_kpi_tracks_vital_items_at_risk():
    """Stoksuz hayati kalem ayrı sayılmalı — ABC'de C olsa bile en kritik."""
    analysis = run_catalog_analysis(_portfolio())
    assert analysis.kpi["vital_at_risk_count"] >= 1


def test_reorder_list_is_sorted_by_priority():
    analysis = run_catalog_analysis(_portfolio())
    priorities = [
        next(d.priority for d in analysis.decisions if d.code == item["code"])
        for item in analysis.kpi["reorder_triggered_items"]
    ]
    assert priorities == sorted(priorities)


def test_abc_distribution_covers_all_classes():
    analysis = run_catalog_analysis(_portfolio())
    assert set(analysis.abc_distribution) == {"A", "B", "C"}
    assert analysis.abc_curve[0]["rank"] == 1


def test_analysis_survives_broken_item():
    """Bir kalem hesaplanamazsa portföyün tamamı düşmemeli."""
    broken = _consumable_item(Category.MOBILYA.value, demand_observations=[])
    analysis = run_catalog_analysis([_weibull_item(), broken])

    assert len(analysis.decisions) == 1
    assert analysis.warnings


# ---------------------------------------------------------------------------
# Geriye uyumluluk — mevcut CSV akışı
# ---------------------------------------------------------------------------

def test_legacy_pipeline_still_exposes_min_max():
    from app.core.data_generator import generate_sample_datasets
    from app.core.pipeline import run_kds_pipeline

    failure_history, fleet = generate_sample_datasets(n_samples_per_type=80, seed=3)
    output = run_kds_pipeline(failure_history, fleet)

    row = output.results[0]
    assert row["min_level"] == pytest.approx(row["reorder_point"])
    assert row["max_level"] == pytest.approx(
        row["reorder_point"] + row["economic_order_quantity"]
    )
    assert "lead_time_std_days" in row


def test_io_utils_defaults_lead_time_std_when_missing():
    import pandas as pd

    from app.core.io_utils import DEFAULT_LEAD_TIME_CV, validate_fleet_inventory

    frame = pd.DataFrame(
        [
            {
                "hardware_type": "X", "device_age_months": 10, "quantity": 5,
                "unit_cost_try": 100, "holding_cost_rate": 0.2,
                "order_cost_try": 50, "lead_time_days": 20, "current_spare_stock": 3,
            }
        ]
    )
    validated = validate_fleet_inventory(frame)
    assert validated["lead_time_std_days"].iloc[0] == pytest.approx(20 * DEFAULT_LEAD_TIME_CV)


def test_io_utils_respects_provided_lead_time_std():
    import pandas as pd

    from app.core.io_utils import validate_fleet_inventory

    frame = pd.DataFrame(
        [
            {
                "hardware_type": "X", "device_age_months": 10, "quantity": 5,
                "unit_cost_try": 100, "holding_cost_rate": 0.2,
                "order_cost_try": 50, "lead_time_days": 20, "current_spare_stock": 3,
                "lead_time_std_days": 7,
            }
        ]
    )
    validated = validate_fleet_inventory(frame)
    assert validated["lead_time_std_days"].iloc[0] == pytest.approx(7)
