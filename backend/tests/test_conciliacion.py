"""Un pago no se pierde aunque falle el aviso de Mercado Pago, y nunca se entrega dos veces."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.payments import make_polling_token
from app.config import get_settings
from app.db.base import Base
from app.db.models import Payment, PaymentStatus, ReportRecord, ReportStatus
from app.db.session import _set_engine_for_tests, reset_engine_for_tests
from app.main import app
from app.services import payment_sync, report_generator
from app.services.mercadopago import MpPaymentInfo

P = PaymentStatus


@pytest_asyncio.fixture
async def base(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/conciliacion.db")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    _set_engine_for_tests(engine, factory)
    payment_sync._ultima_consulta.clear()
    yield factory
    payment_sync._ultima_consulta.clear()
    reset_engine_for_tests()
    await engine.dispose()


def _info(ref: str, estado: str = "approved", monto: float = 49.0, pid: str = "mp-1") -> MpPaymentInfo:
    return MpPaymentInfo(
        payment_id=pid, status=estado, status_detail="x", external_reference=ref, transaction_amount=monto,
    )


async def _pago(base, ref: str, *, edad: timedelta = timedelta(hours=2), estado=P.PENDING, tier="basic") -> str:
    async with base() as s:
        p = Payment(
            amount_mxn=49.0, tier=tier, status=estado, mp_external_reference=ref,
            created_at=datetime.now(UTC) - edad,
        )
        s.add(p)
        await s.commit()
        return p.id


async def _estado(base, pid: str) -> PaymentStatus:
    async with base() as s:
        return (await s.execute(select(Payment.status).where(Payment.id == pid))).scalar_one()


async def _soltar() -> None:
    """Deja terminar lo que quedó en segundo plano."""
    for _ in range(3):
        await asyncio.sleep(0)
    if payment_sync._tareas:
        await asyncio.gather(*payment_sync._tareas)


@pytest.fixture
def entrega():
    with patch.object(report_generator, "generate_report_for_payment", new=AsyncMock(return_value="rep")) as g, \
         patch.object(report_generator, "unlock_report_for_payment", new=AsyncMock(return_value="rep")) as u:
        yield g, u


# ---------------------------------------------------------------------------
# El aviso


@pytest.mark.parametrize(("topico", "consulta"), [
    ("payment", "get_payment_info"), ("preapproval", "get_preapproval_info"),
])
def test_si_no_se_pudo_consultar_a_mp_el_aviso_pide_reintento(topico, consulta) -> None:
    """Antes contestaba 200 «ignored»: Mercado Pago daba el aviso por entregado y el pago se perdía."""
    with patch(f"app.api.payments.{consulta}", side_effect=RuntimeError("MP caído")):
        res = TestClient(app).post("/api/payments/webhook", json={"type": topico, "data": {"id": "1"}})
    assert res.status_code == 503


# ---------------------------------------------------------------------------
# La vuelta periódica


@pytest.mark.asyncio
async def test_rescata_un_pago_acreditado_que_nunca_tuvo_aviso(base, entrega) -> None:
    pid = await _pago(base, "ref-oxxo", edad=timedelta(days=3))
    with patch.object(payment_sync, "search_payments", new=AsyncMock(return_value=[_info("ref-oxxo")])):
        assert await payment_sync.reconcile_pending_payments() == {pid: "paid"}
    await _soltar()
    async with base() as s:
        pago = await s.get(Payment, pid)
    assert pago.status == P.PAID and pago.paid_at is not None and pago.mp_payment_id == "mp-1"
    entrega[0].assert_awaited_once_with(pid)
    entrega[1].assert_not_called()


@pytest.mark.asyncio
async def test_con_preview_ligado_desbloquea_ese_reporte(base, entrega) -> None:
    pid = await _pago(base, "ref-prev")
    async with base() as s:
        s.add(ReportRecord(
            listing_hash="h" * 32, score=50, risk_level="yellow", status=ReportStatus.PREVIEW, report_json={},
            expires_at=datetime.now(UTC) + timedelta(hours=1), payment_id=pid,
        ))
        await s.commit()
    with patch.object(payment_sync, "search_payments", new=AsyncMock(return_value=[_info("ref-prev")])):
        await payment_sync.reconcile_pending_payments()
    await _soltar()
    entrega[1].assert_awaited_once_with(pid)
    entrega[0].assert_not_called()


@pytest.mark.asyncio
async def test_solo_consulta_los_de_5_minutos_a_7_dias_sin_acreditar(base, entrega) -> None:
    dentro = {
        await _pago(base, "a", edad=timedelta(minutes=6)),
        await _pago(base, "b", edad=timedelta(days=6, hours=23)),
        await _pago(base, "c", estado=P.FAILED),  # rechazado y luego aprobado comparten referencia
    }
    await _pago(base, "muy-nuevo", edad=timedelta(minutes=4))
    await _pago(base, "muy-viejo", edad=timedelta(days=7, minutes=1))
    await _pago(base, "ya-pagado", estado=P.PAID)
    await _pago(base, "devuelto", estado=P.REFUNDED)
    await _pago(base, "plan-retirado", tier="dealer")
    with patch.object(payment_sync, "search_payments", new=AsyncMock(return_value=[])):
        assert set(await payment_sync.reconcile_pending_payments()) == dentro


@pytest.mark.asyncio
async def test_misma_verificacion_de_monto_que_el_aviso(base, entrega) -> None:
    pid = await _pago(base, "barato")
    with patch.object(payment_sync, "search_payments", new=AsyncMock(return_value=[_info("barato", monto=1.0)])):
        assert await payment_sync.reconcile_pending_payments() == {pid: "amount-mismatch"}
    await _soltar()
    assert await _estado(base, pid) == P.PENDING
    entrega[0].assert_not_called()


@pytest.mark.asyncio
async def test_ignora_pagos_de_otra_referencia(base, entrega) -> None:
    """Si la búsqueda regresara de más, un pago ajeno no puede desbloquear éste."""
    pid = await _pago(base, "mio")
    with patch.object(payment_sync, "search_payments", new=AsyncMock(return_value=[_info("ajeno")])):
        assert await payment_sync.reconcile_pending_payments() == {pid: "sin-pagos"}
    assert await _estado(base, pid) == P.PENDING


@pytest.mark.asyncio
async def test_si_mp_falla_en_uno_sigue_con_los_demas(base, entrega) -> None:
    falla = await _pago(base, "falla")
    bien = await _pago(base, "bien")

    async def buscar(ref):
        if ref == "falla":
            raise RuntimeError("timeout")
        return [_info(ref)]

    with patch.object(payment_sync, "search_payments", new=buscar):
        assert await payment_sync.reconcile_pending_payments() == {falla: "sin-respuesta", bien: "paid"}


@pytest.mark.parametrize(("estados", "gana"), [
    (["rejected", "approved"], "approved"),
    (["approved", "refunded"], "approved"),
    (["rejected", "pending"], "pending"),
    (["rejected", "refunded"], "refunded"),
    (["cancelled"], "cancelled"),
])
def test_entre_varios_intentos_manda_el_acreditado(estados, gana) -> None:
    for orden in (estados, estados[::-1]):
        assert payment_sync.choose_payment([_info("r", e, pid=e) for e in orden]).status == gana
    assert payment_sync.choose_payment([]) is None


# ---------------------------------------------------------------------------
# Nunca dos entregas


@pytest.mark.asyncio
async def test_aviso_y_conciliacion_a_la_vez_entregan_una(base, entrega) -> None:
    pid = await _pago(base, "carrera")
    barrera = asyncio.Barrier(2)

    async def buscar(ref):
        await barrera.wait()
        return [_info(ref)]

    with patch.object(payment_sync, "search_payments", new=buscar):
        salidas = await asyncio.gather(
            payment_sync.reconcile_payment(pid, "carrera"), payment_sync.reconcile_payment(pid, "carrera"),
        )
    await _soltar()
    assert salidas.count("paid") == 1
    assert entrega[0].await_count == 1


@pytest.mark.asyncio
async def test_la_recuperacion_no_reencola_una_entrega_que_sigue_corriendo(base) -> None:
    pid = await _pago(base, "lento", estado=P.PAID)
    async with base() as s:
        (await s.get(Payment, pid)).paid_at = datetime.now(UTC) - timedelta(minutes=5)
        await s.commit()
    seguir, corridas = asyncio.Event(), []

    async def pipeline(_req):
        corridas.append(1)
        await seguir.wait()
        raise RuntimeError("fin de la prueba")

    with patch("app.services.report_generator.run_pipeline", new=pipeline):
        viva = asyncio.create_task(report_generator.generate_report_for_payment(pid))
        while not corridas:
            await asyncio.sleep(0.01)
        assert await report_generator.recover_orphan_paid_payments() == []
        seguir.set()
        await viva
        # Ya murió: ahora sí toca reintentar.
        assert await report_generator.recover_orphan_paid_payments() == [pid]
        await asyncio.gather(*report_generator._tareas)
    assert len(corridas) == 2


# ---------------------------------------------------------------------------
# El comprador esperando


@pytest.mark.asyncio
async def test_consultar_un_pago_pendiente_pregunta_a_mp_con_freno_de_20_s(base, entrega, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "mp_access_token", "TEST-x")
    pid = await _pago(base, "espera", edad=timedelta(seconds=30))
    url = f"/api/payments/espera?token={make_polling_token(pid, 'espera')}"
    buscar = AsyncMock(return_value=[])
    reloj = [1000.0]
    with patch.object(payment_sync, "search_payments", new=buscar), \
         patch.object(payment_sync.time, "monotonic", side_effect=lambda: reloj[0]):
        assert payment_sync.reconcile_while_buyer_waits(pid, "espera") is True
        reloj[0] += 19.9
        assert payment_sync.reconcile_while_buyer_waits(pid, "espera") is False
        reloj[0] += 0.2
        assert payment_sync.reconcile_while_buyer_waits(pid, "espera") is True
        await _soltar()
    assert buscar.await_count == 2
    with patch("app.api.payments.reconcile_while_buyer_waits") as pregunta:
        assert TestClient(app).get(url).json()["status"] == "pending"
        pregunta.assert_called_once_with(pid, "espera")
        # Sin el token de ese pago no se dispara nada.
        assert TestClient(app).get("/api/payments/espera?token=x").status_code == 401
        pregunta.assert_called_once()


@pytest.mark.asyncio
async def test_sin_credenciales_de_mp_no_pregunta(base, monkeypatch) -> None:
    # Explícito: el CI sí define MP_ACCESS_TOKEN y la prueba dependía de que no existiera.
    monkeypatch.setattr(payment_sync, "get_settings", lambda: SimpleNamespace(mp_access_token=""))
    pid = await _pago(base, "sin-token")
    assert payment_sync.reconcile_while_buyer_waits(pid, "sin-token") is False


@pytest.mark.asyncio
async def test_una_vuelta_que_truena_no_apaga_la_conciliacion(monkeypatch) -> None:
    vueltas = AsyncMock(side_effect=[OSError("base caída"), {}, asyncio.CancelledError()])
    monkeypatch.setattr(payment_sync, "reconcile_pending_payments", vueltas)
    monkeypatch.setattr(payment_sync, "INTERVALO_SEG", 0)
    monkeypatch.setattr(report_generator, "recover_orphan_paid_payments", AsyncMock(return_value=[]))
    with pytest.raises(asyncio.CancelledError):
        await payment_sync.reconciliation_loop()
    assert vueltas.await_count == 3
