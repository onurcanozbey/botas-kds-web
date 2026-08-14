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

    app_name: str = "BOTAŞ Akıllı Envanter Sistemi API"
    version: str = "2.0.0"
    debug: bool = True

    # Vite geliştirme sunucusunun varsayılan adresleri.
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # --- Kalıcılık ---------------------------------------------------------
    #: SQLite dosya yolu. Testler bunu bellek içi veritabanıyla değiştirir.
    database_url: str = "sqlite:///./botas_kds.db"

    # --- Kimlik doğrulama --------------------------------------------------
    #: JWT imzalama anahtarı. ÜRETİMDE mutlaka ortam değişkeniyle
    #: geçersiz kılınmalıdır (backend/.env içinde JWT_SECRET_KEY=...).
    jwt_secret_key: str = "gelistirme-ortami-icin-guvensiz-varsayilan-anahtar"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 8 * 60  # bir mesai günü

    #: Seed sırasında oluşturulan demo hesapların şifresi. PoC kolaylığı;
    #: gerçek kullanımda ilk girişte değiştirilmelidir.
    seed_admin_password: str = "admin123"
    seed_viewer_password: str = "viewer123"
    seed_user_password: str = "kullanici123"


settings = Settings()
