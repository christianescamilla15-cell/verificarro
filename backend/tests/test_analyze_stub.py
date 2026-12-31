from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app

pytestmark = pytest.mark.usefixtures("sin_mercado")


def test_analyze_with_manual_listing_clean(clave_operador) -> None:
    """Manual listing limpio (descripción honesta, sin red flags) debe
    cerrar en green con score alto. El test stub original asumía un
    score placeholder fijo de 50; con el scoring real (D7) el score
    sale del análisis combinado."""
    client = TestClient(app, headers=clave_operador)
    payload = {
        "source": "facebook",
        "plate": "ABC123D",
        "repuve_manual": {"is_stolen": False},
        "manual_listing": {
            "title": "Honda Civic 2018 LX",
            "price_mxn": 230000,
            "year": 2018,
            "make": "Honda",
            "model": "Civic",
            "kilometers": 78000,
            "location": "CDMX",
            "description": "Único dueño, factura agencia",
            "seller_name": "Juan",
            "photo_urls": [],
        },
    }
    res = client.post("/api/analyze", json=payload)
    assert res.status_code == 200
    body = res.json()
    assert body["risk_level"] == "green"
    assert body["score"] >= 80
    assert body["listing"]["make"] == "Honda"
    assert isinstance(body["summary"], str) and len(body["summary"]) > 50
    assert len(body["questions_for_seller"]) >= 3


def test_analyze_rejects_empty_input(clave_operador) -> None:
    client = TestClient(app, headers=clave_operador)
    res = client.post("/api/analyze", json={})
    assert res.status_code == 400


def test_analyze_no_existe_sin_clave_configurada() -> None:
    """El análisis completo es lo que se vende: por omisión la ruta está cerrada, traiga lo que traiga el visitante."""
    client = TestClient(app)
    for headers in ({}, {"X-Operator-Key": ""}, {"X-Operator-Key": "adivinanza"}):
        with patch("app.api.analyze.run_pipeline", new=AsyncMock()) as pipeline:
            res = client.post("/api/analyze", json={"source": "facebook"}, headers=headers)
        assert res.status_code == 404
        pipeline.assert_not_called()


def test_analyze_rechaza_una_clave_equivocada(clave_operador) -> None:
    client = TestClient(app)
    with patch("app.api.analyze.run_pipeline", new=AsyncMock()) as pipeline:
        for clave in ("", clave_operador["X-Operator-Key"][:-1], clave_operador["X-Operator-Key"] + "x"):
            assert client.post("/api/analyze", json={}, headers={"X-Operator-Key": clave}).status_code == 404
    pipeline.assert_not_called()


def test_analyze_no_se_anuncia_en_el_esquema_publico() -> None:
    assert "/api/analyze" not in app.openapi()["paths"]
