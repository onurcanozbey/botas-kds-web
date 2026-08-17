"""
Uygulama Yapılandırması
=========================

Ortam değişkenleriyle (veya backend/.env dosyasıyla) geçersiz kılınabilen
ayarlar. Üretimde en kritik ayar `cors_origins`'dir: frontend'in servis
edildiği origin buraya eklenmelidir.
"""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

#: backend/ klasörü — bu dosya `backend/app/config.py` içinde.
BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # .env de backend/ klasörüne sabitlendi: aksi halde sunucu başka bir
        # dizinden başlatıldığında ortam ayarları sessizce okunmuyordu.
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "BOTAŞ Akıllı Envanter Sistemi API"
    version: str = "2.0.0"
    debug: bool = True

    # Virgülle ayrılmış liste olarak tutulur (JSON dizi değil): dağıtım
    # panellerinde (Vercel ortam değişkeni gibi) bir ortam değişkenine
    # `https://a.com,https://b.com` yazmak, `["https://a.com","https://b.com"]`
    # yazmaktan çok daha az hataya açık — tırnak/kaçış karakteri unutulmuyor.
    # Varsayılan yalnızca Vite geliştirme sunucusunun adreslerini içerir.
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    # --- Kalıcılık ---------------------------------------------------------
    #: SQLite dosya yolu. Testler bunu bellek içi veritabanıyla değiştirir.
    #:
    #: Yol MUTLAK: eskiden `sqlite:///./botas_kds.db` yazıyordu ve dosya
    #: çalışma dizinine göre çözülüyordu. Sunucu backend/ dışından
    #: başlatıldığında (örneğin depo kökünden `uvicorn --app-dir backend`)
    #: SQLAlchemy orada bulamadığı dosyayı sessizce YENİDEN oluşturuyor,
    #: açılıştaki seed onu dolduruyordu; sonuç, hiçbir hata vermeden boş bir
    #: sisteme bakmak oluyordu. Veritabanının yeri artık nereden
    #: başlatıldığına bağlı değil.
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'botas_kds.db').as_posix()}"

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
