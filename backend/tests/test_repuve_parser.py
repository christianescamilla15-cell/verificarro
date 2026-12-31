"""Unit tests para el parser de REPUVE.

Tests puros: HTML del modal de respuesta → `RepuveResult`. Sin red ni
Playwright. La invocación real va en `tests/test_repuve_live.py`,
saltada por default.
"""

import time

import pytest

from app.scrapers.repuve import (
    _is_valid_plate,
    _is_valid_vin,
    _normalize_plate,
    _normalize_vin,
    parse_response,
)


# ---------------------------------------------------------------------------
# parse_response — los 3 caminos


def test_parse_response_sin_reportes() -> None:
    html = """
    <div class="modal-body">
      <h4>Vehículo</h4>
      <p>Marca: HONDA</p>
      <p>Año: 2018</p>
      <p>Sin reportes de robo</p>
      <p>Situación legal: regular</p>
    </div>
    """
    result = parse_response(html, plate="ABC123D")
    assert result.queried is True
    assert result.plate == "ABC123D"
    assert result.is_stolen is False
    assert result.has_legal_status is True
    assert result.raw_status == "sin_reportes"
    assert result.error is None


def test_parse_response_robado() -> None:
    html = """
    <div class="modal-body alert-danger">
      <h4>¡Atención!</h4>
      <p>Este vehículo presenta reporte de robo activo.</p>
      <p>Vehículo robado el 2024-03-15</p>
    </div>
    """
    result = parse_response(html, plate="XYZ789A")
    assert result.queried is True
    assert result.is_stolen is True
    assert result.raw_status == "robado"


def test_parse_response_no_encontrado() -> None:
    html = """
    <div class="modal-body">
      <p>No se encontró información para los datos proporcionados.</p>
    </div>
    """
    result = parse_response(html, plate="WWW000W")
    assert result.queried is False
    assert result.is_stolen is None
    assert result.raw_status == "no_encontrado"
    assert result.error is not None and "no encontrado" in result.error.lower()


def test_parse_response_empty_html() -> None:
    result = parse_response("", plate="ABC123")
    assert result.queried is False
    assert result.error == "REPUVE no respondió"


def test_parse_response_propaga_vin() -> None:
    result = parse_response(
        "<p>Sin reportes de robo</p>", vin="1HGBH41JXMN109186"
    )
    assert result.vin == "1HGBH41JXMN109186"
    assert result.is_stolen is False


def test_parse_response_situacion_legal_irregular() -> None:
    html = "<p>Sin reportes de robo. Situación legal: irregular.</p>"
    result = parse_response(html, plate="ABC123D")
    assert result.is_stolen is False
    assert result.has_legal_status is False


# ---------------------------------------------------------------------------
# Hojas con más de un resultado y otras formas de decir que no (textos inventados: falta comprobar con un PDF real)


@pytest.mark.parametrize("texto", [
    "FISCALÍA: Sin reporte de robo. OCRA: Con reporte de robo vigente",
    "OCRA: Con reporte de robo. FISCALÍA: Sin reporte de robo",
    "FISCALÍA\nSin reporte de robo\nOCRA\nReporte de robo vigente",
    "Sin reporte\nReporte de robo activo",
    "Fiscalía: Con reporte. OCRA: Sin reporte",
    "<div>Sin reporte de robo</div><div>Con <b>reporte</b> de robo</div>",
    "No se encontró el vehículo en el padrón. OCRA: con reporte de robo vigente",
    "Reporte de robo: SÍ", "Reporte de robo No. 123/2023 Fiscalía de Jalisco", "Reportado como robado",
    "Averiguación previa por robo 2023",
])
def test_una_sola_marca_de_robo_gana(texto: str) -> None:
    result = parse_response(texto, plate="ABC123D")
    assert (result.is_stolen, result.raw_status) == (True, "robado")


@pytest.mark.parametrize("texto", [
    "Este vehículo no cuenta con reporte de robo", "NO CUENTA CON REPORTE DE\nROBO", "No tiene reporte de robo",
    "No se encontraron reportes de robo", "No se encontró ningún reporte de robo", "No existe registro de robo",
    "No presenta reportes", "Sin reporte de robo vigente", "Reporte de robo: NO", "Reporte de robo:\nNo",
    "Vehículo no reportado como robado", "Sin averiguación previa por robo",
    "REPORTE DE ROBO\nFiscalía: Sin reporte\nOCRA: Sin reporte",
    "Sin reporte de robo. En caso de que el vehículo tenga reporte de robo, acuda a la fiscalía.",
    "Consulta en la base de vehículos robados. Sin reporte de robo",
])
def test_decir_que_no_de_otra_forma_no_es_robo(texto: str) -> None:
    result = parse_response(texto, plate="ABC123D")
    assert (result.is_stolen, result.raw_status, result.queried) == (False, "sin_reportes", True)


def test_si_una_parte_dice_que_no_y_otra_no_se_entiende_no_se_da_por_limpio() -> None:
    result = parse_response("Sin reporte de robo\nReporte de robo: No. 123/2023", plate="ABC123D")
    assert (result.is_stolen, result.queried, result.raw_status) == (None, False, "no_concluyente")


def test_no_estar_en_el_padron_no_es_estar_limpio() -> None:
    result = parse_response("Vehículo no se encuentra registrado. Sin reporte de robo", plate="ABC123D")
    assert (result.is_stolen, result.raw_status) == (None, "no_encontrado")


# ---------------------------------------------------------------------------
# Normalization + validation


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("abc-123-d", "ABC123D"),
        ("  ABC 123 D ", "ABC123D"),
        ("xyz789a", "XYZ789A"),
        ("123-ABC", "123ABC"),
    ],
)
def test_normalize_plate(raw: str, expected: str) -> None:
    assert _normalize_plate(raw) == expected


@pytest.mark.parametrize(
    ("plate", "expected"),
    [
        ("ABC123D", True),     # 7 char, normalizada
        ("ABC12", True),       # 5 char (mín)
        ("ABC1", False),       # 4 char (corta)
        ("ABCDEFGH", False),   # 8 char (larga)
        ("ABC-123", False),    # tiene guión
        ("", False),
    ],
)
def test_is_valid_plate(plate: str, expected: bool) -> None:
    assert _is_valid_plate(plate) is expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1hgbh41jxmn109186", "1HGBH41JXMN109186"),
        ("1HG-BH41-JXMN-109186", "1HGBH41JXMN109186"),
    ],
)
def test_normalize_vin(raw: str, expected: str) -> None:
    assert _normalize_vin(raw) == expected


@pytest.mark.parametrize(
    ("vin", "expected"),
    [
        ("1HGBH41JXMN109186", True),  # 17 char OK
        ("1HGBH41JXMN10918", False),  # 16 char
        ("1HGBH41JXMN1091867", False),  # 18 char
        ("", False),
    ],
)
def test_is_valid_vin(vin: str, expected: bool) -> None:
    assert _is_valid_vin(vin) is expected


def test_un_texto_lleno_de_signos_no_deja_lento_al_servidor() -> None:
    """La captura la sube quien sea: antes el tiempo crecía al cuadrado (100 mil «<» eran más de diez segundos)."""
    inicio = time.perf_counter()
    assert parse_response("<" * 100_000, plate="ABC123D").queried is False
    assert time.perf_counter() - inicio < 2
