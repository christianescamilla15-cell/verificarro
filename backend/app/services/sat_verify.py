"""Consulta del estado de una factura (CFDI) en el servicio público del SAT.

Es el mismo servicio que atiende el código QR impreso en cada factura: no pide clave y no cuesta. Se le mandan los
cuatro datos de ese QR (folio fiscal, RFC del emisor, RFC del receptor y total) y contesta una de estas cosas:

| Código    | Estado        | Qué significa                                                | Aquí             |
|-----------|---------------|--------------------------------------------------------------|------------------|
| `S - ...` | Vigente       | Existe, y los cuatro datos son los que tiene el SAT           | `vigente`        |
| `S - ...` | Cancelado     | Existió y fue cancelada                                      | `cancelado`      |
| `N - 601` | No Encontrado | El folio existe, pero con otro RFC u otro total              | `no_coincide`    |
| `N - 602` | No Encontrado | El SAT no tiene ese folio                                    | `no_encontrado`  |

El 601 importa: es lo que contesta cuando alguien toma una factura real y le cambia el dueño o el precio. También es
lo que contesta si leímos mal un número, así que quien lo use debe saber de dónde salieron los datos (QR o foto).

Sólo acepta SOAP por POST. Hasta el 30-dic-2026 se le preguntaba por GET, que contesta 400 siempre: ninguna factura
se había podido revisar y nadie lo veía, porque la falla se trata como «el SAT no respondió». Por eso
`tests/test_sat_verify.py` revisa la forma exacta de la petición.

Lo que NO dice el SAT: si quien vende es el dueño, si el auto debe algo o qué auto ampara la factura.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Literal
from xml.sax.saxutils import escape

import httpx

logger = logging.getLogger(__name__)

SatStatus = Literal["vigente", "cancelado", "no_coincide", "no_encontrado"]

_SAT_ENDPOINT = "https://consultaqr.facturaelectronica.sat.gob.mx/ConsultaCFDIService.svc"
_SOAP_ACTION = "http://tempuri.org/IConsultaCFDIService/Consulta"
_TIMEOUT_SEC = 8.0
_ATTEMPTS = 2

UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)
RFC_RE = re.compile(r"[A-ZÑ&]{3,4}[0-9]{6}[A-Z0-9]{3}")


@dataclass(frozen=True)
class SatVerifyResult:
    """Resultado de la consulta SAT."""

    queried: bool
    status: SatStatus | Literal["error"] | None = None
    es_cancelable: bool | None = None
    estatus_cancelacion: str | None = None
    error: str | None = None
    raw_response: str | None = None


def _envelope(uuid: str, rfc_emisor: str, rfc_receptor: str, total: float) -> str:
    # El RFC puede llevar «&» (A&B010101AB1): dentro de la expresión va como `&amp;`, igual que en el QR impreso.
    expression = f"?id={uuid}&re={escape(rfc_emisor)}&rr={escape(rfc_receptor)}&tt={total:.6f}"
    return (
        '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:tem="http://tempuri.org/">'
        "<soapenv:Header/><soapenv:Body><tem:Consulta>"
        f"<tem:expresionImpresa><![CDATA[{expression}]]></tem:expresionImpresa>"
        "</tem:Consulta></soapenv:Body></soapenv:Envelope>"
    )


async def verify_cfdi(uuid: str, rfc_emisor: str, rfc_receptor: str, total: float) -> SatVerifyResult:
    """Pregunta al SAT por la factura. Nunca lanza: lo que impide consultar queda en `error`."""
    if not uuid or not rfc_emisor or not rfc_receptor or total is None:
        return SatVerifyResult(queried=False, error="Faltan campos requeridos (UUID, RFC emisor, RFC receptor, total)")
    if not UUID_RE.fullmatch(uuid):
        return SatVerifyResult(queried=False, error=f"UUID inválido: '{uuid}'")
    rfc_emisor, rfc_receptor = rfc_emisor.strip().upper(), rfc_receptor.strip().upper()
    if not (RFC_RE.fullmatch(rfc_emisor) and RFC_RE.fullmatch(rfc_receptor)):
        return SatVerifyResult(queried=False, error="RFC con formato inválido")

    body = _envelope(uuid, rfc_emisor, rfc_receptor, total).encode("utf-8")
    headers = {"Content-Type": "text/xml; charset=utf-8", "SOAPAction": _SOAP_ACTION}
    failure = ""
    async with httpx.AsyncClient(timeout=_TIMEOUT_SEC) as client:
        for _ in range(_ATTEMPTS):
            try:
                response = await client.post(_SAT_ENDPOINT, content=body, headers=headers)
                response.raise_for_status()
                return parse_sat_response(response.text)
            except httpx.HTTPStatusError as exc:
                failure = f"HTTP {exc.response.status_code}"
                if exc.response.status_code < 500:
                    # Un 4xx es culpa de nuestra petición, no una caída del SAT: que se vea como error.
                    logger.error("El SAT rechazó la consulta de factura: %s", failure)
                    break
            except httpx.HTTPError as exc:
                failure = type(exc).__name__
    logger.warning("No se pudo consultar la factura en el SAT: %s", failure)
    return SatVerifyResult(queried=False, error=f"SAT no respondió: {failure}")


def _tag(raw: str, name: str) -> str:
    # Por expresión regular y no por XML: el prefijo del namespace ha cambiado entre versiones del servicio.
    match = re.search(rf"<(?:\w+:)?{name}(?:\s[^>]*)?>([^<]*)</", raw)
    return match.group(1).strip() if match else ""


def parse_sat_response(raw: str) -> SatVerifyResult:
    """Traduce la respuesta del SAT a `SatVerifyResult` (ver la tabla del módulo)."""
    if not raw:
        return SatVerifyResult(queried=False, error="Respuesta SAT vacía")

    code, state, cancelable = _tag(raw, "CodigoEstatus"), _tag(raw, "Estado").lower(), _tag(raw, "EsCancelable")
    status: SatStatus | Literal["error"] = "error"
    if state == "vigente":
        status = "vigente"
    elif state == "cancelado":
        status = "cancelado"
    elif "601" in code:
        status = "no_coincide"
    elif "602" in code or "no se encuentra" in code.lower():
        status = "no_encontrado"
    return SatVerifyResult(
        queried=True,
        status=status,
        es_cancelable="No cancelable" not in cancelable if cancelable else None,
        estatus_cancelacion=_tag(raw, "EstatusCancelacion") or None,
        raw_response=raw[:500],
    )
