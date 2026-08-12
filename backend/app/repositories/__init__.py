"""Veri erişim katmanı.

Route'lar veritabanına doğrudan değil, buradaki repository fonksiyonları
üzerinden erişir. Böylece sorgu mantığı tek yerde toplanır ve hesaplama
motoru (app/core) kalıcılıktan bağımsız kalır.
"""
