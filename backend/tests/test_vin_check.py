"""Tests del VIN checker — comparación contra listing + repuve.

Cubre los 4 escenarios de fraude que la feature ataca:
1. Placa clonada (marca distinta)
2. Modelo distinto (año fuera de tolerancia)
3. VIN en descripción ≠ VIN escaneado
4. VIN del REPUVE manual ≠ VIN escaneado
"""

import pytest

from app.analyzers.vin_check import check, compare_with_car
from app.models.report import ListingData, RepuveResult, Source

_NIV = "19XFC2F58JE000001"


def _listing(
    make: str = "Honda", model: str = "Civic", year: int = 2018,
    description: str = "",
) -> ListingData:
    return ListingData(
        source=Source.MERCADOLIBRE,
        title=f"{make} {model} {year}",
        price_mxn=230_000,
        year=year,
        make=make,
        model=model,
        kilometers=80_000,
        location="CDMX",
        description=description,
    )


# ---------------------------------------------------------------------------
# Escenario 1: Placa clonada — marca distinta


def test_make_mismatch_high_alert() -> None:
    """VIN escaneado decodifica Toyota pero anuncio dice Honda → alerta high."""
    listing = _listing(make="Honda", model="Civic", year=2020)
    # 5YFEPRAE0LP... = Toyota 2020
    result = check("5YFEPRAE0LP000001", listing)
    assert result.matches_listing is False
    high_alerts = [a for a in result.alerts if a.severity == "high"]
    assert any("es de un Toyota y el anuncio dice Honda" in a.message for a in high_alerts)


def test_make_alias_match_no_alert() -> None:
    """Anuncio dice 'Acura' y VIN es WMI Honda → considerado match."""
    listing = _listing(make="Acura", model="TLX", year=2020)
    # 19U... es Honda con alias Acura
    result = check("19UUB1F5XLA000001", listing)
    assert [a for a in result.alerts if a.severity == "high"] == []


@pytest.mark.parametrize(("marca", "vin", "year"), [
    ("Mercedes Benz", "WDDGF4HB1FR000001", 2015),
    ("mercedes", "WDDGF4HB1FR000001", 2015),
    ("Dodge", "3C4PDCAB1FT000001", 2015),          # Journey
    ("Dodge", "3C6SRADT1FG000001", 2015),          # Ram
    ("RAM", "1C6RR6LT1FS000001", 2015),
    ("Dodge", "KMHCN4AC1AU000001", 2010),          # Attitude, hecho por Hyundai
    ("VW", "3VWD17AJ1FM000001", 2015),
    ("NISSAN MEXICANA", "3N1CN7AD1FL000001", 2015),
    ("Omoda", "LVTDB21B1PD000001", 2023),          # la vende Chirey
    ("Cupra", "VSSZZZKM1NR000001", 2022),
    ("Kia", "5XYKT3A60DG000001", 2013),            # Sorento, de la planta del Santa Fe
    ("Citroen", "VF7DDNFPBAJ000001", 2010),
])
def test_un_auto_honesto_no_sale_como_de_otra_marca(marca: str, vin: str, year: int) -> None:
    result = check(vin, _listing(make=marca, model="", year=year))
    assert result.matches_listing is True
    assert [a.message for a in result.alerts if "dígito" not in a.message and "Checksum" not in a.message] == []


@pytest.mark.parametrize(("marca", "vin"), [
    ("Nisan", "3N1CN7AD1FL000001"),       # marca mal escrita
    ("Hyundai", "5NZCN7AD1FL000001"),     # inicio de NIV que no está en la tabla: la marca se supone
])
def test_si_la_marca_no_es_segura_pregunta_y_no_da_por_hecho_que_es_otro_auto(marca: str, vin: str) -> None:
    result = check(vin, _listing(make=marca, year=2015))
    assert result.matches_listing is True
    assert [a.severity for a in result.alerts if "parece" in a.message] == ["medium"]
    assert not any(a.severity == "high" for a in result.alerts)


@pytest.mark.parametrize(("nombre", "marca", "vin", "year"), [
    ("Tsuru 2014", "Nissan", "3N1EB31S5EK300001", 2014),
    ("Ibiza 2011", "SEAT", "VSSZZZ6JZBR000001", 2011),
    ("Golf 2011", "VW", "WVWZZZ1KZBW000001", 2011),
])
def test_la_vuelta_de_30_anios_no_vuelve_viejo_a_un_auto_honesto(nombre: str, marca: str, vin: str, year: int) -> None:
    """La posición 7 sólo dice la vuelta en autos hechos para Estados Unidos: éstos se leían 30 años más viejos → rojo."""
    result = check(vin, _listing(make=marca, year=year))
    assert (result.decoded.year, result.matches_listing) == (year, True), nombre


@pytest.mark.parametrize(("papeles", "auto", "severidad"), [
    (_NIV, _NIV, None),
    (_NIV, _NIV[:-1] + "7", "medium"),
    (_NIV, _NIV[:-2] + "77", "medium"),
    (_NIV, _NIV[:-3] + "777", "high"),
    (_NIV, "3VWFE21C04M000001", "high"),
    (_NIV[:-1], _NIV, "high"),            # de otro largo no es «casi»: misma regla que el teléfono
])
def test_el_niv_del_auto_contra_el_de_los_papeles(papeles: str, auto: str, severidad: str | None) -> None:
    alerta = compare_with_car(papeles, auto)
    assert (alerta and alerta.severity) == severidad


# ---------------------------------------------------------------------------
# Escenario 2: Año distinto


def test_year_within_tolerance_low_alert_only() -> None:
    """Anuncio 2019, VIN 2018 — diff 1 → low alert solamente."""
    listing = _listing(make="Honda", model="Civic", year=2019)
    # 2HGFC2F65JH... = 2018 ('J' en pos 10)
    result = check("2HGFC2F65JH500001", listing)
    # Debe matchear (tolerancia ±1)
    assert result.matches_listing is True
    # Pero generar low alert informativo
    assert any(a.severity == "low" and "Un año de diferencia" in a.message for a in result.alerts)


def test_year_off_by_2_medium_alert() -> None:
    listing = _listing(make="Honda", model="Civic", year=2020)
    # 2018 (J) vs anuncio 2020 = diff 2
    result = check("2HGFC2F65JH500001", listing)
    medium = [a for a in result.alerts if a.severity == "medium"]
    assert any("2 años" in a.message for a in medium)
    assert result.matches_listing is False


def test_year_off_by_5_high_alert() -> None:
    listing = _listing(make="Honda", model="Civic", year=2024)
    # 2018 (J) vs 2024 = diff 6
    result = check("2HGFC2F65JH500001", listing)
    high = [a for a in result.alerts if a.severity == "high"]
    assert any("años" in a.message for a in high)


# ---------------------------------------------------------------------------
# Escenario 3: VIN en descripción ≠ VIN escaneado


def test_vin_in_description_extracted_and_compared() -> None:
    """El vendedor pegó un VIN en la descripción que NO coincide con
    el VIN escaneado físicamente."""
    listing = _listing(
        make="Honda", model="Civic", year=2018,
        description=(
            "Honda Civic LX 2018, único dueño, factura agencia. "
            "Número de serie: 2HGFC2F65JH500001 disponible para verificar "
            "en REPUVE."
        ),
    )
    # Usuario escanea otro VIN en el auto físico
    result = check("2HGFC2F65JH999999", listing)
    assert result.vin_in_description == "2HGFC2F65JH500001"
    assert any("no coinciden" in a.message and a.severity == "high"
               for a in result.alerts)


def test_vin_in_description_match_no_alert() -> None:
    listing = _listing(
        description="Número de serie 2HGFC2F65JH500001",
    )
    result = check("2HGFC2F65JH500001", listing)
    assert result.vin_in_description == "2HGFC2F65JH500001"
    no_coinciden = [a for a in result.alerts if "no coinciden" in a.message]
    assert no_coinciden == []


def test_vin_extraction_no_vin_in_description() -> None:
    listing = _listing(description="Auto en buen estado, único dueño")
    result = check("2HGFC2F65JH500001", listing)
    assert result.vin_in_description is None


# ---------------------------------------------------------------------------
# Escenario 4: REPUVE manual VIN ≠ escaneado


def test_repuve_vin_mismatch_high_alert() -> None:
    listing = _listing(make="Honda", model="Civic", year=2018)
    repuve = RepuveResult(
        queried=True, vin="2HGFC2F65JH500001",
        is_stolen=False, raw_status="manual",
    )
    result = check("2HGFC2F65JH999999", listing, repuve)
    high = [a for a in result.alerts if a.severity == "high"]
    assert any("REPUVE" in a.message for a in high)


def test_repuve_vin_match_no_alert() -> None:
    listing = _listing(make="Honda", model="Civic", year=2018)
    repuve = RepuveResult(
        queried=True, vin="2HGFC2F65JH500001",
        is_stolen=False, raw_status="manual",
    )
    result = check("2HGFC2F65JH500001", listing, repuve)
    assert not any("REPUVE" in a.message for a in result.alerts)


def test_repuve_without_vin_no_alert() -> None:
    """REPUVE consultado por placa (no por VIN) no genera alerta."""
    listing = _listing()
    repuve = RepuveResult(queried=True, plate="ABC123D", is_stolen=False)
    result = check("2HGFC2F65JH500001", listing, repuve)
    # No debe haber alerta sobre VIN del REPUVE
    repuve_alerts = [a for a in result.alerts if "REPUVE" in a.message]
    assert repuve_alerts == []


# ---------------------------------------------------------------------------
# Format inválido


def test_short_vin_returns_high_alert_no_match() -> None:
    listing = _listing()
    result = check("ABC123", listing)
    assert result.matches_listing is False
    high = [a for a in result.alerts if a.severity == "high"]
    assert any("VIN inválido" in a.message for a in high)


def test_vin_with_prohibited_char_high_alert() -> None:
    listing = _listing()
    bad = "2HGFC2F65JI500001"  # contiene I
    assert len(bad) == 17
    result = check(bad, listing)
    assert result.matches_listing is False


# ---------------------------------------------------------------------------
# Combo


def test_clean_match_no_alerts() -> None:
    listing = _listing(make="Honda", model="Civic", year=2018)
    # Real Civic 2018 con checksum válido (calculado)
    result = check("2HGFC2F65JH500001", listing)
    # Puede tener checksum medium, pero no high
    high = [a for a in result.alerts if a.severity == "high"]
    assert high == []
    assert result.matches_listing is True


# ---------------------------------------------------------------------------
# Reglas que faltaban (docs/reglas.md, sección VIN)


def _check_digit(vin: str) -> str:
    """Dígito verificador ISO 3779 calculado aparte (referencia de la prueba)."""
    valores = dict(zip("ABCDEFGH", range(1, 9))) | {
        "J": 1, "K": 2, "L": 3, "M": 4, "N": 5, "P": 7, "R": 9,
        "S": 2, "T": 3, "U": 4, "V": 5, "W": 6, "X": 7, "Y": 8, "Z": 9,
    } | {str(d): d for d in range(10)}
    pesos = [8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2]
    resto = sum(valores[c] * p for c, p in zip(vin, pesos)) % 11
    return "X" if resto == 10 else str(resto)


# Honda (WMI 2HG), año J = 2018, con dígito verificador correcto.
_HONDA_2018 = "2HGFC2F6" + _check_digit("2HGFC2F60JH500001") + "JH500001"


def test_invalid_checksum_is_medium_and_does_not_decide_match() -> None:
    """Checksum inválido = alerta media informativa (hay VIN europeos que no
    lo usan); por sí solo NO marca discrepancia con el anuncio."""
    malo = "0" if _HONDA_2018[8] != "0" else "1"
    vin = _HONDA_2018[:8] + malo + _HONDA_2018[9:]
    result = check(vin, _listing(make="Honda", year=2018))
    assert [a.severity for a in result.alerts] == ["medium"]
    assert result.matches_listing is True


def test_valid_vin_matching_listing_has_no_alerts() -> None:
    result = check(_HONDA_2018, _listing(make="Honda", year=2018))
    assert result.decoded.valid_checksum is True
    assert result.alerts == []
    assert result.matches_listing is True


def test_scanned_vin_is_normalized_before_comparing() -> None:
    """El VIN escaneado en minúsculas y con guiones se compara normalizado
    contra el de la descripción y el de REPUVE."""
    sucio = f"{_HONDA_2018[:3].lower()}-{_HONDA_2018[3:].lower()}"
    result = check(
        sucio,
        _listing(make="Honda", year=2018, description=f"VIN {_HONDA_2018.lower()}"),
        RepuveResult(queried=True, vin=_HONDA_2018),
    )
    assert result.vin_in_description == _HONDA_2018
    assert result.alerts == []
    assert result.matches_listing is True


def test_any_high_alert_breaks_match_even_if_make_and_year_match() -> None:
    """VIN de la descripción distinto (clonación) → high y sin coincidencia,
    aunque marca y año del VIN físico coincidan con el anuncio."""
    otro = "1HGCM82633A004352"
    result = check(
        _HONDA_2018, _listing(make="Honda", year=2018, description=f"VIN: {otro}"),
    )
    assert any(a.severity == "high" for a in result.alerts)
    assert result.matches_listing is False
