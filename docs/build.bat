@echo off
REM ============================================================
REM  build.bat - Reconstruye HE.exe desde el codigo fuente actual.
REM  Resultado: dist\HE\  (carpeta lista para distribuir)
REM
REM  Este .bat solo busca un Python valido y le pasa el control a
REM  docs\build.py, que hace el trabajo real: avanza por 8 etapas
REM  numeradas, deja un log completo en docs\build-logs\ y, si algo
REM  falla, dice EN QUE etapa fallo y que hacer con ese error.
REM
REM  Uso:
REM    build.bat                construccion normal
REM    build.bat --verbose      muestra toda la salida de pip/PyInstaller
REM    build.bat --skip-deps    no toca pip (util si la red bloquea PyPI)
REM
REM  Requisito: Windows. PyInstaller no genera .exe desde macOS/Linux.
REM ============================================================
setlocal
cd /d "%~dp0.."

if not exist "%~dp0build.py" (
    echo.
    echo  ERROR: falta docs\build.py, que es donde vive la construccion.
    echo         Recuperalo con:  git checkout -- docs/build.py
    echo.
    pause
    exit /b 1
)

REM --- Elegir interprete -------------------------------------------------
REM Se prueba cada candidato ejecutandolo de verdad. Importa el orden: en
REM muchos equipos "python" es el stub de Microsoft Store, que no es un
REM interprete real -- "python -m venv" falla en silencio y deja el entorno a
REM medio crear. El Python Launcher ("py") nunca es el stub, asi que va primero.
set "PYCMD="

py -3 -c "import sys; raise SystemExit(0 if min(sys.version_info[:2],(3,10))==(3,10) else 1)" >nul 2>&1
if not errorlevel 1 set "PYCMD=py -3"
if defined PYCMD goto :found

for /f "delims=" %%p in ('where python 2^>nul') do call :try_exe "%%p"
if defined PYCMD goto :found

for /f "delims=" %%p in ('where python3 2^>nul') do call :try_exe "%%p"
if defined PYCMD goto :found

echo.
echo  ERROR: no se encontro un Python 3.10 o superior utilizable.
echo.
echo  Que hacer:
echo    1. Instala Python desde https://www.python.org/downloads/windows/
echo       (elige "Windows installer (64-bit)", version 3.10 a 3.12).
echo    2. Durante la instalacion MARCA la casilla "Add python.exe to PATH".
echo    3. Cierra esta ventana, abre una nueva y vuelve a correr build.bat.
echo.
echo  Nota: si al escribir "python" se abre la Microsoft Store, ese es el stub
echo        del sistema y no sirve para construir. Instala el de python.org.
echo.
pause
exit /b 1

:found
echo Usando Python: %PYCMD%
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
"%~1" -c "import sys; raise SystemExit(0 if min(sys.version_info[:2],(3,10))==(3,10) else 1)" >nul 2>&1
if errorlevel 1 goto :eof
set PYCMD="%~1"
goto :eof
