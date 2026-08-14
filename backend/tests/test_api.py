"""
API uç noktası testleri (FastAPI TestClient)
==============================================

Frontend'in bağlı olduğu sözleşmeyi (endpoint yolları, durum kodları, yanıt
alanları) doğrular. Böylece backend'de yapılan bir değişiklik arayüzü sessizce
bozarsa test aşamasında yakalanır.
"""

from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient

from app.core.data_generator import generate_sample_datasets
from app.main import app


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture(scope="module")
def analyze_payload() -> dict:
    failure_df, fleet_df = generate_sample_datasets(n_samples_per_type=120, seed=5)
    return {
        "failure_history": failure_df.to_dict(orient="records"),
        "fleet_inventory": fleet_df.to_dict(orient="records"),
        "parameters": {"service_level": 0.95, "annual_horizon_months": 12},
    }


# ---------------------------------------------------------------------------
# Sistem / referans
# ---------------------------------------------------------------------------

def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_hardware_profiles(client):
    response = client.get("/api/hardware-profiles")
    assert response.status_code == 200
    profiles = response.json()
    assert len(profiles) == 6
    assert {"hardware_type", "display_name", "shape", "scale"} <= set(profiles[0])


# ---------------------------------------------------------------------------
# Veri girdisi
# ---------------------------------------------------------------------------

def test_sample_data_generation(client):
    response = client.post("/api/sample-data", json={"n_samples_per_type": 60, "seed": 3})
    assert response.status_code == 200

    body = response.json()
    assert len(body["failure_history"]) == 6 * 60
    assert body["fleet_inventory"]
    assert body["failure_history_preview"]["row_count"] == 6 * 60
    assert len(body["failure_history_preview"]["preview"]) == 10


def test_sample_data_rejects_out_of_range_sample_size(client):
    response = client.post("/api/sample-data", json={"n_samples_per_type": 5})
    assert response.status_code == 422


def test_upload_valid_failure_history_csv(client):
    csv = "hardware_type,time_to_failure_months\n" + "\n".join(
        f"Sunucu_HDD,{v}" for v in [12.5, 20.1, 33.4, 41.0, 8.2, 55.9]
    )
    response = client.post(
        "/api/upload/failure_history",
        files={"file": ("gecmis.csv", csv.encode("utf-8"), "text/csv")},
    )
    assert response.status_code == 200

    body = response.json()
    assert body["dataset"] == "failure_history"
    assert body["row_count"] == 6
    assert body["columns"] == ["hardware_type", "time_to_failure_months"]


def test_upload_rejects_missing_columns(client):
    csv = "device,months\nA,10\n"
    response = client.post(
        "/api/upload/failure_history",
        files={"file": ("hatali.csv", csv.encode("utf-8"), "text/csv")},
    )
    assert response.status_code == 422
    assert "eksik sütun" in response.json()["detail"].lower()


def test_upload_rejects_unknown_dataset_name(client):
    response = client.post(
        "/api/upload/baska_bir_sey",
        files={"file": ("x.csv", b"a,b\n1,2\n", "text/csv")},
    )
    assert response.status_code == 404


def test_upload_rejects_unsupported_extension(client):
    response = client.post(
        "/api/upload/fleet_inventory",
        files={"file": ("rapor.pdf", b"%PDF-1.4", "application/pdf")},
    )
    assert response.status_code == 422


def test_upload_accepts_semicolon_separated_csv(client):
    # Türkçe Excel çıktıları genelde ';' ayracı kullanır.
    csv = "hardware_type;time_to_failure_months\n" + "\n".join(
        f"UPS_Batarya;{v}" for v in [10, 15, 22, 30, 18, 27]
    )
    response = client.post(
        "/api/upload/failure_history",
        files={"file": ("excel_ciktisi.csv", csv.encode("utf-8"), "text/csv")},
    )
    assert response.status_code == 200
    assert response.json()["row_count"] == 6


def _xlsx_bytes(frame) -> bytes:
    """DataFrame'i bellekte .xlsx'e çevirir."""
    import io

    buffer = io.BytesIO()
    frame.to_excel(buffer, index=False)
    return buffer.getvalue()


def test_upload_accepts_xlsx_failure_history(client):
    """Excel yolu CSV'den ayrı bir okuyucu kullanır; ayrıca denenmeli."""
    import pandas as pd

    frame = pd.DataFrame(
        {
            "hardware_type": ["Klima_Kompresoru"] * 6,
            "time_to_failure_months": [31.2, 44.8, 58.1, 22.6, 67.3, 39.9],
        }
    )
    response = client.post(
        "/api/upload/failure_history",
        files={
            "file": (
                "ariza.xlsx",
                _xlsx_bytes(frame),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["row_count"] == 6


def test_upload_accepts_xlsx_fleet_with_optional_column(client):
    """`lead_time_std_days` opsiyoneldir ama verildiğinde korunmalı.

    Sütun düşerse güvenlik stoku yalnızca talep belirsizliğinden hesaplanır
    ve tedarikçi değişkenliği sessizce yok sayılır.
    """
    import pandas as pd

    frame = pd.DataFrame(
        {
            "hardware_type": ["Jenerator_Aku", "Jenerator_Aku"],
            "device_age_months": [8, 26],
            "quantity": [40, 35],
            "unit_cost_try": [7400.0, 7400.0],
            "holding_cost_rate": [0.24, 0.24],
            "order_cost_try": [1400.0, 1400.0],
            "lead_time_days": [18.0, 18.0],
            "current_spare_stock": [4, 4],
            "lead_time_std_days": [5.0, 5.0],
        }
    )
    response = client.post(
        "/api/upload/fleet_inventory",
        files={
            "file": (
                "filo.xlsx",
                _xlsx_bytes(frame),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert response.status_code == 200, response.text

    body = response.json()
    assert body["row_count"] == 2
    assert "lead_time_std_days" in body["columns"]
    assert body["records"][0]["lead_time_std_days"] == 5.0


def test_upload_requires_multipart_body(client):
    """Gövde multipart değilse sunucu dosyayı göremez.

    Bu, arayüzde gerçekten yaşanmış bir hatanın regresyon testidir: axios
    örneğine sabit `Content-Type: application/json` verildiği için FormData
    gövdesi de JSON olarak etiketleniyor, multipart sınır değeri (boundary)
    hiç yazılmıyor ve her yükleme 422 ile düşüyordu.
    """
    response = client.post(
        "/api/upload/failure_history",
        content=b'{"file": "veri"}',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# Hesaplama
# ---------------------------------------------------------------------------

def test_analyze_returns_full_dashboard_payload(client, analyze_payload):
    response = client.post("/api/analyze", json=analyze_payload)
    assert response.status_code == 200

    body = response.json()
    assert set(body) == {
        "parameters",
        "weibull_params",
        "results",
        "kpi",
        "hazard_curves",
        "eoq_curves",
        "cohort_detail",
        "warnings",
    }
    assert len(body["results"]) == 6
    assert body["kpi"]["hardware_type_count"] == 6
    assert body["kpi"]["highest_risk_type"]["display_name"]

    row = body["results"][0]
    assert row["stock_status"] in {"REORDER", "WARNING", "OK", "UNKNOWN"}
    assert row["reorder_point"] >= 0


def test_analyze_rejects_invalid_service_level(client, analyze_payload):
    payload = {**analyze_payload, "parameters": {"service_level": 1.5}}
    response = client.post("/api/analyze", json=payload)
    assert response.status_code == 422


def test_analyze_rejects_insufficient_history(client, analyze_payload):
    payload = {
        "failure_history": [
            {"hardware_type": "Sunucu_HDD", "time_to_failure_months": 12.0}
        ],
        "fleet_inventory": analyze_payload["fleet_inventory"],
    }
    response = client.post("/api/analyze", json=payload)
    assert response.status_code == 422


def test_analyze_rejects_empty_body(client):
    response = client.post("/api/analyze", json={"failure_history": [], "fleet_inventory": []})
    assert response.status_code == 422


def test_service_level_changes_safety_stock_through_api(client, analyze_payload):
    def safety_stock_total(level: float) -> float:
        payload = {**analyze_payload, "parameters": {"service_level": level}}
        body = client.post("/api/analyze", json=payload).json()
        return body["kpi"]["total_safety_stock"]

    assert safety_stock_total(0.99) > safety_stock_total(0.80)


def test_csv_export(client, analyze_payload):
    response = client.post("/api/analyze/export.csv", json=analyze_payload)
    assert response.status_code == 200
    assert "text/csv" in response.headers["content-type"]
    assert "kds_sonuclari.csv" in response.headers["content-disposition"]

    text = response.content.decode("utf-8-sig")
    assert "hardware_type" in text.splitlines()[0]
    assert len(text.strip().splitlines()) == 7  # başlık + 6 donanım türü


def test_csv_export_cohort_detail(client, analyze_payload):
    response = client.post(
        "/api/analyze/export.csv", params={"dataset": "cohort_detail"}, json=analyze_payload
    )
    assert response.status_code == 200
    assert "kds_kohort_detay.csv" in response.headers["content-disposition"]


def test_upload_then_analyze_round_trip(client):
    """Frontend'in gerçek akışı: iki dosya yükle -> dönen kayıtlarla analiz et."""
    failure_df, fleet_df = generate_sample_datasets(n_samples_per_type=60, seed=11)

    def upload(dataset: str, df) -> list[dict]:
        buffer = io.StringIO()
        df.to_csv(buffer, index=False)
        response = client.post(
            f"/api/upload/{dataset}",
            files={"file": (f"{dataset}.csv", buffer.getvalue().encode("utf-8"), "text/csv")},
        )
        assert response.status_code == 200, response.text
        return response.json()["records"]

    payload = {
        "failure_history": upload("failure_history", failure_df),
        "fleet_inventory": upload("fleet_inventory", fleet_df),
        "parameters": {"service_level": 0.90, "annual_horizon_months": 12},
    }
    response = client.post("/api/analyze", json=payload)
    assert response.status_code == 200
    assert len(response.json()["results"]) == 6
