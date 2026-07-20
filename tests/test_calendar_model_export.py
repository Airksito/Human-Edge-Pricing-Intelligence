from datetime import date
import ast
import importlib.util
from pathlib import Path

import pandas as pd

from kyo.forecasting.application.service import (
    FEATURES,
    predict_featured_calendar_detailed,
    train_featured_models,
)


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
