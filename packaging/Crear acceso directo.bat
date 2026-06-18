@echo off
REM Crea un acceso directo "KYO" en el Escritorio del usuario, apuntando al
REM KYO.exe de ESTA carpeta (sea cual sea su ubicacion).
setlocal
set "HERE=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$d=[Environment]::GetFolderPath('Desktop'); $w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut((Join-Path $d 'KYO.lnk')); $s.TargetPath=(Join-Path '%HERE%' 'KYO.exe'); $s.WorkingDirectory='%HERE%'; $ico=(Join-Path '%HERE%' '_internal\kyo.ico'); if (Test-Path $ico) { $s.IconLocation=$ico }; $s.Save()"
echo.
echo  Listo: se creo el acceso directo "KYO" en tu Escritorio.
echo  Desde ahora abre KYO con doble clic en ese icono.
echo.
pause
