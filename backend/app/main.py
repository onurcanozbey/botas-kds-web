"""
BOTAŞ IT Donanım Güvenilirliği ve Dinamik Stok Optimizasyonu — KDS API
========================================================================

FastAPI uygulama giriş noktası.

Çalıştırmak için (backend/ klasöründen):
    uvicorn app.main:app --reload --port 8000

Etkileşimli API dokümantasyonu:
    http://localhost:8000/docs
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.routes import router
from .config import settings

app = FastAPI(
    title=settings.app_name,
    version=settings.version,
    description=(
        "Weibull güvenilirlik modeli ile dinamik talep tahmini yapan ve bu "
        "tahmini EOQ / Güvenlik Stoku / Yeniden Sipariş Noktası hesabına "
        "besleyen Karar Destek Sistemi hesaplama motoru.\n\n"
        "**Not:** Tüm örnek veriler sentetiktir; gerçek BOTAŞ ekipman verisini "
        "temsil etmez (KVKK ve bilgi güvenliği politikaları gereği)."
    ),
)

# Frontend ayrı bir origin'de (Vite dev sunucusu :5173) çalıştığı için CORS şart.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(router)


@app.get("/", tags=["sistem"])
async def root() -> dict[str, str]:
    """Kök adres: API'nin ayakta olduğunu ve dokümantasyon yolunu bildirir."""
    return {
        "service": settings.app_name,
        "version": settings.version,
        "docs": "/docs",
        "health": "/api/health",
    }
