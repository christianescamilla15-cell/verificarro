"""Saca del mismo carro en 3D los iconos, la imagen para compartir y la que se ve en teléfonos sin 3D.

    python modelo/imagenes.py        (pide playwright y pillow)
"""
import functools
import http.server
import io
import threading
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parent.parent


class Sitio(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript"}

    def translate_path(self, ruta: str) -> str:
        ruta = ruta.split("?")[0].lstrip("/")
        return str(RAIZ / ruta if ruta.startswith(("src/", "modelo/")) else RAIZ / "public" / ruta)

    def log_message(self, *_: object) -> None:
        pass


servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Sitio))
threading.Thread(target=servidor.serve_forever, daemon=True).start()
with sync_playwright() as p:
    nav = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"])
    for destino, consulta, ancho, alto, escala in (
        ("og-image.png", "cual=og", 1200, 630, 1), ("icono-512.png", "cual=icono&cerca=1.75", 256, 256, 2), ("icono-192.png", "cual=icono&cerca=1.75", 256, 256, 2),
        ("icono-recortable-512.png", "cual=icono&cerca=1.4", 256, 256, 2), ("apple-touch-icon.png", "cual=icono&cerca=1.75", 256, 256, 2), ("carro.webp", "cual=solo", 400, 260, 2),
    ):
        pagina = nav.new_page(viewport={"width": ancho, "height": alto}, device_scale_factor=escala)
        pagina.goto(f"http://127.0.0.1:{servidor.server_address[1]}/modelo/imagenes.html?{consulta}")
        pagina.wait_for_function("document.title === 'listo'", timeout=15_000)
        foto = Image.open(io.BytesIO(pagina.screenshot(omit_background=destino == "carro.webp")))
        lado = {"icono-192.png": 192, "apple-touch-icon.png": 180}.get(destino)
        if lado:
            foto = foto.resize((lado, lado), Image.LANCZOS)
        if destino.endswith(".webp"):
            foto.save(RAIZ / "public" / destino, quality=82, method=6)
        else:
            foto.convert("RGB").quantize(256, dither=Image.Dither.NONE).save(RAIZ / "public" / destino, optimize=True)
        pagina.close()
    nav.close()
