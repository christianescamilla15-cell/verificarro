"""La factura, desde la foto de su QR hasta el reporte pagado, con el SAT simulado sólo en el último paso (la red).

Cada pieza tenía su prueba y todas pasaban, pero la cadena estaba rota en tres lugares: la página no devolvía la
factura, el reporte previo no guardaba folio ni total, y al SAT se le preguntaba en un formato que rechaza.
"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db import session as db_session
from app.db.base import Base
from app.db.models import Payment, PaymentStatus, ReportRecord, ReportStatus
from app.main import app
from app.models.report import InvoiceExtra, RepuveResult
from app.rate_limit import limiter
from app.services.report_generator import unlock_report_for_payment
from app.services.smart_scanner import SmartScanResult
from tests.test_invoice_qr import URL, UUID, imagen_con_qr

_LIMPIO = RepuveResult(queried=True, is_stolen=False, has_legal_status=True, plate="ABC123D")


@pytest_asyncio.fixture
async def factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    fabrica = async_sessionmaker(engine, expire_on_commit=False)
    db_session._set_engine_for_tests(engine, fabrica)
    limiter.reset()
    yield fabrica
    db_session.reset_engine_for_tests()
    await engine.dispose()


def _sat(codigo: str, estado: str) -> httpx.Response:
    xml = f"<s:Envelope><a:CodigoEstatus>{codigo}</a:CodigoEstatus><a:Estado>{estado}</a:Estado></s:Envelope>"
    return httpx.Response(200, text=xml, request=httpx.Request("POST", "https://sat.ejemplo"))


async def _escanear(cuerpo: dict) -> dict:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba") as c:
        res = await c.post("/api/scan/plate", json=cuerpo)
    assert res.status_code == 200, res.text
    return res.json()


async def _pagar_y_entregar(factory, report_id: str, respuesta_sat: httpx.Response) -> tuple[ReportRecord, list[str]]:
    async with factory() as s:
        pago = Payment(
            amount_mxn=49.0, mp_external_reference="ref-fac", status=PaymentStatus.PAID, paid_at=datetime.now(UTC),
            plate="ABC123D",
        )
        s.add(pago)
        await s.flush()
        previo = (await s.execute(select(ReportRecord).where(ReportRecord.id == report_id))).scalar_one()
        previo.payment_id = pago.id
        await s.commit()
        pago_id = pago.id

    enviados: list[str] = []

    async def _post(self, url, **kw):  # noqa: ANN001, ARG001
        enviados.append(kw["content"].decode())
        return respuesta_sat

    with patch("app.services.pipeline.orchestrator.resolve_repuve", new=AsyncMock(return_value=_LIMPIO)), \
         patch.object(httpx.AsyncClient, "post", _post):
        assert await unlock_report_for_payment(pago_id) == report_id
    async with factory() as s:
        registro = (await s.execute(select(ReportRecord).where(ReportRecord.id == report_id))).scalar_one()
    return registro, enviados


async def _factura_y_placa(lectura: AsyncMock, imagen: str) -> tuple[dict, dict]:
    with patch("app.api.scan.smart_scan", new=lectura), \
         patch("app.services.pipeline.orchestrator.run_repuve_preview", new=AsyncMock(return_value=_LIMPIO)):
        factura = await _escanear({"image_base64": imagen})
        previo = await _escanear({"manual_plate": "ABC123D", "invoice_extra": factura["invoice_extra"]})
    return factura, previo


@pytest.mark.asyncio
@pytest.mark.parametrize(("codigo", "estado", "esperado", "banderas"), [
    ("S - Comprobante obtenido satisfactoriamente.", "Vigente", "vigente", 0),
    ("S - Comprobante obtenido satisfactoriamente.", "Cancelado", "cancelado", 1),
    ("N - 601: La expresión impresa proporcionada no es válida.", "No Encontrado", "no_coincide", 1),
    ("N - 602: Comprobante no encontrado.", "No Encontrado", "no_encontrado", 1),
])
async def test_del_qr_al_reporte_pagado(factory, codigo: str, estado: str, esperado: str, banderas: int) -> None:
    # La IA lee mal el folio y el total: debe ganar el QR. Lo que el QR no trae (qué auto es) sí sale de la IA.
    leido = SmartScanResult(type="invoice", value="", confidence="high", notes="", extra={
        "folio_fiscal_uuid": UUID.replace("A", "4"), "total": 1.0, "marca": "Honda", "modelo": "Civic",
        "anio": "2018", "niv": "19XFC2F58JE000001",
    })
    factura, previo = await _factura_y_placa(AsyncMock(return_value=leido), imagen_con_qr(URL))
    assert factura["detected_type"] == "invoice" and not factura["report_id"]
    assert factura["invoice_extra"]["leido_de"] == "qr"

    registro, enviados = await _pagar_y_entregar(factory, previo["report_id"], _sat(codigo, estado))

    assert len(enviados) == 1
    assert f"?id={UUID}&re=AAA010101AAA&rr=BBB020202BB1&tt=250000.500000" in enviados[0]
    assert registro.status == ReportStatus.UNLOCKED
    datos = registro.report_json["invoice"]
    assert datos["sat_status"] == esperado and datos["sat_checked_at"]
    assert (datos["marca"], datos["modelo"], datos["ano"]) == ("Honda", "Civic", "2018")
    graves = [f for f in registro.report_json["description_findings"] if "SAT" in f["excerpt"]]
    assert [f["severity"] for f in graves] == ["high"] * banderas


@pytest.mark.asyncio
async def test_sin_ia_basta_el_qr(factory) -> None:
    factura, _ = await _factura_y_placa(AsyncMock(side_effect=RuntimeError("sin clave")), imagen_con_qr(URL))
    assert factura["invoice_extra"]["folio_fiscal_uuid"] == UUID


@pytest.mark.asyncio
async def test_leida_de_foto_no_acusa_y_pide_el_qr(factory) -> None:
    leido = SmartScanResult(type="invoice", value=UUID, confidence="medium", notes="", extra={
        "folio_fiscal_uuid": UUID, "rfc_emisor": "AAA010101AAA", "rfc_receptor": "BBB020202BB1", "total": 250000.5,
    })
    _, previo = await _factura_y_placa(AsyncMock(return_value=leido), "x" * 200)
    registro, _ = await _pagar_y_entregar(
        factory, previo["report_id"], _sat("N - 602: Comprobante no encontrado.", "No Encontrado"),
    )
    bandera, = [f for f in registro.report_json["description_findings"] if "SAT" in f["excerpt"]]
    assert bandera["severity"] == "medium" and "QR" in bandera["excerpt"]
    assert "falsa" not in bandera["excerpt"].lower()


@pytest.mark.asyncio
async def test_el_sat_caido_no_detiene_la_entrega(factory) -> None:
    _, previo = await _factura_y_placa(AsyncMock(side_effect=RuntimeError), imagen_con_qr(URL))
    caido = httpx.Response(503, request=httpx.Request("POST", "https://sat.ejemplo"))
    registro, enviados = await _pagar_y_entregar(factory, previo["report_id"], caido)
    assert len(enviados) == 2  # un reintento
    assert registro.status == ReportStatus.UNLOCKED
    assert registro.report_json["invoice"]["sat_status"] is None


def test_un_dato_raro_de_la_factura_no_impide_revisar_la_placa() -> None:
    raro = InvoiceExtra.model_validate({
        "folio_fiscal_uuid": "x" * 500, "rfc_emisor": {"a": 1}, "total": "no se ve", "marca": "  ", "ano": 2018,
        "leido_de": "otro", "sobra": True,
    })
    assert raro.model_dump(exclude_none=True) == {"folio_fiscal_uuid": "x" * 36, "ano": "2018", "leido_de": "foto"}


_FOTO = SmartScanResult(type="invoice", value="", confidence="high", notes="", extra={
    "folio_fiscal_uuid": "", "total": 9.0, "marca": "Honda", "modelo": "Civic", "niv": "19XFC2F58JE000001",
})


@pytest.mark.asyncio
async def test_la_camara_manda_el_texto_del_qr(factory) -> None:
    """El teléfono ya leyó el QR; en el cuadro que manda puede no verse nítido y aun así cuenta."""
    with patch("app.api.scan.smart_scan", new=AsyncMock(return_value=_FOTO)):
        factura = await _escanear({"image_base64": "x" * 200, "invoice_qr": URL})
    assert factura["detected_type"] == "invoice"
    datos = factura["invoice_extra"]
    assert (datos["folio_fiscal_uuid"], datos["total"], datos["marca"]) == (UUID, 250000.5, "Honda")


@pytest.mark.asyncio
async def test_la_segunda_foto_completa_el_auto_sin_tocar_lo_del_qr(factory) -> None:
    with patch("app.api.scan.smart_scan", new=AsyncMock(side_effect=[RuntimeError, _FOTO])):
        primera = await _escanear({"image_base64": "x" * 200, "invoice_qr": URL})
        assert "marca" not in primera["invoice_extra"]
        segunda = await _escanear({"image_base64": "x" * 200, "invoice_extra": primera["invoice_extra"]})
    assert segunda["invoice_extra"] == {
        **primera["invoice_extra"], "marca": "Honda", "modelo": "Civic", "niv": "19XFC2F58JE000001",
    }


@pytest.mark.asyncio
async def test_otra_factura_no_hereda_el_auto_de_la_anterior(factory) -> None:
    anterior = {"folio_fiscal_uuid": UUID.replace("1", "9"), "marca": "Nissan", "leido_de": "qr"}
    with patch("app.api.scan.smart_scan", new=AsyncMock(side_effect=RuntimeError)):
        nueva = await _escanear({"image_base64": "x" * 200, "invoice_qr": URL, "invoice_extra": anterior})
    assert nueva["invoice_extra"]["folio_fiscal_uuid"] == UUID and "marca" not in nueva["invoice_extra"]
