"""Concurrencia e índices únicos contra PostgreSQL real.

SQLite en memoria serializa todo en una conexión: ninguna de estas carreras existe ahí. Cada prueba fuerza el
entrelazado de forma DETERMINISTA (sin `sleep`): una tercera sesión toma un candado y la prueba espera, en
`pg_stat_activity`, a que las dos peticiones estén bloqueadas justo antes de su escritura; al soltarlo, las dos
ya leyeron el mismo estado.

Defectos reproducidos aquí (docs/reglas.md, sección «Invariantes entre corridas»):
- Dos entregas simultáneas del webhook de MP encolaban dos veces el pipeline.
- Dos generaciones del mismo pago insertaban dos reportes (después `/api/payments/{ref}` daba 500).
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from sqlalchemy import func, select, text

from app.db.models import Payment, PaymentStatus, ReportRecord, ReportStatus
from app.db.models.payment import transition_if_unchanged
from app.main import app
from app.models.report import ListingData, PriceEstimate, Report, RepuveResult, RiskLevel, Source
from app.services import payment_sync
from app.services.mercadopago import MpPaymentInfo
from app.services.report_generator import generate_report_for_payment

pytestmark = [pytest.mark.pg, pytest.mark.asyncio]


async def _esperar_bloqueadas(engine, n: int) -> None:
    """Espera (máx. 10 s) a que `n` sesiones estén esperando un candado en esta base."""
    for _ in range(200):
        async with engine.connect() as conn:
            esperando = (
                await conn.execute(
                    text(
                        "SELECT count(*) FROM pg_stat_activity "
                        "WHERE datname = current_database() AND wait_event_type = 'Lock'"
                    )
                )
            ).scalar_one()
        if esperando >= n:
            return
        await asyncio.sleep(0.05)
    raise AssertionError(f"no se bloquearon {n} sesiones: el entrelazado no ocurrió")


async def _pago(factory, status=PaymentStatus.PENDING, ref="ext-conc") -> str:
    async with factory() as s:
        pago = Payment(amount_mxn=49.0, status=status, mp_external_reference=ref, plate="HSA001A")
        s.add(pago)
        await s.commit()
        return pago.id


def _cliente() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba")


# ---------------------------------------------------------------------------
# Webhook de Mercado Pago


async def test_compare_and_set_solo_deja_pasar_una_transicion(pg_factory, pg_engine) -> None:
    """Dos sesiones leen `pending`; la segunda espera el candado de la primera y, al reevaluar, afecta 0 filas."""
    pago_id = await _pago(pg_factory)
    s1, s2 = pg_factory(), pg_factory()
    p1 = (await s1.execute(select(Payment).where(Payment.id == pago_id))).scalar_one()
    p2 = (await s2.execute(select(Payment).where(Payment.id == pago_id))).scalar_one()
    assert p1.status == p2.status == PaymentStatus.PENDING

    assert await transition_if_unchanged(s1, p1, PaymentStatus.PAID) is True
    segunda = asyncio.create_task(transition_if_unchanged(s2, p2, PaymentStatus.PAID))
    await _esperar_bloqueadas(pg_engine, 1)
    await s1.commit()
    assert await segunda is False
    await s2.rollback()
    await s1.close()
    await s2.close()


async def test_control_la_asignacion_simple_del_orm_no_ve_la_carrera(pg_factory, pg_engine) -> None:
    """Control negativo del escenario anterior: con `pago.status = ...` (el código previo) la segunda sesión
    también «gana» y escribe. Si esto dejara de pasar, la prueba de arriba no estaría probando la carrera."""
    pago_id = await _pago(pg_factory)
    s1, s2 = pg_factory(), pg_factory()
    p1 = (await s1.execute(select(Payment).where(Payment.id == pago_id))).scalar_one()
    p2 = (await s2.execute(select(Payment).where(Payment.id == pago_id))).scalar_one()
    p1.status = PaymentStatus.PAID
    await s1.flush()
    p2.status = PaymentStatus.PAID

    segunda = asyncio.create_task(s2.commit())
    await _esperar_bloqueadas(pg_engine, 1)
    await s1.commit()
    await segunda  # no hay error ni señal: las dos sesiones creyeron hacer la transición
    await s1.close()
    await s2.close()


async def test_dos_entregas_simultaneas_del_webhook_encolan_el_pipeline_una_vez(pg_factory, pg_engine) -> None:
    pago_id = await _pago(pg_factory, ref="ext-webhook")
    info = MpPaymentInfo(
        payment_id="mp-1", status="approved", status_detail="accredited",
        external_reference="ext-webhook", transaction_amount=49.0,
    )
    cuerpo = {"type": "payment", "data": {"id": "mp-1"}}

    candado = pg_factory()
    # Candado de fila que NO cambia el estado: ambas peticiones leen `pending` y se detienen en su UPDATE.
    await candado.execute(text("UPDATE payments SET tier = tier WHERE id = :id"), {"id": pago_id})

    generar = AsyncMock(return_value="rep-1")
    with (
        patch("app.api.payments.get_payment_info", new=AsyncMock(return_value=info)),
        patch("app.api.payments.generate_report_for_payment", new=generar),
        patch("app.api.payments.unlock_report_for_payment", new=AsyncMock()),
    ):
        async with _cliente() as cliente:
            peticiones = [asyncio.create_task(cliente.post("/api/payments/webhook", json=cuerpo)) for _ in range(2)]
            await _esperar_bloqueadas(pg_engine, 2)
            await candado.commit()
            respuestas = [(await p).json() for p in peticiones]
    await candado.close()

    assert sorted(r.get("status") or r.get("ignored") for r in respuestas) == ["concurrent-duplicate", "paid"]
    assert generar.await_count == 1
    async with pg_factory() as s:
        assert (await s.get(Payment, pago_id)).status == PaymentStatus.PAID


async def test_el_aviso_y_la_conciliacion_a_la_vez_entregan_una_sola_vez(pg_factory, pg_engine) -> None:
    """El aviso atrasado de MP llega justo cuando la conciliación ya preguntó por el mismo pago."""
    pago_id = await _pago(pg_factory, ref="ext-conc")
    info = MpPaymentInfo(
        payment_id="mp-1", status="approved", status_detail="accredited",
        external_reference="ext-conc", transaction_amount=49.0,
    )
    candado = pg_factory()
    await candado.execute(text("UPDATE payments SET tier = tier WHERE id = :id"), {"id": pago_id})

    generar = AsyncMock(return_value="rep-1")
    with (
        patch("app.api.payments.get_payment_info", new=AsyncMock(return_value=info)),
        patch("app.services.payment_sync.search_payments", new=AsyncMock(return_value=[info])),
        patch("app.api.payments.generate_report_for_payment", new=generar),
        patch("app.services.report_generator.generate_report_for_payment", new=generar),
    ):
        async with _cliente() as cliente:
            aviso = asyncio.create_task(
                cliente.post("/api/payments/webhook", json={"type": "payment", "data": {"id": "mp-1"}})
            )
            conciliacion = asyncio.create_task(payment_sync.reconcile_payment(pago_id, "ext-conc"))
            await _esperar_bloqueadas(pg_engine, 2)
            await candado.commit()
            por_aviso = (await aviso).json()
            salidas = sorted([por_aviso.get("status") or por_aviso.get("ignored"), await conciliacion])
            await asyncio.gather(*payment_sync._tareas)
    await candado.close()

    assert salidas == ["concurrent-duplicate", "paid"]
    assert generar.await_count == 1


# ---------------------------------------------------------------------------
# Un pago, un reporte


def _reporte() -> Report:
    return Report(
        score=85, risk_level=RiskLevel.GREEN, summary="ok",
        listing=ListingData(
            source=Source.MERCADOLIBRE, title="Honda Civic 2018", price_mxn=230_000, year=2018,
            make="Honda", model="Civic", kilometers=80_000, location="CDMX",
        ),
        repuve=RepuveResult(queried=False),
        price=PriceEstimate(comparables_count=0),
    )


async def test_dos_generaciones_del_mismo_pago_dejan_un_solo_reporte(pg_factory) -> None:
    """Las dos corridas pasan el chequeo «¿ya hay reporte?» antes de que alguna inserte (barrera en el
    pipeline); el índice único deja entrar una y la otra devuelve el mismo id en vez de duplicar o fallar."""
    async with pg_factory() as s:
        pago = Payment(
            amount_mxn=49.0, status=PaymentStatus.PAID, mp_external_reference="ext-gen",
            listing_url="https://auto.mercadolibre.com.mx/MLM-123", paid_at=datetime.now(UTC),
        )
        s.add(pago)
        await s.commit()
        pago_id = pago.id

    barrera = asyncio.Barrier(2)

    async def pipeline(_req):
        await barrera.wait()
        return _reporte()

    with patch("app.services.report_generator.run_pipeline", new=pipeline):
        ids = await asyncio.gather(*(generate_report_for_payment(pago_id) for _ in range(2)))

    assert ids[0] is not None and ids[0] == ids[1]
    async with pg_factory() as s:
        filas = (
            await s.execute(select(func.count()).select_from(ReportRecord).where(ReportRecord.payment_id == pago_id))
        ).scalar_one()
        estado = (await s.get(ReportRecord, ids[0])).status
    assert filas == 1
    assert estado == ReportStatus.UNLOCKED  # es el reporte completo y pagado


async def test_el_indice_unico_rechaza_un_segundo_reporte_del_mismo_pago(pg_factory) -> None:
    from sqlalchemy.exc import IntegrityError

    pago_id = await _pago(pg_factory, status=PaymentStatus.PAID, ref="ext-uq")

    def fila():
        return ReportRecord(
            listing_hash="h" * 32, score=80, risk_level="green", report_json={},
            expires_at=datetime.now(UTC) + timedelta(hours=24), payment_id=pago_id,
        )

    async with pg_factory() as s:
        s.add(fila())
        await s.commit()
        s.add(fila())
        with pytest.raises(IntegrityError, match="uq_reports_payment_id"):
            await s.commit()
