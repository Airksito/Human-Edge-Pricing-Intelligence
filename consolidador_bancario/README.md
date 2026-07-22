# Consolidador Bancario

App independiente para cargar múltiples detalles de operaciones FX, homologar los formatos de distintas bancas/carteras y descargar un solo Excel auditable.

## Inicio rápido

En Windows, ejecuta `run.bat`. La app usa su propio entorno virtual si existe y, durante desarrollo dentro de este repositorio, también puede usar el `.venv` ubicado un nivel arriba.

Para instalarla en cualquier otra carpeta:

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py
```

Luego abre `http://127.0.0.1:8765`.

## Qué acepta

- Excel `.xlsx`, `.xls`, `.xlsm` y archivos `.csv`.
- Hasta 30 archivos por consolidación y 60 MB por archivo.
- Formatos Empresa/Corporativa y Banca Negocio, con detección automática.
- Encabezados ubicados dentro de las primeras 20 filas y múltiples hojas de Excel.

## Salida

Genera `Consolidado_Operaciones.xlsx` con:

- `Consolidado`: operaciones homologadas, filtradas a Mesa de Dinero y sin duplicados exactos.
- `Resumen`: trazabilidad por archivo, filas procesadas, formato y advertencias.

La aplicación no importa módulos, datos ni servicios de HE.
