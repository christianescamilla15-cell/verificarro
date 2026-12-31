"""Lo que el comprador consigue gratis (su captura de REPUVE, el texto del anuncio) llega al reporte que paga."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import jwt
import pytest
from fastapi.testclient import TestClient

from app.api import repuve_screenshot
from app.config import get_settings
from app.db.models import Payment, ReportRecord
from app.db.session import get_async_session
from app.main import app
from app.models.report import AnalyzeRequest, ListingIn, RepuveResult, Source
from app.services import repuve_sello
from app.services.pipeline import _preview, steps
from app.services.repuve_screenshot_ocr import RepuveScreenshotResult
from app.services.repuve_sello import seal, unseal

PLACA, NIV = "ABC123D", "19XFC2F58JE000001"


def _leido(**cambios) -> RepuveResult:
    return RepuveResult(**{"queried": True, "plate": PLACA, "is_stolen": False, "has_legal_status": True,
                           "raw_status": "sin_reportes", **cambios})


# --- El sello ---


def test_el_sello_regresa_lo_mismo_que_se_leyo() -> None:
    vuelto = unseal(seal(_leido(is_stolen=True, raw_status="robado")), plate="abc-123-d", vin=None)
    assert vuelto is not None
    assert (vuelto.is_stolen, vuelto.raw_status, vuelto.source, vuelto.queried) == (True, "robado", "captura", True)


def test_el_sello_de_un_auto_no_sirve_para_otro() -> None:
    sello = seal(_leido())
    assert unseal(sello, plate="XYZ789Q", vin=None) is None
    assert unseal(sello, plate=None, vin=NIV) is None
    # Sin placa en ninguno de los dos lados no hay coincidencia: dos vacíos no son el mismo auto.
    assert unseal(seal(_leido(plate=None, vin=None)), plate=None, vin=None) is None


@pytest.mark.parametrize("sello", [None, "", "x.y.z", "robado=false"])
def test_un_sello_inventado_no_vale(sello) -> None:
    assert unseal(sello, plate=PLACA, vin=None) is None


def test_un_sello_retocado_firmado_con_otra_llave_o_caducado_no_vale() -> None:
    limpio = {"plate": PLACA, "vin": "", "is_stolen": False, "raw_status": "sin_reportes"}
    futuro, pasado = (datetime.now(UTC) + timedelta(days=d) for d in (1, -1))
    # La llave de las sesiones no sirve para sellar, ni al revés.
    assert unseal(jwt.encode({**limpio, "exp": futuro}, get_settings().jwt_secret, algorithm="HS256"),
                  plate=PLACA, vin=None) is None
    assert unseal(jwt.encode({**limpio, "exp": pasado}, repuve_sello._key(), algorithm="HS256"),
                  plate=PLACA, vin=None) is None
    assert unseal(jwt.encode(limpio, repuve_sello._key(), algorithm="HS256"), plate=PLACA, vin=None) is None
    cabeza, cuerpo, firma = seal(_leido(is_stolen=True)).split(".")
    otro_cuerpo = seal(_leido(is_stolen=False)).split(".")[1]
    assert unseal(f"{cabeza}.{otro_cuerpo}.{firma}", plate=PLACA, vin=None) is None
    assert cuerpo != otro_cuerpo


# --- La captura ---


def _subir(texto: str, **datos) -> dict:
    leido = RepuveScreenshotResult(text=texto, found_modal=True, confidence="high", notes="")
    with patch.object(repuve_screenshot, "scan_repuve_screenshot", new=AsyncMock(return_value=leido)):
        res = TestClient(app).post("/api/repuve/screenshot", json={"image_base64": "A" * 200, **datos})
    assert res.status_code == 200, res.text
    return res.json()


def test_la_captura_trae_su_sello() -> None:
    cuerpo = _subir(f"REPUVE Placa: {PLACA} Sin reporte de robo", plate=PLACA)
    assert unseal(cuerpo["sello"], plate=PLACA, vin=None).is_stolen is False


@pytest.mark.parametrize(("texto", "datos"), [
    ("REPUVE PLACA: XYZ-789-Q Sin reporte de robo", {"plate": PLACA}),
    ("REPUVE NIV: 3VWFE21C04M000001 Sin reporte de robo", {"vin": NIV}),
    ("REPUVE Placa XYZ789Q NIV 19XFC2F58JE000001 Sin reporte de robo", {"plate": PLACA, "vin": NIV}),
])
def test_la_captura_de_otro_auto_no_se_da_por_buena(texto, datos) -> None:
    cuerpo = _subir(texto, **datos)
    assert (cuerpo["queried"], cuerpo["raw_status"], cuerpo["sello"]) == (False, "screenshot_otro_auto", None)


@pytest.mark.parametrize("texto", [
    "REPUVE Sin reporte de robo",                             # la captura no trae placa: no hay con qué comparar
    "REPUVE PLACA: ABC-123-D Sin reporte de robo",
    "REPUVE Placas vigentes Entidad CDMX Sin reporte de robo",  # «vigentes» no es una placa
])
def test_la_captura_del_mismo_auto_pasa(texto) -> None:
    assert _subir(texto, plate=PLACA)["queried"] is True


# --- El texto del anuncio ---


def _revisar(texto: str) -> list[dict]:
    res = TestClient(app).post("/api/anuncio/revisar", json={"texto": texto})
    assert res.status_code == 200, res.text
    return res.json()["alertas"]


def test_el_texto_de_un_anuncio_se_revisa_gratis() -> None:
    assert any(a["severity"] == "high" for a in _revisar("Estoy en el extranjero, deposita un anticipo para apartarlo"))
    assert _revisar("Honda Civic 2018, único dueño, servicios de agencia") == []


def test_decir_que_no_debe_nada_se_comprueba_pero_no_es_sospecha() -> None:
    assert [a["severity"] for a in _revisar("Todo pagado, sin adeudos")] == ["low"]
    assert [a["severity"] for a in _revisar("No es robado")] == ["medium"]


@pytest.mark.parametrize("texto", ["Enganche de $40,000 y 36 meses", "Enganche desde 20%", "Informes solo WhatsApp"])
def test_lo_que_pone_cualquier_anuncio_honesto_no_alarma(texto) -> None:
    assert [a["severity"] for a in _revisar(texto)] == ["low"]


@pytest.mark.parametrize("texto", ["Anticipo de $5,000", "enganche para apartar", "depósito por adelantado"])
def test_pedir_dinero_antes_si_alarma(texto) -> None:
    assert [a["severity"] for a in _revisar(texto)] == ["high"]


@pytest.mark.parametrize("cuerpo", [{}, {"texto": ""}, {"texto": "x" * 6001}])
def test_un_texto_vacio_o_enorme_no_se_revisa(cuerpo) -> None:
    assert TestClient(app).post("/api/anuncio/revisar", json=cuerpo).status_code == 422


# --- REPUVE sólo atiende personas ---


@pytest.mark.asyncio
async def test_apagado_no_se_le_pregunta_a_repuve() -> None:
    with patch("app.scrapers.repuve.query", new=AsyncMock()) as consulta:
        gratis = await _preview.run_repuve_preview(PLACA, None)
        pagado = await steps.resolve_repuve(AnalyzeRequest(source=Source.MANUAL, plate=PLACA))
    consulta.assert_not_called()
    assert gratis == pagado
    assert (gratis.queried, gratis.raw_status, gratis.is_stolen) == (False, "captcha_required", None)


@pytest.mark.asyncio
async def test_encendido_si_se_le_pregunta(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "repuve_auto", True)
    with patch("app.scrapers.repuve.query", new=AsyncMock(return_value=_leido())) as consulta:
        assert (await _preview.run_repuve_preview(PLACA, None)).is_stolen is False
        assert (await steps.resolve_repuve(AnalyzeRequest(source=Source.MANUAL, plate=PLACA))).is_stolen is False
    assert consulta.await_count == 2


# --- Del teléfono al reporte pagado ---


def _reporte_guardado(**extra) -> ReportRecord:
    """Lo que deja en la base una visita que manda esos datos a `/api/scan/plate`."""
    guardados: list[ReportRecord] = []

    class Sesion:
        def add(self, registro):
            guardados.append(registro)

        async def flush(self):
            guardados[0].id = "r1"

    async def sesion():
        yield Sesion()

    app.dependency_overrides[get_async_session] = sesion
    try:
        res = TestClient(app).post("/api/scan/plate", json={"manual_plate": PLACA, **extra})
    finally:
        app.dependency_overrides.pop(get_async_session)
    assert res.status_code == 200, res.text
    return guardados[0]


def _pedido(preview: ReportRecord) -> AnalyzeRequest:
    from app.services.report_generator import _build_analyze_request

    return _build_analyze_request(Payment(plate=PLACA), preview)


@pytest.mark.asyncio
async def test_la_captura_llega_al_reporte_pagado_y_dice_de_donde_salio() -> None:
    from reportlab.lib.styles import getSampleStyleSheet

    from app.services.pdf_report import _repuve_block

    preview = _reporte_guardado(repuve_sello=seal(_leido(is_stolen=True, raw_status="robado")))
    assert preview.report_json["risk_level"] == "red"
    final = await steps.resolve_repuve(_pedido(preview))
    assert (final.is_stolen, final.source, final.plate) == (True, "captura", PLACA)
    estilos = getSampleStyleSheet()
    bloque = _repuve_block(SimpleNamespace(repuve=final), {"section": estilos["Heading2"]})
    tabla = next(b for b in bloque if hasattr(b, "_cellvalues"))
    assert "según la captura que subiste" in tabla._cellvalues[0][1].getPlainText()


@pytest.mark.asyncio
async def test_un_sello_falso_deja_la_consulta_pendiente() -> None:
    final = await steps.resolve_repuve(_pedido(_reporte_guardado(repuve_sello="limpio")))
    assert (final.queried, final.is_stolen) == (False, None)


def test_lo_copiado_del_anuncio_llega_al_reporte_pagado() -> None:
    anuncio = {"marca": "Honda", "modelo": "Civic", "ano": 2018, "precio": 230000, "texto": "Único dueño"}
    pedido = _pedido(_reporte_guardado(anuncio=anuncio)).manual_listing
    assert (pedido.title, pedido.make, pedido.model, pedido.year, pedido.price_mxn, pedido.description) == (
        "Honda Civic 2018", "Honda", "Civic", 2018, 230000, "Único dueño")


def test_sin_anuncio_no_se_inventa_marca() -> None:
    assert _pedido(_reporte_guardado()).manual_listing.make == ""
    assert _pedido(_reporte_guardado(anuncio={"texto": "Único dueño"})).manual_listing.description == "Único dueño"


def test_los_datos_del_anuncio_se_recortan_y_validan() -> None:
    assert len(ListingIn(texto="x" * 9000).texto) == 6000
    with pytest.raises(ValueError, match="ano"):
        ListingIn(ano=1890)


def test_la_placa_y_el_niv_viajan_juntos() -> None:
    preview = _reporte_guardado(manual_vin="19xfc2f58je000001")
    assert (preview.plate, preview.vin) == (PLACA, NIV)
    assert TestClient(app).post("/api/scan/plate", json={"manual_plate": PLACA, "manual_vin": "19X"}).status_code == 400
