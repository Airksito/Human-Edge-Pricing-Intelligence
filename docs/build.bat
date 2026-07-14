@echo off
REM ============================================================
REM  build.bat - Reconstruye HE.exe (modo carpeta, arranque rapido)
REM  Resultado: dist\HE\  (carpeta lista para distribuir)
REM
REM  Requisito: correr en Windows (PyInstaller no compila .exe
REM  desde macOS/Linux). Se puede ejecutar las veces que haga
REM  falta -- siempre reinstala dependencias y reconstruye desde
REM  el codigo fuente actual, asi que recoge cualquier cambio
REM  nuevo en kyo/, web/ o launcher.py sin pasos manuales extra.
REM ============================================================
cd /d "%~dp0\.."

where py >nul 2>&1 && (set "PYEXE=py") || (set "PYEXE=python")

if not exist ".venv\Scripts\python.exe" (
    echo Creando entorno virtual...
    %PYEXE% -m venv .venv
)

REM Redes corporativas con inspeccion SSL (Netskope/Zscaler, etc.) rompen pip
REM porque su certificado raiz no esta en la lista de confianza de pip.
REM Generamos un bundle con los certificados raiz que Windows ya confia.
set "PIP_CERT=.venv\win_ca_bundle.pem"
.venv\Scripts\python.exe -c "import ssl, pathlib; pathlib.Path(r'.venv\win_ca_bundle.pem').write_text(''.join(ssl.DER_cert_to_PEM_cert(c[0]) for c in ssl.enum_certificates('ROOT')))"

echo Instalando/actualizando dependencias...
.venv\Scripts\python.exe -m pip install --cert "%PIP_CERT%" -r requirements.txt -r docs\requirements-build.txt
if errorlevel 1 (
    echo.
    echo  ERROR: fallo la instalacion de dependencias. Revisa los mensajes de arriba.
    pause
    exit /b 1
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
