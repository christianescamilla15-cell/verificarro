"""Regresión de la actualización del SDK de Anthropic (24-nov): con la versión de API `2026-10-21`, una
petición a Messages que manda `temperature`, `top_p` o `top_k` responde 400 en todos los modelos, aunque el
valor sea el de omisión. Un 400 aquí apaga en silencio el OCR de placas/VIN, la clasificación de imágenes, la
lectura de capturas de REPUVE, el captcha y el análisis de fotos (todos degradan sin error visible).

Dos pruebas complementarias:
- Dinámica: cada función que llama a Claude corre contra un DOBLE HTTP (transporte simulado dentro del SDK
  real): se revisa el JSON que de verdad saldría a la red y el encabezado `anthropic-version`. Ninguna
  llamada real, ninguna llave.
- Estática: ningún archivo de la app menciona esos parámetros (cubre también los sitios de llamada que se
  agreguen después y los que los pasarían por `extra_body`).
"""

from __future__ import annotations

import ast
import base64
import json
from pathlib import Path

import anthropic
import httpx2
import pytest

from app.analyzers import photo_analyzer
from app.config import get_settings
from app.scrapers import repuve
from app.services import plate_ocr, repuve_screenshot_ocr, smart_scanner, vin_ocr

APP = Path(__file__).resolve().parents[1] / "app"
_PROHIBIDOS = ("temperature", "top_p", "top_k")
_VERSION = "2026-10-21"
_IMAGEN = base64.b64encode(b"\xff\xd8\xff" + b"0" * 200).decode()


@pytest.fixture
def peticiones(monkeypatch) -> list[httpx2.Request]:
    """Sustituye el transporte HTTP del cliente real de Anthropic por un doble que guarda cada petición."""
    capturadas: list[httpx2.Request] = []

    def responder(request: httpx2.Request) -> httpx2.Response:
        capturadas.append(request)
        texto = json.dumps({"plate": "HSA001A", "vin": "", "type": "plate", "value": "HSA001A",
                            "confidence": "high", "notes": "", "findings": []})
        return httpx2.Response(200, json={
            "id": "msg_doble", "type": "message", "role": "assistant", "model": "doble",
            "content": [{"type": "text", "text": texto}], "stop_reason": "end_turn",
            "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
        })

    real = anthropic.AsyncAnthropic

    def cliente(*args, **kwargs):
        kwargs["http_client"] = httpx2.AsyncClient(transport=httpx2.MockTransport(responder))
        return real(*args, **kwargs)

    monkeypatch.setattr(anthropic, "AsyncAnthropic", cliente)
    # Las funciones se apagan sin llave: una ficticia (nunca sale de la máquina: el transporte es el doble).
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "sin-llave-real")
    monkeypatch.setattr("app.services.photo_fetcher._check_url_safe", lambda url: (True, ""))
    return capturadas


_LLAMADAS = {
    "ocr de placa": lambda: plate_ocr.scan_plate_from_image(_IMAGEN, "image/jpeg"),
    "ocr de vin": lambda: vin_ocr.scan_vin_from_image(_IMAGEN, "image/jpeg"),
    "escáner inteligente": lambda: smart_scanner.smart_scan(_IMAGEN, "image/jpeg"),
    "preclasificación": lambda: smart_scanner.precheck_image(_IMAGEN, "image/jpeg"),
    "captura de repuve (imagen)": lambda: repuve_screenshot_ocr.scan_repuve_screenshot(_IMAGEN, "image/png"),
    "captura de repuve (pdf)": lambda: repuve_screenshot_ocr.scan_repuve_screenshot(_IMAGEN, "application/pdf"),
    "captcha de repuve": lambda: repuve._read_captcha_with_claude(b"\x89PNG" + b"0" * 64),
    "fotos del anuncio": lambda: photo_analyzer.analyze_photos(["https://http2.mlstatic.com/D_foto-1.jpg"]),
}


def _prohibidos_en(peticion: httpx2.Request) -> list[str]:
    cuerpo = json.loads(peticion.content)
    return [p for p in _PROHIBIDOS if p in cuerpo]


@pytest.mark.asyncio
@pytest.mark.parametrize("nombre", list(_LLAMADAS))
async def test_ninguna_llamada_a_claude_manda_parametros_de_muestreo(peticiones, nombre: str) -> None:
    await _LLAMADAS[nombre]()
    assert peticiones, f"{nombre}: no salió ninguna petición (el doble no se usó)"
    for peticion in peticiones:
        cuerpo = json.loads(peticion.content)
        assert peticion.url.path == "/v1/messages"
        assert peticion.headers["anthropic-version"] == _VERSION
        assert _prohibidos_en(peticion) == [], f"{nombre} manda {sorted(cuerpo)}"
        assert cuerpo["model"] and cuerpo["max_tokens"] > 0


@pytest.mark.asyncio
async def test_control_el_doble_ve_un_parametro_colado_por_extra_body(peticiones) -> None:
    """Control negativo: si alguien lo manda por `extra_body`, el SDK lo pone en el JSON y la revisión lo ve."""
    cliente = anthropic.AsyncAnthropic(api_key="sin-llave-real")
    await cliente.messages.create(
        model="claude-sonnet-4-6", max_tokens=16, messages=[{"role": "user", "content": "hola"}],
        extra_body={"temperature": 0.2},
    )
    assert _prohibidos_en(peticiones[-1]) == ["temperature"]


def test_ningun_archivo_de_la_app_menciona_parametros_de_muestreo() -> None:
    archivos = sorted(APP.rglob("*.py"))
    sitios_de_llamada = 0
    hallazgos: list[str] = []
    for archivo in archivos:
        arbol = ast.parse(archivo.read_text(encoding="utf-8"))
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Attribute) and nodo.func.attr == "create":
                if isinstance(nodo.func.value, ast.Attribute) and nodo.func.value.attr == "messages":
                    sitios_de_llamada += 1
            nombre = (
                nodo.arg if isinstance(nodo, ast.keyword)
                else nodo.value if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str)
                else None
            )
            if nombre in _PROHIBIDOS:
                hallazgos.append(f"{archivo.relative_to(APP)}:{getattr(nodo, 'lineno', '?')} {nombre}")
    assert sitios_de_llamada >= 7, "la búsqueda no encontró las llamadas a messages.create: revisa la prueba"
    assert hallazgos == []
