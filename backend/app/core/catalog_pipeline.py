"""
Katalog Tabanlı KDS Zinciri (çok kategorili)
==============================================

Mevcut `pipeline.py`, tek kategorili CSV sözleşmesi üzerinde çalışır ve
olduğu gibi korunur. Bu modül, veritabanı destekli çok kategorili akışın
zinciridir:

    kalem bağlamı  →  politika yönlendirici  →  ilgili motor  →  ortak çıktı

Her kategori farklı bir matematik kullansa da çıktı TEK bir sözleşmeye
indirgenir (`ItemDecision`). Böylece arayüz, sipariş iş akışı ve KPI
hesabı kalemin hangi motorla hesaplandığını bilmek zorunda kalmaz —
"sipariş önerisi kaç adet, min/max nedir, durum ne?" sorularının cevabı
her zaman aynı yerdedir.

Modül saftır: veritabanı veya web çatısı import etmez. Girdi olarak ORM
nesnesi değil, düz veri taşıyan `ItemContext` alır; repository katmanı bu
dönüşümü yapar.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from . import eoq, mrp_lite, newsvendor, periodic_review
from .abc_classification import classify_abc, class_distribution, combined_priority
from .demand_estimators import DemandEstimate, build_estimator
from .enums import CriticalityClass, InventoryPolicy, StockStatus
from .policy_router import PolicyDecision, resolve_policy

DAYS_PER_MONTH = 30.0


# ---------------------------------------------------------------------------
# Girdi sözleşmesi
# ---------------------------------------------------------------------------

@dataclass
class ItemContext:
    """Tek bir kalem × yerleşke için hesaplamaya gereken her şey."""

    code: str
    display_name: str
    category: str
    unit_cost: float
    holding_cost_rate: float
    order_cost: float
    lead_time_days: float
    lead_time_std_days: float = 0.0

    site_code: str | None = None
    site_name: str | None = None
    subcategory: str | None = None
    demand_model_type: str | None = None
    criticality_class: str = CriticalityClass.ESSENTIAL.value
    shelf_life_days: int | None = None

    #: Kategori parametrelerinden gelen politika ayarları.
    service_level: float = 0.95
    #: Kategorinin veritabanında tanımlı hesaplama motoru. Kategoriler
    #: yönetici tarafından eklenebildiği için karar artık koddaki tablodan
    #: değil kayıttan gelir; bu modül veritabanı tanımadığından değer buraya
    #: veri olarak taşınır.
    policy_override: str | None = None
    review_policy_override: str | None = None
    review_period_days: int | None = None
    annual_horizon_months: float = 12.0
    underage_cost: float | None = None
    overage_cost: float | None = None

    #: Depodaki yedek stok.
    current_stock: float | None = None
    on_order: float = 0.0

    #: Weibull motoru için: yaş kohortları ve kestirilmiş parametreler.
    fleet_cohorts: list[dict] = field(default_factory=list)
    weibull_shape_k: float | None = None
    weibull_scale_lambda: float | None = None

    #: Zaman serisi motoru için: aylık geçmiş tüketim (eskiden yeniye).
    demand_observations: list[float] = field(default_factory=list)

    #: MRP motoru için: bilinen proje ihtiyaçları.
    project_requirements: list[mrp_lite.ProjectRequirement] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Çıktı sözleşmesi
# ---------------------------------------------------------------------------

@dataclass
class ItemDecision:
    """Politikadan bağımsız, ortak karar çıktısı."""

    code: str
    display_name: str
    category: str
    subcategory: str | None
    site_code: str | None
    site_name: str | None

    policy: str
    review_policy: str
    demand_model_type: str
    policy_rationale: str
    policy_overridden_by_criticality: bool

    expected_demand_annual: float
    expected_demand_lead_time: float
    demand_std_lead_time: float

    service_level: float
    z_value: float
    safety_stock: float
    reorder_point: float
    #: Basit görünüm: "şu seviyeye düşünce şu seviyeye kadar doldur".
    min_level: float
    max_level: float
    suggested_order_quantity: float

    current_stock: float | None
    stock_gap: float | None
    stock_status: str

    unit_cost_try: float
    annual_usage_value_try: float
    total_annual_cost_try: float

    criticality_class: str
    abc_class: str | None = None
    priority: int | None = None

    lead_time_days: float = 0.0
    lead_time_std_days: float = 0.0
    shelf_life_days: int | None = None

    #: Politikaya özgü ek alanlar (kritik oran, atık tahmini, gecikmiş
    #: planlı sipariş sayısı gibi). Ortak sözleşmeyi kirletmemek için
    #: ayrı bir sözlükte taşınır.
    extras: dict = field(default_factory=dict)

    warnings: list[str] = field(default_factory=list)


@dataclass
class CatalogAnalysis:
    decisions: list[ItemDecision]
    kpi: dict
    abc_distribution: dict
    abc_curve: list[dict]
    warnings: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Yardımcılar
# ---------------------------------------------------------------------------

def _classify_stock(current_stock: float | None, min_level: float) -> StockStatus:
    """Ortak stok durumu sınıflandırması (tüm politikalar için aynı)."""
    if current_stock is None:
        return StockStatus.UNKNOWN
    if current_stock <= min_level:
        return StockStatus.REORDER
    if current_stock <= min_level * 1.25:
        return StockStatus.WARNING
    return StockStatus.OK


def _build_estimate(context: ItemContext, decision: PolicyDecision) -> tuple[DemandEstimate, DemandEstimate, list[str]]:
    """Yıllık ve tedarik süresi ufku için talep tahminlerini üretir."""
    warnings: list[str] = []
    lead_months = max(context.lead_time_days, 0.0) / DAYS_PER_MONTH

    fleet_df = pd.DataFrame(context.fleet_cohorts) if context.fleet_cohorts else None

    estimator = build_estimator(
        decision.demand_model_type,
        fleet=fleet_df,
        shape=context.weibull_shape_k,
        scale=context.weibull_scale_lambda,
        observations=context.demand_observations or None,
    )

    annual = estimator.estimate(context.annual_horizon_months)
    # Tedarik süresi sıfırsa lead-time talebi de sıfırdır; estimator'a
    # sıfır ufuk vermek yerine doğrudan boş tahmin üretiyoruz.
    if lead_months <= 0:
        lead = DemandEstimate(0.0, 0.0, 0.0, annual.source)
        warnings.append(
            f"'{context.display_name}': tedarik süresi sıfır girilmiş; "
            "güvenlik stoku hesaplanamadı."
        )
    else:
        lead = estimator.estimate(lead_months)

    return annual, lead, warnings


def _monthly_rates(annual: DemandEstimate, horizon_months: float) -> tuple[float, float]:
    """Yıllık tahminden aylık ortalama ve standart sapma türetir."""
    if horizon_months <= 0:
        return 0.0, 0.0
    rate = annual.expected / horizon_months
    # Bağımsız dönemler: varyans ufukla doğrusal, dolayısıyla aylık
    # varyans = toplam varyans / ufuk.
    variance_per_month = annual.variance / horizon_months
    return rate, variance_per_month ** 0.5


# ---------------------------------------------------------------------------
# Politika motorları
# ---------------------------------------------------------------------------

def _run_weibull_eoq(context: ItemContext, annual: DemandEstimate, lead: DemandEstimate) -> dict:
    lead_months = context.lead_time_days / DAYS_PER_MONTH
    policy = eoq.compute_eoq_policy(
        hardware_type=context.code,
        annual_expected_failures=annual.expected,
        lead_time_expected_failures=lead.expected,
        lead_time_failure_std=lead.std,
        unit_cost=context.unit_cost,
        holding_cost_rate=context.holding_cost_rate,
        order_cost=context.order_cost,
        service_level=context.service_level,
        current_stock=context.current_stock,
        lead_time_months=lead_months if lead_months > 0 else None,
        lead_time_std_months=context.lead_time_std_days / DAYS_PER_MONTH,
    )
    shortfall = policy.max_level - (context.current_stock or 0.0)
    return {
        "z_value": policy.z_value,
        "safety_stock": policy.safety_stock,
        "reorder_point": policy.reorder_point,
        "min_level": policy.min_level,
        "max_level": policy.max_level,
        "suggested_order_quantity": max(0.0, policy.economic_order_quantity),
        "total_annual_cost": policy.total_annual_cost,
        "extras": {
            "economic_order_quantity": round(policy.economic_order_quantity, 2),
            "orders_per_year": round(policy.orders_per_year, 2),
            "safety_stock_from_demand": round(policy.safety_stock_from_demand, 2),
            "safety_stock_from_lead_time": round(policy.safety_stock_from_lead_time, 2),
            "annual_ordering_cost_try": round(policy.annual_ordering_cost, 0),
            "annual_holding_cost_try": round(policy.annual_holding_cost, 0),
            "stock_shortfall_to_max": round(max(0.0, shortfall), 2),
        },
    }


def _run_newsvendor(context: ItemContext, annual: DemandEstimate) -> dict:
    period_days = context.review_period_days or 7
    period_months = period_days / DAYS_PER_MONTH
    rate, std_per_month = _monthly_rates(annual, context.annual_horizon_months)

    period_demand = rate * period_months
    period_std = std_per_month * (period_months ** 0.5)

    # Maliyetler verilmemişse birim maliyetten makul bir varsayılan türetilir:
    # stoksuz kalma birim maliyetin 1,5 katı, atık ise birim maliyetin kendisi.
    underage = context.underage_cost if context.underage_cost is not None else context.unit_cost * 1.5
    overage = context.overage_cost if context.overage_cost is not None else context.unit_cost

    result = newsvendor.compute_newsvendor_policy(
        code=context.code,
        expected_demand=period_demand,
        demand_std=period_std,
        underage_cost=underage,
        overage_cost=overage,
        review_period_days=period_days,
    )

    min_level = period_demand
    max_level = result.optimal_order_quantity
    inventory_position = (context.current_stock or 0.0) + context.on_order
    suggested = max(0.0, max_level - inventory_position)

    holding_cost = context.holding_cost_rate * context.unit_cost
    annual_cost = (annual.expected / max(max_level, 1e-9)) * context.order_cost + (
        max_level / 2.0
    ) * holding_cost

    return {
        "z_value": result.z_value,
        "safety_stock": max(0.0, result.optimal_order_quantity - period_demand),
        "reorder_point": min_level,
        "min_level": min_level,
        "max_level": max_level,
        "suggested_order_quantity": suggested,
        "total_annual_cost": annual_cost,
        "extras": {
            "critical_ratio": round(result.critical_ratio, 4),
            "underage_cost_try": round(underage, 2),
            "overage_cost_try": round(overage, 2),
            "expected_leftover": round(result.expected_leftover, 2),
            "expected_shortage": round(result.expected_shortage, 2),
            "review_period_days": period_days,
            "shelf_life_days": context.shelf_life_days,
            # Raf ömrü kısıtı: sipariş miktarı, raf ömrü boyunca
            # tüketilebilecek miktarı aşmamalı.
            "max_shelf_life_quantity": (
                round(rate * (context.shelf_life_days / DAYS_PER_MONTH), 2)
                if context.shelf_life_days
                else None
            ),
        },
    }


def _run_periodic(context: ItemContext, annual: DemandEstimate) -> dict:
    rate, std_per_month = _monthly_rates(annual, context.annual_horizon_months)
    period_days = context.review_period_days or 90

    result = periodic_review.compute_periodic_policy(
        code=context.code,
        demand_rate_per_month=rate,
        demand_std_per_month=std_per_month,
        review_period_days=period_days,
        lead_time_days=context.lead_time_days,
        lead_time_std_days=context.lead_time_std_days,
        service_level=context.service_level,
        current_stock=context.current_stock,
        on_order=context.on_order,
    )

    holding_cost = context.holding_cost_rate * context.unit_cost
    cycle_stock = rate * (period_days / DAYS_PER_MONTH) / 2.0
    annual_cost = (365 / period_days) * context.order_cost + (
        cycle_stock + result.safety_stock
    ) * holding_cost

    return {
        "z_value": result.z_value,
        "safety_stock": result.safety_stock,
        "reorder_point": result.min_level,
        "min_level": result.min_level,
        "max_level": result.max_level,
        "suggested_order_quantity": result.suggested_order_quantity,
        "total_annual_cost": annual_cost,
        "extras": {
            "order_up_to_level": round(result.order_up_to_level, 2),
            "review_period_days": period_days,
            "protection_horizon_months": round(result.protection_horizon_months, 2),
            "reviews_per_year": round(365 / period_days, 1),
        },
    }


def _run_min_max(context: ItemContext, annual: DemandEstimate) -> dict:
    rate, std_per_month = _monthly_rates(annual, context.annual_horizon_months)

    result = periodic_review.compute_min_max_policy(
        code=context.code,
        demand_rate_per_month=rate,
        demand_std_per_month=std_per_month,
        lead_time_days=context.lead_time_days,
        lead_time_std_days=context.lead_time_std_days,
        service_level=context.service_level,
        current_stock=context.current_stock,
    )

    holding_cost = context.holding_cost_rate * context.unit_cost
    average_stock = (result.min_level + result.max_level) / 2.0
    annual_cost = average_stock * holding_cost + (
        annual.expected / max(result.max_level - result.min_level, 1e-9)
    ) * context.order_cost

    return {
        "z_value": result.z_value,
        "safety_stock": result.safety_stock,
        "reorder_point": result.min_level,
        "min_level": result.min_level,
        "max_level": result.max_level,
        "suggested_order_quantity": result.suggested_order_quantity,
        "total_annual_cost": annual_cost,
        "extras": {
            "coverage_months": 1.0,
            "target_service_level": context.service_level,
            "criticality_driven": True,
        },
    }


def _run_mrp(context: ItemContext, annual: DemandEstimate, as_of) -> dict:
    lead_months = context.lead_time_days / DAYS_PER_MONTH
    fallback = mrp_lite.fallback_forecast(context.demand_observations, lead_months)

    if context.project_requirements:
        plan = mrp_lite.plan_requirements(
            code=context.code,
            requirements=context.project_requirements,
            opening_stock=context.current_stock or 0.0,
            lead_time_days=context.lead_time_days,
            as_of=as_of,
        )
        suggested = plan.total_net_requirement
        extras = {
            "planned_order_count": len(plan.planned_orders),
            "late_order_count": plan.late_order_count,
            "total_gross_requirement": round(plan.total_gross_requirement, 2),
            "timeline": plan.timeline,
            "source": "project_plan",
        }
        min_level = fallback["lead_time_buffer"]
        max_level = min_level + suggested
    else:
        # Proje planı yoksa muhafazakâr tampon: patlamalı talepte ortalama
        # yerine yüksek yüzdelik dilim kullanılır.
        min_level = fallback["lead_time_buffer"]
        max_level = min_level + fallback["peak_period_demand"]
        suggested = max(0.0, max_level - (context.current_stock or 0.0)) if (
            context.current_stock or 0.0
        ) <= min_level else 0.0
        extras = {"source": "fallback_forecast"}

    extras.update(
        {
            "peak_period_demand": fallback["peak_period_demand"],
            "coefficient_of_variation": fallback["coefficient_of_variation"],
            "zero_period_share": fallback["zero_period_share"],
            "is_lumpy": fallback["coefficient_of_variation"] > 0.8,
        }
    )

    holding_cost = context.holding_cost_rate * context.unit_cost
    return {
        "z_value": 0.0,  # MRP olasılıksal değil, deterministik plan tabanlı
        "safety_stock": min_level,
        "reorder_point": min_level,
        "min_level": min_level,
        "max_level": max_level,
        "suggested_order_quantity": suggested,
        "total_annual_cost": ((min_level + max_level) / 2.0) * holding_cost,
        "extras": extras,
    }


_ENGINES = {
    InventoryPolicy.WEIBULL_EOQ,
    InventoryPolicy.NEWSVENDOR_FEFO,
    InventoryPolicy.EOQ_PERIODIC,
    InventoryPolicy.MINMAX_CRITICAL,
    InventoryPolicy.MRP_LITE,
}


# ---------------------------------------------------------------------------
# Zincir
# ---------------------------------------------------------------------------

def evaluate_item(context: ItemContext, as_of=None) -> ItemDecision:
    """Tek bir kalemi, kategorisine uygun motorla değerlendirir."""
    from datetime import date

    as_of = as_of or date.today()

    decision = resolve_policy(
        category=context.category,
        demand_model_type=context.demand_model_type,
        criticality_class=context.criticality_class,
        review_policy_override=context.review_policy_override,
        policy_override=context.policy_override,
    )

    annual, lead, warnings = _build_estimate(context, decision)

    if decision.policy is InventoryPolicy.WEIBULL_EOQ:
        outcome = _run_weibull_eoq(context, annual, lead)
    elif decision.policy is InventoryPolicy.NEWSVENDOR_FEFO:
        outcome = _run_newsvendor(context, annual)
    elif decision.policy is InventoryPolicy.EOQ_PERIODIC:
        outcome = _run_periodic(context, annual)
    elif decision.policy is InventoryPolicy.MINMAX_CRITICAL:
        outcome = _run_min_max(context, annual)
    else:
        outcome = _run_mrp(context, annual, as_of)

    status = _classify_stock(context.current_stock, outcome["min_level"])
    stock_gap = (
        None if context.current_stock is None else outcome["min_level"] - context.current_stock
    )

    return ItemDecision(
        code=context.code,
        display_name=context.display_name,
        category=context.category,
        subcategory=context.subcategory,
        site_code=context.site_code,
        site_name=context.site_name,
        policy=decision.policy.value,
        review_policy=decision.review_policy.value,
        demand_model_type=decision.demand_model_type,
        policy_rationale=decision.rationale,
        policy_overridden_by_criticality=decision.overridden_by_criticality,
        expected_demand_annual=round(annual.expected, 2),
        expected_demand_lead_time=round(lead.expected, 2),
        demand_std_lead_time=round(lead.std, 3),
        service_level=context.service_level,
        z_value=round(outcome["z_value"], 3),
        safety_stock=round(outcome["safety_stock"], 1),
        reorder_point=round(outcome["reorder_point"], 1),
        min_level=round(outcome["min_level"], 1),
        max_level=round(outcome["max_level"], 1),
        suggested_order_quantity=round(outcome["suggested_order_quantity"], 1),
        current_stock=context.current_stock,
        stock_gap=round(stock_gap, 1) if stock_gap is not None else None,
        stock_status=status.value,
        unit_cost_try=context.unit_cost,
        annual_usage_value_try=round(annual.expected * context.unit_cost, 2),
        total_annual_cost_try=round(outcome["total_annual_cost"], 0),
        criticality_class=context.criticality_class,
        lead_time_days=context.lead_time_days,
        lead_time_std_days=context.lead_time_std_days,
        shelf_life_days=context.shelf_life_days,
        extras=outcome["extras"],
        warnings=warnings,
    )


def run_catalog_analysis(contexts: list[ItemContext], as_of=None) -> CatalogAnalysis:
    """Tüm kalemleri değerlendirir, ABC sınıflarını atar ve KPI üretir.

    ABC sınıflandırması TÜM kalemler üzerinden yapılır (kalem başına değil),
    çünkü Pareto ancak bir portföy içinde anlamlıdır.
    """
    decisions: list[ItemDecision] = []
    warnings: list[str] = []

    for context in contexts:
        try:
            decision = evaluate_item(context, as_of=as_of)
        except ValueError as exc:
            warnings.append(f"'{context.display_name}': {exc}")
            continue
        decisions.append(decision)
        warnings.extend(decision.warnings)

    # ABC: yıllık kullanım değerine göre.
    abc_results = classify_abc(
        [
            {
                "code": f"{d.code}@{d.site_code or '-'}",
                "annual_demand": d.expected_demand_annual,
                "unit_cost": d.unit_cost_try,
            }
            for d in decisions
        ]
    )
    abc_by_key = {r.code: r for r in abc_results}

    for decision in decisions:
        key = f"{decision.code}@{decision.site_code or '-'}"
        result = abc_by_key.get(key)
        if result:
            decision.abc_class = result.abc_class
            decision.priority = combined_priority(result.abc_class, decision.criticality_class)

    return CatalogAnalysis(
        decisions=decisions,
        kpi=_build_kpi(decisions),
        abc_distribution=class_distribution(abc_results),
        abc_curve=[
            {
                "rank": r.rank,
                "code": r.code,
                "annual_usage_value": r.annual_usage_value,
                "cumulative_share": r.cumulative_share,
                "abc_class": r.abc_class,
            }
            for r in abc_results
        ],
        warnings=warnings,
    )


def _build_kpi(decisions: list[ItemDecision]) -> dict:
    """Genel Özet kartlarının veri kaynağı — sunucuda hesaplanır."""
    if not decisions:
        return {
            "item_count": 0,
            "site_count": 0,
            "category_count": 0,
            "total_stock_value_try": 0.0,
            "total_annual_cost_try": 0.0,
            "total_expected_demand_annual": 0.0,
            "reorder_triggered_count": 0,
            "warning_count": 0,
            "vital_at_risk_count": 0,
            "reorder_triggered_items": [],
        }

    triggered = [d for d in decisions if d.stock_status == StockStatus.REORDER.value]
    warning = [d for d in decisions if d.stock_status == StockStatus.WARNING.value]
    vital_at_risk = [
        d for d in triggered if d.criticality_class == CriticalityClass.VITAL.value
    ]

    return {
        "item_count": len(decisions),
        "site_count": len({d.site_code for d in decisions if d.site_code}),
        "category_count": len({d.category for d in decisions}),
        "total_stock_value_try": round(
            sum((d.current_stock or 0.0) * d.unit_cost_try for d in decisions), 0
        ),
        "total_annual_cost_try": round(sum(d.total_annual_cost_try for d in decisions), 0),
        "total_expected_demand_annual": round(
            sum(d.expected_demand_annual for d in decisions), 1
        ),
        "reorder_triggered_count": len(triggered),
        "warning_count": len(warning),
        # Hayati kalemlerde stok açığı ayrı izlenir: bunlar ABC'de C sınıfı
        # olsalar bile en yüksek önceliklidir.
        "vital_at_risk_count": len(vital_at_risk),
        "reorder_triggered_items": [
            {
                "code": d.code,
                "display_name": d.display_name,
                "site_code": d.site_code,
                "suggested_order_quantity": d.suggested_order_quantity,
                "criticality_class": d.criticality_class,
            }
            for d in sorted(triggered, key=lambda x: (x.priority or 9, -(x.stock_gap or 0)))
        ],
    }
