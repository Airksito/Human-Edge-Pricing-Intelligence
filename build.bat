@echo off
REM ============================================================
REM  build.bat - Reconstruye KYO.exe (modo carpeta, arranque rapido)
REM  Resultado: dist\KYO\  (carpeta lista para distribuir/zipear)
REM ============================================================
cd /d "%~dp0"

if not exist ".venv\Scripts\pyinstaller.exe" (
    echo Instalando herramientas de empaquetado...
    .venv\Scripts\python.exe -m pip install pyinstaller pywebview pillow
)

echo.
echo Construyendo KYO.exe ... (tarda unos minutos)
rmdir /s /q build  >nul 2>&1
rmdir /s /q dist   >nul 2>&1
.venv\Scripts\pyinstaller.exe KYO.spec --noconfirm

if exist "dist\KYO\KYO.exe" (
    echo.
    echo Copiando archivos para el usuario final...
    copy /y "packaging\Crear acceso directo.bat" "dist\KYO\" >nul
    copy /y "packaging\LEEME.txt"                "dist\KYO\" >nul

    echo Generando ZIP de distribucion...
    powershell -NoProfile -Command "Get-ChildItem 'dist\KYO' | Where-Object Name -ne 'KYO_data' | Compress-Archive -DestinationPath 'dist\KYO.zip' -Force"

    echo.
    echo  LISTO.
    echo    Carpeta lista:   dist\KYO\
    echo    ZIP para enviar: dist\KYO.zip
    echo.
    echo  El usuario extrae el ZIP y abre KYO.exe ^(o corre
    echo  "Crear acceso directo.bat" para tener el icono en el Escritorio^).
) else (
    echo.
    echo  ERROR: no se genero dist\KYO\KYO.exe. Revisa los mensajes de arriba.
)
echo.
pause
