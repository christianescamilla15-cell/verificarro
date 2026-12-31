"""Escenarios dorados por rol (e2e/matriz.json) en modo lectura contra el stack local.

Cada escenario abre su propio contexto de navegador con la sesión de su rol, navega a la pantalla, espera a
que el dato aparezca (selectores por texto y rol, sin esperas fijas), compara con el valor del oráculo y deja
captura en e2e/evidencia/<id>.png y el resultado en e2e/evidencia/resultado.json.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

E2E = Path(__file__).resolve().parent
MATRIZ = json.loads((E2E / "matriz.json").read_text(encoding="utf-8"))
EVIDENCIA = E2E / "evidencia"
RESULTADOS: dict[str, dict] = {}


def _preparar_rol(page: Page, rol: str, ruta: str, estado: dict) -> None:
    """Deja en localStorage lo que el front guardaría para ese rol antes de cargar la primera página."""
    claves: dict[str, str] = {}
    if rol in estado["sesiones"]:
        claves["verificarro_jwt"] = estado["sesiones"][rol]
    if rol == "comprador_tras_pago":
        ref = ruta.split("external_reference=")[1]
        claves[f"verificarro_polling_{ref}"] = estado["sondeo"][ref]
    if claves:
        page.add_init_script(
            "for (const [k, v] of Object.entries(" + json.dumps(claves) + ")) localStorage.setItem(k, v);"
        )


def _filas_del_tablero(page: Page) -> Counter:
    filas = page.locator(".report-row")
    expect(filas.first).to_be_visible()
    observadas = []
    for i in range(filas.count()):
        fila = filas.nth(i)
        placa = fila.locator(".report-row-meta strong").inner_text().strip()
        puntaje = fila.locator(".report-row-score")
        color = next(c for c in fila.get_attribute("class").split() if c.startswith("es-"))
        riesgo = {"es-verde": "green", "es-amarillo": "yellow", "es-rojo": "red"}[color]
        observadas.append((placa, puntaje.inner_text().strip(), riesgo))
    return Counter(observadas)


def _verificar(page: Page, esperado: dict) -> dict:
    observado: dict = {}
    if "url_final" in esperado:
        page.wait_for_url(f"**{esperado['url_final']}")
        observado["url_final"] = page.url
    if "titulo" in esperado:
        titulo = page.get_by_role("heading", level=1)
        expect(titulo).to_contain_text(esperado["titulo"])
        observado["titulo"] = titulo.inner_text()
    for texto in esperado.get("textos", []):
        expect(page.get_by_text(texto, exact=False).first).to_be_visible()
    for precio in esperado.get("precios", []):
        expect(page.locator(".amount", has_text=precio).first).to_be_visible()
    for etiqueta, valor in esperado.get("tarjetas", {}).items():
        tarjeta = page.locator(".stat-card").filter(has=page.locator(".stat-label", has_text=etiqueta))
        expect(tarjeta.locator(".stat-value")).to_have_text(valor)
        observado.setdefault("tarjetas", {})[etiqueta] = tarjeta.locator(".stat-value").inner_text()
    if "puntaje" in esperado:
        expect(page.locator(".score-chip .score-num")).to_have_text(esperado["puntaje"])
        expect(page.locator(".score-chip .risk-label")).to_have_text(esperado["riesgo"])
        observado["puntaje"] = page.locator(".score-chip .score-num").inner_text()
    if "filas" in esperado:
        filas = _filas_del_tablero(page)
        observado["filas"] = sorted(filas.elements())
        # Comparador multiconjunto: mismas filas con su multiplicidad, en cualquier orden.
        assert filas == Counter(tuple(f) for f in esperado["filas"])
    for ausente in esperado.get("ausentes", []):
        # Se evalúa después de que la pantalla ya mostró sus datos (los pasos de arriba esperan a la red).
        page.wait_for_load_state("networkidle")
        expect(page.get_by_text(ausente, exact=False)).to_have_count(0)
    return observado


@pytest.mark.parametrize("escenario", MATRIZ["escenarios"], ids=[e["id"] for e in MATRIZ["escenarios"]])
def test_escenario_dorado(stack, navegador, escenario: dict) -> None:
    contexto = navegador.new_context(locale="es-MX", viewport={"width": 1280, "height": 900})
    page = contexto.new_page()
    resultado = {k: escenario[k] for k in ("rol", "pantalla", "funcion", "ruta")}
    try:
        _preparar_rol(page, escenario["rol"], escenario["ruta"], stack["estado"])
        page.goto(stack["front"] + escenario["ruta"])
        resultado["observado"] = _verificar(page, escenario["esperado"])
        resultado["ok"] = True
    except Exception as exc:
        resultado.update(ok=False, error=str(exc)[:500])
        raise
    finally:
        page.screenshot(path=str(EVIDENCIA / f"{escenario['id']}.png"), full_page=True)
        resultado["evidencia"] = f"e2e/evidencia/{escenario['id']}.png"
        RESULTADOS[escenario["id"]] = resultado
        contexto.close()


def test_lectura_no_llamo_a_servicios_externos(stack) -> None:
    """Modo lectura: ningún escenario disparó Claude ni REPUVE (el doble no recibió llamadas)."""
    assert len(RESULTADOS) == len(MATRIZ["escenarios"]), "corre la matriz completa antes de esta comprobación"
    assert stack["doble"].llamadas == []
    (EVIDENCIA / "resultado.json").write_text(
        json.dumps({"modo": MATRIZ["modo"], "escenarios": RESULTADOS, "llamadas_externas": stack["doble"].llamadas},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    assert all(r["ok"] for r in RESULTADOS.values())
