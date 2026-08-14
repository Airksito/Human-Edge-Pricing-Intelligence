from datetime import date
import ast
import asyncio
import importlib.util
from io import BytesIO
from pathlib import Path

import pandas as pd

from kyo.forecasting.application.detailed_export import (
    EXPORT_COLUMNS as APP_EXPORT_COLUMNS,
    build_detailed_calendar_workbook,
)
from kyo.forecasting.application.service import (
    FEATURES,
    _dominant_channel,
    predict_featured_calendar,
    predict_featured_calendar_detailed,
    train_featured_models,
)
from kyo.forecasting.presentation.api import export_detailed_calendar
from kyo.shared.application.state import DataStatus, app_state


def _operations() -> pd.DataFrame:
    rows = []
    days = pd.bdate_range("2026-01-02", "2026-05-29")
    for idx, day in enumerate(days):
        if idx % 3 == 0:
            rows.append({
                "cu": "C1", "nombre_cliente": "Cliente 1", "fecha_laboral": day,
                "volumen_usd": 100_000 + idx, "tipo_ope": "Compra", "producto": "Spot",
            })
        if idx % 5 == 0:
            rows.append({
                "cu": "C2", "nombre_cliente": "Cliente 2", "fecha_laboral": day,
                "volumen_usd": 250_000 + idx, "tipo_ope": "Venta", "producto": "Forward",
            })
    return pd.DataFrame(rows)


def test_main_calendar_excludes_clients_older_than_five_months():
    clean = pd.DataFrame([
        {"cu": "ACTIVE", "fecha_laboral": "2026-03-10", "volumen_usd": 10_000,
         "tipo_ope": "Compra", "producto": "Spot"},
        {"cu": "STALE", "fecha_laboral": "2026-03-09", "volumen_usd": 10_000,
         "tipo_ope": "Compra", "producto": "Spot"},
    ])

    result = predict_featured_calendar(
        clean, None, date(2026, 8, 10), date(2026, 8, 10),
        today=date(2026, 8, 10), threshold=0.0, recent_months=5,
    )
    clients = {row["cu"] for row in result["days"]["2026-08-10"]}

    assert "ACTIVE" in clients
    assert "STALE" not in clients


def test_detailed_calendar_exposes_features_and_both_models():
    clean = _operations()
    model = train_featured_models(clean, incremental=False, persist=False)
    assert model["trained"]

    result = predict_featured_calendar_detailed(
        clean, model, date(2026, 6, 1), date(2026, 6, 12), recent_months=6
    )

    assert not result.empty
    assert set(FEATURES).issubset(result.columns)
    assert {
        "fecha", "cu", "prob_logreg", "prob_gradient_boosting",
        "prob_ensemble", "ranking_fecha", "operacion_real",
    }.issubset(result.columns)
    expected = 0.5 * result["prob_logreg"] + 0.5 * result["prob_gradient_boosting"]
    assert (result["prob_ensemble"] - expected).abs().max() < 1e-12
    assert result.groupby("fecha")["ranking_fecha"].min().eq(1).all()


def test_detailed_calendar_is_causal_for_future_window():
    clean = _operations()
    model = train_featured_models(clean, incremental=False, persist=False)
    result = predict_featured_calendar_detailed(
        clean, model, date(2026, 6, 1), date(2026, 6, 5), recent_months=6
    )

    # No future operation exists in the source after May 29.
    assert result["operacion_real"].eq(0).all()
    assert result["days_since_last"].ge(1).all()


def test_tools_export_is_standalone_and_contains_the_model():
    path = (
        Path(__file__).resolve().parents[1]
        / "tools" / "calendar_model_export" / "export_calendar_model.py"
    )
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imported_roots = {
        alias.name.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    imported_roots.update(
        (node.module or "").split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    )
    assert "kyo" not in imported_roots

    spec = importlib.util.spec_from_file_location("standalone_calendar_export", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    assert len(module.FEATURES) == 12
    assert callable(module.normalize_operations)
    assert callable(module.build_training_set)
    assert callable(module.train_featured_models)
    assert callable(module.predict_featured_calendar_detailed)


def test_export_calendar_is_a_single_detailed_sheet(tmp_path):
    path = (
        Path(__file__).resolve().parents[1]
        / "tools" / "calendar_model_export" / "export_calendar_model.py"
    )
    spec = importlib.util.spec_from_file_location("calendar_matrix_export", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)

    clean = _operations()
    model = module.train_featured_models(clean)
    predictions = module.predict_featured_calendar_detailed(
        clean, model, date(2026, 6, 1), date(2026, 6, 5), recent_months=6
    )
    output = tmp_path / "calendar.xlsx"
    module._build_workbook(output, predictions)

    workbook = pd.ExcelFile(output)
    assert workbook.sheet_names == ["Calendario"]
    exported = pd.read_excel(output, sheet_name="Calendario")
    assert exported.columns.tolist() == module.EXPORT_COLUMNS
    assert len(exported) == clean["cu"].nunique() * 5
    assert set(exported["clasificacion_50"]) <= {"Probable", "No probable"}
    expected_difference = (
        exported["prob_gradient_boosting"] - exported["prob_logreg"]
    )
    assert (
        exported["diferencia_gb_logreg"] - expected_difference
    ).abs().max() < 1e-12


def test_data_tab_calendar_export_preserves_the_28_columns(tmp_path):
    clean = _operations()
    model = train_featured_models(clean, incremental=False, persist=False)
    predictions = predict_featured_calendar_detailed(
        clean, model, date(2026, 6, 1), date(2026, 6, 5), recent_months=6
    )
    output = tmp_path / "calendar_data_tab.xlsx"
    output.write_bytes(build_detailed_calendar_workbook(predictions))

    workbook = pd.ExcelFile(output)
    assert workbook.sheet_names == ["Calendario"]
    exported = pd.read_excel(output, sheet_name="Calendario")
    assert exported.columns.tolist() == APP_EXPORT_COLUMNS
    assert len(APP_EXPORT_COLUMNS) == 28
    assert APP_EXPORT_COLUMNS[4] == "canal"
    assert len(exported) == len(predictions)
    assert set(exported["clasificacion_50"]) <= {
        "Probable", "No probable"
    }


def test_dominant_channel_breaks_ties_with_most_recent_operation():
    group = pd.DataFrame({
        "fecha_laboral": pd.to_datetime(["2026-06-01", "2026-06-02", "2026-07-01", "2026-07-03"]),
        "canal": ["MD", "CE", "MD", "CE"],
    }).sort_values("fecha_laboral")

    assert _dominant_channel(group) == "CE"


def test_data_tab_calendar_endpoint_reports_rows_and_range():
    clean = _operations()
    model = train_featured_models(clean, incremental=False, persist=False)
    app_state.reset()
    try:
        app_state.clean = clean
        app_state.featured_model = model
        app_state.data_status = DataStatus.READY
        response = asyncio.run(
            export_detailed_calendar(months=1, recent_months=6)
        )

        assert response.headers["x-calendar-start"] == "2026-06-01"
        assert int(response.headers["x-calendar-rows"]) > 0
        assert int(response.headers["x-calendar-clients"]) == 2
        exported = pd.read_excel(
            BytesIO(response.body), sheet_name="Calendario"
        )
        assert len(exported) == int(response.headers["x-calendar-rows"])
        assert exported.columns.tolist() == APP_EXPORT_COLUMNS
    finally:
        app_state.reset()


def test_standalone_export_maps_empresa_columns_by_position(tmp_path):
    path = (
        Path(__file__).resolve().parents[1]
        / "tools" / "calendar_model_export" / "export_calendar_model.py"
    )
    spec = importlib.util.spec_from_file_location("positional_empresa_export", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)

    # Encabezados deliberadamente irreconocibles: importa solo la posición.
    raw = pd.DataFrame([[
        "2026-05-01", "60657", "Cliente Posicional", "Spot", "USD",
        "Compra", 100_000, 12, "MD", "T-1", "Mesa FX",
    ]], columns=[f"columna_{i}" for i in range(11)])
    source = tmp_path / "empresa_otra_maquina.xlsx"
    raw.to_excel(source, index=False)

    clean, meta = module._load_operations(
        source, None, "empresa_corporativa"
    )
    assert meta["positional_layout"] == "empresa_corporativa_11"
    assert clean.loc[0, "cu"] == "0000060657"
    assert clean.loc[0, "nombre_cliente"] == "Cliente Posicional"
    assert clean.loc[0, "volumen_usd"] == 100_000


def test_standalone_export_maps_banca_negocio_columns_by_position(tmp_path):
    path = (
        Path(__file__).resolve().parents[1]
        / "tools" / "calendar_model_export" / "export_calendar_model.py"
    )
    spec = importlib.util.spec_from_file_location("positional_negocio_export", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)

    row = [
        "2026-05-02", "Cliente Negocio", "20111111111", "76543", "USD",
        "Venta", "MD", "Banca Negocio", "T-2", 15, 250_000, 500,
        3.7, 3.701, None, None, None, "Trader A", "Cartera A", "Zona",
        "Subzona", "Ejecutivo A", "MX1", "OP1", "2026-05-02", "10:00",
        "TRADING",
    ]
    raw = pd.DataFrame(
        [row], columns=[f"encabezado_distinto_{i}" for i in range(27)]
    )
    source = tmp_path / "negocio_otra_maquina.xlsx"
    raw.to_excel(source, index=False)

    clean, meta = module._load_operations(source, None, "banca_negocio")
    assert meta["positional_layout"] == "banca_negocio_27"
    assert clean.loc[0, "cu"] == "0000076543"
    assert clean.loc[0, "nombre_cliente"] == "Cliente Negocio"
    assert clean.loc[0, "volumen_usd"] == 250_000
    assert clean.loc[0, "producto"] == "Spot"


def test_default_input_ignores_excel_temporary_lock_file(tmp_path):
    path = (
        Path(__file__).resolve().parents[1]
        / "tools" / "calendar_model_export" / "export_calendar_model.py"
    )
    spec = importlib.util.spec_from_file_location("temporary_file_export", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)

    real = tmp_path / "detalle_operaciones.xlsx"
    real.write_bytes(b"real")
    lock = tmp_path / "~$detalle_operaciones.xlsx"
    lock.write_bytes(b"lock")
    module.INPUT_DIR = tmp_path

    assert module._default_input() == real


def test_default_input_prefers_configured_empresa_file(tmp_path):
    path = (
        Path(__file__).resolve().parents[1]
        / "tools" / "calendar_model_export" / "export_calendar_model.py"
    )
    spec = importlib.util.spec_from_file_location("configured_file_export", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)

    empresa = tmp_path / module.FILES["Empresa"]
    empresa.write_bytes(b"empresa")
    (tmp_path / "otro_mas_reciente.xlsx").write_bytes(b"otro")
    module.INPUT_DIR = tmp_path

    assert module._default_input() == empresa
    assert module._default_input("Empresa") == empresa
