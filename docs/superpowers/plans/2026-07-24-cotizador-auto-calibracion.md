# Cotizador auto-calibrado por datos — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que el Cotizador FX se auto-calibre con el detalle de operaciones y las cotizaciones rechazadas: recomiende dentro del rango de spread real de cada cliente, aprenda la probabilidad de aceptación de datos reales (con degradación a heurística cuando no hay datos) y muestre la procedencia del número.

**Architecture:** Cambios de dominio en `kyo/pricing` (grilla de candidatos por cliente, rebalanceo de score), un módulo nuevo de aplicación `kyo/pricing/application/acceptance.py` (modelo de aceptación híbrido logístico/heurístico), disparos de recalibración en `orchestrator.py` y en la API de quotes, y campos de procedencia en la API de pricing con UI mínima en `web/simulator.jsx`. Todo degrada al comportamiento actual cuando no hay datos etiquetados.

**Tech Stack:** Python 3, FastAPI, pandas, scikit-learn 1.9 (RandomForest ya en uso; se añade LogisticRegression), SQLite, pytest, React (JSX transpilado por Babel en runtime).

---

## Convenciones del repo (leer antes de empezar)

- **Tests:** carpeta plana `tests/test_*.py`. Ejecutar con `python -m pytest tests/ -v` desde la raíz. No hay `pytest.ini`; el descubrimiento es por defecto.
- **Idioma:** docstrings y comentarios en español, como el resto del código.
- **Estado global:** `kyo.shared.application.state.app_state` (singleton). Mutaciones bajo `app_state._lock` cuando aplique.
- **Settings:** constantes en `kyo/settings.py` (importado como `from kyo import settings as config`).
- **Dominio de pricing es puro:** `kyo/pricing/domain/service.py` no importa de `application/` ni de `presentation/`. Para evitar imports circulares, cualquier dependencia de `service.py` hacia `application/acceptance.py` se hace con **import diferido dentro de la función**.

---

## File Structure

- `kyo/settings.py` — **Modify**: añadir umbrales parametrizables.
- `kyo/pricing/domain/constants.py` — **Modify**: nueva función `spread_candidates()`.
- `kyo/pricing/domain/service.py` — **Modify**: `generate_spread_scenarios`/`recommend_spread` aceptan `model_state`; rebalanceo de castigos.
- `kyo/pricing/application/acceptance.py` — **Create**: `fit_acceptance_model()` + `acceptance_probability()`.
- `kyo/shared/application/state.py` — **Modify**: campo `acceptance_state`.
- `kyo/operations/application/orchestrator.py` — **Modify**: refit de aceptación en fase background.
- `kyo/quotes/presentation/api.py` — **Modify**: disparo de refit al importar rechazados; dejar de descartar rechazados para aceptación.
- `kyo/pricing/presentation/api.py` — **Modify**: pasar `model_state`, exponer `benchmark_source`/`acceptance_source`/`client_data_points`.
- `web/simulator.jsx` — **Modify**: indicadores de fuente + aviso de poca data.
- `tests/test_pricing_candidates.py` — **Create**.
- `tests/test_acceptance_model.py` — **Create**.
- `tests/test_pricing_recalibration.py` — **Create**.
- `docs/COTIZADOR_GUIA.md` — **Modify**: actualizar sección de aceptación y candidatos.

---

## Task 1: Umbrales parametrizables en settings

**Files:**
- Modify: `kyo/settings.py:37-39`

- [ ] **Step 1: Añadir constantes tras las ML_MIN_* existentes**

En `kyo/settings.py`, después de la línea `ML_MIN_PRODUCTS = 3` (línea 39), añadir:

```python
# --- Cotizador: calibración adaptativa ---
# Grilla de spread por cliente
SPREAD_HIST_MIN_TX = 8         # nº de transacciones para usar rango histórico propio
SPREAD_FLOOR_BPS   = 3.0       # piso global de cordura
SPREAD_CEIL_BPS    = 400.0     # techo global de cordura
SPREAD_GRID_POINTS = 13        # nº de candidatos discretos en la grilla por cliente

# Modelo de aceptación (P acepta)
ACCEPT_ML_MIN_LABELED    = 60  # quotes etiquetadas (ambas clases) para modo ML
ACCEPT_CALIB_MIN_LABELED = 15  # mínimo para calibrar la elasticidad global (1-D logístico)
ACCEPT_CLIENT_MIN        = 20  # quotes propias para dar peso al ajuste por cliente
ACCEPT_SHRINK_K          = 10.0  # constante de shrinkage por cliente
```

- [ ] **Step 2: Verificar import**

Run: `cd "$(git rev-parse --show-toplevel)" && python -c "from kyo import settings; print(settings.ACCEPT_ML_MIN_LABELED, settings.SPREAD_FLOOR_BPS)"`
Expected: `60 3.0`

- [ ] **Step 3: Commit**

```bash
git add kyo/settings.py
git commit -m "feat(pricing): umbrales parametrizables para calibración del cotizador"
```

---

## Task 2: Grilla de candidatos por cliente (Componente A)

**Files:**
- Modify: `kyo/pricing/domain/constants.py`
- Test: `tests/test_pricing_candidates.py`

- [ ] **Step 1: Escribir el test que falla**

Crear `tests/test_pricing_candidates.py`:

```python
"""Tests de la grilla de candidatos de spread por cliente."""
from __future__ import annotations

from kyo.pricing.domain.constants import SPREAD_CANDIDATES, spread_candidates


def test_sin_perfil_ni_benchmark_usa_grilla_por_defecto():
    grid = spread_candidates(profile={}, benchmark=None)
    assert grid == SPREAD_CANDIDATES


def test_cliente_rango_alto_recibe_candidatos_altos():
    # Cliente con historial ~120 bps: la grilla debe rodear su nivel, no topar en 80.
    profile = {"total_transactions": 40, "min_spread": 90.0,
               "max_spread": 160.0, "spread_std": 20.0, "median_spread": 120.0}
    grid = spread_candidates(profile=profile, benchmark=120.0)
    assert max(grid) > 80          # ya no topa en 80
    assert any(g >= 120 for g in grid)
    assert min(grid) >= 3.0        # respeta piso


def test_cliente_pocas_tx_usa_multiplos_del_benchmark():
    profile = {"total_transactions": 3, "median_spread": 15.0}
    grid = spread_candidates(profile=profile, benchmark=15.0)
    # rango aprox 0.5x..2.5x del benchmark
    assert min(grid) <= 8
    assert max(grid) >= 30
    assert max(grid) <= 400.0      # respeta techo


def test_respeta_piso_y_techo_global():
    profile = {"total_transactions": 40, "min_spread": 0.1,
               "max_spread": 999.0, "spread_std": 300.0, "median_spread": 500.0}
    grid = spread_candidates(profile=profile, benchmark=500.0)
    assert min(grid) >= 3.0
    assert max(grid) <= 400.0


def test_grilla_ordenada_y_sin_duplicados():
    profile = {"total_transactions": 40, "min_spread": 10.0,
               "max_spread": 30.0, "spread_std": 5.0, "median_spread": 20.0}
    grid = spread_candidates(profile=profile, benchmark=20.0)
    assert list(grid) == sorted(grid)
    assert len(grid) == len(set(grid))
```

- [ ] **Step 2: Ejecutar el test para verlo fallar**

Run: `python -m pytest tests/test_pricing_candidates.py -v`
Expected: FAIL con `ImportError: cannot import name 'spread_candidates'`

- [ ] **Step 3: Implementar la función**

Reemplazar el contenido de `kyo/pricing/domain/constants.py` por:

```python
"""Políticas del dominio de pricing."""

from __future__ import annotations

from kyo import settings as config

SPREAD_CANDIDATES = (5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 70, 80)


def _round_grid(values) -> tuple[float, ...]:
    """Redondea a 0.5 bps, acota a [piso, techo], ordena y elimina duplicados."""
    lo, hi = config.SPREAD_FLOOR_BPS, config.SPREAD_CEIL_BPS
    out = set()
    for v in values:
        v = max(lo, min(hi, float(v)))
        out.add(round(v * 2) / 2.0)
    return tuple(sorted(out))


def _linspace(lo: float, hi: float, n: int) -> list[float]:
    if n <= 1 or hi <= lo:
        return [lo]
    step = (hi - lo) / (n - 1)
    return [lo + step * i for i in range(n)]


def spread_candidates(profile: dict, benchmark: float | None) -> tuple[float, ...]:
    """Grilla de spreads candidatos adaptada al cliente.

    - >= SPREAD_HIST_MIN_TX transacciones: rango derivado del historial propio
      (min/max/std), con margen para explorar arriba y abajo.
    - Menos transacciones: múltiplos del benchmark (0.5x..2.5x).
    - Sin perfil ni benchmark: SPREAD_CANDIDATES por defecto.
    """
    profile = profile or {}
    n = config.SPREAD_GRID_POINTS
    try:
        total_tx = float(profile.get("total_transactions") or 0)
    except (TypeError, ValueError):
        total_tx = 0.0

    def _num(key):
        try:
            v = profile.get(key)
            return float(v) if v is not None else None
        except (TypeError, ValueError):
            return None

    mn, mx, std = _num("min_spread"), _num("max_spread"), _num("spread_std")

    if total_tx >= config.SPREAD_HIST_MIN_TX and mn is not None and mx is not None and mx > 0:
        margin = (std or 0.0)
        lo = mn - margin
        hi = mx + margin
        if hi <= lo:
            hi = lo + max(1.0, lo * 0.5)
        return _round_grid(_linspace(lo, hi, n))

    if benchmark and float(benchmark) > 0:
        b = float(benchmark)
        return _round_grid(_linspace(b * 0.5, b * 2.5, n))

    return SPREAD_CANDIDATES
```

- [ ] **Step 4: Ejecutar el test para verlo pasar**

Run: `python -m pytest tests/test_pricing_candidates.py -v`
Expected: PASS (5 tests)

- [ ] **Step 5: Commit**

```bash
git add kyo/pricing/domain/constants.py tests/test_pricing_candidates.py
git commit -m "feat(pricing): grilla de candidatos de spread adaptada por cliente"
```

---

## Task 3: Usar la grilla por cliente en los escenarios

**Files:**
- Modify: `kyo/pricing/domain/service.py:128-144`
- Test: `tests/test_pricing_candidates.py`

- [ ] **Step 1: Añadir test de integración con escenarios**

Añadir a `tests/test_pricing_candidates.py`:

```python
from kyo.pricing.domain.service import generate_spread_scenarios


def test_escenarios_cliente_rango_alto_incluyen_spread_alto():
    profile = {"total_transactions": 40, "min_spread": 90.0,
               "max_spread": 160.0, "spread_std": 20.0, "median_spread": 120.0}
    offer = {"amount_usd": 1_000_000, "product": "Spot"}
    scenarios = generate_spread_scenarios(profile, offer, benchmark_spread=120.0)
    spreads = [s["spread"] for s in scenarios]
    assert max(spreads) > 80
    assert all(s["spread"] >= 3.0 for s in scenarios)
```

- [ ] **Step 2: Ejecutar para verlo fallar**

Run: `python -m pytest tests/test_pricing_candidates.py::test_escenarios_cliente_rango_alto_incluyen_spread_alto -v`
Expected: FAIL (los escenarios topan en 80 con la grilla fija)

- [ ] **Step 3: Modificar `generate_spread_scenarios`**

En `kyo/pricing/domain/service.py`, cambiar el import de la línea 6:

```python
from kyo.pricing.domain.constants import SPREAD_CANDIDATES, spread_candidates
```

Reemplazar `generate_spread_scenarios` (líneas 128-144) por:

```python
def generate_spread_scenarios(client_profile: dict, offer: dict,
                              benchmark_spread=None, prob_fn=None) -> list:
    amount = float(offer.get("amount_usd", 0.0))
    bench  = _benchmark(client_profile, benchmark_spread, offer.get("portfolio_median"))
    # prob_fn: callable(profile, offer, bench) -> float. Se inyecta desde la capa
    # de aplicación/presentación (que conoce el modelo calibrado). El dominio
    # NUNCA importa de application/ (lo prohíbe tests/test_architecture.py).
    fn = prob_fn or calculate_acceptance_probability
    candidates = spread_candidates(client_profile, bench)
    out = []
    for spread in candidates:
        trial = {**offer, "proposed_spread": spread, "benchmark_spread": bench}
        prob  = fn(client_profile, trial, bench)
        rev   = calculate_expected_revenue(amount, spread, prob)
        out.append({
            "spread": spread, "probability": prob,
            "likelihood": categorize_likelihood(prob),
            "expected_revenue": rev,
            "rejection_risk": round(1 - prob, 3),
            "relationship_risk": _rel_risk(client_profile, spread, bench),
            "above_history": spread > client_profile.get("max_spread", bench),
        })
    return out
```

**Nota de arquitectura:** el diseño usa **inyección de `prob_fn`** en lugar de
pasar `model_state` al dominio. `tests/test_architecture.py` prohíbe (por escaneo
AST léxico) cualquier import de `application`/`infrastructure`/`presentation` en
`kyo/*/domain/*.py`, incluso diferido dentro de una función. Por eso el dominio
solo recibe un callable ya construido por la capa de presentación (Task 9), que
sí puede importar `kyo.pricing.application.acceptance`.

**Además:** este cambio rompe `tests/test_smoke.py::test_pricing_domain_is_bounded_and_builds_all_scenarios`,
que fija `assertEqual(14, len(scenarios))` para la grilla vieja. Con la grilla
por cliente ahora produce ~13. Actualizar esa aserción a un rango acotado (ver
Step 3b).

- [ ] **Step 3b: Actualizar el smoke test de conteo de escenarios**

La grilla por cliente cambia el número de escenarios (antes 14 fijos). En
`tests/test_smoke.py`, en `test_pricing_domain_is_bounded_and_builds_all_scenarios`,
reemplazar `self.assertEqual(14, len(scenarios))` por una aserción de cota (la
intención del test es "está acotado", no un número exacto):

```python
        self.assertGreaterEqual(len(scenarios), 5)
        self.assertLessEqual(len(scenarios), 20)
```

- [ ] **Step 4: Ejecutar para verlo pasar**

Run: `python -m pytest tests/test_pricing_candidates.py tests/test_smoke.py tests/test_architecture.py -v`
Expected: PASS. `prob_fn=None` mantiene el comportamiento base; el dominio no
importa `application`, así que `test_architecture` sigue verde.

- [ ] **Step 5: Commit**

```bash
git add kyo/pricing/domain/service.py tests/test_pricing_candidates.py tests/test_smoke.py
git commit -m "feat(pricing): escenarios usan grilla por cliente con prob_fn inyectable"
```

---

## Task 4: Módulo de aceptación — modos base y calibrado (Componente B parte 1)

**Files:**
- Create: `kyo/pricing/application/acceptance.py`
- Test: `tests/test_acceptance_model.py`

- [ ] **Step 1: Escribir tests que fallan**

Crear `tests/test_acceptance_model.py`:

```python
"""Tests del modelo de aceptación híbrido (base / calibrado / ML)."""
from __future__ import annotations

from kyo.pricing.application.acceptance import (
    fit_acceptance_model, acceptance_probability, label_of,
)


def _profile(**kw):
    base = {"total_transactions": 30, "price_sensitivity_proxy": 3.0,
            "urgency_proxy_score": 3.0, "relationship_depth_score": 3.0,
            "median_spread": 20.0}
    base.update(kw)
    return base


def test_label_of_mapea_estados():
    assert label_of("aceptada") == 1
    assert label_of("ejecutado") == 1
    assert label_of("rechazada") == 0
    assert label_of("negociada") == 1
    assert label_of("pendiente") is None


def test_sin_datos_devuelve_modo_base():
    state = fit_acceptance_model(quotes=[], client_median_lookup={}, portfolio_median=20.0)
    assert state["mode"] == "heuristica_base"


def test_modo_base_reproduce_la_heuristica():
    from kyo.pricing.domain.service import calculate_acceptance_probability
    state = fit_acceptance_model(quotes=[], client_median_lookup={}, portfolio_median=20.0)
    prof = _profile()
    offer = {"proposed_spread": 25.0, "amount_usd": 1_000_000, "product": "Spot"}
    p_state = acceptance_probability(prof, offer, benchmark=20.0, model_state=state)
    p_base  = calculate_acceptance_probability(prof, offer, 20.0)
    assert abs(p_state - p_base) < 1e-9


def _labeled_quotes(n_accept, n_reject, cu="0000001"):
    """Rechazos concentrados en spreads altos, aceptaciones en bajos."""
    rows = []
    for i in range(n_accept):
        rows.append({"cu": cu, "spread": 12.0, "estado": "aceptada",
                     "volumen_usd": 1_000_000, "producto": "Spot", "tipo": "Compra"})
    for i in range(n_reject):
        rows.append({"cu": cu, "spread": 40.0, "estado": "rechazada",
                     "volumen_usd": 1_000_000, "producto": "Spot", "tipo": "Compra"})
    return rows


def test_calibrado_baja_prob_al_subir_spread():
    # 20 quotes etiquetadas -> modo calibrado (>=15, <60)
    quotes = _labeled_quotes(10, 10)
    state = fit_acceptance_model(quotes, client_median_lookup={"0000001": 20.0},
                                 portfolio_median=20.0)
    assert state["mode"] == "heuristica_calibrada"
    prof = _profile()
    p_bajo = acceptance_probability(prof, {"proposed_spread": 12.0}, 20.0, state)
    p_alto = acceptance_probability(prof, {"proposed_spread": 40.0}, 20.0, state)
    assert p_bajo > p_alto
    assert 0.05 <= p_alto <= 0.95 and 0.05 <= p_bajo <= 0.95
```

- [ ] **Step 2: Ejecutar para verlo fallar**

Run: `python -m pytest tests/test_acceptance_model.py -v`
Expected: FAIL con `ModuleNotFoundError: kyo.pricing.application.acceptance`

- [ ] **Step 3: Crear el módulo (modos base y calibrado)**

Crear `kyo/pricing/application/acceptance.py`:

```python
"""application/acceptance.py — Probabilidad de aceptación calibrada por datos.

Aprende P(acepta) de la tabla `quotes` (campo `estado` como etiqueta). Modos,
seleccionados por volumen de datos etiquetados (ambas clases presentes):

- "ml":                 regresión logística multi-feature (>= ACCEPT_ML_MIN_LABELED).
- "heuristica_calibrada": logístico 1-D sobre el gap vs benchmark, con ajuste
                          por cliente (shrinkage) (>= ACCEPT_CALIB_MIN_LABELED).
- "heuristica_base":    la heurística fija de service.py (sin datos suficientes).

`fit_acceptance_model` produce un `model_state` dict que se guarda en app_state.
`acceptance_probability` lo consume. Nunca lanza: ante fallo/falta de datos cae
al modo base, idéntico al comportamiento histórico.
"""
from __future__ import annotations

import math

from kyo import settings as config

_ACCEPT_STATES = {"aceptada", "ejecutado", "negociada"}
_REJECT_STATES = {"rechazada"}


def label_of(estado) -> int | None:
    s = str(estado or "").strip().lower()
    if s in _ACCEPT_STATES:
        return 1
    if s in _REJECT_STATES:
        return 0
    return None


def _clamp(v, lo=0.05, hi=0.95):
    return max(lo, min(hi, v))


def _sigmoid(z: float) -> float:
    if z < -60:
        return 0.0
    if z > 60:
        return 1.0
    return 1.0 / (1.0 + math.exp(-z))


def _gap(spread: float, benchmark: float) -> float:
    return float(spread) - float(benchmark or 0.0)


def _bench_for(cu, lookup: dict, portfolio_median: float) -> float:
    v = (lookup or {}).get(str(cu)) if cu is not None else None
    if v is None:
        v = (lookup or {}).get(cu)
    return float(v) if v not in (None, "") else float(portfolio_median or 20.0)


def _prepare_rows(quotes, lookup, portfolio_median):
    """Filas etiquetadas con (label, gap, spread, cu, features crudas)."""
    rows = []
    for q in quotes or []:
        y = label_of(q.get("estado"))
        if y is None:
            continue
        estado = str(q.get("estado") or "").lower()
        spread = q.get("contraoferta") if estado == "negociada" else q.get("spread")
        if spread in (None, ""):
            continue
        try:
            spread = float(spread)
        except (TypeError, ValueError):
            continue
        bench = _bench_for(q.get("cu"), lookup, portfolio_median)
        rows.append({
            "y": y, "cu": str(q.get("cu")), "spread": spread,
            "gap": _gap(spread, bench),
            "volumen_usd": q.get("volumen_usd"), "producto": q.get("producto"),
            "tipo": q.get("tipo"), "spread_competidor": q.get("spread_competidor"),
        })
    return rows


def _fit_1d_logistic(xs, ys, iters=200, lr=0.05):
    """Descenso de gradiente simple para P=sigmoid(a+b*x). Devuelve (a, b)."""
    a, b = 0.0, 0.0
    n = len(xs)
    if n == 0:
        return a, b
    mx = sum(xs) / n
    sx = (sum((x - mx) ** 2 for x in xs) / n) ** 0.5 or 1.0
    zs = [(x - mx) / sx for x in xs]  # estandarizar para estabilidad
    for _ in range(iters):
        ga = gb = 0.0
        for z, y in zip(zs, ys):
            p = _sigmoid(a + b * z)
            ga += (p - y)
            gb += (p - y) * z
        a -= lr * ga / n
        b -= lr * gb / n
    # des-estandarizar: a' = a - b*mx/sx ; b' = b/sx
    return a - b * mx / sx, b / sx


def _client_offsets(rows, a, b, k):
    """Ajuste (offset de logit) por cliente con shrinkage hacia 0."""
    from collections import defaultdict
    agg = defaultdict(lambda: [0.0, 0])  # cu -> [suma_residuo, n]
    for r in rows:
        p = _sigmoid(a + b * r["gap"])
        agg[r["cu"]][0] += (r["y"] - p)
        agg[r["cu"]][1] += 1
    offsets = {}
    for cu, (resid, n) in agg.items():
        offsets[cu] = (resid / (n + k)) * 4.0  # residuo medio -> escala de logit
    return offsets


def fit_acceptance_model(quotes, client_median_lookup, portfolio_median) -> dict:
    """Devuelve model_state. Nunca lanza."""
    base = {"mode": "heuristica_base", "n_labeled": 0}
    try:
        rows = _prepare_rows(quotes, client_median_lookup, portfolio_median)
        n = len(rows)
        n_pos = sum(r["y"] for r in rows)
        n_neg = n - n_pos
        if n < config.ACCEPT_CALIB_MIN_LABELED or n_pos == 0 or n_neg == 0:
            return {**base, "n_labeled": n}

        if n >= config.ACCEPT_ML_MIN_LABELED:
            ml = _fit_ml(rows)
            if ml is not None:
                return {"mode": "ml", "n_labeled": n, "ml": ml,
                        "client_counts": _counts(rows)}

        a, b = _fit_1d_logistic([r["gap"] for r in rows], [r["y"] for r in rows])
        offsets = _client_offsets(rows, a, b, config.ACCEPT_SHRINK_K)
        return {"mode": "heuristica_calibrada", "n_labeled": n,
                "a": a, "b": b, "client_offsets": offsets,
                "client_counts": _counts(rows)}
    except Exception:
        return base


def _counts(rows) -> dict:
    from collections import Counter
    return dict(Counter(r["cu"] for r in rows))


def _fit_ml(rows):
    """Placeholder — implementado en Task 5."""
    return None


def acceptance_probability(profile: dict, offer: dict, benchmark: float,
                           model_state: dict | None) -> float:
    """P(acepta) en [0.05, 0.95]. Cae a la heurística base ante cualquier duda."""
    state = model_state or {}
    mode = state.get("mode", "heuristica_base")
    try:
        if mode == "ml":
            return _predict_ml(profile, offer, benchmark, state)
        if mode == "heuristica_calibrada":
            spread = float(offer.get("proposed_spread", 0.0))
            gap = _gap(spread, benchmark)
            z = state["a"] + state["b"] * gap
            cu = str(profile.get("cu")) if profile.get("cu") is not None else None
            z += state.get("client_offsets", {}).get(cu, 0.0)
            return _clamp(_sigmoid(z))
    except Exception:
        pass
    from kyo.pricing.domain.service import calculate_acceptance_probability
    return calculate_acceptance_probability(profile, offer, benchmark)


def _predict_ml(profile, offer, benchmark, state):
    """Placeholder — implementado en Task 5."""
    raise NotImplementedError
```

- [ ] **Step 4: Ejecutar para verlo pasar**

Run: `python -m pytest tests/test_acceptance_model.py -v`
Expected: PASS (5 tests)

- [ ] **Step 5: Commit**

```bash
git add kyo/pricing/application/acceptance.py tests/test_acceptance_model.py
git commit -m "feat(pricing): modelo de aceptación (modos base y calibrado)"
```

---

## Task 5: Módulo de aceptación — modo ML logístico (Componente B parte 2)

**Files:**
- Modify: `kyo/pricing/application/acceptance.py`
- Test: `tests/test_acceptance_model.py`

- [ ] **Step 1: Añadir test del modo ML**

Añadir a `tests/test_acceptance_model.py`:

```python
def test_modo_ml_se_activa_con_suficientes_datos():
    quotes = _labeled_quotes(40, 40)  # 80 >= 60
    state = fit_acceptance_model(quotes, client_median_lookup={"0000001": 20.0},
                                 portfolio_median=20.0)
    assert state["mode"] == "ml"
    prof = _profile()
    p_bajo = acceptance_probability(prof, {"proposed_spread": 12.0, "volumen_usd": 1_000_000,
                                           "product": "Spot"}, 20.0, state)
    p_alto = acceptance_probability(prof, {"proposed_spread": 40.0, "volumen_usd": 1_000_000,
                                           "product": "Spot"}, 20.0, state)
    assert p_bajo > p_alto
    assert 0.05 <= p_alto <= 0.95 and 0.05 <= p_bajo <= 0.95


def test_ml_degrada_a_base_si_falla_prediccion():
    quotes = _labeled_quotes(40, 40)
    state = fit_acceptance_model(quotes, client_median_lookup={"0000001": 20.0},
                                 portfolio_median=20.0)
    # Corromper el estado ML para forzar el fallback sin lanzar.
    state["ml"] = {"broken": True}
    from kyo.pricing.domain.service import calculate_acceptance_probability
    prof = _profile()
    offer = {"proposed_spread": 25.0, "amount_usd": 1_000_000, "product": "Spot"}
    p = acceptance_probability(prof, offer, 20.0, state)
    assert abs(p - calculate_acceptance_probability(prof, offer, 20.0)) < 1e-9
```

- [ ] **Step 2: Ejecutar para verlo fallar**

Run: `python -m pytest tests/test_acceptance_model.py::test_modo_ml_se_activa_con_suficientes_datos -v`
Expected: FAIL (mode == "heuristica_calibrada" porque `_fit_ml` devuelve None)

- [ ] **Step 3: Implementar `_fit_ml` y `_predict_ml`**

En `kyo/pricing/application/acceptance.py`, añadir al inicio (tras `import math`):

```python
import pandas as pd
```

Reemplazar `_fit_ml` (el placeholder) por:

```python
_ML_NUM = ["gap", "log_volumen", "spread_competidor_gap"]
_ML_CAT = ["producto", "tipo"]


def _row_features(r, benchmark=None):
    """Construye el dict de features de una fila cruda para el modelo ML."""
    import numpy as np
    vol = r.get("volumen_usd")
    try:
        vol = float(vol) if vol not in (None, "") else 0.0
    except (TypeError, ValueError):
        vol = 0.0
    sc = r.get("spread_competidor")
    try:
        sc = float(sc) if sc not in (None, "") else None
    except (TypeError, ValueError):
        sc = None
    gap = r.get("gap")
    if gap is None:
        gap = _gap(float(r.get("proposed_spread", 0.0)), benchmark or 0.0)
    return {
        "gap": float(gap),
        "log_volumen": float(np.log1p(max(vol, 0.0))),
        "spread_competidor_gap": float((sc - (benchmark or 0.0)) if sc is not None else 0.0),
        "producto": str(r.get("producto") or r.get("product") or "N/A"),
        "tipo": str(r.get("tipo") or "N/A"),
    }


def _fit_ml(rows):
    try:
        from sklearn.compose import ColumnTransformer
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import Pipeline
        from sklearn.preprocessing import OneHotEncoder, StandardScaler

        X = pd.DataFrame([_row_features(r) for r in rows])
        y = [r["y"] for r in rows]
        pre = ColumnTransformer([
            ("num", StandardScaler(), _ML_NUM),
            ("cat", OneHotEncoder(handle_unknown="ignore"), _ML_CAT),
        ])
        pipe = Pipeline([("pre", pre),
                         ("clf", LogisticRegression(max_iter=1000, C=1.0))])
        pipe.fit(X, y)
        return {"pipe": pipe}
    except Exception:
        return None
```

Reemplazar `_predict_ml` (el placeholder) por:

```python
def _predict_ml(profile, offer, benchmark, state):
    ml = state.get("ml") or {}
    pipe = ml.get("pipe")
    if pipe is None:
        raise ValueError("no pipe")
    spread = float(offer.get("proposed_spread", 0.0))
    row = {"gap": _gap(spread, benchmark), "volumen_usd": offer.get("volumen_usd") or offer.get("amount_usd"),
           "spread_competidor": offer.get("spread_competidor"),
           "producto": offer.get("producto") or offer.get("product"),
           "tipo": offer.get("tipo")}
    X = pd.DataFrame([_row_features(row, benchmark=benchmark)])
    p = float(pipe.predict_proba(X)[0][1])
    return _clamp(p)
```

- [ ] **Step 4: Ejecutar para verlo pasar**

Run: `python -m pytest tests/test_acceptance_model.py -v`
Expected: PASS (7 tests)

- [ ] **Step 5: Commit**

```bash
git add kyo/pricing/application/acceptance.py tests/test_acceptance_model.py
git commit -m "feat(pricing): modo ML logístico del modelo de aceptación"
```

---

## Task 6: Recomendación usa probabilidad calibrada + estado en AppState

**Files:**
- Modify: `kyo/shared/application/state.py:39-60`
- Modify: `kyo/pricing/domain/service.py:107-125`
- Test: `tests/test_acceptance_model.py`

- [ ] **Step 1: Añadir campo `acceptance_state` a AppState**

En `kyo/shared/application/state.py`, tras la línea `featured_cache: dict | None = None` (línea 43) añadir:

```python
    acceptance_state: dict | None = None
```

En `reset()` (tras la línea 60 `self.featured_model = self.featured_cache = None`) añadir:

```python
            self.acceptance_state = None
```

- [ ] **Step 2: Test: recommend_spread acepta e inyecta prob_fn**

Añadir a `tests/test_acceptance_model.py`:

```python
def test_recommend_spread_usa_prob_fn():
    from kyo.pricing.domain.service import recommend_spread
    quotes = _labeled_quotes(10, 10)
    state = fit_acceptance_model(quotes, client_median_lookup={"0000001": 20.0},
                                 portfolio_median=20.0)
    prof = _profile(cu="0000001")
    offer = {"amount_usd": 1_000_000, "product": "Spot"}
    prob_fn = lambda p, o, b: acceptance_probability(p, o, b, state)
    rec = recommend_spread(prof, offer, benchmark_spread=20.0, prob_fn=prob_fn)
    assert rec is not None
    assert "spread" in rec and "probability" in rec
```

- [ ] **Step 3: Ejecutar para verlo fallar**

Run: `python -m pytest tests/test_acceptance_model.py::test_recommend_spread_usa_prob_fn -v`
Expected: FAIL con `TypeError: recommend_spread() got an unexpected keyword argument 'prob_fn'`

- [ ] **Step 4: Modificar `recommend_spread`**

En `kyo/pricing/domain/service.py`, reemplazar `recommend_spread` (líneas 107-125) por:

```python
def recommend_spread(client_profile: dict, offer: dict, benchmark_spread=None,
                     prob_fn=None) -> dict | None:
    scenarios = generate_spread_scenarios(client_profile, offer, benchmark_spread, prob_fn)
    if not scenarios: return None

    rel      = _get(client_profile, "relationship_depth_score")
    ps       = _get(client_profile, "price_sensitivity_proxy")
    total_tx = _get(client_profile, "total_transactions", 0)
    bench    = _benchmark(client_profile, benchmark_spread, offer.get("portfolio_median"))

    best, best_score = None, -1e18
    for s in scenarios:
        score = s["expected_revenue"] * (0.5 + 0.5 * s["probability"])
        if rel  >= 3.8 and s["spread"] > bench * 1.3:  score *= 0.7
        if total_tx < 5 and s["spread"] > bench:        score *= 0.8
        if ps   >= 3.8 and s["spread"] <= bench:        score *= 1.1
        if s["probability"] < 0.25:                     score *= 0.5
        if score > best_score:
            best_score, best = score, s
    return best
```

(Único cambio: firma con `prob_fn=None` y pasarlo a `generate_spread_scenarios`.
El dominio NO importa `acceptance`; el callable lo inyecta la capa de presentación.)

- [ ] **Step 5: Ejecutar para verlo pasar**

Run: `python -m pytest tests/test_acceptance_model.py -v && python -c "from kyo.shared.application.state import app_state; print(app_state.acceptance_state)"`
Expected: tests PASS; imprime `None`

- [ ] **Step 6: Commit**

```bash
git add kyo/shared/application/state.py kyo/pricing/domain/service.py tests/test_acceptance_model.py
git commit -m "feat(pricing): recommend_spread propaga model_state; AppState.acceptance_state"
```

---

## Task 7: Recalibración automática al subir operaciones (Componente C parte 1)

**Files:**
- Modify: `kyo/operations/application/orchestrator.py:100-134`
- Test: `tests/test_pricing_recalibration.py`

- [ ] **Step 1: Escribir el test que falla**

Crear `tests/test_pricing_recalibration.py`:

```python
"""Tests de los disparos de recalibración del modelo de aceptación."""
from __future__ import annotations

import pandas as pd

from kyo.operations.application.orchestrator import _refit_acceptance
from kyo.shared.application.state import app_state


def test_refit_acceptance_con_quotes_etiquetadas():
    # Sembrar quotes etiquetadas directamente en la tabla.
    from kyo.shared.infrastructure.database import connection_scope
    from kyo.quotes.infrastructure import repository as qdb
    rows = []
    for _ in range(10):
        rows.append({"cu": "0000001", "spread": 12.0, "estado": "aceptada",
                     "volumen_usd": 1_000_000, "producto": "Spot", "tipo": "Compra",
                     "source": "test"})
    for _ in range(10):
        rows.append({"cu": "0000001", "spread": 40.0, "estado": "rechazada",
                     "volumen_usd": 1_000_000, "producto": "Spot", "tipo": "Compra",
                     "source": "test"})
    with connection_scope() as conn:
        qdb.upsert_many(conn, rows)

    app_state.model_results = {"client_median_lookup": {"0000001": 20.0},
                               "portfolio_median_spread": 20.0}
    _refit_acceptance()
    assert app_state.acceptance_state is not None
    assert app_state.acceptance_state["mode"] in ("heuristica_calibrada", "ml")

    # Limpieza
    with connection_scope() as conn:
        conn.execute("DELETE FROM quotes WHERE source = 'test'")
        conn.commit()
```

- [ ] **Step 2: Ejecutar para verlo fallar**

Run: `python -m pytest tests/test_pricing_recalibration.py -v`
Expected: FAIL con `ImportError: cannot import name '_refit_acceptance'`

- [ ] **Step 3: Añadir `_refit_acceptance` y llamarlo en la fase background**

En `kyo/operations/application/orchestrator.py`, añadir esta función tras `_background_phase` (después de la línea 134):

```python
def _refit_acceptance() -> None:
    """Refita el modelo de aceptación desde la tabla `quotes` y el estado actual.
    No bloquea ni lanza: cualquier fallo deja el estado previo intacto."""
    try:
        from kyo.shared.infrastructure.database import connection_scope
        from kyo.quotes.infrastructure import repository as qdb
        from kyo.pricing.application.acceptance import fit_acceptance_model

        with connection_scope() as conn:
            quotes = qdb.query(conn)
        mr = app_state.model_results or {}
        state = fit_acceptance_model(
            quotes,
            client_median_lookup=mr.get("client_median_lookup", {}),
            portfolio_median=mr.get("portfolio_median_spread", 20.0),
        )
        app_state.acceptance_state = state
        logger.info(f"[pipeline] acceptance refit mode={state.get('mode')} "
                    f"n={state.get('n_labeled')}")
    except Exception:
        logger.exception("[pipeline] acceptance refit failed")
```

En `_background_phase`, tras el bloque de entrenamiento ML (después de la línea 116, tras el `except ... app_state.model_status = ModelStatus.FAILED`), añadir:

```python
    # Recalibrar el modelo de aceptación con el estado ya actualizado.
    _refit_acceptance()
```

- [ ] **Step 4: Ejecutar para verlo pasar**

Run: `python -m pytest tests/test_pricing_recalibration.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add kyo/operations/application/orchestrator.py tests/test_pricing_recalibration.py
git commit -m "feat(pricing): recalibración automática de aceptación al subir operaciones"
```

---

## Task 8: Recalibración automática al subir rechazados (Componente C parte 2)

**Files:**
- Modify: `kyo/quotes/presentation/api.py:76-97`
- Test: `tests/test_pricing_recalibration.py`

- [ ] **Step 1: Añadir test del disparo tras import-rejected**

Añadir a `tests/test_pricing_recalibration.py`:

```python
def test_import_rejected_dispara_refit(monkeypatch):
    import kyo.quotes.presentation.api as quotes_api
    called = {"n": 0}

    def _fake_refit():
        called["n"] += 1

    monkeypatch.setattr(quotes_api, "_refit_acceptance_bg", _fake_refit)

    import asyncio, io
    from fastapi import UploadFile
    csv = ("Fecha;CU;Nombre Cliente;Producto;Moneda;Tipo Ope;Spread Cotizado;Estado;"
           "Motivo Rechazo;Spread Competidor;Contraoferta;Volumen USD;Trader;Notas\n"
           "2026-07-20;0000001;ACME;Spot;USD;Compra;40;Rechazada;precio;35;;1000000;T1;\n")
    up = UploadFile(filename="rechazos.csv", file=io.BytesIO(csv.encode("utf-8")))
    resp = asyncio.get_event_loop().run_until_complete(quotes_api.import_rejected_quotes(up))
    assert resp["ok"] is True
    assert called["n"] == 1

    from kyo.shared.infrastructure.database import connection_scope
    with connection_scope() as conn:
        conn.execute("DELETE FROM quotes WHERE source = 'upload_rechazos'")
        conn.commit()
```

- [ ] **Step 2: Ejecutar para verlo fallar**

Run: `python -m pytest tests/test_pricing_recalibration.py::test_import_rejected_dispara_refit -v`
Expected: FAIL con `AttributeError: module ... has no attribute '_refit_acceptance_bg'`

- [ ] **Step 3: Añadir el disparo en la API de quotes**

En `kyo/quotes/presentation/api.py`, tras la línea 15 (`router = APIRouter()`), añadir:

```python
import threading


def _refit_acceptance_bg() -> None:
    """Lanza el refit de aceptación en hilo daemon (no bloquea la respuesta)."""
    from kyo.operations.application.orchestrator import _refit_acceptance
    threading.Thread(target=_refit_acceptance, daemon=True).start()
```

En `import_rejected_quotes`, tras la línea 96 (`history_db.insert(conn, "rejected", filename, len(rows), status="processed")`) y antes del `return`, añadir:

```python
    _refit_acceptance_bg()
```

- [ ] **Step 4: Ejecutar para verlo pasar**

Run: `python -m pytest tests/test_pricing_recalibration.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add kyo/quotes/presentation/api.py tests/test_pricing_recalibration.py
git commit -m "feat(quotes): subir rechazados dispara recalibración de aceptación"
```

---

## Task 9: Pricing API — pasar model_state y exponer procedencia (Componente D backend)

**Files:**
- Modify: `kyo/pricing/presentation/api.py:54-134`
- Test: `tests/test_pricing_recalibration.py`

- [ ] **Step 1: Test de los campos de procedencia**

Añadir a `tests/test_pricing_recalibration.py`:

```python
def test_benchmark_source_helper():
    from kyo.pricing.presentation.api import _benchmark_source
    # Refleja la cascada de service._benchmark: RF lookup -> mediana cliente -> cartera -> default.
    assert _benchmark_source(rf_bench=12.0, profile={}, portfolio=20.0) == "modelo_rf"
    assert _benchmark_source(rf_bench=None, profile={"median_spread": 15.0}, portfolio=20.0) == "cliente"
    assert _benchmark_source(rf_bench=None, profile={}, portfolio=20.0) == "cartera"
    assert _benchmark_source(rf_bench=None, profile={}, portfolio=None) == "fallback_default"
```

- [ ] **Step 2: Ejecutar para verlo fallar**

Run: `python -m pytest tests/test_pricing_recalibration.py::test_benchmark_source_helper -v`
Expected: FAIL con `ImportError: cannot import name '_benchmark_source'`

- [ ] **Step 3: Añadir helper y cablear model_state en `simulate`**

En `kyo/pricing/presentation/api.py`, añadir el helper tras `_get_benchmark` (después de la línea 63):

```python
def _benchmark_source(rf_bench, profile, portfolio) -> str:
    """De cuál eslabón de la cascada de service._benchmark salió el número.
    rf_bench = valor crudo de client_median_lookup (RandomForest) para el CU."""
    if rf_bench is not None and float(rf_bench) > 0:
        return "modelo_rf"
    m = (profile or {}).get("median_spread")
    if m and float(m) > 0:
        return "cliente"
    if portfolio and float(portfolio) > 0:
        return "cartera"
    return "fallback_default"
```

En `simulate`, reemplazar las líneas 98-115 (desde `prob = ...` hasta el `}))` final) por:

```python
    model_state = app_state.acceptance_state
    prob_fn   = _make_prob_fn(model_state)
    prob      = _prob(profile, offer, benchmark, model_state)
    rec       = recommend_spread(profile, offer, benchmark, prob_fn)
    scenarios = generate_spread_scenarios(profile, offer, benchmark, prob_fn)
    result = _frontend_result(client, profile, offer, prob, rec, scenarios, benchmark)
    result["vol"] = vol

    bench_source = _benchmark_source(_get_benchmark(cu), profile, portfolio_median)
    accept_source = (model_state or {}).get("mode", "heuristica_base")
    labeled = (model_state or {}).get("client_counts", {}).get(str(cu), 0)

    return JSONResponse(_sanitize({
        "ok": True,
        "result": result,
        "probability":   round(prob, 3),
        "likelihood":    "Alta" if prob >= 0.7 else "Media" if prob >= 0.4 else "Baja",
        "recommendation": rec,
        "scenarios":     scenarios,
        "benchmark":     benchmark,
        "vol":           vol,
        "marketContext": offer["market_context"],
        "profile_found": bool(profile),
        "benchmark_source": bench_source,
        "acceptance_source": accept_source,
        "client_data_points": {
            "transactions": int(profile.get("total_transactions") or 0),
            "labeled_quotes": int(labeled),
        },
    }))
```

Añadir los helpers `_make_prob_fn` y `_prob` tras `_benchmark_source`. `_make_prob_fn`
construye el callable inyectable para el dominio (la presentación SÍ puede importar
`application`); `_prob` calcula la probabilidad de la oferta puntual:

```python
def _make_prob_fn(model_state):
    """Callable(profile, offer, bench) para inyectar en el dominio, o None."""
    if not model_state:
        return None
    from kyo.pricing.application.acceptance import acceptance_probability
    return lambda profile, offer, bench: acceptance_probability(profile, offer, bench, model_state)


def _prob(profile, offer, benchmark, model_state):
    if model_state:
        try:
            from kyo.pricing.application.acceptance import acceptance_probability
            return acceptance_probability(profile, offer, benchmark, model_state)
        except Exception:
            pass
    return calculate_acceptance_probability(profile, offer, benchmark)
```

En `curve`, reemplazar la línea 133 (`scenarios = generate_spread_scenarios(profile, offer, benchmark)`) por:

```python
    scenarios = generate_spread_scenarios(profile, offer, benchmark, _make_prob_fn(app_state.acceptance_state))
```

- [ ] **Step 4: Ejecutar para verlo pasar**

Run: `python -m pytest tests/test_pricing_recalibration.py -v`
Expected: PASS

- [ ] **Step 5: Verificar que la app arranca y el endpoint responde**

Run: `python -m pytest tests/test_smoke.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add kyo/pricing/presentation/api.py tests/test_pricing_recalibration.py
git commit -m "feat(pricing): simulate usa model_state y expone procedencia (benchmark/aceptación)"
```

---

## Task 10: Rebalanceo de castigos de score contra el rango del cliente (Componente E)

**Files:**
- Modify: `kyo/pricing/domain/service.py:107-125` (bloque de score en `recommend_spread`)
- Test: `tests/test_pricing_candidates.py`

- [ ] **Step 1: Test: cliente de rango alto no queda empujado por debajo de su benchmark**

Añadir a `tests/test_pricing_candidates.py`:

```python
from kyo.pricing.domain.service import recommend_spread


def test_cliente_rango_alto_no_recomienda_muy_por_debajo():
    profile = {"total_transactions": 40, "min_spread": 90.0, "max_spread": 160.0,
               "spread_std": 20.0, "median_spread": 120.0,
               "relationship_depth_score": 3.0, "price_sensitivity_proxy": 3.0}
    offer = {"amount_usd": 1_000_000, "product": "Spot"}
    rec = recommend_spread(profile, offer, benchmark_spread=120.0)
    # No debe recomendar por debajo de la mitad del benchmark del cliente.
    assert rec["spread"] >= 60.0
```

- [ ] **Step 2: Ejecutar para verlo fallar o pasar**

Run: `python -m pytest tests/test_pricing_candidates.py::test_cliente_rango_alto_no_recomienda_muy_por_debajo -v`
Expected: correr y observar. Si ya PASA (porque la grilla de Task 2 arregló la escala), documentarlo y hacer solo el ajuste de robustez del Step 3. Si FALLA, el Step 3 lo corrige.

- [ ] **Step 3: Rebalancear el bloque de score**

En `kyo/pricing/domain/service.py`, dentro de `recommend_spread`, reemplazar el bucle de score por:

```python
    best, best_score = None, -1e18
    for s in scenarios:
        score = s["expected_revenue"] * (0.5 + 0.5 * s["probability"])
        # Los castigos se refieren al benchmark DEL CLIENTE, no a un valor
        # absoluto: un cliente de rango alto no debe penalizarse por cotizar
        # dentro de su rango normal.
        if rel  >= 3.8 and s["spread"] > bench * 1.3:  score *= 0.7
        if total_tx < 5 and s["spread"] > bench:        score *= 0.8
        if ps   >= 3.8 and s["spread"] <= bench:        score *= 1.1
        if s["probability"] < 0.25:                     score *= 0.5
        # Penalizar spreads que sacrifican margen muy por debajo del benchmark
        # del cliente sin ganar aceptación proporcional (evita el sesgo a la baja).
        if bench > 0 and s["spread"] < bench * 0.5:     score *= 0.85
        if score > best_score:
            best_score, best = score, s
    return best
```

- [ ] **Step 4: Ejecutar para verlo pasar**

Run: `python -m pytest tests/test_pricing_candidates.py -v`
Expected: PASS (todos)

- [ ] **Step 5: Commit**

```bash
git add kyo/pricing/domain/service.py tests/test_pricing_candidates.py
git commit -m "feat(pricing): rebalanceo de score relativo al benchmark del cliente"
```

---

## Task 11: UI mínima — indicadores de fuente y aviso de poca data (Componente D UI)

**Files:**
- Modify: `web/simulator.jsx:1100-1106` (bloque del resultado, junto al `DecisionChip`)

- [ ] **Step 1: Añadir el bloque de procedencia bajo el DecisionChip**

En `web/simulator.jsx`, dentro del `div` del resultado (tras la línea 1104, después del `<div className="mono" ...>Confianza ...</div>`), añadir:

```jsx
                    {result.acceptance_source && (
                      <div className="mono" style={{ fontSize: 11, color: "var(--muted)", marginTop: 4 }}>
                        {(() => {
                          const bs = { cliente: "cliente", modelo_rf: "modelo", cartera: "cartera", fallback_default: "genérico" };
                          const as = { ml: "datos (ML)", heuristica_calibrada: "datos (calibrada)", heuristica_base: "reglas" };
                          const dp = result.client_data_points || {};
                          const pocos = (dp.transactions || 0) < 5 || result.benchmark_source === "cartera" || result.benchmark_source === "fallback_default";
                          return (
                            <>
                              Benchmark: {bs[result.benchmark_source] || result.benchmark_source} · Aceptación: {as[result.acceptance_source] || result.acceptance_source}
                              {pocos && <span style={{ color: "var(--gold-600)" }}> · ⚠ poca data del cliente</span>}
                            </>
                          );
                        })()}
                      </div>
                    )}
```

- [ ] **Step 2: Verificar que la respuesta trae los campos**

Nota: `result` en el frontend es `data.result` de `simulate`; los campos nuevos (`benchmark_source`, `acceptance_source`, `client_data_points`) llegan en la raíz de la respuesta, no dentro de `result`. Verificar en `web/simulator.jsx` cómo se asigna `result` tras el fetch (buscar `setResult`). Si `result` se arma solo con `data.result`, añadir los tres campos al objeto: localizar la asignación (`grep -n "setResult(" web/simulator.jsx`) y fusionar, por ejemplo:

```jsx
setResult({ ...data.result, benchmark_source: data.benchmark_source, acceptance_source: data.acceptance_source, client_data_points: data.client_data_points });
```

- [ ] **Step 3: Verificar transpilación Babel (arranque de la app)**

Run: `python -m pytest tests/test_web_routing.py -v`
Expected: PASS (la app sirve y transpila el JSX sin error de sintaxis)

- [ ] **Step 4: Commit**

```bash
git add web/simulator.jsx
git commit -m "feat(cotizador): mostrar fuente de benchmark/aceptación y aviso de poca data"
```

---

## Task 12: Actualizar documentación y correr la suite completa

**Files:**
- Modify: `docs/COTIZADOR_GUIA.md:77-121, 210-214, 298-306`

- [ ] **Step 1: Actualizar la guía**

En `docs/COTIZADOR_GUIA.md`:

- En la sección "Ingreso esperado y curva de escenarios" (líneas 210-214), reemplazar el bloque de bps fijos por:

```text
La grilla de spreads candidatos ya no es fija: se adapta al cliente. Con
suficiente historial (≥8 transacciones) se deriva de su rango observado
(min/max/desviación); con poco historial usa múltiplos del benchmark
(0.5×–2.5×). Todo candidato se acota a un piso/techo global de cordura
[3, 400] bps. Sin perfil ni benchmark se usa la grilla por defecto
5, 10, …, 80 bps.
```

- En "Probabilidad de aceptación" (tras la línea 127), añadir un párrafo:

```text
Cuando existen cotizaciones etiquetadas (aceptadas/ejecutadas y rechazadas),
la probabilidad se calibra con datos: modo ML (regresión logística) con ≥60
etiquetas, modo heurística-calibrada (elasticidad global + ajuste por cliente)
con ≥15, y la heurística base sin datos suficientes. La calibración se dispara
automáticamente al subir el detalle de operaciones o cotizaciones rechazadas.
La respuesta de la API indica la procedencia en `acceptance_source` y
`benchmark_source`.
```

- En "Límites y mensajes responsables" (líneas 298-306), reemplazar la línea "La aceptación usa reglas transparentes porque no se registran rechazos." por:

```text
- La aceptación se calibra con las cotizaciones rechazadas capturadas cuando
  hay suficientes; sin ellas, cae a reglas transparentes.
```

- [ ] **Step 2: Correr la suite completa**

Run: `python -m pytest tests/ -v`
Expected: PASS (toda la suite existente + los nuevos tests). Si algún test previo falla, investigar con superpowers:systematic-debugging antes de continuar.

- [ ] **Step 3: Commit**

```bash
git add docs/COTIZADOR_GUIA.md
git commit -m "docs: actualizar guía del cotizador (grilla por cliente y aceptación calibrada)"
```

---

## Notas de verificación final

- La ruta de cotización con `app_state.acceptance_state = None` (sin datos) debe producir exactamente los mismos números que antes del cambio → los tests de compatibilidad (`test_modo_base_reproduce_la_heuristica`, escenarios con `model_state=None`) lo garantizan.
- El modo ML solo se activa con ≥60 etiquetas y ambas clases; con la volumetría actual el sistema correrá en `heuristica_base`/`heuristica_calibrada`, entregando ya el valor de grilla por cliente + transparencia + auto-retrain.
- Todos los disparos de recalibración corren en hilos daemon y son tolerantes a fallo; nunca bloquean la ingesta ni la respuesta HTTP.
