"""Configuración por ambiente (local · preview · producción): adónde apunta la API, CORS, Sentry y el correo.

`scripts/ambientes.py` lee las fuentes reales (render.yaml, frontend/vercel.json, env.example, el proxy de
Vite y los valores por omisión de Settings) y falla si un destino de desarrollo llega a producción o uno de
producción a local. El CI lo corre y además lo prueba aquí, con controles negativos que demuestran que
detecta cada cruce.
"""

from __future__ import annotations

import copy
import importlib.util
import re
from pathlib import Path

import pytest

_RUTA = Path(__file__).resolve().parents[1] / "scripts" / "ambientes.py"
_spec = importlib.util.spec_from_file_location("ambientes", _RUTA)
ambientes = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ambientes)


@pytest.fixture(scope="module")
def inventario() -> dict:
    return ambientes.inventario()


def test_lista_los_tres_ambientes_con_api_cors_sentry_y_correo(inventario) -> None:
    assert set(inventario) == {"local", "preview", "produccion"}
    for ambiente in ("local", "produccion"):
        assert {"api (front)", "cors", "sentry", "correo (SMTP)", "enlace del correo"} <= set(inventario[ambiente])
    assert inventario["produccion"]["ENV"] == "production"
    assert "http://localhost:3009" in inventario["local"]["api (front)"].split()
    api = re.search(r"https://[^\s)',]+", inventario["produccion"]["api (front)"])
    assert api and api.group(0) == "https://verificarro-api.onrender.com"


def test_el_repo_no_tiene_cruces_entre_ambientes(inventario) -> None:
    assert ambientes.cruces(inventario) == []


def test_el_preview_no_puede_hablar_con_la_api_de_produccion(inventario) -> None:
    """La CSP de Vercel (compartida por preview y producción) sólo admite la API de producción y el CORS de
    producción no admite orígenes de preview: un preview no puede crear pagos reales."""
    origenes = inventario["produccion"]["cors"].split(",")
    assert all("*" not in o and "-git-" not in o for o in origenes)


@pytest.mark.parametrize(
    ("ambiente", "campo", "valor", "esperado"),
    [
        ("produccion", "cors", "https://verificarro.mx,http://localhost:5173", "valor de desarrollo «localhost»"),
        ("produccion", "base de datos", "sqlite+aiosqlite:///./verificarro.db", "valor de desarrollo «sqlite»"),
        ("produccion", "mercado pago", "TEST-1234", "valor de desarrollo «TEST-»"),
        ("produccion", "enlace del correo", "http://verificarro.mx/auth/verify", "URL sin TLS"),
        ("produccion", "enlace del correo", "https://otro-front.example/auth/verify", "que el CORS no admite"),
        ("produccion", "cors", "https://*.vercel.app", "comodín"),
        ("local", "api (front)", "https://verificarro-api.onrender.com", "destino de producción «onrender.com»"),
        ("local", "correo (SMTP)", "smtp.sendgrid.net", "destino de producción «sendgrid»"),
        ("local", "base de datos", "postgresql://u@dpg-x.oregon-postgres.render.com/db", "«render.com»"),
    ],
)
def test_control_negativo_cada_cruce_se_detecta(inventario, ambiente, campo, valor, esperado) -> None:
    alterado = copy.deepcopy(inventario)
    alterado[ambiente][campo] = valor
    problemas = ambientes.cruces(alterado)
    assert any(esperado in p and campo in p for p in problemas), problemas


def test_el_script_sale_con_cero_y_reporta_lo_que_reviso(capsys) -> None:
    assert ambientes.main() == 0
    salida = capsys.readouterr().out
    assert "[produccion]" in salida and "0 cruces" in salida
