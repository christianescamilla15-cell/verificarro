"""El seguimiento en vivo: qué sale, qué nunca sale, y que jamás estorba al cobro."""

from __future__ import annotations

import asyncio
import time
from unittest.mock import patch

import httpx
import pytest

from app.api.payments import CheckoutRequest
from app.config import get_settings
from app.services import seguimiento
from app.services.mercadopago import _to_payment_info


class _Base:
    """Doble de la base común: guarda lo que recibe."""

    def __init__(self, espera: float = 0, falla: bool = False, estado: int = 202) -> None:
        self.recibido, self.espera, self.falla, self.estado = [], espera, falla, estado

    async def atender(self, peticion: httpx.Request) -> httpx.Response:
        await asyncio.sleep(self.espera)
        if self.falla:
            raise httpx.ConnectError("caída")
        self.recibido.append(peticion)
        return httpx.Response(self.estado)


@pytest.fixture
def conectar(monkeypatch):
    def _conectar(base: _Base, url: str = "https://maquina.ejemplo/") -> _Base:
        monkeypatch.setattr(get_settings(), "maquina_url", url)
        monkeypatch.setattr(get_settings(), "maquina_clave", "clave-x")
        real = httpx.AsyncClient
        monkeypatch.setattr(
            seguimiento.httpx, "AsyncClient", lambda **k: real(transport=httpx.MockTransport(base.atender), **k),
        )
        return base
    return _conectar


async def _soltar() -> None:
    await asyncio.gather(*seguimiento._tareas)


@pytest.mark.asyncio
async def test_contrato_del_aviso(conectar) -> None:
    import json
    base = conectar(_Base())
    seguimiento.avisar("pago_ok", visitante="v-12345678", monto=49.0, moneda="MXN", referencia="r1", via="aviso")
    await _soltar()
    [p] = base.recibido
    assert str(p.url) == "https://maquina.ejemplo/api/eventos"
    assert p.headers["X-Clave"] == "clave-x"
    assert json.loads(p.content) == {
        "apuesta": "verificarro", "tipo": "pago_ok", "visitante": "v-12345678", "pagina": "servidor",
        "origen": "servidor", "datos": {"monto": 49.0, "moneda": "MXN", "referencia": "r1", "via": "aviso"},
    }


@pytest.mark.asyncio
async def test_nunca_salen_datos_del_comprador_ni_del_auto(conectar) -> None:
    base = conectar(_Base())
    seguimiento.avisar("entrega_ok", referencia="r1", correo="a@b.mx", plate="ABC123D", vin="V" * 17, titulo="Civic")
    await _soltar()
    cuerpo = base.recibido[0].content.decode()
    for dato in ("a@b.mx", "ABC123D", "VVVV", "Civic"):
        assert dato not in cuerpo


@pytest.mark.asyncio
async def test_apagado_sin_direccion(conectar) -> None:
    base = conectar(_Base(), url="")
    seguimiento.avisar("pago_ok", monto=49.0)
    assert not seguimiento._tareas and not base.recibido


def test_sin_bucle_de_eventos_no_truena(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "maquina_url", "https://maquina.ejemplo")
    seguimiento.avisar("pago_ok", monto=49.0)


@pytest.mark.asyncio
@pytest.mark.parametrize("base", [_Base(falla=True), _Base(estado=500), _Base(espera=30)])
async def test_una_base_caida_o_lenta_no_frena_ni_rompe(conectar, monkeypatch, base) -> None:
    conectar(base)
    monkeypatch.setattr(seguimiento, "TOPE_SEG", 0.05)
    t = time.perf_counter()
    seguimiento.avisar("pago_ok", monto=49.0)
    assert time.perf_counter() - t < 0.05  # regresa sin esperar la red
    await asyncio.wait_for(_soltar(), 1)


def test_el_id_de_visita_viaja_con_el_pago_y_uno_raro_no_cuesta_la_venta() -> None:
    assert CheckoutRequest(visitante="0f8b-visita-1234").visitante == "0f8b-visita-1234"
    for raro in ("<script>", "a@b.mx", "x", 7, ["x"], "a" * 65):
        assert CheckoutRequest(visitante=raro).visitante is None
    info = _to_payment_info({"id": 1, "status": "approved", "metadata": {"visitante": "v-12345678"}})
    assert info.visitante == "v-12345678"
    assert _to_payment_info({"id": 1, "metadata": None}).visitante is None


@pytest.mark.asyncio
async def test_la_busqueda_usa_la_referencia_y_traduce_los_resultados() -> None:
    from app.services import mercadopago as mp

    class _Pagos:
        def search(self, filtros, _opciones):
            assert filtros["external_reference"] == "r1"
            return {"status": 200, "response": {"results": [
                {"id": 5, "status": "approved", "external_reference": "r1", "transaction_amount": 49},
            ]}}

    class _Sdk:
        def payment(self):
            return _Pagos()

    with patch.object(mp, "_get_sdk", return_value=_Sdk()):
        [p] = await mp.search_payments("r1")
    assert (p.payment_id, p.status, p.transaction_amount) == ("5", "approved", 49)
    with patch.object(mp, "_get_sdk", side_effect=OSError("red")), pytest.raises(RuntimeError):
        await mp.search_payments("r1")
