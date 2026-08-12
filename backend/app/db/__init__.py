"""Kalıcılık katmanı: SQLAlchemy modelleri, oturum yönetimi ve seed.

Bu paket `core` katmanına bağımlıdır (alan enumları için); tersi asla olmaz.
Hesaplama motoru veritabanını tanımaz.
"""

from .base import Base, SessionLocal, create_all, drop_all, engine, get_session

__all__ = ["Base", "SessionLocal", "create_all", "drop_all", "engine", "get_session"]
