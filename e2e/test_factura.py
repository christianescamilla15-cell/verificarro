"""Del código QR de la factura a la pantalla de pago, en un celular y con la IA y REPUVE caídos (doble en 503)."""

from __future__ import annotations

import base64
import re
import sys

from playwright.sync_api import Browser, expect

from conftest import EVIDENCIA, RAIZ

sys.path.insert(0, str(RAIZ / "backend"))

from tests.test_invoice_qr import URL, UUID, imagen_con_qr  # noqa: E402


def test_la_factura_llega_hasta_el_pago(stack, navegador: Browser) -> None:
    contexto = navegador.new_context(viewport={"width": 390, "height": 844}, locale="es-MX")
    page = contexto.new_page()
    errores: list[str] = []
    page.on("pageerror", lambda e: errores.append(str(e)))
    try:
        page.goto(stack["front"])
        page.get_by_role("button", name=re.compile("escanear placa", re.I)).first.click()
        expect(page.get_by_text("Empieza por su código QR")).to_be_visible()
        page.locator("input[type=file]").set_input_files(
            {"name": "factura.jpg", "mimeType": "image/jpeg", "buffer": base64.b64decode(imagen_con_qr(URL))}
        )
        expect(page.get_by_text("Detectamos una factura del auto")).to_be_visible(timeout=20_000)
        expect(page.get_by_text(UUID)).to_be_visible()
        expect(page.get_by_text("$250,000.50 MXN")).to_be_visible()
        page.screenshot(path=str(EVIDENCIA / "factura_1_qr.png"), animations="disabled")

        page.get_by_role("button", name=re.compile("ahora escanea la placa", re.I)).click()
        expect(page.get_by_text("Factura lista")).to_be_visible()
        page.get_by_role("button", name=re.compile("ingresar placa manualmente", re.I)).click()
        page.locator(".manual-form input[type=text]").fill("ABC123D")
        page.locator(".manual-form button[type=submit]").click()
        page.wait_for_url(re.compile("/preview/"), timeout=30_000)

        page.get_by_role("button", name=re.compile("desbloquear", re.I)).first.click()
        expect(page.get_by_text("Ya tenemos tu factura")).to_be_visible()
        page.screenshot(path=str(EVIDENCIA / "factura_2_pago.png"), animations="disabled")
        ancho = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        assert ancho <= 0, f"la página se desborda {ancho} px"
        assert errores == []
    finally:
        contexto.close()
