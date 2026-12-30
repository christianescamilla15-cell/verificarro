"""Adónde apunta cada ambiente: lo lista y falla si un valor de desarrollo llega a producción o al revés.

Uso (desde backend/):  python scripts/ambientes.py      → tabla por ambiente; sale con 1 si hay cruces.

Lee las fuentes REALES del repo, no una copia:
- producción (API): `render.yaml` (Blueprint de Render, ENV=production).
- producción y preview (front): `frontend/vercel.json` (la CSP de Vercel aplica a los dos; `connect-src` es la
  única API a la que el navegador puede hablar).
- local: valores por omisión de `app/config.Settings`, `backend/env.example`, `frontend/env.example` y el
  proxy de `frontend/vite.config.js`.

Lo que vive sólo en los paneles (secretos con `sync: false`, `VITE_API_BASE` de Vercel) se reporta como
«panel» y no se inventa. Al arrancar, `Settings` aplica las mismas fronteras (app/config.py).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

import yaml

BACKEND = Path(__file__).resolve().parents[1]
RAIZ = BACKEND.parent
sys.path.insert(0, str(BACKEND))

# Destinos que identifican a cada lado. Los de desarrollo no pueden aparecer en producción y viceversa.
MARCAS_DESARROLLO = ("localhost", "127.0.0.1", "0.0.0.0", "sqlite", "TEST-")
MARCAS_PRODUCCION = ("verificarro.mx", "onrender.com", "render.com", "vercel.app", "sendgrid", "ingest.sentry.io")
PANEL = "panel"  # valor que se carga a mano en Render/Vercel (no está en el repo)


def _env_render(render: dict) -> dict[str, str]:
    servicio = next(s for s in render["services"] if s["name"] == "verificarro-api")
    valores: dict[str, str] = {}
    for var in servicio["envVars"]:
        if "value" in var:
            valores[var["key"]] = str(var["value"])
        elif var.get("fromDatabase"):
            valores[var["key"]] = f"postgres de Render ({var['fromDatabase']['name']})"
        else:
            valores[var["key"]] = PANEL
    return valores


def _csp_connect_src(vercel: dict) -> list[str]:
    for regla in vercel.get("headers", []):
        for h in regla.get("headers", []):
            if h["key"] == "Content-Security-Policy":
                directiva = next(d for d in h["value"].split(";") if d.strip().startswith("connect-src"))
                return directiva.split()[1:]
    return []


def _env_example(ruta: Path) -> dict[str, str]:
    valores = {}
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if linea and not linea.startswith("#") and "=" in linea:
            clave, _, valor = linea.partition("=")
            valores[clave.strip()] = valor.strip()
    return valores


def _host(url: str) -> str:
    return urlparse(url).hostname or ""


def inventario() -> dict[str, dict[str, str]]:
    from app.config import Settings

    render = yaml.safe_load((RAIZ / "render.yaml").read_text(encoding="utf-8"))
    vercel = json.loads((RAIZ / "frontend" / "vercel.json").read_text(encoding="utf-8"))
    prod = _env_render(render)
    api_csp = [o for o in _csp_connect_src(vercel) if o.startswith("https://") and "sentry" not in o
               and "vercel" not in o]
    sentry_csp = [o for o in _csp_connect_src(vercel) if "sentry" in o]

    defectos = Settings(_env_file=None, ENV="development")
    local_back = _env_example(BACKEND / "env.example")
    local_front = _env_example(RAIZ / "frontend" / "env.example")
    proxy = re.search(r"VITE_PROXY_API \|\| '([^']+)'", (RAIZ / "frontend" / "vite.config.js").read_text(encoding="utf-8"))

    return {
        "local": {
            "ENV": local_back.get("ENV", defectos.env),
            "api (front)": f"proxy de Vite → {proxy.group(1) if proxy else '?'} (VITE_API_BASE={local_front.get('VITE_API_BASE', '')!r})",
            "cors": local_back.get("CORS_ORIGINS", defectos.cors_origins),
            "enlace del correo": local_back.get("MAGIC_LINK_BASE_URL", defectos.magic_link_base_url),
            "regreso de Mercado Pago": local_back.get("MP_SUCCESS_URL", defectos.mp_success_url),
            "base de datos": local_back.get("DATABASE_URL", defectos.database_url),
            "correo (SMTP)": local_back.get("SMTP_HOST") or "sin SMTP: el enlace se imprime en la consola",
            "sentry": defectos.sentry_dsn or "apagado (SENTRY_DSN vacío)",
            "mercado pago": local_back.get("MP_ACCESS_TOKEN", ""),
        },
        "preview": {
            "ENV": "(sólo front: Vercel preview; no hay API de preview en render.yaml)",
            "api (front)": "CSP de vercel.json → " + ", ".join(api_csp),
            "cors": "el de producción: " + prod.get("CORS_ORIGINS", ""),
            "enlace del correo": "no aplica (sin API propia)",
            "sentry": "CSP admite " + ", ".join(sentry_csp),
        },
        "produccion": {
            "ENV": prod.get("ENV", ""),
            "api (front)": "CSP de vercel.json → " + ", ".join(api_csp),
            "cors": prod.get("CORS_ORIGINS", ""),
            "enlace del correo": prod.get("MAGIC_LINK_BASE_URL", ""),
            "regreso de Mercado Pago": prod.get("MP_SUCCESS_URL", ""),
            "base de datos": prod.get("DATABASE_URL", ""),
            "correo (SMTP)": f"{prod.get('SMTP_HOST', '')} · remitente {prod.get('SMTP_FROM_EMAIL', '')}",
            "sentry": prod.get("SENTRY_DSN", "no declarado en render.yaml (se carga en el panel si existe)"),
            "mercado pago": prod.get("MP_ACCESS_TOKEN", ""),
        },
    }


def cruces(inv: dict[str, dict[str, str]]) -> list[str]:
    """Valores de desarrollo en producción, de producción en local, y orígenes que el CORS no admite."""
    problemas: list[str] = []
    for campo, valor in inv["produccion"].items():
        for marca in MARCAS_DESARROLLO:
            if marca in valor:
                problemas.append(f"produccion · {campo}: valor de desarrollo «{marca}» en {valor!r}")
        if "http://" in valor:
            problemas.append(f"produccion · {campo}: URL sin TLS en {valor!r}")
    for campo, valor in inv["local"].items():
        for marca in MARCAS_PRODUCCION:
            if marca in valor:
                problemas.append(f"local · {campo}: destino de producción «{marca}» en {valor!r}")

    if "*" in inv["produccion"]["cors"]:
        problemas.append("produccion · cors: comodín (abriría la API de producción a cualquier preview)")
    if inv["produccion"].get("ENV") != "production":
        problemas.append(f"produccion · ENV={inv['produccion'].get('ENV')!r}: Settings no aplicaría sus candados")
    origenes = {o.strip() for o in inv["produccion"]["cors"].split(",") if o.strip()}
    for campo in ("enlace del correo", "regreso de Mercado Pago"):
        url = inv["produccion"][campo]
        origen = f"{urlparse(url).scheme}://{_host(url)}"
        if origen not in origenes:
            problemas.append(f"produccion · {campo} cae en {origen}, que el CORS no admite: la página no podría "
                             "llamar a la API")
    return problemas


def main() -> int:
    inv = inventario()
    for ambiente, campos in inv.items():
        print(f"\n[{ambiente}]")
        for campo, valor in campos.items():
            print(f"  {campo:<26} {valor}")
    problemas = cruces(inv)
    print()
    if problemas:
        for p in problemas:
            print(f"CRUCE: {p}")
        return 1
    print(f"ambientes: {sum(len(c) for c in inv.values())} valores revisados en {len(inv)} ambientes · 0 cruces")
    return 0


if __name__ == "__main__":
    sys.exit(main())
