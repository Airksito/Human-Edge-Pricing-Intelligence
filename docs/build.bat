@echo off
REM ============================================================
REM  build.bat - Reconstruye HE.exe desde el codigo fuente actual.
REM  Resultado: dist\HE\  (carpeta lista para distribuir)
REM
REM  Este .bat solo elige un Python valido y le pasa el control a
REM  docs\build.py, que hace el trabajo real: avanza por 8 etapas
REM  numeradas, deja un log completo en docs\build-logs\ y, si algo
REM  falla, dice EN QUE etapa fallo y que hacer con ese error.
REM
REM  Uso:
REM    build.bat                construccion normal
REM    build.bat --verbose      muestra toda la salida de pip/PyInstaller
REM    build.bat --skip-deps    no toca pip (util si la red bloquea PyPI)
REM    build.bat --latest       ignora las versiones fijadas e instala lo ultimo
REM
REM  Requisito: Windows. PyInstaller no genera .exe desde macOS/Linux.
REM ============================================================
setlocal
cd /d "%~dp0.."

REM Rango soportado. Replica MIN_PYTHON/MAX_PYTHON de docs\build.py: si cambias
REM uno, cambia el otro. El piso lo fija el set de dependencias (numpy 2.5 y
REM pandas 3 exigen 3.12); el techo, pythonnet y PyInstaller.
set "PYMIN_MAJOR=3"
set "PYMIN_MINOR=12"
set "PYMAX_MINOR=14"

if not exist "%~dp0build.py" (
    echo.
    echo  ERROR: falta docs\build.py, que es donde vive la construccion.
    echo         Recuperalo con:  git checkout -- docs/build.py
    echo.
    pause
    exit /b 1
)

REM --- Elegir interprete -------------------------------------------------
REM Se prueba cada candidato ejecutandolo de verdad, y se exige que caiga
REM DENTRO del rango soportado. Antes bastaba con "3.10 o superior" y se tomaba
REM el primero que apareciera: en una maquina con 3.11 y 3.12 instaladas ganaba
REM la 3.11, pip no podia resolver numpy/pandas y el build moria en la etapa 4
REM tras varios minutos de retroceso. Ahora se recorren todas y se elige una
REM que sirva, sin desinstalar nada.
set "PYCMD="

REM 1) El Python Launcher sabe listar TODAS las versiones instaladas. Se
REM    recorren de la mas nueva a la mas vieja dentro del rango.
for /l %%v in (%PYMAX_MINOR%,-1,%PYMIN_MINOR%) do (
    if not defined PYCMD (
        py -%PYMIN_MAJOR%.%%v -c "import sys;raise SystemExit(0 if sys.maxsize>2**32 else 1)" >nul 2>&1
        if not errorlevel 1 set "PYCMD=py -%PYMIN_MAJOR%.%%v"
    )
)
if defined PYCMD goto :found

REM 2) Sin launcher: probar los python.exe del PATH.
for /f "delims=" %%p in ('where python 2^>nul') do call :try_exe "%%p"
if defined PYCMD goto :found

for /f "delims=" %%p in ('where python3 2^>nul') do call :try_exe "%%p"
if defined PYCMD goto :found

REM --- Nada sirvio: decir QUE hay instalado, no solo que falta -----------
echo.
echo  ERROR: no se encontro un Python utilizable.
echo.
echo  Este proyecto necesita Python %PYMIN_MAJOR%.%PYMIN_MINOR% a %PYMIN_MAJOR%.%PYMAX_MINOR% de 64 bits.
echo  El piso no es un capricho: numpy 2.5 y pandas 3 (las versiones que usa
echo  Human Edge) no publican ruedas para Windows en versiones anteriores, asi
echo  que pip no puede resolverlas y la instalacion falla.
echo.
echo  Versiones detectadas en esta maquina:
py -0p 2>nul || echo    (el Python Launcher "py" no esta instalado)
echo.
echo  Que hacer:
echo    1. Instala Python %PYMIN_MAJOR%.%PYMIN_MINOR% desde
echo       https://www.python.org/downloads/windows/
echo       (elige "Windows installer (64-bit)").
echo    2. MARCA la casilla "Add python.exe to PATH" durante la instalacion.
echo    3. NO hace falta desinstalar las otras versiones: build.bat elige sola.
echo    4. Cierra esta ventana, abre una nueva y vuelve a correr build.bat.
echo.
echo  Nota: si al escribir "python" se abre la Microsoft Store, ese es el stub
echo        del sistema y no sirve para construir. Instala el de python.org.
echo.
pause
exit /b 1

:found
for /f "delims=" %%v in ('%PYCMD% -c "import sys;print(sys.version.split()[0])" 2^>nul') do set "PYVER=%%v"
echo Usando Python %PYVER%  (%PYCMD%)
%PYCMD% "%~dp0build.py" %*
set "RC=%ERRORLEVEL%"
echo.
pause
exit /b %RC%

REM --- Subrutina: valida un python.exe concreto --------------------------
:try_exe
if defined PYCMD goto :eof
REM El stub de Microsoft Store vive bajo ...\WindowsApps\ y no es interprete.
echo %~1| findstr /i "WindowsApps" >nul && goto :eof
REM Exige rango soportado Y 64 bits en una sola comprobacion.
"%~1" -c "import sys;v=sys.version_info[:2];raise SystemExit(0 if (%PYMIN_MAJOR%,%PYMIN_MINOR%)<=v<=(%PYMIN_MAJOR%,%PYMAX_MINOR%) and sys.maxsize>2**32 else 1)" >nul 2>&1
if errorlevel 1 goto :eof
set PYCMD="%~1"
goto :eof
