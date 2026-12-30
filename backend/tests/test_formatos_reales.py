"""Variantes REALES de formatos públicos: placas por entidad (NOM-001-SCT-2-2016), VIN publicados
(49 CFR 565.15) y cómo se escribe un precio o una estafa en un anuncio mexicano.

Cada caso parametrizado sale de una fuente citada (tests/fixtures/*.json) o de una variante de escritura
nombrada (falta de ortografía g/j, s/c/z, b/v; separadores de miles; «mil», «k», «a tratar»; dólares).
Los textos de anuncios son sintéticos (no se copian anuncios de personas) pero cada uno reproduce una
variante concreta.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from app.analyzers import vin_decoder
from app.analyzers.description_analyzer import analyze
from app.analyzers.plates import is_valid_plate, normalize_plate
from app.scrapers import repuve
from app.scrapers.ml_search import _coerce_money
from app.scrapers.money import mxn_amount, parse_price_text
from app.scrapers.multi_marketplace import _parse_price

FIXTURES = Path(__file__).parent / "fixtures"
PLACAS = json.loads((FIXTURES / "placas_nom_001_sct_2_2016.json").read_text(encoding="utf-8"))
VINS = json.loads((FIXTURES / "vin_publicados.json").read_text(encoding="utf-8"))

_SERIES = [
    pytest.param(serie, id=f"{e['entidad']}-{cual}")
    for e in PLACAS["series_automovil_particular"]
    for cual, serie in (("inicial", e["serie_inicial"]), ("final", e["serie_final"]))
]


# ---------------------------------------------------------------------------
# Placas (NOM-001-SCT-2-2016)


@pytest.mark.parametrize("serie", _SERIES)
def test_la_primera_y_la_ultima_serie_de_cada_entidad_son_placas_validas(serie: str) -> None:
    """Apéndice C: las 32 entidades, del principio y del final de su rango de automóviles particulares."""
    normalizada = normalize_plate(serie)
    assert normalizada == serie.replace("-", "")
    assert is_valid_plate(normalizada)
    assert repuve._is_valid_plate(normalizada)


@pytest.mark.parametrize(
    "caso", PLACAS["otras_configuraciones"], ids=[c["configuracion"] for c in PLACAS["otras_configuraciones"]]
)
def test_las_otras_configuraciones_de_la_tabla_c_son_placas_validas(caso: dict) -> None:
    assert is_valid_plate(normalize_plate(caso["ejemplo"])), caso["tipo"]


def test_el_auto_antiguo_de_cuatro_caracteres_queda_fuera_por_decision() -> None:
    """Documentado en app/analyzers/plates.py: 4 caracteres no se distinguen de una lectura parcial."""
    (caso,) = PLACAS["fuera_de_rango_por_decision"]
    assert not is_valid_plate(normalize_plate(caso["ejemplo"]))


@pytest.mark.parametrize(
    ("escrita", "esperada"),
    [
        ("jhs-123-a", "JHS123A"),       # minúsculas con guiones, como se teclea
        (" HSA 001 A ", "HSA001A"),     # con espacios, como se lee de la lámina
        ("A01·AAA", "A01AAA"),          # punto medio que algunos estados pintan como separador
        ("HÑA-001-A", "HA001A"),        # la Ñ no existe en las series: se descarta
    ],
)
def test_la_placa_se_normaliza_como_se_escribe(escrita: str, esperada: str) -> None:
    assert normalize_plate(escrita) == esperada


@pytest.mark.asyncio
async def test_la_captura_manual_usa_la_misma_validacion_que_repuve() -> None:
    """La captura manual del escáner y la consulta a REPUVE comparten `is_valid_plate`: una placa de 8
    caracteres se rechaza antes de llamar a REPUVE."""
    from fastapi import HTTPException

    from app.api.scan import PlateScanRequest, _resolve_plate_and_vin

    with pytest.raises(HTTPException) as err:
        await _resolve_plate_and_vin(PlateScanRequest(manual_plate="HSA-0011-AB"))
    assert err.value.status_code == 400
    plate, *_ = await _resolve_plate_and_vin(PlateScanRequest(manual_plate="hsa-001-a"))
    assert plate == "HSA001A"


# ---------------------------------------------------------------------------
# VIN publicados (49 CFR 565.15 / ISO 3779)


@pytest.mark.parametrize("caso", VINS["publicados"], ids=[c["vin"] for c in VINS["publicados"]])
def test_vin_publicado_tiene_el_digito_verificador_de_su_fuente(caso: dict) -> None:
    vin = caso["vin"]
    assert vin[8] == caso["digito"]
    assert vin_decoder.decode(vin).valid_checksum is True
    # De los 11 valores posibles en la posición 9, sólo el publicado es válido.
    validos = [c for c in "0123456789X" if vin_decoder.decode(vin[:8] + c + vin[9:]).valid_checksum]
    assert validos == [caso["digito"]]


@pytest.mark.parametrize(
    "caso", VINS["europeos_sin_digito_norteamericano"], ids=[c["vin"] for c in VINS["europeos_sin_digito_norteamericano"]]
)
def test_vin_europeo_valido_no_pasa_el_digito_norteamericano_y_no_es_formato_invalido(caso: dict) -> None:
    decodificado = vin_decoder.decode(caso["vin"])
    assert (decodificado.valid_format, decodificado.valid_checksum) == (True, False)


@pytest.mark.parametrize(
    ("leido", "motivo"),
    [
        ("1M8GDM9AXKP04278O", "O en lugar de 0 (lectura de la cámara)"),
        ("1G4AH59H45GI18341", "I en lugar de 1"),
        ("1G4AH59H45G11834Q", "Q en lugar de 0"),
    ],
)
def test_repuve_no_consulta_un_niv_con_i_o_q(leido: str, motivo: str) -> None:
    """Defecto: `_is_valid_vin` de REPUVE sólo contaba 17 caracteres, contra su propio comentario."""
    assert repuve._is_valid_vin(leido) is False, motivo


@pytest.mark.asyncio
async def test_repuve_corta_antes_de_consultar_con_un_niv_imposible() -> None:
    with patch.object(repuve, "_run_query", new=AsyncMock()) as consulta:
        resultado = await repuve.query(vin="1M8GDM9AXKP04278O")
    assert consulta.await_count == 0
    assert resultado.queried is False and "sin I, O ni Q" in (resultado.error or "")


# ---------------------------------------------------------------------------
# Precio escrito en el anuncio


@pytest.mark.parametrize(
    ("texto", "monto", "moneda", "negociable"),
    [
        ("$185,000", 185_000, "MXN", False),                       # formato de Mercado Libre
        ("$185,000.00 MXN", 185_000, "MXN", False),                # con centavos (antes: 18,500,000)
        ("$1,250,000.50", 1_250_000.5, "MXN", False),
        ("$ 185.000", 185_000, "MXN", False),                      # punto como separador de miles
        ("$1.850.000", 1_850_000, "MXN", False),
        ("185 000 pesos", 185_000, "MXN", False),                  # espacio como separador (antes: 185)
        ("185000", 185_000, "MXN", False),                         # sin separadores
        ("185mil", 185_000, "MXN", False),                         # antes: 185
        ("185 mil a tratar", 185_000, "MXN", True),
        ("Precio: 185k negosiable", 185_000, "MXN", True),         # falta de ortografía común
        ("$1.2 millones", 1_200_000, "MXN", False),
        ("1.25 mdp", 1_250_000, "MXN", False),
        ("Vendo Jetta 2017 en $165,000 o mejor oferta", 165_000, "MXN", True),  # el año no es el precio
        ("US$ 12,500", 12_500, "USD", False),                      # antes entraba como pesos
        ("12,500 dlls", 12_500, "USD", False),
        ("15 mil dólares", 15_000, "USD", False),
        ("Precio a tratar", None, None, True),
    ],
)
def test_precio_escrito_en_el_anuncio(texto: str, monto, moneda, negociable: bool) -> None:
    leido = parse_price_text(texto)
    assert (leido.amount, leido.currency, leido.negotiable) == (monto, moneda, negociable)


@pytest.mark.parametrize("lector", [_parse_price, _coerce_money], ids=["vivanuncios/seminuevos", "ml-busqueda"])
def test_los_lectores_de_precio_de_los_marketplaces_no_multiplican_por_cien(lector) -> None:
    assert lector("$185,000.00") == 185_000
    assert lector("185 000") == 185_000


def test_un_precio_en_dolares_no_entra_como_pesos() -> None:
    assert mxn_amount("US$ 12,500") is None
    assert _parse_price("US$ 12,500") is None
    assert _coerce_money("US$ 12,500") == 0.0  # 0 = sin precio: ml_search descarta el comparable


def test_la_ficha_de_mercado_libre_con_centavos_en_itemprop() -> None:
    """Respaldo CSS de mercadolibre.py: `<meta itemprop="price" content="185000.00">` (antes 18,500,000)."""
    from bs4 import BeautifulSoup

    from app.scrapers.mercadolibre import _extract_price

    soup = BeautifulSoup('<meta itemprop="price" content="185000.00">', "lxml")
    assert _extract_price(soup, {}) == 185_000


# ---------------------------------------------------------------------------
# Banderas en descripciones con faltas de ortografía


@pytest.mark.parametrize(
    ("texto", "bandera", "severidad"),
    [
        ("Estoy en el extrangero por trabajo, le mando el carro por paquetería", "seller_abroad", "high"),  # g/j
        ("estoy en el estranjero, mi hermano lo entrega", "seller_abroad", "high"),                      # x/s
        ("bivo en usa, el carro esta en guadalajara", "seller_abroad", "high"),                          # b/v
        ("Le mando el coche por transporte cuando me depositas", "advance_payment_request", "high"),       # indicativo
        ("deposito de 5000 para apartar, sin vueltas", "advance_payment_request", "high"),  # antes: \d\b
        ("se aparta con anticipo de 3000", "advance_payment_request", "high"),
        ("pago por wester union", "advance_payment_request", "medium"),                     # falta la n
        ("URJE VENDER, me cambio de ciudad", "urgency", "medium"),                         # g/j
        ("no se permite revicion mecanica", "no_inspection_allowed", "high"),               # s/c
        ("no se aseptan revisiones ni mecanicos", "no_inspection_allowed", "high"),         # c/s y plural
    ],
)
def test_bandera_de_estafa_con_falta_de_ortografia(texto: str, bandera: str, severidad: str) -> None:
    assert (bandera, severidad) in {(f.flag, f.severity) for f in analyze(texto)}


@pytest.mark.parametrize(
    "texto",
    [
        "Único dueño, factura original, se puede revisar con tu mecánico. Precio a tratar, llamadas o whats.",
        "Servicios de agencia, tenencias pagadas, verificado. Acepto cambio por camioneta.",
        "Se entrega con depósito en garantía de la agencia; trato directo en Guadalajara.",
    ],
)
def test_control_un_anuncio_legitimo_no_levanta_banderas_graves(texto: str) -> None:
    """Los patrones ampliados no deben acusar a un vendedor normal (falso positivo = reporte que asusta)."""
    assert [f for f in analyze(texto) if f.severity == "high"] == []
