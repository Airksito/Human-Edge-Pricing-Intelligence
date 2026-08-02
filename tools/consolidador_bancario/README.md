# Herramientas Bancarias

App independiente ubicada en `tools/consolidador_bancario`. Incluye dos módulos
separados:

- **Consolidar operaciones**: carga un detalle por banca y un VPC mensual
  separado, homologa los formatos y genera el consolidado por cliente.
- **Calendario para HE**: tiene su propia zona de arrastre y procesa cada detalle
  de forma independiente con las mismas 27 columnas del export Calendario de HE.
  Un detalle genera un `.xlsx`; varios detalles generan un `.zip` con un Excel
  distinto por cada archivo de origen.

Ambos módulos incluyen un segundo botón **Procesar/Descargar sin nombres** al
lado de la acción principal. Los nombres se usan para procesar los datos, pero
se vacían únicamente en ese Excel final; la columna conserva su encabezado,
posición y estructura.

## Inicio rápido

En Windows, ejecuta `run.bat` o `python launcher.py`. El launcher abre
automáticamente la aplicación en el navegador. La app usa su propio entorno virtual si existe y,
durante desarrollo dentro de este repositorio, también puede usar el `.venv`
ubicado dos niveles arriba.

Para instalarla en cualquier otra carpeta:

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe launcher.py
```

Luego abre `http://127.0.0.1:8765`.

## Qué acepta

- Excel `.xlsx`, `.xls`, `.xlsm` y archivos `.csv`.
- Hasta 30 archivos por consolidación y 60 MB por archivo.
- Formatos Banca Empresa, Banca Corpo, Banca Negocio y Banca Institucional,
  con detección automática.
- VPC antiguo con encabezado en la fila 1 y VPC nuevo con encabezado en la
  fila 5; las variaciones mensuales se resuelven mediante alias.
- Encabezados ubicados dentro de las primeras 20 filas y múltiples hojas de Excel.
- CU normalizado a 10 dígitos en todos los módulos.
- Una operación se conserva cuando `Canal` o `Canal de Atención` identifica MD.

## Salida del consolidador

Sin VPC, genera `Consolidado_Operaciones.xlsx` con:

- `Consolidado`: operaciones homologadas, filtradas a Mesa de Dinero y sin duplicados exactos.
- `Resumen`: trazabilidad por archivo, filas procesadas, formato y advertencias.

Cuando se carga un VPC, genera:

- `Consolidado`: una fila por CU con métricas 2026/2025 y atributos VPC.
- `Operaciones_Unificadas`: detalles homologados de las cuatro bancas.
- `VPC_Limpia`: campos relevantes del VPC, normalizados y deduplicados por CU.
- `Resumen`: trazabilidad, fechas de corte y conteos.

En Institucional, `Sectorista` es el `TRADER`; `Nivel 1` es cartera y `Nivel 2`
se conserva como segundo nivel. `ROF_VPC_*` se exporta como referencia externa
y nunca reemplaza el ROF calculado desde operaciones. Los flujos Izipay se
mantienen en columnas `IZI_IBK_*` e `IZI_OB_*`.

Las consolidaciones extensas se ejecutan como trabajos en segundo plano y la
interfaz muestra la hoja que se está escribiendo y su porcentaje de avance.

La aplicación no importa módulos, datos ni servicios de HE.

## Salida del Calendario para HE

Cada archivo de origen se normaliza, entrena y proyecta por separado. El Excel
resultante contiene una sola hoja `Calendario` y conserva, en este orden:

`fecha`, `dia_semana`, `cu`, `nombre_cliente`, `operacion_real`,
`direccion_esperada`, `producto_esperado`, `monto_estimado_usd`,
`days_since_last`, `ops_7d`, `ops_30d`, `ops_90d`, `dow_rate`, `month_end`,
`avg_gap_days`, `ops_so_far`, `log_avg_volume`, `cadence_due`, `dom_rate`,
`wom_dow_rate`, `prob_logreg`, `prob_gradient_boosting`, `prob_ensemble`,
`ranking_fecha`, `modelo_usado`, `clasificacion_50` y
`diferencia_gb_logreg`.

El módulo usa el motor autocontenido de `tools/calendar_model_export`; no importa
el paquete `kyo` ni modifica datos o modelos persistidos de HE.
