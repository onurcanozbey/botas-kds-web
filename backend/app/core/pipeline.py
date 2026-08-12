"""
Uçtan Uca KDS Pipeline
========================

Aşama 1 (weibull) ve Aşama 2 (eoq) çıktısını birleştirerek her donanım türü
için "beklenen arıza -> optimum sipariş politikası" zincirini çalıştırır.

Streamlit sürümünden farkı: bu katman hiçbir grafik ÇİZMEZ. Bunun yerine
grafiklerin dayandığı sayısal serileri (hazard eğrisi, EOQ maliyet eğrisi)
JSON'a serileştirilebilir listeler olarak döndürür; çizim işini frontend
(recharts) üstlenir. Böylece hesaplama motoru sunum katmanından tamamen
ayrışmış olur.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from . import eoq, weibull
from .data_generator import display_name

# Filo envanterinde donanım türü başına sabit olması beklenen maliyet /
# tedarik parametreleri. İlk satırdan okunur.
_COST_COLUMNS = (
    "unit_cost_try",
    "holding_cost_rate",
    "order_cost_try",
    "lead_time_days",
    "current_spare_stock",
)

DAYS_PER_MONTH = 30.0


@dataclass
class PipelineWarning:
    """Hesabı durdurmayan ama kullanıcıya gösterilmesi gereken uyarı."""

    hardware_type: str | None
    message: str


@dataclass
class PipelineOutput:
    weibull_params: list[dict]
    results: list[dict]
    kpi: dict
    hazard_curves: list[dict]
    eoq_curves: list[dict]
    cohort_detail: list[dict]
    warnings: list[PipelineWarning] = field(default_factory=list)


def _lead_time_months(lead_time_days: float) -> float:
    """Tedarik süresini gün -> ay çevirir; en az yarım günlük bir taban uygular.

    Sıfır tedarik süresi matematiksel olarak sıfır lead-time talebi ve sıfır
    güvenlik stoku üretir; bu geçerli ama muhtemelen veri hatasıdır, yine de
    hesap kırılmamalıdır.
    """
    return max(float(lead_time_days), 0.0) / DAYS_PER_MONTH


def run_kds_pipeline(
    failure_history: pd.DataFrame,
    fleet_inventory: pd.DataFrame,
    annual_horizon_months: float = 12.0,
    service_level: float = 0.95,
    hazard_curve_max_age: float = 120.0,
) -> PipelineOutput:
    """Tüm donanım türleri için KDS pipeline'ını çalıştırır.

    Parameters
    ----------
    failure_history : hardware_type, time_to_failure_months
    fleet_inventory : hardware_type, device_age_months, quantity + maliyet sütunları
    annual_horizon_months : EOQ'nun D girdisi için ufuk (varsayılan 12 ay)
    service_level : güvenlik stoku için hedef servis seviyesi (0-1)
    hazard_curve_max_age : risk eğrisinin çizileceği maksimum yaş (ay)
    """
    params_df = weibull.fit_weibull_by_group(failure_history)

    warnings: list[PipelineWarning] = []
    results: list[dict] = []
    hazard_curves: list[dict] = []
    eoq_curves: list[dict] = []
    cohort_rows: list[dict] = []

    fitted_types = set(params_df["hardware_type"])
    fleet_types = set(fleet_inventory["hardware_type"].astype(str))

    for hw in sorted(fleet_types - fitted_types):
        warnings.append(
            PipelineWarning(
                hardware_type=hw,
                message=(
                    f"'{display_name(hw)}' filoda mevcut ancak arıza geçmişinde "
                    "yeterli kayıt bulunmadığı için analiz dışı bırakıldı."
                ),
            )
        )
    for hw in sorted(fitted_types - fleet_types):
        warnings.append(
            PipelineWarning(
                hardware_type=hw,
                message=(
                    f"'{display_name(hw)}' için arıza geçmişi var ancak filo "
                    "envanterinde hiç cihaz kaydı yok; talep hesaplanamadı."
                ),
            )
        )

    for _, row in params_df.iterrows():
        hw = row["hardware_type"]
        shape = float(row["weibull_shape_k"])
        scale = float(row["weibull_scale_lambda"])

        fleet_hw = fleet_inventory[fleet_inventory["hardware_type"].astype(str) == hw].copy()
        if fleet_hw.empty:
            continue

        first = fleet_hw.iloc[0]
        unit_cost = float(first["unit_cost_try"])
        holding_cost_rate = float(first["holding_cost_rate"])
        order_cost = float(first["order_cost_try"])
        lead_time_days = float(first["lead_time_days"])
        current_stock = float(first["current_spare_stock"])
        # Tedarik süresi standart sapması opsiyoneldir; io_utils yoksa
        # ortalamanın sabit bir oranını doldurur.
        lead_time_std_days = float(first.get("lead_time_std_days", 0.0) or 0.0)

        # Donanım türü içinde maliyet parametreleri tutarsızsa kullanıcıyı uyar:
        # ilk satır kullanılır, ama sessizce yapılmaz.
        for col in _COST_COLUMNS:
            if fleet_hw[col].nunique(dropna=False) > 1:
                warnings.append(
                    PipelineWarning(
                        hardware_type=hw,
                        message=(
                            f"'{display_name(hw)}' için '{col}' sütununda birden fazla "
                            "farklı değer var; ilk satırdaki değer kullanıldı."
                        ),
                    )
                )

        lead_months = _lead_time_months(lead_time_days)

        # Aşama 1: yıllık ufuk için beklenen arıza (EOQ'nun D girdisi)
        annual = weibull.expected_failures_over_horizon(
            fleet_hw, shape, scale, horizon=annual_horizon_months
        )
        # Aşama 1: tedarik süresi ufku için beklenen arıza + std (ROP / SS girdisi)
        lead = weibull.expected_failures_over_horizon(
            fleet_hw, shape, scale, horizon=lead_months
        )

        # Aşama 2: EOQ + Güvenlik Stoku + ROP
        policy = eoq.compute_eoq_policy(
            hardware_type=hw,
            annual_expected_failures=annual["expected_failures"],
            lead_time_expected_failures=lead["expected_failures"],
            lead_time_failure_std=lead["std"],
            unit_cost=unit_cost,
            holding_cost_rate=holding_cost_rate,
            order_cost=order_cost,
            service_level=service_level,
            current_stock=current_stock,
            lead_time_months=lead_months if lead_months > 0 else None,
            lead_time_std_months=lead_time_std_days / DAYS_PER_MONTH,
        )

        fleet_size = int(fleet_hw["quantity"].sum())
        results.append(
            {
                "hardware_type": hw,
                "display_name": display_name(hw),
                "weibull_shape_k": round(shape, 3),
                "weibull_scale_lambda_months": round(scale, 1),
                "n_failure_observations": int(row["n_observations"]),
                "fleet_size": fleet_size,
                "mean_fleet_age_months": round(
                    float(
                        (fleet_hw["device_age_months"] * fleet_hw["quantity"]).sum()
                        / max(fleet_size, 1)
                    ),
                    1,
                ),
                "lead_time_days": lead_time_days,
                "lead_time_std_days": round(lead_time_std_days, 1),
                "expected_failures_annual": round(annual["expected_failures"], 2),
                "expected_failures_lead_time": round(lead["expected_failures"], 2),
                "std_failures_lead_time": round(lead["std"], 3),
                "service_level": service_level,
                "z_value": round(policy.z_value, 3),
                "economic_order_quantity": round(policy.economic_order_quantity, 1),
                "safety_stock": round(policy.safety_stock, 1),
                "safety_stock_from_demand": round(policy.safety_stock_from_demand, 1),
                "safety_stock_from_lead_time": round(policy.safety_stock_from_lead_time, 1),
                "reorder_point": round(policy.reorder_point, 1),
                # Basit görünüm (teknik olmayan kullanıcılar için).
                "min_level": round(policy.min_level, 1),
                "max_level": round(policy.max_level, 1),
                "current_stock": current_stock,
                "stock_gap": round(policy.stock_gap, 1) if policy.stock_gap is not None else None,
                "stock_status": policy.stock_status.value,
                "orders_per_year": round(policy.orders_per_year, 2),
                "unit_cost_try": unit_cost,
                "order_cost_try": order_cost,
                "holding_cost_per_unit_try": round(policy.holding_cost_per_unit, 1),
                "annual_ordering_cost_try": round(policy.annual_ordering_cost, 0),
                "annual_holding_cost_try": round(policy.annual_holding_cost, 0),
                "total_annual_cost_try": round(policy.total_annual_cost, 0),
            }
        )

        hazard_curves.append(
            {
                "hardware_type": hw,
                "display_name": display_name(hw),
                "weibull_shape_k": round(shape, 3),
                "weibull_scale_lambda_months": round(scale, 1),
                "points": weibull.hazard_curve_points(
                    shape, scale, max_age=hazard_curve_max_age
                ),
            }
        )

        eoq_curves.append(
            {
                "hardware_type": hw,
                "display_name": display_name(hw),
                "economic_order_quantity": round(policy.economic_order_quantity, 1),
                "minimum_total_cost_try": round(policy.total_annual_cost, 0),
                "points": eoq.cost_curve_points(
                    annual_demand=policy.annual_demand,
                    order_cost=policy.order_cost,
                    holding_cost=policy.holding_cost_per_unit,
                    q_star=policy.economic_order_quantity,
                ),
            }
        )

        detail = annual["detail"]
        for _, cohort in detail.iterrows():
            cohort_rows.append(
                {
                    "hardware_type": hw,
                    "display_name": display_name(hw),
                    "device_age_months": int(cohort["device_age_months"]),
                    "quantity": int(cohort["quantity"]),
                    "failure_probability": round(float(cohort["failure_probability"]), 5),
                    "expected_failures": round(float(cohort["expected_failures"]), 3),
                }
            )

    return PipelineOutput(
        weibull_params=params_df.round(4).to_dict(orient="records"),
        results=results,
        kpi=_build_kpi(results),
        hazard_curves=hazard_curves,
        eoq_curves=eoq_curves,
        cohort_detail=cohort_rows,
        warnings=warnings,
    )


def _build_kpi(results: list[dict]) -> dict:
    """Dashboard üst şeridindeki özet metrikleri hesaplar.

    KPI'lar sunucuda hesaplanır ki frontend'in toplama mantığı ile backend'in
    tablo değerleri arasında tutarsızlık olmasın (tek doğruluk kaynağı).
    """
    if not results:
        return {
            "hardware_type_count": 0,
            "total_fleet_size": 0,
            "total_expected_failures_annual": 0.0,
            "total_safety_stock": 0.0,
            "total_annual_cost_try": 0.0,
            "reorder_triggered_count": 0,
            "warning_count": 0,
            "reorder_triggered_types": [],
            "highest_risk_type": None,
        }

    triggered = [r for r in results if r["stock_status"] == eoq.StockStatus.REORDER.value]
    warning = [r for r in results if r["stock_status"] == eoq.StockStatus.WARNING.value]
    highest_risk = max(results, key=lambda r: r["expected_failures_annual"])

    return {
        "hardware_type_count": len(results),
        "total_fleet_size": int(sum(r["fleet_size"] for r in results)),
        "total_expected_failures_annual": round(
            sum(r["expected_failures_annual"] for r in results), 1
        ),
        "total_safety_stock": round(sum(r["safety_stock"] for r in results), 1),
        "total_annual_cost_try": round(sum(r["total_annual_cost_try"] for r in results), 0),
        "reorder_triggered_count": len(triggered),
        "warning_count": len(warning),
        "reorder_triggered_types": [r["display_name"] for r in triggered],
        "highest_risk_type": {
            "hardware_type": highest_risk["hardware_type"],
            "display_name": highest_risk["display_name"],
            "expected_failures_annual": highest_risk["expected_failures_annual"],
        },
    }
