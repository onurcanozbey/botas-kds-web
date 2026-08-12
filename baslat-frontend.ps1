# ---------------------------------------------------------------------------
# Frontend'i (React + Vite arayuzu) baslatir.
#
# Kullanim:  .\baslat-frontend.ps1
# Durdurma:  Ctrl+C
#
# Not: Backend'in AYRI bir terminalde calisiyor olmasi gerekir
#      (.\baslat-backend.ps1).
# ---------------------------------------------------------------------------

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot\frontend

if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Write-Host 'npm bulunamadi. Node.js 20.19+ kurulu olmalidir: https://nodejs.org' -ForegroundColor Red
    exit 1
}

if (-not (Test-Path .\node_modules)) {
    Write-Host 'Bagimliliklar yukleniyor (npm install)...' -ForegroundColor Yellow
    npm install
}

Write-Host 'Arayuz baslatiliyor -> http://localhost:5173' -ForegroundColor Green
npm run dev
