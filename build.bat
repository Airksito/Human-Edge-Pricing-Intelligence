@echo off
REM ============================================================
REM  build.bat - Reconstruye HE.exe (modo carpeta, arranque rapido)
REM  Resultado: dist\HE\  (carpeta lista para distribuir/zipear)
REM ============================================================
cd /d "%~dp0"

if not exist ".venv\Scripts\pyinstaller.exe" (
    echo Instalando herramientas de empaquetado...
    .venv\Scripts\python.exe -m pip install pyinstaller pywebview pillow
)

echo.
echo Construyendo HE.exe ... (tarda unos minutos)
rmdir /s /q build  >nul 2>&1
rmdir /s /q dist   >nul 2>&1
.venv\Scripts\pyinstaller.exe HE.spec --noconfirm

if exist "dist\HE\HE.exe" (
    echo.
    echo Copiando archivos para el usuario final...
    if exist "packaging\Crear acceso directo.bat" copy /y "packaging\Crear acceso directo.bat" "dist\HE\" >nul
    if exist "packaging\LEEME.txt" copy /y "packaging\LEEME.txt" "dist\HE\" >nul

    echo Generando ZIP de distribucion...
    powershell -NoProfile -Command "Get-ChildItem 'dist\HE' | Where-Object Name -ne 'HE_data' | Where-Object Name -ne 'KYO_data' | Compress-Archive -DestinationPath 'dist\HE.zip' -Force"

    echo.
    echo  LISTO.
    echo    Carpeta lista:   dist\HE\
    echo    ZIP para enviar: dist\HE.zip
    echo.
    echo  El usuario extrae el ZIP y abre HE.exe ^(o corre
    echo  "Crear acceso directo.bat" para tener el icono en el Escritorio^).
) else (
    echo.
    echo  ERROR: no se genero dist\HE\HE.exe. Revisa los mensajes de arriba.
)
echo.
pause
