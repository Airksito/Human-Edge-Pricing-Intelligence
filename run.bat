@echo off
cd /d "%~dp0"

REM Liberar el puerto 8502 si quedo un proceso colgado de un arranque anterior
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8502" ^| findstr "LISTENING"') do taskkill /F /PID %%a >nul 2>&1

REM Elegir un Python del rango soportado (3.12-3.14), igual que build.bat.
REM Si build.bat ya creo .venv\, este bloque ni se ejecuta.
REM No basta con "el primero que haya": numpy 2.5 y pandas 3 no publican ruedas
REM para Windows en versiones anteriores, asi que con 3.10/3.11 pip retrocede
REM entre decenas de combinaciones y la instalacion falla. Se prueba de la mas
REM nueva a la mas vieja; no hay que desinstalar nada.
set "PYEXE="
for /l %%v in (14,-1,12) do (
    if not defined PYEXE (
        py -3.%%v -c "import sys" >nul 2>&1
        if not errorlevel 1 set "PYEXE=py -3.%%v"
    )
)
REM Sin launcher: caer al python del PATH y dejar que build/pip avisen si no sirve.
if not defined PYEXE (
    where py >nul 2>&1 && (set "PYEXE=py") || (set "PYEXE=python")
)

REM Redes corporativas (proxy con inspeccion SSL, ej. Netskope/Zscaler) rompen
REM la descarga de paquetes porque su certificado raiz no esta en la lista de
REM confianza de pip. En vez de desactivar la verificacion, generamos un bundle
REM con los certificados raiz que Windows ya confia (incluido el del proxy) y
REM se lo pasamos a pip.
REM
REM OJO: esta asignacion va FUERA del bloque "if (...)" a proposito. cmd expande
REM las variables al leer el bloque entero, antes de ejecutarlo, asi que un
REM "set" y su "%uso%" dentro del mismo bloque dejan la variable vacia y pip
REM terminaba recibiendo --cert "".
set "PIP_CERT=.venv\win_ca_bundle.pem"

if not exist ".venv\Scripts\uvicorn.exe" (
    echo Creando entorno virtual...
    %PYEXE% -m venv .venv

    .venv\Scripts\python.exe -c "import ssl, pathlib; pathlib.Path(r'.venv\win_ca_bundle.pem').write_text(''.join(ssl.DER_cert_to_PEM_cert(c[0]) for c in ssl.enum_certificates('ROOT')))"

    echo Instalando dependencias...
    .venv\Scripts\pip install --cert "%PIP_CERT%" -r requirements.txt
)

echo Iniciando Human Edge... (espera a ver "Uvicorn running"; el navegador se abre solo en unos segundos)

REM Abrir el navegador en segundo plano tras dar tiempo a que el server levante
start "" cmd /c "ping -n 9 127.0.0.1 >nul & start http://localhost:8502/HE.html"

.venv\Scripts\uvicorn.exe main:app --port 8502 --log-level info
