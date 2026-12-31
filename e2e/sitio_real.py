"""Recorre el sitio publicado como lo haría un comprador en su celular, hasta la pantalla de pago. No paga nada.

    python e2e/sitio_real.py https://verificarro.mx

La cámara enseña una factura de muestra con datos inventados (RFC genérico del SAT). A diferencia del E2E local, aquí
contesta todo lo de verdad: el servidor, la base y la IA, que debe leer de la hoja la marca, el modelo y el NIV.
Lo corre `publicado.yml` después de cada publicación.
"""

from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from test_factura import CELULAR, _hoja, _sin_desborde

FOLIO, RFC = "11111111-2222-3333-4444-555555555555", "XAXX010101000"
QR = f"https://verificacfdi.facturaelectronica.sat.gob.mx/default.aspx?id={FOLIO}&re={RFC}&rr={RFC}&tt=185000.00&fe=AAAAAA=="
ESPERA_MS = 90_000  # Render dormido tarda en despertar


def recorrer(sitio: str, carpeta: Path) -> None:
    video = carpeta / "hoja.mjpeg"
    video.write_bytes(_hoja(qr=QR) * 30)
    with sync_playwright() as p:
        navegador = p.chromium.launch(args=[
            "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
            f"--use-file-for-fake-video-capture={video}",
        ])
        contexto = navegador.new_context(**CELULAR, permissions=["camera"])
        page = contexto.new_page()
        errores: list[str] = []
        page.on("pageerror", lambda e: errores.append(str(e)))
        try:
            page.goto(f"{sitio}/?escanear=1")
            page.get_by_role("button", name=re.compile("abrir cámara", re.I)).click()
            expect(page.get_by_text("Detectamos una factura del auto")).to_be_visible(timeout=ESPERA_MS)
            for dato in (FOLIO, "$185,000.00 MXN"):
                expect(page.get_by_text(dato, exact=True)).to_be_visible()
            print("  ok    la cámara leyó el QR y el servidor devolvió los datos exactos")
            page.screenshot(path=str(carpeta / "real_1_datos.png"), animations="disabled")
            expect(page.get_by_text("Honda Civic 2018")).to_be_visible()
            expect(page.get_by_text("19XFC2F58JE000001")).to_be_visible()
            print("  ok    la IA leyó de la hoja la marca, el modelo, el año y el NIV")

            page.get_by_role("button", name=re.compile("ahora escanea la placa", re.I)).click()
            page.get_by_role("button", name=re.compile("ingresar placa manualmente", re.I)).click()
            page.locator(".manual-form input[type=text]").fill("ABC123D")
            page.locator(".manual-form button[type=submit]").click()
            page.wait_for_url(re.compile("/preview/"), timeout=ESPERA_MS)
            page.get_by_role("button", name=re.compile("desbloquear", re.I)).first.click()
            expect(page.get_by_text("Ya tenemos tu factura")).to_be_visible()
            _sin_desborde(page)
            page.screenshot(path=str(carpeta / "real_2_pago.png"), animations="disabled")
            print("  ok    la placa se consultó y la factura llegó a la pantalla de pago")

            faltas = {e["errorId"] for e in contexto.new_cdp_session(page).send("Page.getInstallabilityErrors")
                      ["installabilityErrors"]} - {"in-incognito"}
            assert not faltas, f"no se puede instalar en el celular: {faltas}"
            print("  ok    se puede instalar en el celular")
            assert errores == [], errores
        except Exception:
            page.screenshot(path=str(carpeta / "real_falla.png"), full_page=True)
            raise
        finally:
            navegador.close()


if __name__ == "__main__":
    destino = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(tempfile.mkdtemp())
    destino.mkdir(parents=True, exist_ok=True)
    recorrer(sys.argv[1].rstrip("/"), destino)
    print("sitio real: todo en orden")
