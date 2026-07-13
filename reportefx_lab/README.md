# Reportes FX Lab

Laboratorio autónomo para validar Reportes FX antes de integrarlo a Human Edge.
No importa módulos de `kyo`, no usa la base de datos de HE y corre en su propio puerto.

## Ejecutar

```powershell
..\.venv\Scripts\python.exe main.py
```

Luego abre `http://127.0.0.1:8510`.

## Entradas

- Detalle de operaciones: CSV o XLSX, incluido el layout de Banca Negocio.
- Metas/resultados: selecciona explícitamente una de estas variantes antes de cargar:
  - Banca Negocio: CSV mensual con `AÑO, Mes, Meta, ROF, MONTO USD (formateado), Avance, nombres`.
  - Banca Empresa: Excel acumulado con `Level1, Level2, Meta, ROF, Avance`.

En Banca Negocio, el CSV contiene las cifras mensuales oficiales y el cruce usa año, mes y
ejecutivo normalizado. En Banca Empresa, `Level1` identifica el grupo, `Level2` al ejecutivo y
las filas `Total` contienen los consolidados oficiales al corte. El motor separa los tres
granos (ejecutivo, total de grupo y total general) para no duplicar metas ni ROF.

El detalle de operaciones explica ambas variantes por cliente, producto, canal, spread y
tipo de operación. El archivo de metas no se persiste.

## Contexto de Human Edge

Cuando el módulo se abra desde HE, la banca se selecciona automáticamente con la primera
fuente disponible:

1. Parámetro de URL `banca`, `team`, `desk` o `he_banca`.
2. Usuario activo en `window.KYO.user`.
3. Perfil persistido en `localStorage.kyo_user_profile`.

Ejemplos de integración: `/?banca=Banca%20Negocio` y `/?banca=Banca%20Empresa`.
En ese contexto el selector queda bloqueado. Ejecutado como proyecto independiente, conserva
la selección manual.

## Descargas

- Cada gráfico ofrece PNG, SVG y CSV desde su menú **Descargar**.
- El botón **Descargar Excel** genera el libro completo con resumen mensual, avance,
  conciliaciones y fuentes normalizadas.

## Pruebas

```powershell
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
