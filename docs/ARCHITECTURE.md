# Arquitectura DDD de Human Edge

Human Edge está organizado por **contextos delimitados**. Dentro de cada contexto, el
código se separa en `domain`, `application`, `infrastructure` y `presentation`
solo cuando esa capa existe. La unidad principal de diseño es el negocio, no el
framework ni el tipo de archivo.

```text
kyo/
├── operations/    carga, limpieza, features y consulta de operaciones
├── clients/       actividad, riesgo, leads y correcciones de clientes
├── pricing/       probabilidad, recomendación y modelo de spread
├── quotes/        ciclo de vida y persistencia de cotizaciones
├── market/        datos FX y volatilidad
├── reports/       generación y persistencia local de reportes FX
├── forecasting/   predicción de próximas operaciones
├── ai/            conversación de escenarios y proveedor de IA local
└── shared/        estado de proceso, base de datos y primitivas comunes
```

## Regla de dependencias

```text
presentation ──> application ──> domain
       │               │
       └───────────────┴────> infrastructure (adaptadores en la composición)
```

- `domain` contiene políticas y objetos del negocio. No importa FastAPI,
  persistencia, presentación ni casos de uso.
- `application` coordina casos de uso y modelos analíticos; puede consumir
  adaptadores explícitos de infraestructura.
- `infrastructure` contiene SQLite, APIs externas, archivos y runtimes de IA.
- `presentation` traduce HTTP a llamadas del sistema y conserva el contrato
  público `/api/*`.
- `kyo/bootstrap.py` es la raíz de composición. `main.py` y `launcher.py` son
  adaptadores de entrada compatibles con los comandos y el ejecutable actuales.

## Lenguaje ubicuo

- **Operación:** transacción FX ejecutada e importada desde Excel/CSV.
- **Cotización:** propuesta capturada manualmente o por IA; puede ser aceptada,
  rechazada o negociada.
- **Perfil de cliente:** agregados y señales de comportamiento derivados de sus
  operaciones.
- **Oferta:** producto, monto, spread y contexto usados para simular pricing.
- **Pronóstico destacado:** probabilidad de una próxima operación por cliente.
- **Reporte FX:** análisis de cumplimiento contra metas comerciales cargadas localmente.

## Cómo extender el sistema

1. Ubicar la capacidad en un contexto existente o crear uno nuevo.
2. Modelar primero reglas y tipos en `domain` sin dependencias externas.
3. Crear el caso de uso en `application`.
4. Implementar persistencia o proveedores en `infrastructure`.
5. Exponerlo desde `presentation` y registrarlo en `kyo/bootstrap.py`.
6. Mantener estable el contrato HTTP o versionarlo explícitamente.

Los módulos duplicados de la arquitectura anterior (`src`, `services`,
`pipeline`, `db` y `api`) fueron retirados; no deben reintroducirse como rutas
de importación.
