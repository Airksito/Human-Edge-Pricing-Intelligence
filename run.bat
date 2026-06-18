@echo off
cd /d "%~dp0"

REM Liberar el puerto 8502 si quedo un proceso colgado de un arranque anterior
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8502" ^| findstr "LISTENING"') do taskkill /F /PID %%a >nul 2>&1

if not exist ".venv\Scripts\uvicorn.exe" (
    echo Creando entorno virtual...
    python -m venv .venv
    echo Instalando dependencias...
    .venv\Scripts\pip install -r requirements.txt
)

echo Iniciando KYO... (espera a ver "Uvicorn running"; el navegador se abre solo en unos segundos)

REM Abrir el navegador en segundo plano tras dar tiempo a que el server levante
start "" cmd /c "ping -n 9 127.0.0.1 >nul & start http://localhost:8502/KYO.html"

.venv\Scripts\uvicorn.exe main:app --port 8502 --log-level info
