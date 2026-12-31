"""Lo que recibe quien paga, por el mismo camino que la página: escanear, cobrar, aviso de Mercado Pago y leer el reporte.

Sólo se simula lo que sale a internet (Mercado Pago, el SAT, Mercado Libre, el correo y los precios).
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from reportlab.platypus import Paragraph
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.models import ReportRecord, ReportStatus
from app.db.session import _set_engine_for_tests, reset_engine_for_tests
from app.main import app
from app.models.report import ListingData, PhotoFinding, RepuveResult, Source
from app.scrapers import mercadolibre
from app.services import pdf_report
from app.services.mercadopago import CheckoutPreference, MpPaymentInfo
from app.services.pipeline import steps
from app.services.repuve_sello import seal
from app.services.sat_verify import SatVerifyResult

PLACA, NIV = "ABC123D", "19XFC2F53JE000003"
LIGA = "https://auto.mercadolibre.com.mx/MLM-1-honda-civic_JM"
FACTURA = {
    "folio_fiscal_uuid": "11111111-2222-4333-8444-555555555555", "rfc_emisor": "AAA010101AAA",
    "rfc_receptor": "BBB010101BB1", "total": 250000, "leido_de": "qr",
}
ANUNCIO = {
    "marca": "Honda", "modelo": "Civic", "ano": 2018, "precio": 250000,
    "texto": "Estoy en el extranjero, deposita un anticipo de $5,000 para apartarlo",
}
VIGENTE, CANCELADO = SatVerifyResult(queried=True, status="vigente"), SatVerifyResult(queried=True, status="cancelado")
MUDO = SatVerifyResult(queried=False, status=None)


@pytest_asyncio.fixture
async def base(tmp_path, sin_mercado, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/reporte.db")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    _set_engine_for_tests(engine, factory)
    monkeypatch.setattr("app.analyzers.vin_check.nhtsa_decode", AsyncMock(return_value=None))
    monkeypatch.setattr(mercadolibre, "scrape", AsyncMock(side_effect=TimeoutError("no contestó")))
    monkeypatch.setattr(steps, "fetch_photos", AsyncMock(return_value=[]))
    monkeypatch.setattr("app.services.report_generator.fetch_photos", AsyncMock(return_value=[]))
    monkeypatch.setattr("app.services.report_generator.send_report_email", AsyncMock())
    yield factory
    reset_engine_for_tests()
    await engine.dispose()


def _sello(**ids) -> str:
    return seal(RepuveResult(queried=True, is_stolen=False, has_legal_status=True, source="captura", **ids))


def _cobrar(escaneo: dict | None = None, cobro: dict | None = None) -> tuple[dict, dict]:
    """Escanea y manda cobrar. Regresa lo que contestó el cobro y lo que se le mandó a Mercado Pago."""
    cliente = TestClient(app)
    cuerpo = {"manual_plate": PLACA, "repuve_sello": _sello(plate=PLACA), "invoice_extra": FACTURA, **(escaneo or {})}
    previo = cliente.post("/api/scan/plate", json=cuerpo)
    assert previo.status_code == 200, previo.text
    pref = AsyncMock(return_value=CheckoutPreference(
        preference_id="p", init_point="https://mp", sandbox_init_point="", external_reference="x",
    ))
    with patch("app.api.payments.create_preference", new=pref):
        cobrado = cliente.post("/api/payments/checkout", json={
            "report_id": previo.json()["report_id"], "payer_email": "comprador@example.com", **(cobro or {}),
        })
    assert cobrado.status_code == 200, cobrado.text
    return cobrado.json(), pref.await_args.kwargs


def _pagar(cobrado: dict, sat: SatVerifyResult = VIGENTE) -> dict:
    info = MpPaymentInfo(
        payment_id="99", status="approved", status_detail="accredited",
        external_reference=cobrado["external_reference"], transaction_amount=cobrado["amount_mxn"],
    )
    with patch("app.api.payments.get_payment_info", return_value=info), \
         patch("app.services.pipeline.invoice.verify_cfdi", new=AsyncMock(return_value=sat)):
        aviso = TestClient(app).post("/api/payments/webhook", json={"type": "payment", "data": {"id": "99"}})
    assert aviso.status_code == 200, aviso.text
    return _leer(cobrado)


def _leer(cobrado: dict) -> dict:
    res = TestClient(app).get(f"/api/payments/{cobrado['external_reference']}?token={cobrado['polling_token']}")
    assert res.status_code == 200, res.text
    return res.json()


def _comprar(escaneo: dict | None = None, cobro: dict | None = None, sat: SatVerifyResult = VIGENTE) -> dict:
    pagado = _pagar(_cobrar(escaneo, cobro)[0], sat)
    assert pagado["report_status"] == "unlocked"
    return pagado["report_json"]


def _pdf(cobrado: dict) -> str:
    """Los párrafos que se le mandan al PDF que se descarga."""
    dichos: list[str] = []

    class Parrafo(Paragraph):
        def __init__(self, text, *args, **kw) -> None:  # noqa: ANN001
            dichos.append(str(text))
            super().__init__(text, *args, **kw)

    with patch.object(pdf_report, "Paragraph", new=Parrafo):
        res = TestClient(app).post("/api/analyze/pdf", json={
            "external_reference": cobrado["external_reference"], "token": cobrado["polling_token"],
        })
    assert res.status_code == 200 and res.content.startswith(b"%PDF-")
    return " ".join(dichos)


# ---------------------------------------------------------------------------
# La liga del anuncio no se puede leer


@pytest.mark.asyncio
@pytest.mark.parametrize("liga", [
    LIGA,
    "https://www.mercadolibre.com.mx/honda-civic/p/MLM123",  # el lector no conoce este dominio
    "https://www.facebook.com/marketplace/item/1",
])
async def test_si_la_liga_no_se_puede_leer_se_revisa_lo_que_se_pego(base, liga: str) -> None:
    from app.services import report_generator

    reporte = _comprar({"anuncio": ANUNCIO}, {"listing_url": liga}, CANCELADO)
    assert reporte["risk_level"] == "red" and reporte["invoice"]["sat_status"] == "cancelado"
    assert {f["severity"] for f in reporte["description_findings"]} == {"high"}
    assert (reporte["listing"]["title"], reporte["listing"]["year"]) == ("Honda Civic 2018", 2018)
    assert "anuncio" not in reporte["sin_revisar"]
    report_generator.send_report_email.assert_awaited_once()


@pytest.mark.asyncio
async def test_una_pagina_que_pide_demostrar_que_eres_humano_no_es_un_anuncio(base) -> None:
    vacia = ListingData(source=Source.MERCADOLIBRE, title="Verifica que eres humano", price_mxn=0, year=0, make="",
                        model="", kilometers=0, location="", description="")
    with patch.object(mercadolibre, "scrape", new=AsyncMock(return_value=vacia)):
        reporte = _comprar({"anuncio": ANUNCIO}, {"listing_url": LIGA})
    assert reporte["listing"]["title"] == "Honda Civic 2018"
    assert any(f["flag"] == "abroad_seller" or "extranjero" in f["excerpt"] for f in reporte["description_findings"])


@pytest.mark.asyncio
async def test_lo_que_se_leyo_en_la_liga_y_lo_que_se_pego_se_suman(base) -> None:
    leido = ListingData(source=Source.MERCADOLIBRE, title="Civic 2018", price_mxn=240000, year=0, make="Honda",
                        model="Civic", kilometers=80000, location="CDMX", description="Único dueño, factura original")
    with patch.object(mercadolibre, "scrape", new=AsyncMock(return_value=leido)):
        reporte = _comprar({"anuncio": ANUNCIO}, {"listing_url": LIGA})
    anuncio = reporte["listing"]
    assert (anuncio["price_mxn"], anuncio["year"]) == (240000, 2018)  # manda la liga; lo pegado llena el hueco
    assert "Único dueño" in anuncio["description"] and "extranjero" in anuncio["description"]
    assert "high" in {f["severity"] for f in reporte["description_findings"]}


@pytest.mark.asyncio
async def test_lo_que_no_se_pudo_leer_dice_sin_revisar(base) -> None:
    cobrado, _ = _cobrar(cobro={"listing_url": LIGA})
    reporte = _pagar(cobrado)["report_json"]
    assert set(reporte["sin_revisar"]) == {"anuncio", "precio", "fotos", "vendedor"}
    sin_revisar = "el texto del anuncio, si el precio es justo, las fotos, la cuenta de quien vende"
    assert f"Quedó sin revisar: {sin_revisar}." in reporte["summary"]
    texto = _pdf(cobrado)
    assert "No pudimos leer el texto del anuncio" in texto and "No pudimos revisar las fotos" in texto
    assert "Sin señales de alerta" not in texto


@pytest.mark.asyncio
async def test_las_fotos_que_no_se_pudieron_analizar_no_salen_limpias(base) -> None:
    leido = ListingData(source=Source.MERCADOLIBRE, title="Civic", price_mxn=240000, year=2018, make="Honda",
                        model="Civic", kilometers=1, location="", description="Buen auto", seller_name="Ana",
                        photo_urls=["https://http2.mlstatic.com/a.jpg"])
    with patch.object(mercadolibre, "scrape", new=AsyncMock(return_value=leido)):
        with patch.object(steps.photo_analyzer, "analyze_photos", new=AsyncMock(side_effect=RuntimeError("sin IA"))):
            sin_ia = _comprar(cobro={"listing_url": LIGA})
        with patch.object(steps.photo_analyzer, "analyze_photos", new=AsyncMock(return_value=[])):
            limpias = _comprar(cobro={"listing_url": LIGA})
    assert "fotos" in sin_ia["sin_revisar"] and "fotos" not in limpias["sin_revisar"]


@pytest.mark.asyncio
async def test_si_el_analisis_truena_no_se_entrega_la_vista_previa(base) -> None:
    cobrado, _ = _cobrar({"anuncio": ANUNCIO})
    with patch("app.services.report_generator.run_pipeline", new=AsyncMock(side_effect=ValueError("x"))):
        pagado = _pagar(cobrado)
    assert (pagado["status"], pagado["report_status"], pagado["report_json"]) == ("paid", "preview", None)
    async with base() as s:
        assert (await s.execute(select(ReportRecord))).scalar_one().status == ReportStatus.PREVIEW


# ---------------------------------------------------------------------------
# Lo que la página manda al cobrar


@pytest.mark.asyncio
async def test_el_anuncio_que_llega_en_el_cobro_entra_al_reporte(base) -> None:
    reporte = _comprar({"anuncio": {"marca": "Honda", "precio": 1}}, {"manual_listing": {**ANUNCIO, "marca": None}})
    anuncio = reporte["listing"]
    assert (anuncio["title"], anuncio["make"], anuncio["price_mxn"]) == ("Honda Civic 2018", "Honda", 250000)
    assert "extranjero" in anuncio["description"]


@pytest.mark.asyncio
async def test_lo_opcional_mal_escrito_no_impide_pagar(base) -> None:
    _, enviado = _cobrar(cobro={
        "listing_url": "esto no es una liga", "title_hint": "Honda Civic " + "x" * 500, "plate": "x" * 90,
        "vin": "y" * 90, "invoice_number": 123, "manual_listing": "no es un objeto", "niv_auto": "corto",
    })
    assert enviado["metadata"]["listing_url"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize("titulo", [
    f"Placa {PLACA}", f"Reporte {PLACA}", "Honda Civic abc-123-d", "NIV …000001", f"Honda {NIV}", "VIN 000001",
    "3VWFE21C04M000001", None, "",
])
async def test_el_titulo_del_cobro_no_lleva_placa_ni_niv(base, titulo) -> None:
    _, enviado = _cobrar({"manual_vin": NIV, "repuve_sello": None}, {"title_hint": titulo})
    assert enviado["title"] == "Verificarro basic — Reporte de auto usado"


@pytest.mark.asyncio
@pytest.mark.parametrize("titulo", ["Honda Civic 2018", "BMW Serie 3", "Nissan Versa Advance 2020"])
async def test_el_titulo_del_cobro_si_dice_que_auto_es(base, titulo) -> None:
    assert _cobrar(cobro={"title_hint": titulo})[1]["title"] == f"Verificarro basic — {titulo}"


@pytest.mark.asyncio
@pytest.mark.parametrize("por", ["escaneo", "cobro"])
@pytest.mark.parametrize(("niv_auto", "gravedad", "riesgo"), [
    ("3VWFE21C04M000001", "high", "red"), (NIV[:-1] + "8", "medium", "yellow"), (NIV, None, "green"),
])
async def test_el_niv_del_auto_se_compara_con_el_de_los_papeles(base, por, niv_auto, gravedad, riesgo) -> None:
    escaneo = {"manual_vin": NIV, "repuve_sello": _sello(plate=PLACA, vin=NIV)}
    cobro: dict = {}
    (escaneo if por == "escaneo" else cobro)["niv_auto"] = niv_auto
    reporte = _comprar(escaneo, cobro)
    assert (reporte["niv_auto"], reporte["risk_level"]) == (niv_auto, riesgo)
    alertas = reporte["vin_check"]["alerts"]
    assert (alertas[0]["severity"] if alertas else None) == gravedad


# ---------------------------------------------------------------------------
# Precio


@pytest.mark.asyncio
@pytest.mark.parametrize(("quita", "falta"), [("ano", "el año"), ("precio", "el precio")])
async def test_sin_ano_o_sin_precio_no_se_estima_y_se_dice(base, quita, falta) -> None:
    reporte = _comprar({"anuncio": {**ANUNCIO, quita: None}})
    steps.ml_search.find_comparables.assert_not_awaited()
    assert reporte["price"]["fair_price_mxn"] is None and reporte["price"]["delta_pct"] is None
    assert reporte["sin_revisar"]["precio"] == f"Para saber si el precio es justo falta: {falta}."


# ---------------------------------------------------------------------------
# Volver a preguntarle al SAT, sin cobrar


def _reintentar(cobrado: dict, sat: SatVerifyResult = CANCELADO, token: str | None = None):
    pregunta = AsyncMock(return_value=sat)
    with patch("app.services.pipeline.invoice.verify_cfdi", new=pregunta):
        res = TestClient(app).post(
            f"/api/payments/{cobrado['external_reference']}/sat", params={"token": token or cobrado["polling_token"]},
        )
    return res, pregunta.await_count


@pytest.mark.asyncio
async def test_se_vuelve_a_preguntar_al_sat_y_todo_queda_al_dia(base) -> None:
    cobrado, _ = _cobrar()
    antes = _pagar(cobrado, MUDO)["report_json"]
    assert (antes["risk_level"], antes["invoice"]["sat_status"]) == ("green", None)
    assert "sin pagar otra vez" in antes["sin_revisar"]["factura"]

    res, preguntas = _reintentar(cobrado)
    assert (res.status_code, preguntas) == (200, 1)
    assert res.json() == _leer(cobrado)  # misma forma que la lectura, y quedó guardado
    reporte = res.json()["report_json"]
    assert (reporte["risk_level"], reporte["score"], reporte["invoice"]["sat_status"]) == ("red", 39, "cancelado")
    assert reporte["invoice"]["folio_fiscal_uuid"] == FACTURA["folio_fiscal_uuid"]
    assert reporte["invoice"]["sat_checked_at"] and "factura" not in reporte["sin_revisar"]
    assert reporte["rules_version"] == antes["rules_version"]
    assert "CANCELADA" in _pdf(cobrado)
    async with base() as s:
        fila = (await s.execute(select(ReportRecord))).scalar_one()
    assert (fila.score, fila.risk_level) == (39, "red")

    # Ya contestó: no se le pregunta otra vez ni cambia nada.
    otra, preguntas = _reintentar(cobrado, VIGENTE)
    assert (otra.json(), preguntas) == (res.json(), 0)


@pytest.mark.asyncio
async def test_el_reintento_al_sat_dice_por_que_no_se_pudo(base) -> None:
    cobrado, _ = _cobrar()
    assert _reintentar(cobrado)[0].status_code == 409  # todavía no paga
    antes = _pagar(cobrado, MUDO)
    for token in ("otro", "ñ"):
        assert _reintentar(cobrado, token=token)[0].status_code == 401
    assert _reintentar({**cobrado, "external_reference": "no-existe"})[0].status_code == 404
    mudo, _ = _reintentar(cobrado, MUDO)
    assert mudo.status_code == 503 and "no te cuesta" in mudo.json()["detail"]
    assert _leer(cobrado) == antes

    sin_total, _ = _cobrar({"invoice_extra": {**FACTURA, "total": None}})
    _pagar(sin_total)
    res, preguntas = _reintentar(sin_total)
    assert (res.status_code, preguntas) == (409, 0) and "faltan datos" in res.json()["detail"]


@pytest.mark.asyncio
async def test_el_reintento_al_sat_tiene_tope_y_nadie_le_gasta_los_intentos_a_otro(base, enable_rate_limit) -> None:
    cobrado, _ = _cobrar()
    _pagar(cobrado, MUDO)
    assert [_reintentar(cobrado, token="ajeno")[0].status_code for _ in range(4)] == [401, 401, 401, 429]
    assert [_reintentar(cobrado, MUDO)[0].status_code for _ in range(4)] == [503, 503, 503, 429]


# ---------------------------------------------------------------------------
# El contrato que lee la página


@pytest.mark.asyncio
async def test_el_reporte_trae_folio_respuesta_del_sat_y_color(base) -> None:
    reporte = _comprar({"anuncio": {**ANUNCIO, "texto": "Buen auto"}})
    assert (reporte["risk_level"], reporte["invoice"]["sat_status"]) == ("green", "vigente")
    assert reporte["invoice"]["folio_fiscal_uuid"] == FACTURA["folio_fiscal_uuid"]
    assert reporte["repuve"]["plate"] == PLACA and reporte["repuve"]["source"] == "captura"


@pytest.mark.asyncio
async def test_una_foto_con_hallazgo_grave_no_sale_en_verde(base) -> None:
    leido = ListingData(source=Source.MERCADOLIBRE, title="Civic", price_mxn=240000, year=2018, make="Honda",
                        model="Civic", kilometers=1, location="", description="Buen auto", seller_name="Ana",
                        photo_urls=["https://http2.mlstatic.com/a.jpg"])
    grave = [PhotoFinding(photo_index=0, issue="watermark_or_stock", severity="high", note="Foto de catálogo")]
    with patch.object(mercadolibre, "scrape", new=AsyncMock(return_value=leido)), \
         patch.object(steps.photo_analyzer, "analyze_photos", new=AsyncMock(return_value=grave)):
        reporte = _comprar(cobro={"listing_url": LIGA})
    assert (reporte["risk_level"], reporte["score"]) == ("yellow", 69)
