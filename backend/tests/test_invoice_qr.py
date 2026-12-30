"""Lectura del código QR de una factura. Los QR se dibujan aquí mismo: no hay facturas de nadie en el repo."""

from __future__ import annotations

import base64
import io

import pytest
import zxingcpp
from PIL import Image

from app.services.invoice_qr import parse_sat_qr, read_sat_qr

UUID = "ABCD1234-EF56-7890-ABCD-EF1234567890"
URL = (
    f"https://verificacfdi.facturaelectronica.sat.gob.mx/default.aspx?id={UUID}"
    "&re=AAA010101AAA&rr=BBB020202BB1&tt=250000.50&fe=/OAgdg=="
)
DATOS = {
    "folio_fiscal_uuid": UUID, "rfc_emisor": "AAA010101AAA", "rfc_receptor": "BBB020202BB1", "total": 250000.5,
    "leido_de": "qr",
}


def imagen_con_qr(texto: str, lado: int = 400) -> str:
    codigo = zxingcpp.create_barcode(texto, zxingcpp.BarcodeFormat.QRCode)
    qr = Image.fromarray(zxingcpp.write_barcode_to_image(codigo, scale=4)).convert("RGB").resize((lado, lado))
    hoja = Image.new("RGB", (lado * 2, lado * 3), "white")
    hoja.paste(qr, (lado // 2, lado))
    salida = io.BytesIO()
    hoja.save(salida, "JPEG", quality=85)
    return base64.b64encode(salida.getvalue()).decode()


@pytest.mark.parametrize("texto", [
    URL,
    URL.replace("&re=", "&amp;re=").replace("&rr=", "&amp;rr=").replace("&tt=", "&amp;tt="),
    f"?re=AAA010101AAA&rr=BBB020202BB1&tt=0000250000.500000&id={UUID}",  # CFDI 3.2
    URL.replace(UUID, UUID.lower()),
])
def test_lee_las_formas_en_que_se_imprime_el_qr(texto: str) -> None:
    assert parse_sat_qr(texto) == DATOS


@pytest.mark.parametrize("escrito", ["A&B010101AB1", "A&amp;B010101AB1", "A%26B010101AB1"])
def test_rfc_con_ampersand(escrito: str) -> None:
    datos = parse_sat_qr(URL.replace("AAA010101AAA", escrito))
    assert datos is not None and datos["rfc_emisor"] == "A&B010101AB1"


@pytest.mark.parametrize("texto", [
    "",
    "https://wa.me/5215500000000",
    URL.replace("verificacfdi.facturaelectronica.sat.gob.mx", "verificacfdi-sat.ejemplo.mx"),  # sitio que se hace pasar
    URL.replace("250000.50", "nan"),
    URL.replace("250000.50", "-1"),
    URL.replace("AAA010101AAA", "AAA]]>"),
    URL.replace(UUID, "1234"),
])
def test_lo_que_no_es_una_factura_del_sat_se_ignora(texto: str) -> None:
    assert parse_sat_qr(texto) is None


def test_encuentra_el_qr_dentro_de_la_foto() -> None:
    assert read_sat_qr(imagen_con_qr(URL)) == DATOS


@pytest.mark.parametrize("imagen", ["x" * 200, "no es base64 ñ", base64.b64encode(b"GIF89a").decode()])
def test_una_imagen_rota_no_tumba_el_escaneo(imagen: str) -> None:
    assert read_sat_qr(imagen) is None
