"""
BOTAŞ Akıllı Envanter Sistemi — API
====================================

FastAPI uygulama giriş noktası.

Çalıştırmak için (backend/ klasöründen):
    uvicorn app.main:app --reload --port 8000

Etkileşimli API dokümantasyonu:
    http://localhost:8000/docs
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.routes import router
from .api.routes_auth import router as auth_router
from .api.routes_catalog import router as catalog_router
from .api.routes_inventory import router as inventory_router
from .api.routes_notifications import router as notifications_router
from .api.routes_orders import router as orders_router
from .api.routes_tickets import router as tickets_router
from .config import settings
from .db.base import SessionLocal, create_all


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Uygulama açılışında şemayı hazırlar ve boşsa sentetik veriyi yükler.

    `seed_database` dolu bir veritabanına dokunmaz, bu yüzden her açılışta
    güvenle çağrılabilir. Böylece yeni bir geliştirici depoyu klonlayıp
    tek komutla çalışan bir sistem elde eder.

    **Sunucusuz ortamda maliyetli olan kısım atlanıyor.** `create_all()`
    her tablo için var mı diye ayrı bir sorgu atıyor (13 tablo = 13 round
    trip); veritabanı zaten doluysa bunun hiçbir faydası yok. Uzak bir
    veritabanına her soğuk başlangıçta bağlanan bir fonksiyonda bu, saniyeler
    mertebesinde gereksiz gecikme demek. Önce tek bir hafif sorguyla
    ("dolu mu?") kontrol ediyoruz; yalnızca boşsa (ilk kurulum) şemayı
    oluşturup veriyi yüklüyoruz.
    """
    from .db.seed import is_seeded, seed_database

    with SessionLocal() as session:
        try:
            already_seeded = is_seeded(session)
        except Exception:
            # Tablolar henüz hiç oluşturulmamış (ilk kurulum) — "dolu mu?"
            # sorgusu bu durumda hata verir, bu da "boş" ile aynı anlama gelir.
            session.rollback()
            already_seeded = False

    if not already_seeded:
        create_all()
        with SessionLocal() as session:
            seed_database(session)

    yield

app = FastAPI(
    title=settings.app_name,
    version=settings.version,
    lifespan=lifespan,
    description=(
        "BOTAŞ bünyesindeki envanterlerin stok planlaması ve yönetiminin "
        "gerçekleştirildiği, Endüstri Mühendisliği yöntemlerinin kullanıldığı "
        "sistemin hesaplama motoru.\n\n"
        "Ürettiği çıktı, kalem başına **optimum stok planıdır**: ekonomik "
        "sipariş miktarı (EOQ), güvenlik stoku, yeniden sipariş noktası ve "
        "Min-Max seviyeleri. Talep tahmini kategoriye göre Weibull "
        "güvenilirlik modelinden ya da zaman serisinden türetilir.\n\n"
        "**Not:** Tüm örnek veriler sentetiktir; gerçek BOTAŞ ekipman verisini "
        "temsil etmez (KVKK ve bilgi güvenliği politikaları gereği)."
    ),
)

# Frontend ayrı bir origin'de (Vite dev sunucusu :5173) çalıştığı için CORS şart.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

#  v1 — CSV tabanlı tek kategorili analiz akışı (kimlik doğrulama gerektirmez,
#  geriye uyumluluk için korunuyor).
app.include_router(router)

#  v2 — kalıcılık destekli çok kategorili akış (kimlik doğrulama gerektirir).
app.include_router(auth_router)
app.include_router(catalog_router)
app.include_router(inventory_router)
app.include_router(orders_router)
app.include_router(tickets_router)
app.include_router(notifications_router)


@app.get("/", tags=["sistem"])
async def root() -> dict[str, str]:
    """Kök adres: API'nin ayakta olduğunu ve dokümantasyon yolunu bildirir."""
    return {
        "service": settings.app_name,
        "version": settings.version,
        "docs": "/docs",
        "health": "/api/health",
    }
