"""Paridad del puntaje y del precio justo contra oráculos calculados a mano (tests/golden/).

Por qué así (lecciones del programa de calidad, 24-nov):
- Una prueba que copia la fórmula del código deja pasar el mismo error dos veces: los esperados de
  `score_golden.json` y `precio_justo_golden.json` salen de la tabla de reglas de docs/reglas.md, calculados
  a mano, con la cuenta escrita en cada caso.
- Se compara SEÑAL POR SEÑAL (repuve, precio, fotos, descripción, vendedor, VIN), no sólo el total: dos
  errores que se compensan dan el mismo puntaje.
- Cuadre interno: en el oráculo y en el código, 100 - suma de señales (con piso 0) = puntaje.
- Control negativo: un oráculo alterado a propósito TIENE que producir diferencias; si no, el comparador no
  está comparando.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from app.analyzers import price_estimator, scoring
from app.models.report import (
    DescriptionFinding,
    ListingData,
    PhotoFinding,
    PriceEstimate,
    Report,
    RepuveResult,
    RiskLevel,
    SellerFinding,
    Source,
    VinAlertModel,
    VinCheck,
    VinDecodedModel,
)
from app.scrapers.ml_search import Comparable

GOLDEN = Path(__file__).parent / "golden"
SCORE = json.loads((GOLDEN / "score_golden.json").read_text(encoding="utf-8"))
PRECIO = json.loads((GOLDEN / "precio_justo_golden.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Construcción de entradas (sólo traduce el caso a los modelos; no calcula nada)


def _reporte(entrada: dict) -> Report:
    repuve = entrada.get("repuve") or {"queried": False}
    precio = entrada.get("precio")
    return Report(
        score=0, risk_level=RiskLevel.RED, summary="",
        listing=ListingData(
            source=Source.MERCADOLIBRE, title="Mazda 3 2017", price_mxn=210_000, year=2017, make="Mazda",
            model="3", kilometers=90_000, location="Monterrey, Nuevo León",
        ),
        repuve=RepuveResult(**repuve),
        price=(
            PriceEstimate(fair_price_mxn=precio["fair"], delta_pct=precio["delta_pct"], comparables_count=8)
            if precio else PriceEstimate(comparables_count=0)
        ),
        photo_findings=[
            PhotoFinding(photo_index=i, issue="other", severity=s, note="caso golden")
            for i, s in enumerate(entrada.get("fotos", []))
        ],
        description_findings=[
            DescriptionFinding(flag="other", severity=s, excerpt="caso golden") for s in entrada.get("descripcion", [])
        ],
        seller_findings=[SellerFinding(flag="other", severity=s, note="caso golden") for s in entrada.get("vendedor", [])],
        vin_check=(
            VinCheck(
                decoded=VinDecodedModel(vin="1G4AH59H45G118341", valid_format=True, valid_checksum=True, wmi="1G4"),
                matches_listing=False,
                alerts=[VinAlertModel(severity=s, message="caso golden") for s in entrada["vin"]],
            )
            if entrada.get("vin") else None
        ),
    )


def comparar_puntaje(oraculo: dict) -> tuple[list[str], dict[str, list[int]]]:
    """Corre el código sobre cada caso y devuelve (diferencias, coincidencias por señal [ok, total])."""
    diferencias: list[str] = []
    por_senal = {s: [0, 0] for s in oraculo["senales"]}
    for caso in oraculo["casos"]:
        esperado = caso["esperado"]
        suma_oraculo = sum(esperado["senales"].values())
        if max(0, 100 - suma_oraculo) != esperado["score"]:
            diferencias.append(f"{caso['id']}: el oráculo no cuadra (100 - {suma_oraculo} ≠ {esperado['score']})")

        reporte = _reporte(caso["entrada"])
        desglose = scoring.score_breakdown(reporte)
        score, riesgo, _ = scoring.compute_score(reporte)
        if max(0, 100 - sum(desglose.values())) != score:
            diferencias.append(f"{caso['id']}: el código no cuadra (desglose {desglose} vs score {score})")
        for senal in oraculo["senales"]:
            por_senal[senal][1] += 1
            if desglose[senal] == esperado["senales"][senal]:
                por_senal[senal][0] += 1
            else:
                diferencias.append(
                    f"{caso['id']}: señal {senal} esperado {esperado['senales'][senal]}, obtenido {desglose[senal]}"
                )
        if score != esperado["score"]:
            diferencias.append(f"{caso['id']}: score esperado {esperado['score']}, obtenido {score}")
        if riesgo.value != esperado["riesgo"]:
            diferencias.append(f"{caso['id']}: riesgo esperado {esperado['riesgo']}, obtenido {riesgo.value}")
    return diferencias, por_senal


def test_el_puntaje_coincide_senal_por_senal_con_el_oraculo() -> None:
    diferencias, por_senal = comparar_puntaje(SCORE)
    assert diferencias == []
    # Cifra que se reporta en docs/reglas.md: todas las señales de todos los casos.
    assert {s: tuple(v) for s, v in por_senal.items()} == {s: (24, 24) for s in SCORE["senales"]}


def test_el_desglose_tiene_exactamente_las_senales_del_oraculo() -> None:
    assert tuple(SCORE["senales"]) == scoring.SIGNALS
    assert set(scoring.score_breakdown(_reporte({}))) == set(scoring.SIGNALS)


def test_control_negativo_un_oraculo_alterado_produce_diferencias() -> None:
    """Se cambia UNA contribución (robado 50 → 25): el comparador debe señalar esa señal y el descuadre del
    oráculo, y nada más."""
    alterado = copy.deepcopy(SCORE)
    caso = next(c for c in alterado["casos"] if c["id"] == "G06-robado")
    caso["esperado"]["senales"]["repuve"] = 25
    diferencias, por_senal = comparar_puntaje(alterado)
    assert diferencias == [
        "G06-robado: el oráculo no cuadra (100 - 25 ≠ 50)",
        "G06-robado: señal repuve esperado 25, obtenido 50",
    ]
    assert por_senal["repuve"] == [23, 24]


def test_control_negativo_dos_errores_que_se_compensan_no_pasan() -> None:
    """Total correcto con señales intercambiadas (fotos 30 ↔ descripción 0): sólo la comparación por señal lo ve."""
    alterado = copy.deepcopy(SCORE)
    caso = next(c for c in alterado["casos"] if c["id"] == "G13-tope-fotos-altas")
    caso["esperado"]["senales"].update({"fotos": 0, "descripcion": 30})
    diferencias, _ = comparar_puntaje(alterado)
    assert diferencias == [
        "G13-tope-fotos-altas: señal fotos esperado 0, obtenido 30",
        "G13-tope-fotos-altas: señal descripcion esperado 30, obtenido 0",
    ]


# ---------------------------------------------------------------------------
# Precio justo


def _estimar(caso: dict) -> PriceEstimate:
    anuncio = caso["anuncio"]
    listing = ListingData(
        source=Source.MERCADOLIBRE, title="caso golden", price_mxn=anuncio["precio"], year=anuncio["year"],
        make="Honda", model="Civic", kilometers=anuncio["kms"], location="CDMX",
    )
    comparables = [
        Comparable(title="comparable", price_mxn=p, year=y, kilometers=k, location="CDMX",
                   url=f"https://auto.mercadolibre.com.mx/MLM-{i}")
        for i, (p, y, k) in enumerate(caso["comparables"])
    ]
    return price_estimator.estimate(listing, comparables)


@pytest.mark.parametrize("caso", PRECIO["casos"], ids=[c["id"] for c in PRECIO["casos"]])
def test_el_precio_justo_coincide_con_el_oraculo(caso: dict) -> None:
    esperado = caso["esperado"]
    est = _estimar(caso)
    obtenido = {
        "justo": est.fair_price_mxn, "p10": est.range_low_mxn, "p90": est.range_high_mxn,
        "delta_pct": None if est.delta_pct is None else round(est.delta_pct, 4), "n": est.comparables_count,
    }
    assert obtenido == {k: esperado[k] for k in obtenido}


@pytest.mark.parametrize("caso", PRECIO["casos"], ids=[c["id"] for c in PRECIO["casos"]])
def test_el_precio_justo_llega_al_puntaje_con_el_castigo_del_oraculo(caso: dict) -> None:
    """Cadena completa comparables → precio justo → delta → castigo S4."""
    reporte = _reporte({})
    reporte.price = _estimar(caso)
    assert scoring.score_breakdown(reporte)["precio"] == caso["esperado"]["precio_en_score"]


def test_control_negativo_el_oraculo_del_precio_no_es_vacio() -> None:
    """Si el estimador devolviera siempre lo mismo, al menos un caso tiene que diferir."""
    justos = {c["esperado"]["justo"] for c in PRECIO["casos"]}
    castigos = {c["esperado"]["precio_en_score"] for c in PRECIO["casos"]}
    assert len(justos) >= 6 and None in justos
    assert castigos == {0, 10, 15}
