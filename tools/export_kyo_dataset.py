"""Exporta localmente todos los outputs procesados de Human Edge a un solo Excel.

Ejemplos:
    python tools/export_kyo_dataset.py data/demo_operations.xlsx
    python tools/export_kyo_dataset.py mi_libro.xlsx --output salida.xlsx

El script ejecuta el mismo pipeline que la aplicacion y usa la misma funcion de
exportacion que el endpoint /api/data/export?dataset=compiled.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kyo.operations.application import clean, features, ingest, payload, profile  # noqa: E402
from kyo.operations.application.export import build_kyo_workbook  # noqa: E402
from kyo.pricing.application.model import train_spread_benchmark_model  # noqa: E402
from kyo.forecasting.application.service import train_featured_models  # noqa: E402


def compile_file(input_path: Path, output_path: Path, calendar_days: int = 31) -> Path:
    raw = input_path.read_bytes()
    ingested = ingest.load(raw, input_path.name)
    cleaned = clean.normalize(ingested)
    tx_features, client_features = features.build(cleaned)
    profiles = profile.score(client_features)

    print(f"[1/4] Pipeline listo: {len(cleaned.df):,} operaciones")
    spread_model = train_spread_benchmark_model(tx_features, profiles)
    print(f"[2/4] Modelo spread: {spread_model.get('model_type', 'sin modelo')}")
    # El exportador no modifica el modelo persistido de la aplicacion.
    featured_model = train_featured_models(cleaned.df, incremental=False, persist=False)
    print(f"[3/4] Modelo operacion: {featured_model.get('message', 'sin modelo')}")
    frontend_payload = payload.build(input_path.name, cleaned, tx_features, profiles, spread_model)

    content = build_kyo_workbook(
        clean=cleaned.df,
        tx_features=tx_features,
        client_features=client_features,
        profiles=profiles,
        payload=frontend_payload,
        spread_model_results=spread_model,
        featured_model=featured_model,
        filename=input_path.name,
        calendar_start=date.today(),
        calendar_days=calendar_days,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(content)
    print(f"[4/4] Excel generado: {output_path.resolve()}")
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Compila todos los outputs de Human Edge en un Excel")
    parser.add_argument("input", type=Path, help="Libro Excel/CSV de operaciones que procesa Human Edge")
    parser.add_argument("--output", "-o", type=Path, default=None, help="Ruta del .xlsx resultante")
    parser.add_argument("--calendar-days", type=int, default=31, help="Dias calendario futuros a exportar")
    args = parser.parse_args()

    if not args.input.exists():
        parser.error(f"No existe el archivo: {args.input}")
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    output = args.output or Path(f"he_dataset_compilado_{stamp}.xlsx")
    compile_file(args.input, output, args.calendar_days)


if __name__ == "__main__":
    main()
