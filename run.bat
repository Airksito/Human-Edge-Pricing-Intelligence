@echo off
cd /d "%~dp0"

REM Liberar el puerto 8502 si quedo un proceso colgado de un arranque anterior
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8502" ^| findstr "LISTENING"') do taskkill /F /PID %%a >nul 2>&1

REM Elegir un Python del rango soportado (3.11-3.14), el mismo que usa
REM tools\build\build.bat. Si build.bat ya creo .venv\, este bloque ni se
REM ejecuta. No basta con "el primero que haya": por debajo de 3.11 los
REM paquetes nativos (numpy, scipy, pandas, scikit-learn) no publican ruedas
REM para Windows, pip retrocede entre decenas de combinaciones y la
REM instalacion falla. No hay que desinstalar nada.
set "PYEXE="
for /l %%v in (14,-1,11) do (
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
    REM Las mismas versiones exactas que usa la construccion del .exe, para que
    REM lo que se prueba aqui sea lo que se acaba distribuyendo.
    .venv\Scripts\pip install --cert "%PIP_CERT%" -r requirements.txt --constraint tools\build\constraints-build.txt
)

echo Iniciando Human Edge... (espera a ver "Uvicorn running"; el navegador se abre solo en unos segundos)

REM Abrir el navegador en segundo plano tras dar tiempo a que el server levante
start "" cmd /c "ping -n 9 127.0.0.1 >nul & start http://localhost:8502/HE.html"

.venv\Scripts\uvicorn.exe main:app --port 8502 --log-level info
