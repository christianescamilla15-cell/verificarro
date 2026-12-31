"""Pytest fixtures globales del backend.

## Rate limiter (MOD-004)

Por default, deshabilitamos el `slowapi.Limiter` en tests. Razón:
TestClient siempre hace requests desde la IP `testclient` así que
todos los tests del proyecto comparten el mismo bucket — los que
hacen 6+ requests al mismo endpoint en ráfaga (`test_request_link_*`,
`test_verify_*`) hitean el límite y devuelven 429 en lugar del
status real esperado.

Para los tests específicos que VALIDAN el rate limiter, usar el
fixture `enable_rate_limit` que vuelve a activarlo solo durante esa
prueba.
"""

from __future__ import annotations

import os

# Las pruebas que levantan la app (TestClient como context manager) corren
# el lifespan, que dispara `playwright install chromium` si no encuentra el
# navegador. En CI eso descargaba ~150 MB y dejaba Chromium en el HOME del
# runner, lo que cambiaba el resultado de test_playwright_bootstrap.py
# (CI rojo desde mayo de 2026). Las pruebas no tocan la red: el auto-install
# se prueba con mocks en test_playwright_bootstrap.py.
os.environ["PLAYWRIGHT_AUTO_INSTALL"] = "false"

import pytest  # noqa: E402

from app.rate_limit import limiter  # noqa: E402


@pytest.fixture(autouse=True)
def _disable_rate_limit_by_default():
    """Auto-fixture: deshabilita el limiter para cada test."""
    original = limiter.enabled
    limiter.enabled = False
    try:
        yield
    finally:
        limiter.enabled = original


@pytest.fixture
def enable_rate_limit():
    """Re-habilita el limiter solo dentro del test que lo solicite.

    Uso:

        def test_rate_limit_works(client, enable_rate_limit):
            for _ in range(6):
                res = client.post("/api/auth/request-link", ...)
            assert res.status_code == 429
    """
    limiter.reset()
    limiter.enabled = True
    try:
        yield
    finally:
        limiter.enabled = False
        limiter.reset()


CLAVE_OPERADOR = "clave-de-operador-solo-para-pruebas"


@pytest.fixture
def clave_operador(monkeypatch) -> dict[str, str]:
    """Abre `POST /api/analyze` como en soporte: pone la clave en la configuración y devuelve el encabezado."""
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "operator_key", CLAVE_OPERADOR)
    return {"X-Operator-Key": CLAVE_OPERADOR}


@pytest.fixture
def sin_mercado(monkeypatch):
    """El reporte sin salir a buscar precios: los portales de anuncios contestan «nada»."""
    from unittest.mock import AsyncMock

    from app.scrapers.multi_marketplace import CrossListingResult
    from app.services.pipeline import steps

    monkeypatch.setattr(steps.ml_search, "find_comparables", AsyncMock(return_value=[]))
    monkeypatch.setattr(steps, "find_cross_listings", AsyncMock(return_value=CrossListingResult()))
