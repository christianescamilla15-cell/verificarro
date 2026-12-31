"""Stack local del E2E: base SQLite migrada y sembrada, API FastAPI, front de `vite preview` y un navegador.

Requisitos: el front construido (`cd frontend && npm ci && npm run build`), las dependencias del backend y
Chromium de Playwright (`python -m playwright install chromium`). Correr desde la raíz:

    pytest e2e -q

Nada sale de la máquina: la API no tiene llaves reales y sus servicios externos apuntan a un doble local.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import Browser, Playwright, sync_playwright

RAIZ = Path(__file__).resolve().parents[1]
E2E = Path(__file__).resolve().parent
EVIDENCIA = E2E / "evidencia"
sys.path.insert(0, str(E2E))

from doble_externos import Doble  # noqa: E402


def _puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _esperar(url: str, contiene: str, proceso: subprocess.Popen, segundos: int = 60) -> None:
    """Espera a que `url` responda con `contiene` (sin sleeps fijos de prueba: sondea y corta si el proceso muere)."""
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        if proceso.poll() is not None:
            raise RuntimeError(f"{proceso.args} terminó con {proceso.returncode} antes de responder en {url}")
        try:
            if contiene in httpx.get(url, timeout=2).text:
                return
        except httpx.HTTPError:
            pass  # todavía no levanta: se vuelve a preguntar
        time.sleep(0.3)
    raise RuntimeError(f"{url} no respondió en {segundos} s")


@pytest.fixture(scope="session")
def stack(tmp_path_factory) -> Iterator[dict]:
    dist = RAIZ / "frontend" / "dist" / "index.html"
    if not dist.exists():
        raise pytest.UsageError("Falta el front construido: cd frontend && npm ci && npm run build")
    EVIDENCIA.mkdir(exist_ok=True)
    tmp = tmp_path_factory.mktemp("e2e")
    base_url = f"sqlite+aiosqlite:///{tmp / 'e2e.db'}"
    estado_ruta = tmp / "estado.json"

    with Doble() as doble:
        env = {
            **os.environ,
            "ENV": "development",
            "DATABASE_URL": base_url,
            "JWT_SECRET": "e2e-solo-local-" + "x" * 40,
            "FERNET_KEY": "",
            "ANTHROPIC_API_KEY": "e2e-sin-llave-real",
            "ANTHROPIC_BASE_URL": doble.url,
            "REPUVE_SCRAPER_URL": doble.url,
            "REPUVE_SCRAPER_TOKEN": "e2e",
            # Vacía: con cualquier valor, la conciliación preguntaría por el pago pendiente a la API real de MP.
            "MP_ACCESS_TOKEN": "",
            "MP_WEBHOOK_SECRET": "",
            "SMTP_HOST": "",
            "SENTRY_DSN": "",
            "PLAYWRIGHT_AUTO_INSTALL": "false",
        }
        subprocess.run([sys.executable, str(E2E / "sembrar.py"), "--estado", str(estado_ruta)],
                       cwd=RAIZ, env=env, check=True)
        estado = json.loads(estado_ruta.read_text(encoding="utf-8"))

        puerto_api, puerto_front = _puerto_libre(), _puerto_libre()
        api = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(puerto_api)],
            cwd=RAIZ / "backend", env=env, stdout=subprocess.DEVNULL, stderr=(tmp / "api.log").open("w"),
        )
        front = subprocess.Popen(
            # Sin npx: al terminarlo quedaba vivo su hijo `vite preview` después de las pruebas.
            ["node", "node_modules/vite/bin/vite.js", "preview", "--host", "127.0.0.1", "--port", str(puerto_front), "--strictPort"],
            cwd=RAIZ / "frontend", env={**os.environ, "VITE_PROXY_API": f"http://127.0.0.1:{puerto_api}"},
            stdout=subprocess.DEVNULL, stderr=(tmp / "front.log").open("w"),
        )
        try:
            _esperar(f"http://127.0.0.1:{puerto_api}/health", '"status":"ok"', api)
            front_url = f"http://127.0.0.1:{puerto_front}"
            _esperar(front_url, "<div id=\"root\">", front)
            # La API responde a través del proxy del front (lo que usará el navegador).
            _esperar(f"{front_url}/api/config", "{", front)
            yield {"front": front_url, "estado": estado, "doble": doble, "logs": tmp, "env": env}
        finally:
            for proceso in (front, api):
                proceso.terminate()
                try:
                    proceso.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proceso.kill()


@pytest.fixture(scope="session")
def motor() -> Iterator[Playwright]:
    """Uno solo por corrida: Playwright no admite dos a la vez en el mismo proceso."""
    with sync_playwright() as p:
        yield p


@pytest.fixture(scope="session")
def navegador(motor: Playwright) -> Iterator[Browser]:
    # Sin tarjeta de video, Chromium dibuja el carro en 3D por programa sólo si se le permite.
    browser = motor.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
    yield browser
    browser.close()
