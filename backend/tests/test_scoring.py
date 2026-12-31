"""Tests del scoring engine.

Función pura: Report → (score, risk_level, summary). Sin red.
"""

import pytest

from app.analyzers.scoring import compute_score, populate, populate_for_delivery
from app.models.report import (
    DescriptionFinding,
    InvoiceData,
    ListingData,
    PhotoFinding,
    PriceEstimate,
    Report,
    RepuveResult,
    RiskLevel,
    SellerFinding,
    Source,
)


def _base_report(**overrides) -> Report:
    base = {
        "score": 0,
        "risk_level": RiskLevel.RED,
        "summary": "",
        "listing": ListingData(
            source=Source.MERCADOLIBRE,
            title="Honda Civic 2018",
            price_mxn=230_000,
            year=2018,
            make="Honda",
            model="Civic",
            kilometers=80_000,
            location="CDMX",
        ),
        "repuve": RepuveResult(queried=False),
        "price": PriceEstimate(comparables_count=0),
        "photo_findings": [],
        "description_findings": [],
        "seller_findings": [],
        "questions_for_seller": [],
    }
    base.update(overrides)
    return Report(**base)


# ---------------------------------------------------------------------------
# Cases that should land green (≥70)


def test_clean_listing_lands_green() -> None:
    score, risk, summary = compute_score(_base_report())
    assert score == 100
    assert risk == RiskLevel.GREEN
    assert "Verificarro le da 100/100" in summary


def test_clean_with_minor_low_findings_still_green() -> None:
    rep = _base_report(
        photo_findings=[
            PhotoFinding(photo_index=0, issue="low_quality", severity="low", note="x"),
            PhotoFinding(photo_index=1, issue="low_quality", severity="low", note="x"),
        ],
        seller_findings=[
            SellerFinding(flag="other", severity="low", note="sin nombre"),
        ],
    )
    score, risk, _ = compute_score(rep)
    assert risk == RiskLevel.GREEN
    assert score >= 95


# ---------------------------------------------------------------------------
# Casos amarillos y fronteras: tests/golden/score_golden.json (G03-G05, G14, G17, G24), comparados señal por
# señal en test_paridad_golden.py. Aquí había dos pruebas que aceptaban «verde o amarillo» y «≥ 60» con
# comentarios que reconocían no saber el resultado; el oráculo fija el valor exacto.


# ---------------------------------------------------------------------------
# Cases that should land RED (< 40)


def test_stolen_vehicle_drops_to_red() -> None:
    """Vehículo robado fuerza red por kill switch, aunque score sea 50.

    El penalty es -50, score quedaría en 50 (yellow numéricamente),
    pero el kill switch del scoring escala a red automáticamente —
    un auto robado nunca debe mostrarse como yellow.
    """
    rep = _base_report(
        repuve=RepuveResult(queried=True, is_stolen=True, raw_status="robado"),
    )
    score, risk, summary = compute_score(rep)
    assert score == 50
    assert risk == RiskLevel.RED  # kill switch
    assert "ROBADO" in summary


def test_stolen_plus_findings_lands_red() -> None:
    rep = _base_report(
        repuve=RepuveResult(queried=True, is_stolen=True),
        description_findings=[
            DescriptionFinding(flag="seller_abroad", severity="high", excerpt="x"),
            DescriptionFinding(flag="advance_payment_request", severity="high", excerpt="x"),
        ],
        seller_findings=[
            SellerFinding(flag="new_account", severity="high", note="10 días"),
        ],
    )
    # 100 - 50 (stolen) - 20 (2 high desc) - 15 (high seller) = 15 → red
    score, risk, _ = compute_score(rep)
    assert score == 15
    assert risk == RiskLevel.RED


def test_vin_high_alert_kill_switch_forces_red() -> None:
    """Una alerta high en vin_check (placa clonada, VIN no coincide)
    fuerza red por kill switch, aunque el score numérico esté en
    rango green/yellow."""
    from app.models.report import (
        VinAlertModel,
        VinCheck,
        VinDecodedModel,
    )
    rep = _base_report(
        vin_check=VinCheck(
            decoded=VinDecodedModel(
                vin="5YFEPRAE0LP000001",
                valid_format=True, valid_checksum=True,
                wmi="5YF", country="USA", manufacturer="Toyota",
                year=2020,
            ),
            matches_listing=False,
            alerts=[VinAlertModel(
                severity="high",
                message="VIN físico es Toyota pero anuncio dice Honda. POSIBLE PLACA CLONADA",
            )],
        ),
    )
    score, risk, _ = compute_score(rep)
    # Penalty -25 → score 75 (verde numéricamente) pero kill switch escala
    assert score == 75
    assert risk == RiskLevel.RED


def test_vin_low_alert_no_kill_switch() -> None:
    """Una alerta low (año ±1) NO dispara el kill switch."""
    from app.models.report import (
        VinAlertModel,
        VinCheck,
        VinDecodedModel,
    )
    rep = _base_report(
        vin_check=VinCheck(
            decoded=VinDecodedModel(
                vin="2HGFC2F65JH500001",
                valid_format=True, valid_checksum=True,
                wmi="2HG", country="Canadá", manufacturer="Honda",
                year=2018,
            ),
            matches_listing=True,
            alerts=[VinAlertModel(
                severity="low",
                message="Diferencia de 1 año normal por fechas de fabricación",
            )],
        ),
    )
    score, risk, _ = compute_score(rep)
    assert risk == RiskLevel.GREEN


def test_too_cheap_red_flag() -> None:
    """Anuncio sospechosamente barato (delta -37%) suma penalty."""
    rep = _base_report(
        price=PriceEstimate(
            fair_price_mxn=365_000, range_low_mxn=300_000, range_high_mxn=633_000,
            delta_pct=-37.0, comparables_count=7, sources=["mercadolibre"],
        ),
    )
    score, _, summary = compute_score(rep)
    assert score == 85  # 100 - 15
    assert "abajo de autos iguales" in summary


# ---------------------------------------------------------------------------
# Caps


def test_low_findings_capped() -> None:
    """20 findings low no rompen el score: el cap es 5."""
    rep = _base_report(
        photo_findings=[
            PhotoFinding(photo_index=i, issue="low_quality", severity="low", note="x")
            for i in range(20)
        ],
    )
    score, _, _ = compute_score(rep)
    assert score == 95  # 100 - 5 (cap low)


def test_high_findings_capped_at_30() -> None:
    """5 findings high no penalizan más que 3: el cap es 30."""
    rep = _base_report(
        description_findings=[
            DescriptionFinding(flag="urgency", severity="high", excerpt=f"x{i}")
            for i in range(5)
        ],
    )
    score, _, _ = compute_score(rep)
    assert score == 70  # 100 - 30 (cap high)


# ---------------------------------------------------------------------------
# populate mutates


def test_populate_writes_score_and_risk() -> None:
    rep = _base_report(
        repuve=RepuveResult(queried=True, is_stolen=True),
    )
    out = populate(rep)
    assert out is rep  # same instance
    assert rep.score == 50
    # Kill switch: REPUVE robado → red, aunque score sea 50 (yellow num).
    assert rep.risk_level == RiskLevel.RED
    assert rep.summary  # non-empty


def test_populate_summary_includes_recommendation() -> None:
    rep = _base_report(
        repuve=RepuveResult(queried=True, is_stolen=True),
        description_findings=[
            DescriptionFinding(flag="seller_abroad", severity="high", excerpt="x")
        ] * 3,
    )
    populate(rep)
    assert "Recomendación" in rep.summary
    assert "no pagues todavía" in rep.summary


@pytest.mark.parametrize(("robado", "riesgo"), [(None, "yellow"), (False, "green"), (True, "red")])
def test_sin_la_respuesta_de_repuve_no_se_entrega_en_verde(robado, riesgo) -> None:
    rep = populate_for_delivery(_base_report(repuve=RepuveResult(queried=robado is not None, is_stolen=robado)))
    assert rep.risk_level.value == riesgo
    assert ("Falta saber si tiene reporte de robo" in rep.summary) == (robado is None)
    if not robado:  # robado es rojo por interruptor, no por puntaje
        assert _risk_level(rep.score).value == riesgo


def test_lo_que_ya_estaba_peor_no_mejora_por_faltar_repuve() -> None:
    graves = [DescriptionFinding(flag="other", severity="high", excerpt="x")] * 3
    vendedor = [SellerFinding(flag="new_account", severity="high", note="x")] * 2
    antes = populate(_base_report(description_findings=graves, seller_findings=vendedor))
    despues = populate_for_delivery(_base_report(description_findings=graves, seller_findings=vendedor))
    assert antes.risk_level.value != "green"
    assert (despues.score, despues.risk_level, despues.summary) == (antes.score, antes.risk_level, antes.summary)


_LIMPIO = RepuveResult(queried=True, is_stolen=False)


@pytest.mark.parametrize(("sat", "leido_de", "riesgo"), [
    ("cancelado", "qr", "red"), ("cancelado", "foto", "red"),
    ("no_encontrado", "qr", "red"), ("no_coincide", "qr", "red"),
    ("no_encontrado", "foto", "yellow"), ("no_coincide", None, "yellow"),  # puede ser una letra mal leída
    ("vigente", "qr", "green"), (None, "qr", "green"),
])
def test_la_respuesta_del_sat_manda_en_la_entrega(sat, leido_de, riesgo) -> None:
    rep = populate_for_delivery(_base_report(repuve=_LIMPIO, invoice=InvoiceData(sat_status=sat, leido_de=leido_de)))
    assert (rep.risk_level.value, _risk_level(rep.score).value) == (riesgo, riesgo)
    assert ("SAT" in rep.summary) == (riesgo != "green")


@pytest.mark.parametrize("hallazgos", [
    {"photo_findings": [PhotoFinding(photo_index=0, issue="rust", severity="high", note="x")]},
    {"description_findings": [DescriptionFinding(flag="other", severity="high", excerpt="x")]},
    {"seller_findings": [SellerFinding(flag="other", severity="high", note="x")]},
])
def test_con_un_hallazgo_grave_no_se_entrega_en_verde(hallazgos) -> None:
    rep = populate_for_delivery(_base_report(repuve=_LIMPIO, **hallazgos))
    assert (rep.score, rep.risk_level) == (69, RiskLevel.YELLOW)
    assert "No encontramos alertas graves" not in rep.summary
    # La fórmula del puntaje no cambió: es una regla de la entrega.
    assert compute_score(_base_report(repuve=_LIMPIO, **hallazgos))[1] == RiskLevel.GREEN


@pytest.mark.parametrize("rojo", [
    {"repuve": RepuveResult(queried=True, is_stolen=True)}, {"repuve": _LIMPIO, "vin": True},
])
def test_en_la_entrega_el_numero_no_contradice_al_color(rojo) -> None:
    rojo = dict(rojo)
    if rojo.pop("vin", False):
        rojo["vin_check"] = _vin_check("high")
    rep = populate_for_delivery(_base_report(**rojo))
    assert (rep.score, rep.risk_level) == (39, RiskLevel.RED)


def test_el_resumen_dice_que_quedo_sin_revisar() -> None:
    rep = populate_for_delivery(_base_report(repuve=_LIMPIO, sin_revisar={"anuncio": "x", "fotos": "y"}))
    assert "Quedó sin revisar: el texto del anuncio, las fotos." in rep.summary


# ---------------------------------------------------------------------------
# Reglas de puntaje que faltaban (docs/reglas.md, sección Puntaje)

from app.analyzers.scoring import _risk_level  # noqa: E402
from app.models.report import VinAlertModel, VinCheck, VinDecodedModel  # noqa: E402


@pytest.mark.parametrize(
    ("score", "risk"),
    [
        (100, RiskLevel.GREEN),
        (70, RiskLevel.GREEN),
        (69, RiskLevel.YELLOW),
        (40, RiskLevel.YELLOW),
        (39, RiskLevel.RED),
        (0, RiskLevel.RED),
    ],
)
def test_risk_level_boundaries(score: int, risk: RiskLevel) -> None:
    """verde ≥ 70 · amarillo 40-69 · rojo < 40."""
    assert _risk_level(score) == risk


def _score(**overrides) -> int:
    return compute_score(_base_report(**overrides))[0]


def test_repuve_legal_irregular_penalty_25() -> None:
    assert _score(repuve=RepuveResult(queried=True, has_legal_status=False)) == 75


def test_repuve_not_queried_has_no_penalty() -> None:
    """Sin consulta no hay castigo: el tope del preview se aplica aparte."""
    assert _score(repuve=RepuveResult(queried=False)) == 100


@pytest.mark.parametrize(
    ("delta", "expected"),
    [
        (30.0, 90),     # exactamente +30 % → sobrepuesto (-10)
        (29.9, 100),
        (-30.0, 85),    # exactamente -30 % → sospechosamente barato (-15)
        (-29.9, 100),
        (-80.0, 85),    # el castigo no crece con la magnitud
    ],
)
def test_price_thresholds_are_inclusive(delta: float, expected: int) -> None:
    price = PriceEstimate(fair_price_mxn=200_000, delta_pct=delta, comparables_count=10)
    assert _score(price=price) == expected


def test_price_without_fair_price_has_no_penalty() -> None:
    price = PriceEstimate(fair_price_mxn=None, delta_pct=-60.0, comparables_count=0)
    assert _score(price=price) == 100


@pytest.mark.parametrize(("n", "expected"), [(1, 97), (5, 85), (6, 85), (20, 85)])
def test_medium_findings_3_each_capped_at_15(n: int, expected: int) -> None:
    findings = [
        PhotoFinding(photo_index=i, issue="other", severity="medium", note="x")
        for i in range(n)
    ]
    assert _score(photo_findings=findings) == expected


@pytest.mark.parametrize(
    ("severity", "n", "expected"),
    [
        ("high", 1, 85),
        ("high", 2, 70),
        ("high", 5, 70),     # tope 30
        ("medium", 1, 95),
        ("medium", 3, 85),
        ("medium", 9, 85),   # tope 15
        ("low", 10, 100),    # informativo, sin castigo
    ],
)
def test_seller_penalties_and_caps(severity: str, n: int, expected: int) -> None:
    findings = [SellerFinding(flag="other", severity=severity, note="x") for _ in range(n)]
    assert _score(seller_findings=findings) == expected


def _vin_check(*severities: str) -> VinCheck:
    return VinCheck(
        decoded=VinDecodedModel(
            vin="5YFEPRAE0LP000001", valid_format=True, valid_checksum=True, wmi="5YF",
        ),
        matches_listing=False,
        alerts=[VinAlertModel(severity=s, message="x") for s in severities],
    )


@pytest.mark.parametrize(
    ("severities", "expected"),
    [
        (("high",), 75),
        (("high", "high"), 50),
        (("high", "high", "high"), 50),       # tope 50
        (("medium",), 92),
        (("medium", "medium", "medium"), 84),  # tope 16
        (("high", "medium"), 75),             # con high, las medias no suman
        (("low", "low"), 100),
    ],
)
def test_vin_penalties_and_caps(severities: tuple[str, ...], expected: int) -> None:
    assert _score(vin_check=_vin_check(*severities)) == expected


def test_score_never_below_zero() -> None:
    """Con todas las señales al máximo el puntaje se queda en 0, nunca negativo."""
    rep = _base_report(
        repuve=RepuveResult(queried=True, is_stolen=True, has_legal_status=False),
        price=PriceEstimate(fair_price_mxn=200_000, delta_pct=-50.0, comparables_count=5),
        photo_findings=[
            PhotoFinding(photo_index=i, issue="rust", severity=s, note="x")
            for i in range(10) for s in ("high", "medium", "low")
        ],
        description_findings=[
            DescriptionFinding(flag="urgency", severity=s, excerpt="x")
            for _ in range(10) for s in ("high", "medium", "low")
        ],
        seller_findings=[
            SellerFinding(flag="new_account", severity=s, note="x")
            for _ in range(5) for s in ("high", "medium")
        ],
        vin_check=_vin_check("high", "high"),
    )
    score, risk, _ = compute_score(rep)
    assert score == 0
    assert risk == RiskLevel.RED


def test_stolen_penalty_is_terminal_not_cumulative_with_legal() -> None:
    """Robado castiga 50 y no suma además la situación legal irregular."""
    rep = _base_report(repuve=RepuveResult(queried=True, is_stolen=True, has_legal_status=False))
    score, risk, _ = compute_score(rep)
    assert score == 50
    assert risk == RiskLevel.RED   # kill switch
