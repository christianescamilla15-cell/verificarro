"""La revisión de un auto en un celular, de la portada al semáforo en verde, y todos los botones de cada pantalla.

Sólo se sustituye lo que está afuera: la IA (contesta el doble), Mercado Pago (`pagar.py`) y el SAT.
"""

from __future__ import annotations

import io
import json
import re
from collections.abc import Iterator

import pytest
from PIL import Image
from playwright.sync_api import Browser, Page, expect

from conftest import EVIDENCIA, RAIZ
from test_factura import CELULAR, _con_mercado_pago, _hoja, _sin_desborde

NIV = "19XFC2F58JE000001"
ANUNCIO = "Honda Civic 2018, único dueño, todo pagado. $230,000. Urge vender, solo WhatsApp"
ANDROID = "Mozilla/5.0 (Linux; Android 15; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Mobile Safari/537.36"
COPIA = json.loads((RAIZ / "frontend/src/lib/__tests__/copia_v1.json").read_text(encoding="utf-8"))
ID = COPIA["autos"][0]["id"]
PASOS = ["robo", "niv", "factura", "dueno", "placas", "nivIntacto", "original", "adeudos", "motor", "mecanico", "sinPrisa", "cuenta"]


def _boton(page: Page, nombre: str):
    return page.get_by_role("button", name=re.compile(nombre, re.I))


TAPADOS = """() => {
  const donde = [...document.querySelectorAll('[role=dialog]')].pop() ?? document, y = scrollY, tapados = []
  for (const e of donde.querySelectorAll('a, button, summary, select, textarea, input:not([type=file])')) {
    if (e.disabled || e.closest('p, footer') || !e.checkVisibility({ visibilityProperty: true, opacityProperty: true })) continue
    e.scrollIntoView({ block: 'center', behavior: 'instant' })
    const { x, y, width, height } = e.getBoundingClientRect()
    if (width < 4 || height < 4) continue
    for (const [a, b] of [[.5, .5], [.12, .5], [.88, .5], [.5, .15], [.5, .85]]) {
      const encima = document.elementFromPoint(x + width * a, y + height * b)
      if (encima && !e.contains(encima) && !encima.closest('label')?.contains(e)) {
        tapados.push(`${e.innerText || e.name || e.type} ← ${encima.tagName}.${encima.className}`); break
      }
    }
  }
  scrollTo({ top: y, behavior: 'instant' })
  return tapados
}"""


def _nada_tapado(page: Page) -> None:
    """Todo lo que se toca recibe el toque: en su centro y cerca de sus cuatro lados."""
    page.wait_for_timeout(700)  # lo que entra con animación ya se acomodó
    assert page.evaluate(TAPADOS) == []


def _foto(page: Page, nombre: str, *, entera: bool = True) -> None:
    page.wait_for_load_state("networkidle")
    _sin_desborde(page)
    _nada_tapado(page)
    page.screenshot(path=str(EVIDENCIA / f"revision_{nombre}.png"), full_page=entera, animations="disabled")


@pytest.fixture
def celular(navegador: Browser, stack: dict) -> Iterator[Page]:
    contexto = navegador.new_context(**CELULAR, color_scheme="light", user_agent=ANDROID)
    page = contexto.new_page()
    errores: list[str] = []
    page.on("pageerror", lambda e: errores.append(str(e)))
    contexto.route(re.compile(r"^https://(?!127)"), lambda ruta: ruta.abort())  # nada sale de la máquina
    yield page
    contexto.close()
    stack["doble"].ia = None
    assert errores == []


def test_del_anuncio_al_verde(stack: dict, celular: Page) -> None:
    page = celular
    page.goto(stack["front"])
    expect(page.get_by_role("heading", level=1)).to_contain_text("Checa tu auto antes de soltar el cash")
    _foto(page, "01_inicio")

    # El anuncio: los datos se llenan solos.
    _boton(page, "el anuncio").click()
    page.get_by_label("Texto del anuncio").fill(ANUNCIO)
    expect(page.get_by_label("Marca")).to_have_value("Honda")
    expect(page.get_by_label("Precio")).to_have_value("230000")
    _foto(page, "02_anuncio")
    _boton(page, "revisar el anuncio").click()
    expect(page.get_by_role("heading", name="Honda Civic 2018")).to_be_visible()
    expect(page.get_by_role("heading", name="Aclara esto antes de pagar")).to_be_visible()
    expect(page.get_by_text("El anuncio: mete prisa para vender")).to_be_visible()
    expect(page.get_by_role("img", name="0 de 4 esenciales")).to_be_visible()
    _foto(page, "03_auto_amarillo")

    # La placa se escribe y se guarda sin esperar a nadie.
    _boton(page, "pon la placa").click()
    page.get_by_label("Escribe la placa").fill("abc-123-d")
    _foto(page, "04_placa", entera=False)
    _boton(page, "^seguir$").click()
    _boton(page, "revisar si tiene reporte de robo").click()

    # REPUVE: la captura de otro auto no pasa; la de éste sí.
    expect(page.get_by_role("link", name=re.compile("copiar ABC123D y abrir REPUVE", re.I))).to_be_visible()
    _foto(page, "05_robo")
    leido = {"text": "REPUVE PLACA: XYZ-789-Q Sin reporte de robo", "found_modal": True, "confidence": "high", "notes": ""}
    archivo = {"name": "repuve.jpg", "mimeType": "image/jpeg", "buffer": _hoja()}
    stack["doble"].ia = leido
    page.locator("input[type=file]").set_input_files(archivo)
    expect(page.get_by_text("La captura es de XYZ789Q, no de este auto")).to_be_visible(timeout=20_000)
    stack["doble"].ia = {**leido, "text": "REPUVE PLACA: ABC-123-D Sin reporte de robo. Situación legal: Regular"}
    _boton(page, "intentar de nuevo").click()
    page.locator("input[type=file]").set_input_files(archivo)
    expect(page.get_by_text("Sin reporte de robo en REPUVE")).to_be_visible(timeout=20_000)
    expect(page.get_by_text("Comprobado.")).to_be_visible()
    stack["doble"].ia = None
    _boton(page, "^seguir$").click()

    # El NIV: sin cámara se escribe; con los dos, los compara la página.
    expect(page.get_by_role("heading", level=1)).to_contain_text("¿El NIV del auto es igual")
    _foto(page, "06_niv")
    for cual in ("en los papeles", "en el auto"):
        _boton(page, f"escanear el niv: {cual}").click()
        page.get_by_label(re.compile("NIV")).last.fill(NIV)
        _boton(page, "está bien, guardar").click()
    expect(page.get_by_text("El NIV del auto es el de los papeles")).to_be_visible()
    _boton(page, "^seguir$").click()

    # La factura: de la foto sale el QR; el SAT contesta en el reporte.
    _boton(page, "escanear el qr de la factura").click()
    page.get_by_label("Foto de la factura").set_input_files({**archivo, "name": "factura.jpg"})
    expect(page.get_by_text("estos son los datos exactos")).to_be_visible(timeout=20_000)
    _boton(page, "guardar y seguir").click()
    _foto(page, "07_factura")
    _con_mercado_pago(page, stack)
    _boton(page, "que lo haga verificarro").click()
    page.get_by_label(re.compile("tu correo", re.I)).fill("comprador@example.com")
    _foto(page, "08_pago", entera=False)
    _boton(page, "pagar \\$49").click()
    expect(page.get_by_text("Vigente: el SAT la tiene con estos mismos datos")).to_be_visible(timeout=40_000)
    expect(page.get_by_text("De la captura que subiste")).to_be_visible()
    expect(page.get_by_text("Honda Civic 2018").first).to_be_visible()
    _foto(page, "09_reporte")

    # Lo que contestó el SAT pasa al semáforo, y al recargar sigue ahí.
    page.get_by_role("link", name="Honda Civic 2018").click()
    page.wait_for_url("**/auto/*")
    page.reload()
    expect(page.get_by_role("img", name="3 de 4 esenciales")).to_be_visible()
    expect(page.get_by_role("link", name="Abrir mi reporte")).to_be_visible()
    _boton(page, "comparar quién vende").click()
    for _ in range(9):  # los que faltan, todos con «sí»
        page.get_by_role("button", name="Sí", exact=True).click()
    # La prisa del anuncio deja de contar porque ya confirmó que no le pidieron dinero antes.
    expect(page.get_by_role("heading", name="Sin alertas en lo que revisaste")).to_be_visible()
    assert page.evaluate("scrollY") == 0
    page.get_by_text("Lo que está bien (12)").click()
    _foto(page, "10_verde")


def test_no_y_no_pude_ver(stack: dict, celular: Page) -> None:
    page = celular
    page.goto(stack["front"])
    _boton(page, "estoy frente al auto").click()
    expect(page.get_by_role("heading", level=1)).to_contain_text("reporte de robo")
    _boton(page, "no pude ver").click()
    page.get_by_role("button", name="No", exact=True).click()
    expect(page.get_by_text("esos papeles son de otro auto")).to_be_visible()
    _foto(page, "12_no")
    _boton(page, "^seguir$").click()
    page.get_by_role("link", name="Ver cómo va").click()
    expect(page.get_by_role("heading", name="No pagues todavía")).to_be_visible()
    expect(page.get_by_text("No lo pudiste ver")).to_be_visible()
    _foto(page, "13_rojo")
    # La segunda vez pregunta de cuál auto es; «es otro» no toca el primero.
    page.goto(stack["front"])
    _foto(page, "14_inicio_con_auto", entera=False)
    _boton(page, "la placa").click()
    page.get_by_label("Escribe la placa").fill("XYZ789Q")
    _boton(page, "^seguir$").click()
    expect(page.get_by_text("¿De cuál auto es?")).to_be_visible()
    _boton(page, "es otro auto").click()
    expect(page.get_by_role("heading", name="Placa XYZ789Q")).to_be_visible()
    page.goto(f"{stack['front']}/autos")
    expect(page.locator(".lista-autos li")).to_have_count(2)
    _foto(page, "15_mis_autos")


def _colores(page: Page, puntos: list[tuple[float, float]]) -> list[tuple[int, int, int]]:
    """El color de la pantalla en cada punto (de 0 a 1) del primer carro."""
    foto = Image.open(io.BytesIO(page.locator(".carro canvas").first.screenshot())).convert("RGB")
    return [foto.getpixel((int(foto.width * x), int(foto.height * y))) for x, y in puntos]


def test_el_carro_se_pinta_gira_y_lleva_a_la_pieza(stack: dict, celular: Page) -> None:
    page = celular
    page.add_init_script("localStorage.getItem('verificarro_autos_v1') || localStorage.setItem('verificarro_autos_v1', "
                         """JSON.stringify({v: 1, autos: [{id: '1', creado: 1, tocado: 1, placa: 'ABC123D', respuestas: {factura: 'si'}}]}))""")
    page.goto(stack["front"] + "/auto/1")
    lienzo = page.locator(".carro canvas")
    expect(lienzo).to_be_visible()
    page.wait_for_timeout(1500)
    techo, cofre = (0.62, 0.17), (0.25, 0.47)
    [de_techo], [de_cofre] = _colores(page, [techo]), _colores(page, [cofre])
    assert min(de_techo) > 185, f"el techo ya se revisó y va en crema: {de_techo}"
    assert max(de_cofre) < 215, f"el cofre falta y va sin pintar: {de_cofre}"

    # Un toque en el cofre abre su pregunta; con «no» queda de otro color.
    caja = lienzo.bounding_box()
    page.touchscreen.tap(caja["x"] + caja["width"] * cofre[0], caja["y"] + caja["height"] * cofre[1])
    expect(page.get_by_role("heading", level=1)).to_contain_text("¿Arranca en frío")
    page.get_by_role("button", name="No", exact=True).click()
    page.get_by_role("link", name="Ver cómo va").click()
    page.wait_for_timeout(2500)
    [r, g, b] = _colores(page, [cofre])[0]
    assert r > 200 and b < 110 and r - g > 60, f"el cofre salió mal y va de otro color: {(r, g, b)}"

    # De lado a lado se gira y no cambia de pantalla.
    antes = lienzo.screenshot()
    page.mouse.move(caja["x"] + 300, caja["y"] + 100)
    page.mouse.down()
    page.mouse.move(caja["x"] + 120, caja["y"] + 100, steps=6)
    page.mouse.up()
    page.wait_for_timeout(300)
    assert lienzo.screenshot() != antes
    assert page.url.endswith("/auto/1")


def test_sin_3d_se_ve_una_imagen_y_todo_funciona(stack: dict, celular: Page) -> None:
    page = celular
    page.add_init_script("delete window.WebGL2RenderingContext")
    page.goto(stack["front"])
    expect(page.locator(".portada .carro img")).to_be_visible()
    _boton(page, "estoy frente al auto").click()
    page.get_by_role("button", name="Sí", exact=True).click()
    expect(page.get_by_role("heading", level=1)).to_contain_text("NIV")


def test_sin_senal_frente_al_auto_la_guia_abre(stack: dict, celular: Page) -> None:
    page = celular
    page.goto(stack["front"])
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(500)
    page.context.set_offline(True)
    _boton(page, "estoy frente al auto").click()
    expect(page.get_by_role("heading", level=1)).to_contain_text("reporte de robo")


RUTAS = ["/", "/anuncio", "/autos", "/guia", "/cuenta", f"/auto/{ID}", f"/auto/{ID}/anuncio", "/precios",
         *(f"/auto/{ID}/revisar?paso={p}" for p in PASOS)]


@pytest.mark.parametrize("ruta", RUTAS)
def test_todos_los_botones_de(stack: dict, celular: Page, ruta: str) -> None:
    """Toca cada botón y liga, cada uno desde la pantalla recién abierta: ninguno truena ni deja la pantalla vacía."""
    page = celular
    page.set_viewport_size({"width": 360, "height": 740})
    page.add_init_script("delete window.WebGL2RenderingContext")  # el carro en 3D tiene su prueba; dibujarlo sin tarjeta es lento
    page.add_init_script(f"localStorage.setItem('verificarro_autos_v1', {json.dumps(json.dumps(COPIA))})")
    page.goto(stack["front"] + ruta)
    page.wait_for_load_state("networkidle")
    _sin_desborde(page)
    _nada_tapado(page)
    if "revisar" not in ruta:
        _foto(page, "todo_" + (re.sub(r"\W+", "_", ruta.replace(ID, "id")).strip("_") or "inicio"))
    tocables = "main :is(button, a, summary):visible"
    chicos = page.locator(tocables).evaluate_all(
        "els => els.filter(e => e.getBoundingClientRect().height < 40 && !e.closest('p, footer')).map(e => e.innerText)")
    assert chicos == [], "difíciles de atinar con el pulgar"
    for n in range(page.locator(tocables).count()):
        page.goto(stack["front"] + ruta)
        cosa = page.locator(tocables).nth(n)
        nombre = cosa.inner_text()
        if cosa.is_disabled() or (cosa.get_attribute("href") or "").startswith(("http", "mailto")):
            continue
        cosa.click()
        expect(page.locator("main"), nombre).not_to_be_empty()
        _sin_desborde(page)
