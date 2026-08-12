"""
API Uç Noktaları (Endpoints)
==============================

Frontend'in konuştuğu tüm rotalar burada tanımlıdır. Rotalar `async def`
olarak yazılmıştır; ancak Weibull/EOQ hesabı CPU-bağımlı (CPU-bound) ve
senkron olduğundan, olay döngüsünü (event loop) bloklamamak için
`anyio.to_thread.run_sync` ile bir çalışan iş parçacığına (worker thread)
devredilir. Bu, çok kullanıcılı bir ortamda tek bir ağır analizin diğer
isteklerin yanıtlanmasını geciktirmesini önler.
"""

from __future__ import annotations

import io

import anyio
import pandas as pd
from fastapi import APIRouter, File, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse

from ..core import io_utils
from ..core.data_generator import HARDWARE_PROFILES, generate_sample_datasets
from ..core.pipeline import run_kds_pipeline
from ..schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    DatasetPreview,
    HardwareProfile,
    HealthResponse,
    SampleDataRequest,
    SampleDataResponse,
    UploadResponse,
)

router = APIRouter(prefix="/api")

PREVIEW_ROW_LIMIT = 10


# ---------------------------------------------------------------------------
# Sağlık ve referans bilgileri
# ---------------------------------------------------------------------------

@router.get("/health", response_model=HealthResponse, tags=["sistem"])
async def health() -> HealthResponse:
    """Frontend'in backend'e ulaşıp ulaşamadığını sınayan hafif uç nokta."""
    from ..config import settings

    return HealthResponse(status="ok", service=settings.app_name, version=settings.version)


@router.get("/hardware-profiles", response_model=list[HardwareProfile], tags=["referans"])
async def hardware_profiles() -> list[HardwareProfile]:
    """Sentetik veri üretiminde kullanılan donanım profillerini döndürür.

    Arayüzde "hangi türler destekleniyor / hangi varsayımlar kullanılıyor"
    bilgisini göstermek için kullanılır.
    """
    return [
        HardwareProfile(
            hardware_type=key,
            display_name=profile["display_name"],
            shape=profile["shape"],
            scale=profile["scale"],
            unit_cost=profile["unit_cost"],
            holding_cost_rate=profile["holding_cost_rate"],
            order_cost=profile["order_cost"],
            lead_time_days=profile["lead_time_days"],
        )
        for key, profile in HARDWARE_PROFILES.items()
    ]


# ---------------------------------------------------------------------------
# Veri girdisi
# ---------------------------------------------------------------------------

def _build_preview(df: pd.DataFrame) -> DatasetPreview:
    return DatasetPreview(
        row_count=int(len(df)),
        columns=[str(c) for c in df.columns],
        preview=io_utils.dataframe_to_records(df, limit=PREVIEW_ROW_LIMIT),
    )


@router.post("/sample-data", response_model=SampleDataResponse, tags=["veri"])
async def sample_data(request: SampleDataRequest) -> SampleDataResponse:
    """Demo amaçlı sentetik arıza geçmişi + filo envanteri üretir.

    Kullanıcının kendi verisi olmadan sistemi denemesini sağlar (Streamlit
    sürümündeki "Örnek sentetik veriyi kullan" seçeneğinin karşılığı).
    """
    failure_df, fleet_df = await anyio.to_thread.run_sync(
        generate_sample_datasets, request.n_samples_per_type, request.seed
    )
    return SampleDataResponse(
        failure_history=failure_df.to_dict(orient="records"),
        fleet_inventory=fleet_df.to_dict(orient="records"),
        failure_history_preview=_build_preview(failure_df),
        fleet_inventory_preview=_build_preview(fleet_df),
    )


@router.post("/upload/{dataset}", response_model=UploadResponse, tags=["veri"])
async def upload_dataset(
    dataset: str,
    file: UploadFile = File(..., description="CSV veya XLSX dosyası"),
) -> UploadResponse:
    """Kullanıcının yüklediği CSV/XLSX dosyasını okur, doğrular ve döndürür.

    Analiz burada YAPILMAZ; dosya doğrulanıp normalize edilmiş kayıtlar
    frontend'e geri verilir. Böylece kullanıcı önce veriyi önizleyip
    parametreleri ayarlar, sonra /api/analyze'ı tetikler.
    """
    if dataset not in ("failure_history", "fleet_inventory"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                f"Bilinmeyen veri seti: '{dataset}'. "
                "'failure_history' veya 'fleet_inventory' olmalı."
            ),
        )

    content = await file.read()

    def _parse() -> pd.DataFrame:
        raw = io_utils.read_tabular_file(file.filename or "", content)
        if dataset == "failure_history":
            return io_utils.validate_failure_history(raw)
        return io_utils.validate_fleet_inventory(raw)

    try:
        df = await anyio.to_thread.run_sync(_parse)
    except io_utils.DataValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    return UploadResponse(
        dataset=dataset,  # type: ignore[arg-type]
        filename=file.filename or "yuklenen_dosya",
        row_count=int(len(df)),
        columns=[str(c) for c in df.columns],
        preview=io_utils.dataframe_to_records(df, limit=PREVIEW_ROW_LIMIT),
        records=io_utils.dataframe_to_records(df),
        dropped_rows=int(df.attrs.get("dropped_rows", 0)),
    )


# ---------------------------------------------------------------------------
# Hesaplama
# ---------------------------------------------------------------------------

def _run_analysis(request: AnalyzeRequest):
    """Senkron hesaplama gövdesi (worker thread içinde çalıştırılır)."""
    failure_df = pd.DataFrame([r.model_dump() for r in request.failure_history])
    fleet_df = pd.DataFrame([r.model_dump() for r in request.fleet_inventory])
    return run_kds_pipeline(
        failure_history=failure_df,
        fleet_inventory=fleet_df,
        annual_horizon_months=request.parameters.annual_horizon_months,
        service_level=request.parameters.service_level,
        hazard_curve_max_age=request.parameters.hazard_curve_max_age_months,
    )


@router.post("/analyze", response_model=AnalyzeResponse, tags=["hesaplama"])
async def analyze(request: AnalyzeRequest) -> AnalyzeResponse:
    """Weibull + EOQ zincirini çalıştırıp tüm dashboard verisini döndürür.

    Aşama 1: her donanım türü için Weibull(k, λ) MLE ile kestirilir, filo yaş
    kohortlarının koşullu arıza olasılıkları toplanarak beklenen arıza sayısı
    ve varyansı bulunur.
    Aşama 2: bu talep tahmini EOQ / Güvenlik Stoku / ROP hesabına beslenir.
    """
    try:
        output = await anyio.to_thread.run_sync(_run_analysis, request)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    return AnalyzeResponse(
        parameters=request.parameters,
        weibull_params=output.weibull_params,
        results=output.results,
        kpi=output.kpi,
        hazard_curves=output.hazard_curves,
        eoq_curves=output.eoq_curves,
        cohort_detail=output.cohort_detail,
        warnings=[{"hardware_type": w.hardware_type, "message": w.message} for w in output.warnings],
    )


@router.post("/analyze/export.csv", tags=["hesaplama"])
async def export_csv(
    request: AnalyzeRequest,
    dataset: str = Query(
        "results",
        pattern="^(results|cohort_detail)$",
        description="İndirilecek tablo: 'results' veya 'cohort_detail'",
    ),
) -> StreamingResponse:
    """Karar destek tablosunu CSV olarak indirilebilir biçimde döndürür.

    Excel'in Türkçe yerel ayarında UTF-8 karakterleri doğru göstermesi için
    BOM'lu UTF-8 (utf-8-sig) kullanılır.
    """
    try:
        output = await anyio.to_thread.run_sync(_run_analysis, request)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    rows = output.results if dataset == "results" else output.cohort_detail
    buffer = io.StringIO()
    pd.DataFrame(rows).to_csv(buffer, index=False)

    filename = "kds_sonuclari.csv" if dataset == "results" else "kds_kohort_detay.csv"
    return StreamingResponse(
        iter([buffer.getvalue().encode("utf-8-sig")]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
