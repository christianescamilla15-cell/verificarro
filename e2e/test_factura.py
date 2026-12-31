"""La factura de punta a punta, en un celular: la cámara lee el QR, se escribe la placa, se paga y el reporte dice qué
contestó el SAT.

La IA y REPUVE están caídos a propósito (doble en 503): lo que pide el SAT sale del QR y no depende de ellos. Con
RUN_LIVE_SAT=1 la consulta va al SAT de verdad, con la factura de ejemplo que publica la librería CfdiUtils.
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import subprocess
import sys

import pytest
from PIL import Image, ImageDraw
from playwright.sync_api import Browser, Page, Playwright, Route, expect

from conftest import E2E, EVIDENCIA, RAIZ

sys.path.insert(0, str(RAIZ / "backend"))

from tests.test_invoice_qr import imagen_con_qr  # noqa: E402

FOLIO, EMISOR, RECEPTOR, TOTAL = "CEE4BE01-ADFA-4DEB-8421-ADD60F0BEDAC", "POT9207213D6", "DIM8701081LA", "2010.01"
QR = (f"https://verificacfdi.facturaelectronica.sat.gob.mx/default.aspx?id={FOLIO}&re={EMISOR}&rr={RECEPTOR}"
      f"&tt={TOTAL}&fe=/OAgdg==")
CELULAR = {"viewport": {"width": 390, "height": 844}, "locale": "es-MX", "has_touch": True, "is_mobile": True}


def _hoja(ancho: int = 1280, alto: int = 720, qr: str = QR) -> bytes:
    """Lo que ve la cámara: una hoja de muestra inclinada, con el QR en una esquina, sobre una mesa oscura."""
    hoja = Image.new("RGB", (900, 640), "white")
    codigo = Image.open(io.BytesIO(base64.b64decode(imagen_con_qr(qr, 330)))).crop((165, 330, 495, 660))
    hoja.paste(codigo, (40, 270))
    lapiz = ImageDraw.Draw(hoja)
    lapiz.text((40, 40), "FACTURA DE MUESTRA - SIN VALOR FISCAL", fill="black", font_size=32)
    for n, texto in enumerate(("Automovil usado", "Marca: Honda   Modelo: Civic   2018", "NIV: 19XFC2F58JE000001")):
        lapiz.text((420, 300 + n * 50), texto, fill="black", font_size=26)
    foto = Image.new("RGB", (ancho, alto), (70, 62, 55))
    girada = hoja.rotate(4, expand=True, fillcolor=(70, 62, 55))
    foto.paste(girada, ((ancho - girada.width) // 2, (alto - girada.height) // 2))
    salida = io.BytesIO()
    foto.save(salida, "JPEG", quality=88)
    return salida.getvalue()


@pytest.fixture(scope="module")
def con_camara(motor: Playwright, tmp_path_factory):
    """Navegador cuya cámara enseña la hoja de muestra."""
    video = tmp_path_factory.mktemp("camara") / "hoja.mjpeg"
    video.write_bytes(_hoja() * 30)
    navegador = motor.chromium.launch(args=[
        "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
        f"--use-file-for-fake-video-capture={video}",
    ])
    yield navegador
    navegador.close()


def _pagar(stack: dict, report_id: str) -> dict:
    salida = subprocess.run([sys.executable, str(E2E / "pagar.py"), report_id], cwd=RAIZ / "backend",
                            env={**os.environ, **stack["env"]}, capture_output=True, text=True, timeout=90)
    assert salida.returncode == 0, salida.stderr[-2000:]
    return json.loads(re.search(r"^PAGO (.+)$", salida.stdout, re.M).group(1))


def _datos_en_pantalla(page: Page) -> None:
    expect(page.get_by_text("Leímos la factura")).to_be_visible(timeout=20_000)
    expect(page.get_by_text("estos son los datos exactos")).to_be_visible()
    for dato in (FOLIO, EMISOR, RECEPTOR, "$2,010.01 MXN"):
        expect(page.get_by_text(dato, exact=True)).to_be_visible()


def _con_mercado_pago(page: Page, stack: dict) -> None:
    """El cobro lo da por bueno `pagar.py`, que entrega el reporte con el código real y regresa a la página."""

    def cobrar(ruta: Route) -> None:
        pago = _pagar(stack, ruta.request.post_data_json["report_id"])
        ruta.fulfill(json={"external_reference": pago["ref"], "polling_token": pago["token"], "amount_mxn": 49,
                           "init_point": f"{stack['front']}/checkout/success?external_reference={pago['ref']}"})

    page.route("**/api/payments/checkout", cobrar)


def _guardar_y_pedir(page: Page) -> None:
    """De los datos de la factura a la ventana de pago, pasando por la placa."""
    page.get_by_role("button", name=re.compile("guardar y seguir", re.I)).click()
    page.get_by_role("button", name=re.compile("pon la placa", re.I)).click()
    page.get_by_label("Escribe la placa").fill("ABC123D")
    page.get_by_role("button", name="Seguir", exact=True).click()
    page.get_by_role("button", name=re.compile("pedirlo por", re.I)).click()
    expect(page.get_by_role("dialog").get_by_text("Qué contesta el SAT de la factura")).to_be_visible()
    expect(page.get_by_role("dialog").get_by_text("escanea el QR de la factura")).to_have_count(0)


def _sin_desborde(page: Page) -> None:
    ancho = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    assert ancho <= 0, f"la página se desborda {ancho} px"


def test_de_la_camara_al_reporte_con_la_respuesta_del_sat(stack, con_camara: Browser) -> None:
    contexto = con_camara.new_context(**CELULAR, permissions=["camera"])
    page = contexto.new_page()
    errores: list[str] = []
    page.on("pageerror", lambda e: errores.append(str(e)))
    try:
        page.goto(stack["front"] + "/?escanear=1")  # así abre el acceso directo de la app instalada
        expect(page.get_by_text("Busca el código QR de la factura")).to_be_visible()
        page.get_by_role("button", name=re.compile("abrir cámara", re.I)).click()
        _datos_en_pantalla(page)
        page.screenshot(path=str(EVIDENCIA / "factura_1_datos.png"), animations="disabled")

        _guardar_y_pedir(page)
        page.screenshot(path=str(EVIDENCIA / "factura_2_pago.png"), animations="disabled")
        _con_mercado_pago(page, stack)
        page.get_by_label(re.compile("tu correo", re.I)).fill("comprador@example.com")
        page.get_by_role("button", name=re.compile("pagar", re.I)).click()
        respuesta = page.get_by_text("Vigente: el SAT la tiene con estos mismos datos")
        expect(respuesta).to_be_visible(timeout=40_000)
        for dato in (EMISOR, RECEPTOR, "$2,010.01 MXN"):
            expect(page.get_by_text(dato, exact=True)).to_be_visible()
        respuesta.scroll_into_view_if_needed()
        page.screenshot(path=str(EVIDENCIA / "factura_3_reporte.png"), animations="disabled")
        _sin_desborde(page)
        assert errores == []
    finally:
        contexto.close()


def test_subir_la_foto_desde_la_galeria(stack, navegador: Browser) -> None:
    contexto = navegador.new_context(**CELULAR)
    page = contexto.new_page()
    try:
        page.goto(stack["front"])
        page.get_by_role("button", name=re.compile("la factura", re.I)).click()
        page.locator("input[type=file]").set_input_files(
            {"name": "factura.jpg", "mimeType": "image/jpeg", "buffer": _hoja(1600, 1200)}
        )
        _datos_en_pantalla(page)
        _guardar_y_pedir(page)
    finally:
        contexto.close()


def test_se_puede_instalar_en_el_celular(stack, navegador: Browser) -> None:
    contexto = navegador.new_context(**CELULAR)
    page = contexto.new_page()
    try:
        page.goto(stack["front"])
        cdp = contexto.new_cdp_session(page)
        assert cdp.send("Page.getAppManifest")["errors"] == []
        faltas = [e["errorId"] for e in cdp.send("Page.getInstallabilityErrors")["installabilityErrors"]]
        # «in-incognito»: el navegador de pruebas abre ventanas privadas; no es una falta del sitio.
        assert set(faltas) <= {"in-incognito"}, faltas
        for archivo in ("/apple-touch-icon.png", "/icono-192.png", "/icono-512.png", "/icono-recortable-512.png"):
            assert page.request.get(stack["front"] + archivo).headers["content-type"] == "image/png"
        _sin_desborde(page)
    finally:
        contexto.close()
