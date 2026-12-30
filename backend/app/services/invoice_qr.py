"""Lee el código QR de una factura (CFDI) y saca los datos exactos que pide el SAT.

El QR trae folio, RFC del emisor, RFC del receptor y total tal como se timbraron. Leerlo evita el riesgo de la foto: un
solo carácter mal leído hace que el SAT conteste «no encontrada» y pareceríamos acusar de falsa a una factura buena.
"""

from __future__ import annotations

import base64
import binascii
import io
import logging
import math
import re
from typing import Any
from urllib.parse import unquote, urlsplit

import zxingcpp
from PIL import Image

from app.services.sat_verify import RFC_RE, UUID_RE

logger = logging.getLogger(__name__)

_SAT_HOST = "verificacfdi.facturaelectronica.sat.gob.mx"
_FIELD_RE = re.compile(r"(?:^|&)(id|re|rr|tt|fe)=(.*?)(?=&(?:id|re|rr|tt|fe)=|$)", re.IGNORECASE)
_MAX_PIXELS = 40_000_000  # una foto de celular de 12 a 25 MP pasa; una imagen hecha para agotar memoria, no


def parse_sat_qr(text: str) -> dict[str, Any] | None:
    """Datos de la factura si el texto es el QR de un CFDI; si no, None.

    Acepta las dos formas en uso: la dirección del SAT (CFDI 3.3 y 4.0) y sólo la consulta `?re=...&id=...` (3.2).
    """
    head, _, query = text.strip().partition("?")
    if head and urlsplit(head).hostname != _SAT_HOST:
        return None
    # Se parte por los nombres conocidos y no por «&», que también puede ser parte de un RFC (A&B010101AB1).
    fields = {key.lower(): unquote(value).strip() for key, value in _FIELD_RE.findall(query.replace("&amp;", "&"))}

    uuid, issuer, receiver = fields.get("id", ""), fields.get("re", "").upper(), fields.get("rr", "").upper()
    try:
        total = float(fields.get("tt", ""))
    except ValueError:
        return None
    if not (UUID_RE.fullmatch(uuid) and RFC_RE.fullmatch(issuer) and RFC_RE.fullmatch(receiver)):
        return None
    if not math.isfinite(total) or total < 0:
        return None
    return {
        "folio_fiscal_uuid": uuid.upper(), "rfc_emisor": issuer, "rfc_receptor": receiver, "total": total,
        "leido_de": "qr",
    }


def read_sat_qr(image_base64: str) -> dict[str, Any] | None:
    """Busca en la imagen el QR de un CFDI. Nunca lanza: sin QR legible, devuelve None y sigue la lectura con IA."""
    try:
        image = Image.open(io.BytesIO(base64.b64decode(image_base64)))
        if image.width * image.height > _MAX_PIXELS:
            return None
        codes = zxingcpp.read_barcodes(image.convert("L"), formats=zxingcpp.BarcodeFormat.QRCode)
    except (binascii.Error, OSError, ValueError, RuntimeError, Image.DecompressionBombError) as exc:
        logger.info("No se pudo buscar el QR en la imagen: %s", type(exc).__name__)
        return None
    return next((data for code in codes if (data := parse_sat_qr(code.text))), None)
