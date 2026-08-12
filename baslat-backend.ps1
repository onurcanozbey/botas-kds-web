# ---------------------------------------------------------------------------
# Backend'i (FastAPI hesaplama motoru) başlatır.
#
# Kullanım:  .\baslat-backend.ps1
# Durdurma:  Ctrl+C
#
# Sanal ortam yoksa kurar, bağımlılıklar eksikse yükler.
# ---------------------------------------------------------------------------

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot\backend

if (-not (Test-Path .\venv\Scripts\python.exe)) {
    Write-Host 'Sanal ortam bulunamadi, olusturuluyor...' -ForegroundColor Yellow
    python -m venv venv
    .\venv\Scripts\python.exe -m pip install --upgrade pip
    .\venv\Scripts\python.exe -m pip install -r requirements.txt
}

Write-Host 'Hesaplama motoru baslatiliyor -> http://localhost:8000/docs' -ForegroundColor Green
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
