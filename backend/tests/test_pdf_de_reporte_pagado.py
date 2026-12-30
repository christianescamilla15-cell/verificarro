"""El PDF sale de la base y sólo para quien pagó; nadie puede fabricar un «reporte Verificarro» con su propio JSON."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.payments import make_polling_token
from app.db.base import Base
from app.db.models import Payment, PaymentStatus, ReportRecord, ReportStatus
from app.db.session import _set_engine_for_tests, reset_engine_for_tests
from app.main import app

REPORTE = {
    "score": 31,
    "risk_level": "red",
    "summary": "Reporte de prueba",
    "listing": {
        "source": "mercadolibre", "title": "Honda Civic 2018", "price_mxn": 230000, "year": 2018,
        "make": "Honda", "model": "Civic", "kilometers": 80000, "location": "CDMX",
    },
    "repuve": {"queried": False},
    "price": {"comparables_count": 0},
}


@pytest_asyncio.fixture
async def base(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/pdf.db")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    _set_engine_for_tests(engine, factory)
    yield factory
    reset_engine_for_tests()
    await engine.dispose()


async def _pago(base, ref: str, estado_reporte: ReportStatus) -> str:
    async with base() as s:
        pago = Payment(amount_mxn=49.0, status=PaymentStatus.PAID, mp_external_reference=ref, paid_at=datetime.now(UTC))
        s.add(pago)
        await s.flush()
        s.add(ReportRecord(
            listing_hash="h" * 32, score=31, risk_level="red", status=estado_reporte, report_json=REPORTE,
            expires_at=datetime.now(UTC) + timedelta(hours=24), payment_id=pago.id,
        ))
        await s.commit()
        return make_polling_token(pago.id, ref)


@pytest.mark.asyncio
async def test_pdf_del_reporte_pagado(base) -> None:
    token = await _pago(base, "ref-a", ReportStatus.UNLOCKED)
    res = TestClient(app).post("/api/analyze/pdf", json={"external_reference": "ref-a", "token": token})
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    assert res.content.startswith(b"%PDF-")
    assert res.headers["content-disposition"] == 'attachment; filename="verificarro-2018-31.pdf"'


@pytest.mark.asyncio
async def test_no_se_puede_fabricar_un_reporte_con_json_propio(base) -> None:
    falso = {**REPORTE, "score": 98, "risk_level": "green", "summary": "Auto sin problemas"}
    with patch("app.api.analyze.generate_pdf") as generar:
        assert TestClient(app).post("/api/analyze/pdf", json=falso).status_code == 422
        # Ni colando el JSON junto a un pago válido: el contenido sale siempre de la base.
        token = await _pago(base, "ref-b", ReportStatus.UNLOCKED)
        generar.return_value = b"%PDF-"
        TestClient(app).post("/api/analyze/pdf", json={**falso, "external_reference": "ref-b", "token": token})
    assert generar.call_args.args[0].score == 31


@pytest.mark.asyncio
async def test_pdf_exige_el_token_de_ese_pago_y_un_reporte_desbloqueado(base) -> None:
    token_a = await _pago(base, "ref-a", ReportStatus.UNLOCKED)
    token_preview = await _pago(base, "ref-preview", ReportStatus.PREVIEW)
    cliente = TestClient(app)
    for ref, token in (
        ("ref-a", "x"), ("ref-a", token_preview), ("ref-preview", token_preview), ("no-existe", token_a),
        ("ref-a", "ñ"),
    ):
        res = cliente.post("/api/analyze/pdf", json={"external_reference": ref, "token": token})
        assert res.status_code == 404, (ref, token)
