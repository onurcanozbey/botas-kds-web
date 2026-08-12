"""
Veritabanı Oturum Altyapısı
=============================

SQLAlchemy 2.x + SQLite. Kalıcılık katmanının giriş noktası.

Neden SQLite? Bu bir Kavram Kanıtı; tek dosyalık, sunucu gerektirmeyen bir
veritabanı kurulum yükünü sıfıra indiriyor. Şema ve repository katmanı
SQLAlchemy üzerinden yazıldığı için, kurumsal ortamda PostgreSQL'e geçiş
yalnızca bağlantı adresinin değişmesini gerektirir.

Alembic bilerek eklenmedi: PoC aşamasında şema hızla değişiyor ve tek
kullanıcılı bir dosya veritabanında `create_all` + seed yeterli. Üretime
geçişte migration aracı gerekecektir (bkz. README, bilinen sınırlamalar).
"""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from ..config import settings


class Base(DeclarativeBase):
    """Tüm ORM modellerinin ortak tabanı."""


def _create_engine(url: str) -> Engine:
    # check_same_thread=False: FastAPI ağır hesapları worker thread'e
    # devrettiği için oturum, onu açan iş parçacığından farklı bir yerde
    # kullanılabiliyor. Oturumlar istek başına açılıp kapandığından bu
    # güvenlidir.
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args, future=True)


engine: Engine = _create_engine(settings.database_url)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
    """SQLite'ta yabancı anahtar kısıtları varsayılan olarak KAPALIDIR.

    Açılmazsa, var olmayan bir yerleşkeye stok kaydı eklemek gibi hatalar
    veritabanı düzeyinde yakalanmaz. Her bağlantıda açıyoruz.
    """
    # Yalnızca SQLite bağlantılarında uygula (PostgreSQL'e geçilirse atla).
    if type(dbapi_connection).__module__.startswith("sqlite3"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def get_session() -> Iterator[Session]:
    """FastAPI bağımlılığı: istek başına bir oturum açar ve kapatır."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def create_all() -> None:
    """Tüm tabloları oluşturur (varsa dokunmaz).

    `models` modülünün import edilmiş olması gerekir ki tablolar Base'in
    metadata'sına kayıtlı olsun.
    """
    from . import models  # noqa: F401  (yan etki: modelleri kaydeder)

    Base.metadata.create_all(bind=engine)


def drop_all() -> None:
    """Tüm tabloları siler. Yalnızca testlerde ve seed --reset akışında."""
    from . import models  # noqa: F401

    Base.metadata.drop_all(bind=engine)
