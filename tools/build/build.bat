@echo off
REM ============================================================
REM  build.bat - Construye Human Edge para Windows.
REM  Resultado:  dist\HE\HE.exe  (carpeta lista para distribuir)
REM
REM  Se lanza desde cualquier sitio (doble clic incluido): el script se
REM  situa solo en la raiz del proyecto, dos niveles mas arriba.
REM
REM  Proceso estandar de PyInstaller, en 4 pasos visibles:
REM     1. Elegir un Python 3.11-3.14 de 64 bits
REM     2. Crear el entorno virtual .venv
REM     3. Instalar las dependencias con pip
REM     4. Empaquetar con PyInstaller usando tools\build\HE.spec
REM
REM  Uso:
REM     build.bat
REM     build.bat --python "C:\ruta\a\python.exe"   forzar el interprete
REM     build.bat --skip-deps                       no tocar pip
REM     build.bat --clean                           rebuild total (mas lento)
REM
REM  Requisito: Windows. PyInstaller no genera .exe desde macOS ni Linux.
REM ============================================================
setlocal EnableExtensions
cd /d "%~dp0..\.."

set "ROOT=%CD%\"
set "BUILDDIR=tools\build"
set "PYMIN=11"
set "PYMAX=14"
set "VENV=.venv"
set "VPY=%VENV%\Scripts\python.exe"
set "SPEC=%BUILDDIR%\HE.spec"

set "PYCMD="
set "SKIPDEPS="
set "CLEANFLAG="

REM ------------------------------------------------------------
REM  Argumentos
REM ------------------------------------------------------------
:parse_args
if "%~1"=="" goto args_done
if /i "%~1"=="--python"    goto arg_python
if /i "%~1"=="--skip-deps" goto arg_skipdeps
if /i "%~1"=="--clean"     goto arg_clean
if /i "%~1"=="--help"      goto usage
if /i "%~1"=="-h"          goto usage
echo.
echo  ERROR: opcion desconocida: %~1
goto usage

:arg_python
set "PYCMD=%~2"
if not defined PYCMD goto usage
shift
shift
goto parse_args

:arg_skipdeps
set "SKIPDEPS=1"
shift
goto parse_args

:arg_clean
set "CLEANFLAG=--clean"
shift
goto parse_args

:args_done

echo.
echo ============================================================
echo   Human Edge - construccion del ejecutable para Windows
echo   Proyecto: %CD%
echo ============================================================

REM ------------------------------------------------------------
REM  Paso 1/4 - Interprete de Python
REM
REM  Todo candidato se normaliza a la ruta real de su python.exe, para
REM  que despues siempre se pueda entrecomillar (el proyecto puede vivir
REM  en una carpeta con espacios, y "py -3.11" no es una ruta).
REM ------------------------------------------------------------
echo.
echo [1/4] Buscando Python 3.%PYMIN% - 3.%PYMAX% de 64 bits...

if defined PYCMD goto forced_python

REM 1) El lanzador "py" conoce todas las versiones instaladas. Se prueba de la
REM    mas antigua a la mas nueva: los pines de constraints-build.txt cubren
REM    3.11-3.14 entero, y 3.11 es la que hay en la maquina de construccion.
for /l %%v in (%PYMIN%,1,%PYMAX%) do call :try_launcher 3.%%v

REM 2) Sin lanzador: los python.exe que esten en el PATH.
if not defined PYCMD for /f "delims=" %%p in ('where python 2^>nul') do call :check_exe "%%p"
if not defined PYCMD for /f "delims=" %%p in ('where python3 2^>nul') do call :check_exe "%%p"

REM 3) Instalaciones que existen pero no estan en el PATH ni tienen lanzador.
REM    Este es el caso que mas veces deja el build sin Python utilizable: el
REM    instalador de python.org sin "Add python.exe to PATH" marcado.
for /l %%v in (%PYMIN%,1,%PYMAX%) do call :try_wellknown %%v

if not defined PYCMD goto no_python
goto have_python

REM Ruta forzada con --python. Se vacia PYCMD antes de validar porque
REM :check_exe sale de inmediato si ya hay un interprete elegido: sin esto la
REM ruta se aceptaria sin comprobar nada. Va fuera de un bloque "if (...)" a
REM proposito -- cmd expande las variables al leer el bloque entero, asi que un
REM `set` y su `%uso%` dentro del mismo bloque leerian el valor viejo.
:forced_python
set "FORCED=%PYCMD%"
set "PYCMD="
call :check_exe "%FORCED%"
if not defined PYCMD goto bad_forced_python

:have_python
echo    Interprete: %PYCMD%
"%PYCMD%" -c "import sys;print('   Version:    '+sys.version.split()[0]+' ('+('64' if sys.maxsize.bit_length()==63 else '32')+' bits)')"

REM ------------------------------------------------------------
REM  Paso 2/4 - Entorno virtual
REM ------------------------------------------------------------
echo.
echo [2/4] Entorno virtual...
if exist "%VPY%" (
    echo    Ya existe: %VENV%\
) else (
    echo    Creando %VENV%\ ...
    "%PYCMD%" -m venv "%VENV%"
    if errorlevel 1 goto venv_failed
    if not exist "%VPY%" goto venv_failed
    echo    Creado.
)

REM ------------------------------------------------------------
REM  Paso 3/4 - Dependencias
REM ------------------------------------------------------------
echo.
echo [3/4] Dependencias...
if defined SKIPDEPS (
    echo    Omitido por --skip-deps.
    goto deps_done
)

REM Redes corporativas con inspeccion TLS (Netskope, Zscaler) presentan un
REM certificado propio que pip no reconoce. En vez de desactivar la
REM verificacion, se exportan los certificados raiz en los que Windows YA
REM confia -- incluido el del proxy -- y se le pasan a pip via PIP_CERT.
set "CERTFILE=%ROOT%%VENV%\win_ca_bundle.pem"
"%VPY%" -c "import ssl,pathlib;pathlib.Path(r'%CERTFILE%').write_text(''.join(ssl.DER_cert_to_PEM_cert(c[0]) for c in ssl.enum_certificates('ROOT')))" 2>nul
if exist "%CERTFILE%" (
    set "PIP_CERT=%CERTFILE%"
    echo    Usando los certificados raiz de Windows para pip.
) else (
    echo    AVISO: no se pudo exportar el almacen de certificados de Windows.
    echo           Se continua con la configuracion por defecto de pip.
)

"%VPY%" -m pip install --disable-pip-version-check --upgrade pip
if errorlevel 1 echo    AVISO: no se pudo actualizar pip; se sigue con el que hay.

echo    Instalando requirements.txt + PyInstaller...
"%VPY%" -m pip install --disable-pip-version-check --no-input --timeout 60 --retries 3 -r requirements.txt -r "%BUILDDIR%\requirements-build.txt" --constraint "%BUILDDIR%\constraints-build.txt"
if errorlevel 1 goto deps_failed
:deps_done

REM ------------------------------------------------------------
REM  Paso 4/4 - PyInstaller
REM
REM  No se borra dist\ antes de tiempo: --noconfirm sobrescribe, y si el
REM  empaquetado falla el usuario conserva la version anterior que funcionaba.
REM ------------------------------------------------------------
echo.
echo [4/4] Empaquetando con PyInstaller (tarda varios minutos)...
echo.
"%VPY%" -m PyInstaller "%SPEC%" --noconfirm --distpath dist --workpath build %CLEANFLAG%
if errorlevel 1 goto build_failed
if not exist "dist\HE\HE.exe" goto build_failed

echo.
echo ============================================================
echo   LISTO
echo.
echo   Ejecutable : dist\HE\HE.exe
echo   Distribuir : comprime la carpeta dist\HE\ completa en un ZIP.
echo                HE.exe NO funciona separado de _internal\.
echo ============================================================
echo.
pause
exit /b 0


REM ============================================================
REM  Subrutinas
REM ============================================================

REM --- Prueba "py -3.X" y lo normaliza a la ruta de su python.exe -----------
:try_launcher
if defined PYCMD goto :eof
set "CAND="
for /f "delims=" %%e in ('py -%~1 -c "import sys;print(sys.executable)" 2^>nul') do set "CAND=%%e"
if defined CAND call :check_exe "%CAND%"
set "CAND="
goto :eof

REM --- Rutas de instalacion habituales de python.org ------------------------
:try_wellknown
if defined PYCMD goto :eof
call :check_exe "%LocalAppData%\Programs\Python\Python3%~1\python.exe"
call :check_exe "%ProgramFiles%\Python3%~1\python.exe"
call :check_exe "%ProgramFiles(x86)%\Python3%~1\python.exe"
call :check_exe "C:\Python3%~1\python.exe"
goto :eof

REM --- Acepta un python.exe concreto si cumple version y arquitectura -------
REM  El test no usa < ni > a proposito: son operadores de redireccion de cmd y
REM  dentro de la linea -c hacen fragil el entrecomillado. `in range(...)` y
REM  `bit_length()` expresan lo mismo sin ningun caracter especial.
:check_exe
if defined PYCMD goto :eof
if not exist "%~1" goto :eof
REM El stub de la Microsoft Store vive en ...\WindowsApps\ y no es un interprete.
echo %~1 | findstr /i "WindowsApps" >nul
if not errorlevel 1 goto :eof
"%~1" -c "import sys;v=sys.version_info;ok=v[0]==3 and v[1] in range(int(sys.argv[1]),int(sys.argv[2])+1) and sys.maxsize.bit_length()==63;sys.exit(0 if ok else 1)" %PYMIN% %PYMAX% >nul 2>&1
if errorlevel 1 goto :eof
set "PYCMD=%~1"
goto :eof


REM ============================================================
REM  Errores - cada uno dice que paso y como salir de el
REM ============================================================

:bad_forced_python
echo.
echo  ERROR: la ruta indicada con --python no sirve para construir.
echo         %FORCED%
echo.
echo  Tiene que ser un python.exe de version 3.%PYMIN% a 3.%PYMAX% y de 64 bits.
echo  Comprueba cual es con:
echo      "ruta\a\python.exe" -c "import sys; print(sys.version)"
echo.
pause
exit /b 1

:no_python
echo.
echo  ERROR: no se encontro un Python 3.%PYMIN%-3.%PYMAX% de 64 bits.
echo.
echo  Lo que hay en esta maquina:
py -0p 2>nul || echo    (el lanzador "py" no esta instalado)
where python 2>nul || echo    (no hay "python" en el PATH)
echo.
echo  Como salir de esto:
echo.
echo    A) Si NO tienes Python: instala el 3.%PYMIN% de 64 bits desde
echo       https://www.python.org/downloads/windows/
echo       ("Windows installer (64-bit)") y MARCA la casilla
echo       "Add python.exe to PATH" durante la instalacion.
echo.
echo    B) Si YA lo tienes instalado pero no aparece arriba, no hace falta
echo       reinstalar nada: pasale la ruta directamente.
echo       Suele estar en una de estas:
echo          %%LocalAppData%%\Programs\Python\Python311\python.exe
echo          C:\Python311\python.exe
echo       y se usa asi:
echo          build.bat --python "C:\ruta\a\python.exe"
echo.
echo    Nota: si al escribir "python" se abre la Microsoft Store, ese es el
echo          stub del sistema y no sirve. Instala el de python.org.
echo.
pause
exit /b 1

:venv_failed
echo.
echo  ERROR: no se pudo crear el entorno virtual en %VENV%\
echo.
echo  Causas habituales:
echo    - La carpeta %VENV%\ quedo a medias de un intento anterior.
echo      Borrala y vuelve a lanzar:   rmdir /s /q %VENV%
echo    - El antivirus o los permisos bloquean la escritura en esta carpeta.
echo    - El proyecto esta en OneDrive y la carpeta no esta sincronizada.
echo.
pause
exit /b 1

:deps_failed
echo.
echo  ERROR: pip no pudo instalar las dependencias.
echo         El mensaje exacto de pip esta JUSTO ARRIBA: leelo, dice la causa.
echo.
echo  Segun lo que diga:
echo    - "CERTIFICATE_VERIFY_FAILED" / "SSLError"
echo         La red inspecciona TLS y el certificado raiz no se pudo exportar.
echo         Pide a Sistemas el certificado .pem de la empresa y lanza:
echo            set PIP_CERT=C:\ruta\al\certificado.pem
echo            build.bat
echo    - "403 Forbidden" / "ProxyError" / "407"
echo         El proxy bloquea PyPI. Define el proxy y reintenta:
echo            set HTTPS_PROXY=http://usuario:clave@proxy.empresa.com:8080
echo    - "Could not find a version" / "No matching distribution"
echo         Ese paquete no publica ruedas para este Python. El rango probado
echo         es 3.%PYMIN%-3.%PYMAX%; fuera de ahi los pines no resuelven.
echo.
echo  Si las dependencias YA estaban instaladas, puedes saltarte este paso:
echo     build.bat --skip-deps
echo.
pause
exit /b 1

:build_failed
echo.
echo  ERROR: PyInstaller no genero dist\HE\HE.exe
echo         El mensaje exacto esta JUSTO ARRIBA: leelo, dice la causa.
echo.
echo  Causas habituales:
echo    - "Access is denied" / "PermissionError"
echo         HE.exe sigue abierto de una prueba anterior: cierralo (incluida su
echo         ventana de consola). Si el proyecto esta en OneDrive, pausa la
echo         sincronizacion. Agrega la carpeta a las exclusiones de Defender.
echo    - "ModuleNotFoundError" durante el analisis
echo         Falta una dependencia: lanza build.bat sin --skip-deps.
echo.
echo  Para forzar una reconstruccion limpia:
echo     build.bat --clean
echo.
pause
exit /b 1

:usage
echo.
echo  Uso:
echo     build.bat                              construccion normal
echo     build.bat --python "C:\...\python.exe" forzar el interprete
echo     build.bat --skip-deps                  no tocar pip
echo     build.bat --clean                      reconstruccion total
echo.
pause
exit /b 2
