"""Combina los hallazgos de un `Report` en score 0-100 + risk_level + summary.

100% local. Función pura sin red ni I/O.

## Ponderación

Pesos style CWE: cada categoría aporta penalties con cap propio para que
un anuncio con 30 findings `low` no termine peor que uno robado.

| Señal                                      | Penalty | Cap (max acumulado) |
|--------------------------------------------|---------|---------------------|
| REPUVE: vehículo robado                    | 50      | 50 (terminal)       |
| REPUVE: situación legal irregular          | 25      | 25                  |
| Precio sobrepuesto (anuncio +30% vs fair)  | 10      | 10                  |
| Precio sospechosamente barato (-30%+)      | 15      | 15                  |
| photo / description finding `high`         | 10 c/u  | 30                  |
| photo / description finding `medium`       | 3 c/u   | 15                  |
| photo / description finding `low`          | 1 c/u   | 5                   |
| seller_finding `high`                      | 15 c/u  | 30                  |
| seller_finding `medium`                    | 5 c/u   | 15                  |
| seller_finding `low`                       | 0       | 0 (informativo)     |

`score = max(0, 100 - sum(penalties))`.

## Risk levels

- `green` ≥ 70: probablemente legítimo
- `yellow` 40-69: precaución, varios flags
- `red` < 40: red flags graves, no compres sin verificar

## Summary

Texto en español explicando el score con los 3 hallazgos más importantes
y una recomendación accionable.
"""

from __future__ import annotations

from app.analyzers.vin_decoder import compare_vins
from app.models.report import (
    DescriptionFinding,
    InvoiceData,
    PhotoFinding,
    PriceEstimate,
    Report,
    RepuveResult,
    RiskLevel,
    SellerFinding,
)


_PRICE_OVERPRICED_THRESHOLD = 30.0  # delta_pct ≥ +30% → sobrepuesto
_PRICE_TOO_CHEAP_THRESHOLD = -30.0  # delta_pct ≤ -30% → sospechoso

_GREEN_MIN = 70
_YELLOW_MIN = 40

# Caps acumulados por categoría
_CAP_FINDING_HIGH = 30
_CAP_FINDING_MEDIUM = 15
_CAP_FINDING_LOW = 5
_CAP_SELLER_HIGH = 30
_CAP_SELLER_MEDIUM = 15


def compute_score(report: Report) -> tuple[int, RiskLevel, str]:
    """Devuelve (score, risk_level, summary) para el `Report` dado.

    No muta el report — solo lee. La función `populate` lo escribe.

    Kill switches: ciertas señales convierten el risk a `red`
    independientemente del score numérico, porque indican fraude
    terminal:
    - REPUVE marca el vehículo como robado
    - VIN escaneado tiene alerta `high` (placa clonada / VIN distinto
      al de la descripción / VIN no coincide con REPUVE)
    """
    penalty, reasons = _compute_penalty(report)
    score = max(0, 100 - penalty)
    risk = _risk_level(score)

    # Kill switches → fuerzan red sin importar el score
    if report.repuve.is_stolen is True:
        risk = RiskLevel.RED
    if report.vin_check is not None and any(
        a.severity == "high" for a in report.vin_check.alerts
    ):
        risk = RiskLevel.RED

    summary = _build_summary(report, score, risk, reasons)
    return score, risk, summary


def populate(report: Report) -> Report:
    """Mutante conveniente: corre `compute_score` y escribe los campos."""
    score, risk, summary = compute_score(report)
    report.score = score
    report.risk_level = risk
    report.summary = summary
    return report


def populate_for_delivery(report: Report) -> Report:
    """`populate` para un reporte que se entrega: hay cosas que el puntaje solo no alcanza a decir.

    - Rojo si el SAT canceló la factura, o si con los datos exactos del QR no la tiene o no coincide.
    - Nunca verde con un hallazgo grave o con algo por salir de dudas (`_to_clear_up`): no saber si es robado no resta
      puntos, pero tampoco es «riesgo bajo».
    - El número nunca contradice al color: «75/100, alto riesgo» no se entiende.
    """
    populate(report)
    first = _to_clear_up(report) if report.risk_level == RiskLevel.GREEN else []
    if sat_reason := _sat_reason(report.invoice):
        report.risk_level = RiskLevel.RED
        first = [sat_reason]
    elif report.risk_level == RiskLevel.GREEN and (first or _has_grave(report)):
        report.risk_level = RiskLevel.YELLOW
    ceiling = {RiskLevel.RED: _YELLOW_MIN - 1, RiskLevel.YELLOW: _GREEN_MIN - 1}.get(report.risk_level, 100)
    report.score = min(report.score, ceiling)
    report.summary = _build_summary(
        report, report.score, report.risk_level, [*first, *_compute_penalty(report)[1]],
    )
    return report


def _sat_reason(invoice: InvoiceData | None) -> str | None:
    """Por qué la respuesta del SAT manda a rojo, o None. De una foto, «no la tiene» puede ser una letra mal leída."""
    if invoice is None:
        return None
    if invoice.sat_status == "cancelado":
        return "El SAT dice que la factura está cancelada"
    if invoice.leido_de != "qr":
        return None
    return {
        "no_encontrado": "El SAT no tiene esa factura",
        "no_coincide": "El SAT tiene ese folio, pero con otros datos",
    }.get(invoice.sat_status or "")


def _to_clear_up(report: Report) -> list[str]:
    """Dudas que se quitan con una consulta o comparando: en el teléfono estas mismas salen en amarillo."""
    reasons = []
    invoice, vin_check = report.invoice, report.vin_check
    if report.repuve.is_stolen is None:
        reasons.append("Falta saber si tiene reporte de robo: consúltalo en REPUVE")
    papers = (vin_check.decoded.vin if vin_check else None, invoice.niv if invoice else None)
    if report.niv_auto and any(niv and compare_vins(niv, report.niv_auto) == "casi" for niv in papers):
        reasons.append("El NIV del auto y el de los papeles casi son iguales: compáralos letra por letra")
    if invoice and invoice.sat_status in ("no_encontrado", "no_coincide"):
        reasons.append("El SAT no encontró la factura con los datos que leímos: escanea su código QR")
    return reasons


def _has_grave(report: Report) -> bool:
    findings = (*report.photo_findings, *report.exif_findings, *report.description_findings, *report.seller_findings)
    return any(f.severity == "high" for f in findings)


# ---------------------------------------------------------------------------
# Penalty calculator

# Señales del puntaje, en el orden en que se evalúan (y en que aparecen las razones del resumen).
SIGNALS: tuple[str, ...] = ("repuve", "precio", "fotos", "descripcion", "vendedor", "vin")


def score_breakdown(report: Report) -> dict[str, int]:
    """Castigo que aporta cada señal (ya con su tope). `score = max(0, 100 - suma)`.

    Es la misma cuenta que usa `compute_score`: permite comparar el puntaje señal por señal contra un
    oráculo (tests/golden/score_golden.json) y no sólo el total.
    """
    return _compute_breakdown(report, [])


def _compute_breakdown(report: Report, reasons: list[str]) -> dict[str, int]:
    return {
        "repuve": _repuve_penalty(report.repuve, reasons),
        "precio": _price_penalty(report.price, reasons),
        "fotos": _findings_penalty(report.photo_findings, label="fotos", reasons=reasons),
        "descripcion": _findings_penalty(
            report.description_findings, label="descripción", reasons=reasons
        ),
        "vendedor": _seller_penalty(report.seller_findings, reasons),
        "vin": _vin_penalty(report.vin_check, reasons),
    }


def _compute_penalty(report: Report) -> tuple[int, list[str]]:
    """Devuelve (penalty_total, lista de razones legibles para el summary)."""
    reasons: list[str] = []
    breakdown = _compute_breakdown(report, reasons)
    return sum(breakdown.values()), reasons


def _vin_penalty(vin_check, reasons: list[str]) -> int:
    """Penaliza alertas del VIN escaneado.

    `high` es penalty -25 (equivalente a REPUVE legal irregular) porque
    indica posible clonación de placa — uno de los fraudes más caros.
    `medium` es -8 (año fuera de tolerancia, etc).
    `low` es 0 (informativo, ej. ±1 año).
    """
    if vin_check is None:
        return 0
    high = sum(1 for a in vin_check.alerts if a.severity == "high")
    med = sum(1 for a in vin_check.alerts if a.severity == "medium")
    if high:
        reasons.append(
            "El NIV no cuadra con el anuncio o con los papeles"
        )
        return min(25 * high, 50)
    if med:
        return min(8 * med, 16)
    return 0


def _repuve_penalty(repuve: RepuveResult, reasons: list[str]) -> int:
    if repuve.is_stolen is True:
        reasons.append("REPUVE marca el vehículo como ROBADO")
        return 50
    penalty = 0
    if repuve.has_legal_status is False:
        reasons.append("REPUVE indica situación legal irregular")
        penalty += 25
    return penalty


def _price_penalty(price: PriceEstimate, reasons: list[str]) -> int:
    if price.delta_pct is None or price.fair_price_mxn is None:
        return 0
    delta = price.delta_pct
    if delta >= _PRICE_OVERPRICED_THRESHOLD:
        reasons.append(
            f"El precio está {delta:.0f}% arriba de autos iguales"
        )
        return 10
    if delta <= _PRICE_TOO_CHEAP_THRESHOLD:
        reasons.append(
            f"El precio está {-delta:.0f}% abajo de autos iguales: pregunta por qué tan barato"
        )
        return 15
    return 0


def _findings_penalty(
    findings: list[PhotoFinding] | list[DescriptionFinding],
    *,
    label: str,
    reasons: list[str],
) -> int:
    """Pondera findings de fotos o descripción con cap por severidad."""
    high = sum(1 for f in findings if f.severity == "high")
    med = sum(1 for f in findings if f.severity == "medium")
    low = sum(1 for f in findings if f.severity == "low")

    pen_high = min(high * 10, _CAP_FINDING_HIGH)
    pen_med = min(med * 3, _CAP_FINDING_MEDIUM)
    pen_low = min(low * 1, _CAP_FINDING_LOW)

    if high:
        reasons.append(_count(high, "alerta grave", "alertas graves", label))
    elif med:
        reasons.append(_count(med, "punto por aclarar", "puntos por aclarar", label))

    return pen_high + pen_med + pen_low


def _count(n: int, one: str, many: str, where: str) -> str:
    article = {"fotos": "las fotos", "descripción": "el anuncio o la factura", "vendedor": "el vendedor"}[where]
    return f"{n} {one if n == 1 else many} en {article}"


def _seller_penalty(findings: list[SellerFinding], reasons: list[str]) -> int:
    high = sum(1 for f in findings if f.severity == "high")
    med = sum(1 for f in findings if f.severity == "medium")

    pen_high = min(high * 15, _CAP_SELLER_HIGH)
    pen_med = min(med * 5, _CAP_SELLER_MEDIUM)

    if high:
        reasons.append(_count(high, "alerta grave", "alertas graves", "vendedor"))

    return pen_high + pen_med


# ---------------------------------------------------------------------------
# Summary builder


def _risk_level(score: int) -> RiskLevel:
    if score >= _GREEN_MIN:
        return RiskLevel.GREEN
    if score >= _YELLOW_MIN:
        return RiskLevel.YELLOW
    return RiskLevel.RED


def _build_summary(
    report: Report,
    score: int,
    risk: RiskLevel,
    reasons: list[str],
) -> str:
    """Texto narrativo en español. Cierra con recomendación según risk."""
    head = _head_for_risk(score, risk, report)
    body = ""
    if reasons:
        top = reasons[:3]
        bullets = "\n".join(f"  • {r}" for r in top)
        body = f"\n\nHallazgos principales:\n{bullets}"
        if len(reasons) > 3:
            body += f"\n  • Y {len(reasons) - 3} más, abajo"
    if report.sin_revisar:
        body += f"\n\nQuedó sin revisar: {', '.join(_PARTS[part] for part in report.sin_revisar)}."
    recommendation = _recommendation_for_risk(risk)
    return f"{head}{body}\n\n{recommendation}"


_PARTS = {
    "robo": "si tiene reporte de robo", "factura": "la factura ante el SAT", "anuncio": "el texto del anuncio",
    "precio": "si el precio es justo", "fotos": "las fotos", "vendedor": "la cuenta de quien vende",
}


def _head_for_risk(score: int, risk: RiskLevel, report: Report) -> str:
    listing = report.listing
    titulo = listing.title or f"{listing.make} {listing.model}".strip() or "el anuncio"
    titulo = titulo if titulo.startswith("(") else f"({titulo})"
    if risk == RiskLevel.GREEN:
        return (
            f"Verificarro le da {score}/100 a este anuncio {titulo}. "
            "No encontramos alertas graves."
        )
    if risk == RiskLevel.YELLOW:
        return (
            f"Verificarro le da {score}/100 a este anuncio {titulo}. "
            "Hay cosas por aclarar antes de soltar el cash."
        )
    return (
        f"Verificarro le da {score}/100 a este anuncio {titulo}. "
        "Encontramos alertas graves: puedes perder el dinero o el auto."
    )


def _recommendation_for_risk(risk: RiskLevel) -> str:
    if risk == RiskLevel.GREEN:
        return (
            "Recomendación: ve el auto en persona, compara la factura original "
            "y llévalo con tu mecánico antes de cerrar."
        )
    if risk == RiskLevel.YELLOW:
        return (
            "Recomendación: no cierres el trato sin ver el auto en persona, "
            "consultar la placa en REPUVE y llevarlo con tu mecánico."
        )
    return (
        "Recomendación: no pagues todavía. Si te mete prisa o no deja que lo "
        "revises, busca otro auto: ningún precio vale ese riesgo."
    )
