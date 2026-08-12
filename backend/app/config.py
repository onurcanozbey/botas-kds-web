"""
Uygulama Yapılandırması
=========================

Ortam değişkenleriyle (veya backend/.env dosyasıyla) geçersiz kılınabilen
ayarlar. Üretimde en kritik ayar `cors_origins`'dir: frontend'in servis
edildiği origin buraya eklenmelidir.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "BOTAŞ IT KDS API"
    version: str = "1.0.0"
    debug: bool = True

    # Vite geliştirme sunucusunun varsayılan adresleri.
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]


settings = Settings()
