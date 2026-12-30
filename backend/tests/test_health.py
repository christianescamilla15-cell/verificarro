from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.api import health
from app.main import app
from app.services.sat_verify import SatVerifyResult


def test_health(monkeypatch) -> None:
    monkeypatch.setenv("RENDER_GIT_COMMIT", "abcdef1234567890")
    client = TestClient(app)
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["service"] == "verificarro"
    assert body["commit"] == "abcdef1"


@pytest.mark.parametrize(("respuesta", "codigo"), [
    (SatVerifyResult(queried=True, status="no_encontrado"), 200),
    (SatVerifyResult(queried=True, status="error"), 503),
    (SatVerifyResult(queried=False, error="SAT no respondió"), 503),
])
def test_health_sat_dice_si_el_servidor_llega_al_sat_y_no_lo_satura(monkeypatch, respuesta, codigo: int) -> None:
    monkeypatch.setattr(health, "_sat_last", {})
    with patch.object(health, "verify_cfdi", new=AsyncMock(return_value=respuesta)) as sat:
        client = TestClient(app)
        assert [client.get("/health/sat").status_code for _ in range(3)] == [codigo] * 3
    assert sat.await_count == 1
