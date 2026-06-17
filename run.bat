@echo off
cd /d "%~dp0"

if not exist ".venv\Scripts\uvicorn.exe" (
    echo Creando entorno virtual...
    python -m venv .venv
    echo Instalando dependencias...
    .venv\Scripts\pip install -r requirements.txt
)

echo Iniciando KYO...
start "" http://localhost:8502/KYO.html
.venv\Scripts\uvicorn.exe main:app --port 8502 --log-level warning
