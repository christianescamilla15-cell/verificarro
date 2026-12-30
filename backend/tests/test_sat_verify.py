"""Tests del SAT CFDI verifier. Pure parser + mocked HTTP."""

from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from unittest.mock import patch

import httpx
import pytest

from app.services.sat_verify import parse_sat_response, verify_cfdi


def _vigente_xml() -> str:
    return (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/">'
        '<s:Body>'
        '<ConsultaResponse xmlns="http://tempuri.org/">'
        '<ConsultaResult xmlns:a="http://schemas.datacontract.org/2004/07/">'
        '<a:CodigoEstatus>S - Comprobante obtenido satisfactoriamente.</a:CodigoEstatus>'
        '<a:EsCancelable>Cancelable sin aceptación</a:EsCancelable>'
        '<a:Estado>Vigente</a:Estado>'
        '<a:EstatusCancelacion></a:EstatusCancelacion>'
        '</ConsultaResult>'
        '</ConsultaResponse>'
        '</s:Body>'
        '</s:Envelope>'
    )


def _cancelado_xml() -> str:
    return (
        '<a:Estado>Cancelado</a:Estado>'
        '<a:EsCancelable>No cancelable</a:EsCancelable>'
        '<a:EstatusCancelacion>Cancelado sin aceptación</a:EstatusCancelacion>'
        '<a:CodigoEstatus>S - Comprobante obtenido satisfactoriamente.</a:CodigoEstatus>'
    )


def _no_encontrado_xml() -> str:
    return (
        '<a:CodigoEstatus>N - 602 ... no se encuentra en los controles del SAT</a:CodigoEstatus>'
        '<a:Estado></a:Estado>'
    )


# ---------------------------------------------------------------------------
# parse_sat_response


def test_parse_vigente() -> None:
    out = parse_sat_response(_vigente_xml())
    assert out.queried is True
    assert out.status == "vigente"


def test_parse_cancelado() -> None:
    out = parse_sat_response(_cancelado_xml())
    assert out.status == "cancelado"
    assert out.estatus_cancelacion == "Cancelado sin aceptación"


def test_parse_no_encontrado() -> None:
    out = parse_sat_response(_no_encontrado_xml())
    assert out.status == "no_encontrado"


def test_parse_no_coincide() -> None:
    """601: el folio existe con otro RFC u otro total. Antes caía en «error» y el reporte no decía nada."""
    out = parse_sat_response(
        "<a:CodigoEstatus>N - 601: La expresión impresa proporcionada no es válida.</a:CodigoEstatus>"
        "<a:Estado>No Encontrado</a:Estado>"
    )
    assert out.status == "no_coincide"


def test_parse_empty_response() -> None:
    out = parse_sat_response("")
    assert out.queried is False
    assert out.status is None


def test_parse_unknown_xml_falls_to_error() -> None:
    out = parse_sat_response("<xml>weird response</xml>")
    assert out.status == "error"


# ---------------------------------------------------------------------------
# verify_cfdi


@pytest.mark.asyncio
async def test_verify_cfdi_invalid_uuid_returns_error() -> None:
    out = await verify_cfdi(
        "not-a-uuid", "AAA010101AAA", "BBB020202BBB", 250000.0
    )
    assert out.queried is False
    assert "UUID inválido" in (out.error or "")


@pytest.mark.asyncio
async def test_verify_cfdi_missing_fields_returns_error() -> None:
    out = await verify_cfdi("", "AAA010101AAA", "BBB020202BBB", 250000.0)
    assert out.queried is False
    assert "Faltan campos" in (out.error or "")


def _responder(*respuestas):
    """Simula sólo la red: guarda lo que se mandó y contesta en orden."""
    enviados: list[dict] = []
    pendientes = list(respuestas)

    async def _post(self, url, **kwargs):  # noqa: ARG001
        enviados.append({"url": url, **kwargs})
        r = pendientes.pop(0)
        if isinstance(r, Exception):
            raise r
        return httpx.Response(r[0], text=r[1], request=httpx.Request("POST", url))

    return enviados, patch.object(httpx.AsyncClient, "post", _post)


_DATOS = ("abcd1234-ef56-7890-abcd-ef1234567890", "AAA010101AAA", "BBB020202BB1", 250000.0)


@pytest.mark.asyncio
async def test_verify_cfdi_calls_sat_endpoint() -> None:
    """La forma exacta de la petición. Por GET el SAT contesta 400 y la prueba anterior, que la fingía, pasaba."""
    enviados, red = _responder((200, _vigente_xml()))
    with red:
        out = await verify_cfdi(*_DATOS)
    assert out.queried is True and out.status == "vigente"
    peticion, = enviados
    assert peticion["url"] == "https://consultaqr.facturaelectronica.sat.gob.mx/ConsultaCFDIService.svc"
    assert peticion["headers"]["SOAPAction"] == "http://tempuri.org/IConsultaCFDIService/Consulta"
    assert peticion["headers"]["Content-Type"].startswith("text/xml")
    cuerpo = peticion["content"].decode()
    ET.fromstring(cuerpo)
    assert "<![CDATA[?id=abcd1234-ef56-7890-abcd-ef1234567890&re=AAA010101AAA&rr=BBB020202BB1&tt=250000.000000]]>" \
        in cuerpo


@pytest.mark.asyncio
async def test_rfc_con_ampersand_va_como_en_el_qr() -> None:
    enviados, red = _responder((200, _vigente_xml()))
    with red:
        await verify_cfdi(_DATOS[0], "a&b010101ab1", _DATOS[2], 1.0)
    assert "&re=A&amp;B010101AB1&rr=" in enviados[0]["content"].decode()


@pytest.mark.asyncio
@pytest.mark.parametrize("rfc", ["AAA]]><x/>", "AAA010101AAA&tt=1", "OTRO"])
async def test_un_rfc_con_formato_invalido_no_sale_a_la_red(rfc: str) -> None:
    enviados, red = _responder()
    with red:
        out = await verify_cfdi(_DATOS[0], rfc, _DATOS[2], 1.0)
    assert out.queried is False and enviados == []


@pytest.mark.asyncio
async def test_verify_cfdi_handles_timeout() -> None:
    enviados, red = _responder(httpx.TimeoutException("lento"), httpx.TimeoutException("lento"))
    with red:
        out = await verify_cfdi(*_DATOS)
    assert out.queried is False and len(enviados) == 2
    assert "no respondió" in (out.error or "")


@pytest.mark.asyncio
async def test_se_recupera_de_una_falla_pasajera() -> None:
    _, red = _responder((503, ""), (200, _cancelado_xml()))
    with red:
        out = await verify_cfdi(*_DATOS)
    assert out.status == "cancelado"


@pytest.mark.asyncio
async def test_un_rechazo_del_sat_se_registra_como_error_nuestro(caplog) -> None:
    enviados, red = _responder((400, ""))
    with red, caplog.at_level("ERROR"):
        out = await verify_cfdi(*_DATOS)
    assert out.queried is False and len(enviados) == 1
    assert "rechazó" in caplog.text
    assert _DATOS[1] not in caplog.text


@pytest.mark.asyncio
@pytest.mark.skipif(os.getenv("RUN_LIVE_SAT") != "1", reason="Pregunta al SAT de verdad: RUN_LIVE_SAT=1 para correrla")
@pytest.mark.parametrize(("total", "folio", "esperado"), [
    (2010.01, "CEE4BE01-ADFA-4DEB-8421-ADD60F0BEDAC", "vigente"),
    (2011.01, "CEE4BE01-ADFA-4DEB-8421-ADD60F0BEDAC", "no_coincide"),
    (2010.01, "CEE4BE07-ADFA-4DEB-8421-ADD60F0BEDAC", "no_encontrado"),
])
async def test_sat_en_vivo(total: float, folio: str, esperado: str) -> None:
    """Factura de ejemplo que publica la librería CfdiUtils (eclipxe13) en sus propias pruebas."""
    out = await verify_cfdi(folio, "POT9207213D6", "DIM8701081LA", total)
    assert out.status == esperado, out
