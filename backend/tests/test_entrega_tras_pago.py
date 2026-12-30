"""El pago se guarda ANTES de encolar la entrega, y el reporte llega de verdad.

Las demás pruebas del webhook simulan `generate_report_for_payment`, así que no veían esto: desde FastAPI 0.118 las
dependencias con `yield` cierran DESPUÉS de las tareas en segundo plano. El commit del pago ocurría cuando la tarea ya
había leído la base, encontraba el pago en `pending` y se retiraba: el comprador pagaba y no recibía nada.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.models import Payment, PaymentStatus, ReportRecord, ReportStatus
from app.db.session import _set_engine_for_tests, reset_engine_for_tests
from app.main import app
from app.services.mercadopago import MpPaymentInfo


@pytest_asyncio.fixture
async def base(tmp_path):
    """Base en archivo y SIN reemplazar `get_async_session`: cada sesión es una conexión aparte, como en producción."""
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/pagos.db")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    _set_engine_for_tests(engine, factory)
    yield factory
    reset_engine_for_tests()
    await engine.dispose()


@pytest.mark.asyncio
async def test_el_webhook_entrega_el_reporte_sin_simular_la_tarea(base) -> None:
    async with base() as s:
        s.add(Payment(amount_mxn=49.0, tier="basic", mp_external_reference="ref-real", plate="ABC123D"))
        await s.commit()
    info = MpPaymentInfo(
        payment_id="99", status="approved", status_detail="accredited",
        external_reference="ref-real", transaction_amount=49.0,
    )

    async def sin_repuve(*_a, **_k):
        from app.models.report import RepuveResult
        return RepuveResult(queried=False, error="sin red en pruebas")

    with patch("app.api.payments.get_payment_info", return_value=info), \
         patch("app.scrapers.repuve.query", new=sin_repuve):
        res = TestClient(app).post("/api/payments/webhook", json={"type": "payment", "data": {"id": "99"}})
    assert res.status_code == 200

    async with base() as s:
        pago = (await s.execute(select(Payment))).scalar_one()
        reporte = (await s.execute(select(ReportRecord))).scalar_one_or_none()
    assert pago.status == PaymentStatus.PAID
    assert reporte is not None, "el pago quedó acreditado pero nadie generó el reporte"
    assert reporte.payment_id == pago.id
    assert reporte.status == ReportStatus.UNLOCKED
