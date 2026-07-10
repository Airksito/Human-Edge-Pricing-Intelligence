@echo off
REM ============================================================
REM  build.bat - Reconstruye HE.exe (modo carpeta, arranque rapido)
REM  Resultado: dist\HE\  (carpeta lista para distribuir)
REM ============================================================
cd /d "%~dp0\.."

if not exist ".venv\Scripts\pyinstaller.exe" (
    echo Instalando herramientas de empaquetado...
    .venv\Scripts\python.exe -m pip install pyinstaller pywebview pillow
)

echo.
echo Construyendo HE.exe ... (tarda unos minutos)
rmdir /s /q build  >nul 2>&1
rmdir /s /q dist   >nul 2>&1
.venv\Scripts\pyinstaller.exe docs\HE.spec --noconfirm

if exist "dist\HE\HE.exe" (
    echo.
    echo Copiando archivos para el usuario final...
    if exist "packaging\Crear acceso directo.bat" copy /y "packaging\Crear acceso directo.bat" "dist\HE\" >nul
    if exist "packaging\LEEME.txt" copy /y "packaging\LEEME.txt" "dist\HE\" >nul

    echo.
    echo  LISTO.
    echo    Carpeta lista:   dist\HE\
    echo.
    echo  El usuario abre HE.exe desde la carpeta ^(o corre
    echo  "Crear acceso directo.bat" para tener el icono en el Escritorio^).
) else (
    echo.
    echo  ERROR: no se genero dist\HE\HE.exe. Revisa los mensajes de arriba.
)
echo.
pause
