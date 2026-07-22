# Export auditable del modelo de Calendario

La carpeta es autocontenida y el ejecutable no importa ningún módulo de KYO:

```text
tools/calendar_model_export/
├── export_calendar_model.py
├── requirements.txt
├── inputs/
└── outputs/
```

`export_calendar_model.py` incluye en un único archivo:

- lectura de Excel/CSV y normalización de columnas;
- mapeo por posición física, independiente del texto de los encabezados;
- filtro del canal Mesa de Dinero y validación de operaciones;
- construcción del dataset causal día-cliente;
- las 12 features del Calendario;
- LogisticRegression con estandarización;
- GradientBoostingClassifier;
- ensemble 50/50 y fallback heurístico;
- predicción diaria por cliente;
- creación y formato del Excel.

El Excel generado contiene una sola hoja llamada `Calendario`, con una fila por
combinación cliente-fecha. Incluye, en este orden:

`fecha`, `dia_semana`, `cu`, `nombre_cliente`, `operacion_real`,
`direccion_esperada`, `producto_esperado`, `monto_estimado_usd`, las 12
features causales, `prob_logreg`, `prob_gradient_boosting`, `prob_ensemble`,
`ranking_fecha`, `modelo_usado`, `clasificacion_50` y
`diferencia_gb_logreg`.

## Instalación independiente

Requiere Python 3.10 o superior. La carpeta puede copiarse fuera del
repositorio. Desde ella:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

En Windows:

```bat
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

## Uso rápido

Al inicio de `export_calendar_model.py` se encuentra el bloque editable de
configuración:

```python
folderPath = Path(r"C:\ruta\a\inputs")

FILES = {
    "Empresa": "Detalle de Operaciones_Empresa.xlsx",
    "Corpo": "Detalle de Operaciones_Corpo.xlsx",
    "VPC": "Clientes-VPC.xlsx",
}
```

Se puede seleccionar un archivo configurado por su nombre:

```bash
python export_calendar_model.py --file-key Empresa
python export_calendar_model.py --file-key Corpo
python export_calendar_model.py --file-key VPC
```

También se puede colocar el detalle de operaciones en `inputs/` y ejecutar
desde la raíz:

```bash
.venv/bin/python tools/calendar_model_export/export_calendar_model.py
```

Sin argumentos se intenta usar primero `DEFAULT_FILE_KEY` de la carpeta
configurada. Si no está disponible, se usa el archivo `.xlsx`, `.xls` o `.csv`
más reciente de `inputs/`, ignorando archivos temporales de Excel que empiecen
por `~$`. El resultado se guarda automáticamente en `outputs/`.

También se puede indicar un archivo y una ventana:

```bash
.venv/bin/python tools/calendar_model_export/export_calendar_model.py \
  tools/calendar_model_export/inputs/detalle_operaciones.xlsx \
  --start 2026-07-01 \
  --end 2026-08-31
```

Opciones:

- `--sheet "Detalle Operaciones"` selecciona una hoja.
- `--schema auto|empresa_corporativa|banca_negocio` fuerza el esquema.
- `--months 2` define la ventana cuando no se usa `--end`.
- `--recent-months 6` filtra clientes inactivos; `0` incluye todos.

El modelo se entrena desde cero con el archivo de `inputs/`; no lee ni modifica
ningún modelo persistido de Human Edge.

## Orden posicional de los archivos

El texto del encabezado no se utiliza cuando el archivo coincide con una de las
plantillas soportadas. El modo `auto` selecciona el layout por cantidad de
columnas:

- Empresa/Corporativa compacta: 11 columnas.
- Empresa/Corporativa ampliada: 25 columnas.
- Banca Negocio: 27 columnas.

Las columnas deben conservar el orden de su plantilla. Para evitar cualquier
ambigüedad en otra máquina se puede ejecutar, por ejemplo:

```bash
python export_calendar_model.py --schema empresa_corporativa
```

o:

```bash
python export_calendar_model.py --schema banca_negocio
```
