"""Evaluador compartido del Cotizador individual y batch.

Centraliza normalizacion, cascada de benchmark, escenarios y probabilidad de
aceptacion. El endpoint batch puede reutilizar perfiles/benchmarks indexados y
resolver todas las filas ML en una sola inferencia.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

from kyo.pricing.application.acceptance import acceptance_probabilities
from kyo import settings as config
from kyo.pricing.application.benchmark import (
    benchmark_details,
    benchmark_for,
    benchmark_source_for,
    client_band,
)
from kyo.shared.domain.fx import (
    canonical_from_display,
    client_rate_from_spread,
    currency_code,
    display_from_canonical,
    is_divisa,
    market_pair,
    quote_amounts,
    quote_convention,
)
from kyo.pricing.domain.constants import spread_candidates
from kyo.pricing.domain.profile import (
    PROFILE_HISTORY_FIELDS,
    PROFILE_NUMERIC_DEFAULTS,
    canonical_cu,
    canonical_text,
    normalise_profile,
    optional_finite,
)
from kyo.pricing.domain.service import (
    calculate_expected_revenue,
    commercial_spread_floor,
    generate_spread_scenarios,
    recommend_from_scenarios,
    resolve_benchmark,
)


def _finite(value, default: float, *, positive: bool = False) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return float(default)
    if not math.isfinite(parsed) or (positive and parsed <= 0):
        return float(default)
    return parsed


def _text(value, default: str = "") -> str:
    return canonical_text(value, default)


def _normalise_profile(profile: dict | None) -> dict:
    """Alias local conservado para los consumidores/tests historicos."""
    return normalise_profile(profile)


def benchmark_source(rf_bench, profile, portfolio) -> str:
    """Cascada historica, sin el indice condicionado por ticket.

    Se conserva para los consumidores del helper antiguo. La etiqueta
    ``modelo_rf`` desaparecio: el RandomForest nunca fijo el precio, el valor
    provenia de ``client_median_lookup``, una mediana plana por cliente.
    """
    rf = optional_finite(rf_bench)
    if rf is not None and rf > 0:
        return "cliente_mediana"
    median = optional_finite((profile or {}).get("median_spread"))
    if median is not None and median > 0:
        return "cliente_mediana"
    portfolio_value = optional_finite(portfolio)
    if portfolio_value is not None and portfolio_value > 0:
        return "cartera"
    return "fallback_default"


@dataclass(frozen=True)
class PricingContext:
    profiles_by_cu: dict[str, dict]
    clients_by_cu: dict[str, dict]
    benchmarks_by_cu: dict[str, Any]
    portfolio_median: float | None
    acceptance_state: dict
    volatility: dict
    volatility_premium: float
    market_context: str
    benchmark_index: dict


def build_pricing_context(*, profiles, payload, model_results, acceptance_state,
                          volatility: dict, volatility_premium: float,
                          market_context: str,
                          benchmark_index: dict | None = None) -> PricingContext:
    """Toma un snapshot inmutable de los indices usados por una evaluacion."""
    profile_index: dict[str, dict] = {}
    if profiles is not None and hasattr(profiles, "columns") and "cu" in profiles.columns:
        for _, row in profiles.iterrows():
            record = row.to_dict()
            cu = _text(record.get("cu"))
            if cu:
                profile_index.setdefault(cu, _normalise_profile(record))

    client_index: dict[str, dict] = {}
    for client in (payload or {}).get("clients", []):
        cu = _text((client or {}).get("cu"))
        if cu:
            client_index.setdefault(cu, client)

    results = model_results or {}
    median_lookup = {
        _text(key): value
        for key, value in (results.get("client_median_lookup") or {}).items()
        if _text(key)
    }
    portfolio = optional_finite(results.get("portfolio_median_spread"))
    # La prima representa un ensanchamiento; valores negativos del proveedor
    # no deben invertir la cascada ni invalidar un benchmark positivo.
    premium = max(0.0, _finite(volatility_premium, 0.0))
    return PricingContext(
        profiles_by_cu=profile_index,
        clients_by_cu=client_index,
        benchmarks_by_cu=median_lookup,
        portfolio_median=portfolio,
        acceptance_state=acceptance_state or {},
        volatility=volatility or {},
        volatility_premium=premium,
        market_context=_text(market_context, "Estable"),
        benchmark_index=benchmark_index if isinstance(benchmark_index, dict) else {},
    )


def _normalise_item(item: dict, context: PricingContext) -> dict:
    data = item if isinstance(item, dict) else {}
    spread_value = data.get("proposedSpread")
    if spread_value is None:
        spread_value = data.get("spread")
    if spread_value is None:
        spread_value = 20.0
    amount_value = (data.get("amount") or data.get("volumeUSD")
                    or data.get("volumen_usd") or 100_000.0)
    product = _text(data.get("product") or data.get("producto"), "Spot")
    currency = currency_code(data.get("currency") or data.get("pair") or data.get("moneda"))
    spread = _finite(spread_value, 20.0)
    if spread < 0:
        spread = 20.0
    amount_usd = _finite(amount_value, 100_000.0, positive=True)
    volume_div = _finite(data.get("volumeDIV") or data.get("volumen_div"), 0.0, positive=True)
    basis = _text(data.get("volumeBasis"), "USD").upper()
    desk_display = _finite(data.get("deskRate") or data.get("div_usd_tr"), 0.0, positive=True)
    usd_pen = _finite(data.get("usdPenReference") or data.get("usd_pen_reference"), 0.0, positive=True)
    divisa = is_divisa(currency, product)
    fx_error = None
    desk_canonical = canonical_from_display(desk_display, currency) if divisa else None
    client_canonical = None
    if divisa:
        try:
            client_canonical = client_rate_from_spread(
                desk_canonical, spread, usd_pen, data.get("tipo"),
            )
            amounts = quote_amounts(
                client_rate_canonical=client_canonical,
                spread_bps=spread,
                volume_usd=amount_usd,
                volume_div=volume_div,
                volume_basis=basis,
            )
            amount_usd = amounts["volume_usd"]
            volume_div = amounts["volume_div"]
            basis = amounts["volume_basis"]
        except ValueError as exc:
            fx_error = str(exc)
    return {
        "id": data.get("id"),
        "cu": canonical_cu(data.get("cu")),
        "proposed_spread": spread,
        "amount_usd": amount_usd,
        "volume_div": volume_div,
        "volume_basis": basis if basis in {"USD", "DIV"} else "USD",
        "product": product,
        "tipo": _text(data.get("tipo"), "N/A"),
        "currency": currency,
        "pair": market_pair(currency),
        "quote_convention": quote_convention(currency),
        "is_divisa": divisa,
        "desk_rate": desk_display,
        "desk_rate_canonical": desk_canonical,
        "usd_pen_reference": usd_pen,
        "desk_rate_source": _text(data.get("deskRateSource")),
        "usd_pen_source": _text(data.get("usdPenSource")),
        "client_rate_canonical": client_canonical,
        "fx_error": fx_error,
        "market_context": _text(data.get("marketContext"), context.market_context),
        "client_profile": _normalise_profile(data.get("clientProfile")),
    }


def _offer_signature(item: dict, profile: dict) -> tuple:
    # ``tipo`` y contexto forman parte del modelo ML, por eso tambien integran
    # la firma aunque el contrato minimo destaque CU/producto/monto/spread.
    return (
        item["cu"], item["proposed_spread"], item["amount_usd"],
        item["volume_div"], item["volume_basis"], item["product"], item["tipo"],
        item["currency"], item["desk_rate"], item["usd_pen_reference"], item["market_context"],
        _profile_fingerprint(profile),
    )


_PRICING_PROFILE_FIELDS = (
    "cu", "avg_spread", "median_spread", "min_spread", "max_spread", "spread_std",
    "total_transactions",
    "price_sensitivity_proxy", "urgency_proxy_score",
    "relationship_depth_score", "negotiation_proxy_score",
    "sophistication_score", "client_segment",
)


def _profile_fingerprint(profile: dict) -> tuple:
    """Firma estable de los campos del perfil que pueden cambiar el pricing."""
    # Normalizar aqui tambien hace imposible que un llamador futuro construya
    # una firma con semantica distinta a la usada por el evaluador.
    data = normalise_profile(profile)
    values = []
    for field in _PRICING_PROFILE_FIELDS:
        if field in PROFILE_NUMERIC_DEFAULTS:
            value = _finite(data.get(field), PROFILE_NUMERIC_DEFAULTS[field])
        elif field in PROFILE_HISTORY_FIELDS:
            value = optional_finite(data.get(field))
        else:
            value = _text(data.get(field))
        values.append((field, value))
    return tuple(values)


def _effective_benchmark(item: dict, profile: dict, context: PricingContext):
    """Cascada de degradacion del benchmark.

    | Escalon | Fuente                                   | Etiqueta           |
    | 1       | indice con elasticidad propia            | cliente_ajustado   |
    | 2       | indice con elasticidad pooled            | cliente_pool       |
    | 3       | client_median_lookup (mediana plana)     | cliente_mediana    |
    | 4       | mediana de cartera                       | cartera            |
    | 5       | 20.0 bps                                 | fallback_default   |

    La prima de volatilidad se aplica una sola vez y de forma uniforme sobre el
    escalon que gane. Antes se sumaba al lookup y a la cartera pero no a
    ``profile.median_spread``, de modo que ese escalon quedaba sin prima.
    """
    if item.get("is_divisa"):
        details = benchmark_details(
            context.benchmark_index, item["cu"], item["amount_usd"],
            currency=item["currency"], tipo=item["tipo"], product=item["product"],
        )
        effective = optional_finite(details.get("value"))
        if effective is None or effective <= 0:
            effective = 20.0
            details = {**details, "source": "fallback_default", "insufficient": True,
                       "data_sufficiency": "fallback", "confidence": "baja"}
        # La prima disponible hoy está calibrada para USD/PEN. Aplicarla a un
        # spread económico de divisas mezclaría unidades y queda deshabilitada.
        return effective, None, None, effective, details.get("source"), details

    raw_rf = context.benchmarks_by_cu.get(item["cu"])
    rf = optional_finite(raw_rf)
    # La validez se decide sobre la salida cruda. Un cero, negativo o NaN no
    # puede convertirse en benchmark valido al sumarle volatilidad.
    valid_rf = rf if rf is not None and rf > 0 else None
    benchmark_arg = (
        valid_rf + context.volatility_premium if valid_rf is not None else None
    )
    portfolio = context.portfolio_median
    adjusted_portfolio = (
        portfolio + context.volatility_premium if portfolio is not None and portfolio > 0 else portfolio
    )

    conditioned = benchmark_for(
        context.benchmark_index, item["cu"], item["amount_usd"],
    )
    if conditioned is not None:
        effective = conditioned + context.volatility_premium
        source = benchmark_source_for(context.benchmark_index, item["cu"])
        details = {
            "source": source, "valid_operations": 0, "effective_n": None,
            "confidence": "baja", "data_sufficiency": "fallback",
            "insufficient": source in {"cartera", "fallback_default"}, "profile": {},
        }
        return effective, raw_rf, benchmark_arg, adjusted_portfolio, source, details

    effective = resolve_benchmark(profile, benchmark_arg, adjusted_portfolio)
    source = benchmark_source(benchmark_arg, profile, adjusted_portfolio)
    details = {
        "source": source, "valid_operations": 0, "effective_n": None,
        "confidence": "baja", "data_sufficiency": "fallback",
        "insufficient": source in {"cartera", "fallback_default"}, "profile": {},
    }
    return effective, raw_rf, benchmark_arg, adjusted_portfolio, source, details


def _fx_quote_for_spread(item: dict, spread: float) -> dict:
    if not item.get("is_divisa"):
        return {}
    if item.get("fx_error"):
        return {"error": item["fx_error"]}
    try:
        client_canonical = client_rate_from_spread(
            item["desk_rate_canonical"], spread,
            item["usd_pen_reference"], item["tipo"],
        )
        amounts = quote_amounts(
            client_rate_canonical=client_canonical,
            spread_bps=spread,
            volume_usd=item["amount_usd"],
            volume_div=item["volume_div"],
            volume_basis=item["volume_basis"],
        )
        return {
            "clientRate": display_from_canonical(client_canonical, item["currency"]),
            "clientRateCanonical": client_canonical,
            "volumeUSD": amounts["volume_usd"],
            "volumeDIV": amounts["volume_div"],
            "volumeBasis": amounts["volume_basis"],
            "rofPen": amounts["rof_pen"],
        }
    except ValueError as exc:
        return {"error": str(exc)}


def _apply_fx_result(item: dict, result: dict, scenarios: list[dict], meta: dict) -> None:
    if not item.get("is_divisa"):
        return
    proposed = _fx_quote_for_spread(item, item["proposed_spread"])
    scenario_rates = {}
    labels = {
        "minimumChargeable": result.get("minimumChargeable", result.get("conservative")),
        "recommended": result.get("recommended"),
        "maximumChargeable": result.get("maximumChargeable", result.get("aggressive")),
    }
    for label, spread in labels.items():
        scenario_rates[label] = _fx_quote_for_spread(item, float(spread))
    for scenario in scenarios:
        scenario.update(_fx_quote_for_spread(item, float(scenario.get("spread") or 0)))
    result.update({
        "currency": item["currency"],
        "pair": item["pair"],
        "quoteConvention": item["quote_convention"],
        "deskRate": item["desk_rate"],
        "usdPenReference": item["usd_pen_reference"],
        "deskRateSource": item["desk_rate_source"],
        "usdPenSource": item["usd_pen_source"],
        "clientRate": proposed.get("clientRate"),
        "volumeUSD": proposed.get("volumeUSD", item["amount_usd"]),
        "volumeDIV": proposed.get("volumeDIV", item["volume_div"]),
        "volumeBasis": proposed.get("volumeBasis", item["volume_basis"]),
        "rofPen": proposed.get("rofPen"),
        "fxError": proposed.get("error"),
        "scenarioRates": scenario_rates,
        "pricingSource": meta.get("source"),
        "dataSufficiency": meta.get("data_sufficiency"),
        "dataConfidence": meta.get("confidence"),
        "validOperations": int(meta.get("valid_operations") or 0),
        "effectiveOperations": meta.get("effective_n"),
        "insufficientData": bool(meta.get("insufficient")),
    })


def evaluate_pricing_items(items, context: PricingContext) -> list[dict]:
    """Evalua ofertas preservando orden e IDs y deduplicando firmas identicas."""
    normalised = [_normalise_item(item, context) for item in (items or [])]
    unique: dict[tuple, tuple[dict, dict]] = {}
    signatures = []
    for item in normalised:
        # La firma se construye sobre el mismo perfil efectivo que usara el
        # evaluador. Si existe uno almacenado, clientProfile no cambia pricing;
        # si no, su version canonica determina tanto pricing como dedupe.
        profile = context.profiles_by_cu.get(item["cu"]) or item["client_profile"]
        signature = _offer_signature(item, profile)
        signatures.append(signature)
        unique.setdefault(signature, (item, profile))

    prepared = []
    probability_cases = []
    for signature, (item, profile) in unique.items():
        cu = item["cu"]
        client = context.clients_by_cu.get(cu) or {}
        benchmark, raw_rf, model_benchmark, portfolio, bench_source, benchmark_meta = _effective_benchmark(
            item, profile, context,
        )
        if item.get("is_divisa") and benchmark_meta.get("profile"):
            profile = _normalise_profile({**profile, **benchmark_meta["profile"], "cu": item["cu"]})
        offer = {
            "proposed_spread": item["proposed_spread"],
            "amount_usd": item["amount_usd"],
            "product": item["product"],
            "tipo": item["tipo"],
            "currency": item["currency"],
            "pair": item["pair"],
            "market_context": item["market_context"],
            "portfolio_median": portfolio,
            "client_at_risk": bool((client.get("activity") or {}).get("risk")),
            "months_since_last": (client.get("activity") or {}).get("monthsSinceLast"),
            "risk_reason": (client.get("activity") or {}).get("riskReason"),
        }
        band = client_band(
            context.benchmark_index, cu, item["amount_usd"],
            currency=item["currency"], tipo=item["tipo"], product=item["product"],
        )
        candidates = list(spread_candidates(profile, benchmark, band))
        pricing_floor = float(math.ceil(commercial_spread_floor(
            profile, benchmark, portfolio,
            client_at_risk=offer["client_at_risk"],
        )))
        if pricing_floor not in candidates:
            candidates.append(pricing_floor)
            candidates.sort()
        probability_positions: dict[float, int] = {}
        # Reusar la probabilidad propuesta si coincide con un candidato.
        for spread in [offer["proposed_spread"], *candidates]:
            key = float(spread)
            if key in probability_positions:
                continue
            trial = {**offer, "proposed_spread": key, "benchmark_spread": benchmark}
            probability_positions[key] = len(probability_cases)
            probability_cases.append((profile, trial, benchmark))
        prepared.append({
            "signature": signature,
            "item": item,
            "profile": profile,
            "client": client,
            "benchmark": benchmark,
            "raw_rf": raw_rf,
            "model_benchmark": model_benchmark,
            "portfolio": portfolio,
            "benchmark_source": bench_source,
            "benchmark_meta": benchmark_meta,
            "offer": offer,
            "candidates": candidates,
            "positions": probability_positions,
        })

    probabilities, acceptance_source = acceptance_probabilities(
        probability_cases, context.acceptance_state, return_source=True,
    )
    evaluated: dict[tuple, dict] = {}
    client_counts = context.acceptance_state.get("client_counts", {})

    for row in prepared:
        positions = row["positions"]
        candidate_probabilities = [probabilities[positions[float(spread)]]
                                   for spread in row["candidates"]]
        scenarios = generate_spread_scenarios(
            row["profile"], row["offer"], row["benchmark"],
            probabilities=candidate_probabilities,
            candidates=row["candidates"],
        )
        recommendation = recommend_from_scenarios(
            row["profile"], row["offer"], row["benchmark"], scenarios,
        )
        proposed_probability = probabilities[
            positions[float(row["offer"]["proposed_spread"])]
        ]
        recommended_probability = (
            float(recommendation.get("probability")) if recommendation
            else proposed_probability
        )
        result = frontend_result(
            row["client"], row["profile"], row["offer"], proposed_probability,
            recommendation, scenarios, row["benchmark"], recommended_probability,
        )
        _apply_fx_result(row["item"], result, scenarios, row["benchmark_meta"])
        cu = row["item"]["cu"]
        profile_cu = canonical_cu(row["profile"].get("cu")) or cu
        evaluated[row["signature"]] = {
            "cu": cu,
            "result": result,
            "probability": round(proposed_probability, 3),
            "likelihood": "Alta" if proposed_probability >= 0.7 else "Media" if proposed_probability >= 0.4 else "Baja",
            "recommendation": recommendation,
            "scenarios": scenarios,
            "benchmark": row["benchmark"],
            "legacy_benchmark": row["model_benchmark"],
            "marketContext": row["offer"]["market_context"],
            "profile_found": bool(row["profile"]),
            "benchmark_source": row["benchmark_source"],
            "acceptance_source": acceptance_source,
            "recommended_probability": recommended_probability,
            "client_data_points": {
                "transactions": int(
                    row["benchmark_meta"].get("valid_operations")
                    if row["item"].get("is_divisa")
                    else _finite(row["profile"].get("total_transactions"), 0.0)
                ),
                "labeled_quotes": int(_finite(client_counts.get(profile_cu), 0.0)),
            },
            "currency": row["item"]["currency"],
            "pair": row["item"]["pair"],
            "data_sufficiency": row["benchmark_meta"].get("data_sufficiency"),
        }

    output = []
    for item, signature in zip(normalised, signatures):
        output.append({"id": item["id"], **evaluated[signature]})
    return output


def compact_result(evaluation: dict) -> dict:
    result = evaluation["result"]
    compact = {
        "id": evaluation.get("id"),
        "cu": evaluation.get("cu"),
        "conservative": result.get("conservative"),
        "recommended": result.get("recommended"),
        "aggressive": result.get("aggressive"),
        "minimumChargeable": result.get("minimumChargeable"),
        "minimumChargeableProbability": result.get("minimumChargeableProbability"),
        "maximumChargeable": result.get("maximumChargeable"),
        "maximumChargeableProbability": result.get("maximumChargeableProbability"),
        "pricingMode": result.get("pricingMode"),
        "pricingFloor": result.get("pricingFloor"),
        "pricingReason": result.get("pricingReason"),
        "benchmark": result.get("benchmark"),
        "recommendedProbability": round(float(evaluation.get("recommended_probability") or 0), 3),
        "confidence": result.get("confidence"),
        "benchmarkSource": evaluation.get("benchmark_source"),
        "acceptanceSource": evaluation.get("acceptance_source"),
    }
    for key in (
        "currency", "pair", "quoteConvention", "deskRate", "usdPenReference",
        "deskRateSource", "usdPenSource",
        "clientRate", "volumeUSD", "volumeDIV", "volumeBasis", "rofPen",
        "scenarioRates", "pricingSource", "dataSufficiency", "dataConfidence",
        "validOperations", "effectiveOperations", "insufficientData", "fxError",
    ):
        if key in result:
            compact[key] = result.get(key)
    return compact


def frontend_result(client: dict, profile: dict, offer: dict, prob: float,
                    rec: dict | None, scenarios: list[dict], benchmark: float | None,
                    recommended_probability: float | None = None) -> dict:
    amount = _finite(offer.get("amount_usd"), 0.0)
    proposed = _finite(offer.get("proposed_spread"), 0.0)
    scenarios = sorted(scenarios or [], key=lambda scenario: scenario.get("spread", 0))
    if rec:
        recommended = _finite(rec.get("spread") or proposed or benchmark or 20, 20.0)
    else:
        recommended = _finite(benchmark or proposed or 20, 20.0)

    def closest(target: float, default: float) -> float:
        if not scenarios:
            return float(round(default))
        scenario = min(scenarios, key=lambda candidate: abs(float(candidate.get("probability", 0)) - target))
        return float(round(_finite(scenario.get("spread") or default, default)))

    minimum_chargeable = closest(
        float(config.MINIMUM_CHARGEABLE_TARGET_PROB), recommended,
    )
    chargeable = [
        scenario for scenario in scenarios
        if _finite(scenario.get("probability"), 0.0)
        >= float(config.MAXIMUM_CHARGEABLE_MIN_PROB)
    ]
    maximum_chargeable = max(minimum_chargeable, (
        float(round(max(_finite(scenario.get("spread"), 0.0)
                            for scenario in chargeable)))
        if chargeable else float(round(recommended))
    ))
    # El selector del dominio ya respeta el piso y 66%; estas defensas mantienen
    # el contrato ordenado incluso ante una grilla incompleta o un modelo externo.
    recommended = max(minimum_chargeable, min(float(round(recommended)), maximum_chargeable))

    def probability_at(value: float, default: float) -> float:
        if not scenarios:
            return default
        scenario = min(
            scenarios,
            key=lambda candidate: abs(_finite(candidate.get("spread"), value) - value),
        )
        return _finite(scenario.get("probability"), default)

    minimum_probability = probability_at(minimum_chargeable, prob)
    maximum_probability = probability_at(maximum_chargeable, prob)
    rec_prob = probability_at(recommended, _finite(recommended_probability, prob))
    decision = "Acepta" if prob >= 0.66 else "Negocia" if prob >= 0.40 else "Rechaza"
    scores = client.get("scores") or {}
    stats = client.get("stats") or {}
    spread_reference = _finite(benchmark or stats.get("medianAccepted") or recommended, recommended)
    spread_gap = proposed - spread_reference
    # Piso de 1 bp: la mesa cotiza en enteros, una concesión de medio punto no
    # es representable y se mostraría como 0.
    concession = max(1.0, min(5.0, max(0, spread_gap) * 0.35 + _finite(scores.get("neg"), 50) / 45))
    relationship = _finite(scores.get("rel"), 50)
    price = _finite(scores.get("price"), 50)
    risk_score = int(max(0, min(96, max(0, proposed - maximum_chargeable) * 12 + price * 0.28 - relationship * 0.10)))
    drivers = [
        {"label": "Historial reciente del cliente", "val": round(-(spread_gap / max(recommended, 1)), 2)},
        {"label": "Sensibilidad al precio", "val": round(-(price / 100) * max(0, spread_gap) / 10, 2)},
        {"label": "Profundidad de relacion", "val": round((relationship / 100) * 0.6, 2)},
        {"label": "Benchmark Python", "val": round((float(benchmark or recommended) - proposed) / max(proposed, 1), 2)},
    ]
    total_transactions = _finite(profile.get("total_transactions"), 0.0)
    return {
        "probability": round(prob, 3),
        "recommendedProbability": round(rec_prob, 3),
        "decision": decision,
        "recommended": float(round(recommended)),
        # Claves legacy conservadas para agenda/exportaciones existentes.
        "conservative": float(round(minimum_chargeable)),
        "aggressive": float(round(maximum_chargeable)),
        "minimumChargeable": float(round(minimum_chargeable)),
        "minimumChargeableProbability": round(minimum_probability, 3),
        "maximumChargeable": float(round(maximum_chargeable)),
        "maximumChargeableProbability": round(maximum_probability, 3),
        "pricingMode": "reactivacion" if offer.get("client_at_risk") else "normal",
        "pricingFloor": float(round(minimum_chargeable)),
        "pricingReason": offer.get("risk_reason") if offer.get("client_at_risk") else None,
        "recommendedMinProbability": float(config.RECOMMENDED_MIN_PROB),
        "maximumChargeableMinProbability": float(config.MAXIMUM_CHARGEABLE_MIN_PROB),
        "counteroffer": {
            "prob": 0.55 if decision == "Negocia" else 0.22,
            "counter": float(round(max(1.0, proposed - concession))),
            "concession": float(round(concession)),
        },
        "relationshipRisk": {
            "score": risk_score,
            "level": "Alto" if risk_score >= 60 else "Medio" if risk_score >= 32 else "Bajo",
        },
        "expRevenue": calculate_expected_revenue(amount, proposed, prob),
        "maxRevenue": amount * proposed / 10000.0,
        "recRevenue": calculate_expected_revenue(amount, recommended, rec_prob),
        "drivers": sorted(drivers, key=lambda driver: abs(driver["val"]), reverse=True),
        # El benchmark es una referencia analítica, no un spread cotizable:
        # conserva su precisión (la prima de volatilidad es fraccionaria).
        "benchmark": round(float(benchmark or recommended), 1),
        "threshold": round(_finite(stats.get("spreadThreshold") or maximum_chargeable, maximum_chargeable), 1),
        "confidence": round(max(0.5, min(0.95, 0.56 + min(total_transactions / 500, 0.25) + abs(prob - 0.5) * 0.35)), 2),
    }
