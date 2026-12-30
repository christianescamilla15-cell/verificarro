"""Invariantes ENTRE corridas (lo que suele escaparse aunque haya miles de pruebas por corrida).

Cada prueba compara dos corridas del mismo análisis, no una sola:

- I1 · La versión del modelo de reglas es la huella del código que decide el reporte: cambia si cambia una
  regla o el modelo de visión, y no depende del orden de lectura.
- I2 · La caché de 24 h sólo reusa reportes de la MISMA versión de reglas; con reglas nuevas recalcula en un
  registro nuevo y el reporte anterior queda intacto.
- I3 · Un reporte entregado (`unlocked`) no se recalcula con reglas nuevas en silencio: conserva su JSON, su
  puntaje y su versión.
- I4 · El reporte completo del flujo sin preview nace `unlocked` y el sondeo del comprador lo entrega
  (antes quedaba `preview` y `/api/payments/{ref}` nunca devolvía el JSON).
- I5 · Tras un reinicio, un pago acreditado cuyo preview no alcanzó a desbloquearse SÍ se re-encola
  (antes el preview ligado contaba como «ya tiene reporte» y el comprador se quedaba sin su reporte).
- La concurrencia de estos mismos invariantes vive en `tests/pg/` (PostgreSQL real).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.analyzers import rules_version
from app.analyzers.rules_version import current_rules_version, fingerprint, rule_sources
from app.db import session as db_session
from app.db.base import Base
from app.db.models import Payment, PaymentStatus, ReportRecord, ReportStatus
from app.db.session import get_async_session
from app.main import app
from app.models.report import ListingData, PriceEstimate, Report, RepuveResult, RiskLevel, Source
from app.services.report_generator import (
    _hash_listing,
    generate_report_for_payment,
    recover_orphan_paid_payments,
    unlock_report_for_payment,
)

URL = "https://auto.mercadolibre.com.mx/MLM-INVARIANTE"


def _reporte(score: int, risk: RiskLevel) -> Report:
    return Report(
        score=score, risk_level=risk, summary=f"puntaje {score}",
        listing=ListingData(
            source=Source.MERCADOLIBRE, title="Nissan Versa 2019", price_mxn=185_000, year=2019,
            make="Nissan", model="Versa", kilometers=62_000, location="Guadalajara, Jalisco",
        ),
        repuve=RepuveResult(queried=True, is_stolen=False, has_legal_status=True),
        price=PriceEstimate(comparables_count=0),
    )


@pytest_asyncio.fixture
async def factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    fabrica = async_sessionmaker(engine, expire_on_commit=False)
    db_session._set_engine_for_tests(engine, fabrica)
    yield fabrica
    db_session.reset_engine_for_tests()
    await engine.dispose()


async def _pago(fabrica, ref: str, **campos) -> str:
    async with fabrica() as s:
        pago = Payment(
            amount_mxn=49.0, mp_external_reference=ref, status=PaymentStatus.PAID,
            paid_at=datetime.now(UTC), **campos,
        )
        s.add(pago)
        await s.commit()
        return pago.id


async def _registro(fabrica, report_id: str) -> ReportRecord:
    async with fabrica() as s:
        return (await s.execute(select(ReportRecord).where(ReportRecord.id == report_id))).scalar_one()


# ---------------------------------------------------------------------------
# I1 · versión del modelo de reglas


def test_la_version_de_reglas_mira_el_codigo_de_los_analizadores() -> None:
    """La huella se calcula sobre archivos reales (no vacía) y cubre las reglas del puntaje y del precio."""
    nombres = {nombre for nombre, _ in rule_sources()}
    assert {"analyzers/scoring.py", "analyzers/price_estimator.py", "services/pipeline/orchestrator.py"} <= nombres


def test_cambiar_un_umbral_cambia_la_version_de_reglas() -> None:
    fuentes = rule_sources()
    base = fingerprint(fuentes, "claude-sonnet-4-6")
    tocadas = [
        (n, c.replace(b"_PRICE_OVERPRICED_THRESHOLD = 30.0", b"_PRICE_OVERPRICED_THRESHOLD = 31.0"))
        for n, c in fuentes
    ]
    assert tocadas != fuentes, "el umbral ya no está en scoring.py: actualiza la prueba"
    assert fingerprint(tocadas, "claude-sonnet-4-6") != base


def test_cambiar_el_modelo_de_vision_cambia_la_version_y_el_orden_no() -> None:
    fuentes = rule_sources()
    assert fingerprint(fuentes, "claude-sonnet-4-6") != fingerprint(fuentes, "otro-modelo")
    assert fingerprint(list(reversed(fuentes)), "m") == fingerprint(fuentes, "m")


# ---------------------------------------------------------------------------
# I2 · caché con la versión en la llave


@pytest.mark.asyncio
async def test_la_cache_no_reusa_un_reporte_de_otras_reglas(factory) -> None:
    async with factory() as s:
        viejo_pago = Payment(amount_mxn=49.0, mp_external_reference="viejo", status=PaymentStatus.PAID,
                             listing_url=URL)
        s.add(viejo_pago)
        await s.flush()
        viejo = ReportRecord(
            listing_hash=_hash_listing(URL, None, None), score=91, risk_level="green",
            status=ReportStatus.UNLOCKED, rules_version="reglas-viejas", report_json={"score": 91},
            expires_at=datetime.now(UTC) + timedelta(hours=20), payment_id=viejo_pago.id,
        )
        s.add(viejo)
        await s.commit()
        viejo_id = viejo.id
    nuevo_pago = await _pago(factory, "nuevo", listing_url=URL)

    with (
        patch("app.services.report_generator.current_rules_version", return_value="reglas-nuevas"),
        patch("app.services.report_generator.run_pipeline", new=AsyncMock(return_value=_reporte(64, RiskLevel.YELLOW))) as pipe,
    ):
        nuevo_id = await generate_report_for_payment(nuevo_pago)

    assert pipe.await_count == 1, "reusó un reporte calculado con otras reglas"
    nuevo, viejo = await _registro(factory, nuevo_id), await _registro(factory, viejo_id)
    assert (nuevo.rules_version, nuevo.score, nuevo.report_json["rules_version"]) == ("reglas-nuevas", 64, "reglas-nuevas")
    assert (viejo.rules_version, viejo.score, viejo.report_json) == ("reglas-viejas", 91, {"score": 91})


@pytest.mark.asyncio
async def test_la_cache_reusa_el_reporte_de_las_mismas_reglas(factory) -> None:
    primero = await _pago(factory, "p1", listing_url=URL)
    segundo = await _pago(factory, "p2", listing_url=URL)
    with patch(
        "app.services.report_generator.run_pipeline", new=AsyncMock(return_value=_reporte(77, RiskLevel.GREEN))
    ) as pipe:
        r1 = await generate_report_for_payment(primero)
        r2 = await generate_report_for_payment(segundo)
    assert pipe.await_count == 1
    a, b = await _registro(factory, r1), await _registro(factory, r2)
    assert a.rules_version == b.rules_version == current_rules_version()
    assert a.report_json == b.report_json


# ---------------------------------------------------------------------------
# I3 · un reporte entregado no se recalcula


@pytest.mark.asyncio
async def test_un_reporte_entregado_no_se_recalcula_con_reglas_nuevas(factory) -> None:
    pago_id = await _pago(factory, "entregado", plate="HSA001A")
    async with factory() as s:
        preview = ReportRecord(
            listing_hash="p" * 32, score=50, risk_level="yellow", status=ReportStatus.PREVIEW,
            plate="HSA001A", report_json={"preview": True},
            expires_at=datetime.now(UTC) + timedelta(hours=24), payment_id=pago_id,
        )
        s.add(preview)
        await s.commit()
        preview_id = preview.id

    with patch("app.services.report_generator.run_pipeline", new=AsyncMock(return_value=_reporte(88, RiskLevel.GREEN))):
        assert await unlock_report_for_payment(pago_id) == preview_id
    entregado = await _registro(factory, preview_id)
    assert entregado.status == ReportStatus.UNLOCKED
    foto = (entregado.score, entregado.rules_version, entregado.report_json)

    otra_corrida = AsyncMock(return_value=_reporte(12, RiskLevel.RED))
    with (
        patch("app.services.report_generator.current_rules_version", return_value="reglas-de-manana"),
        patch("app.services.report_generator.run_pipeline", new=otra_corrida),
    ):
        assert await unlock_report_for_payment(pago_id) == preview_id
    assert otra_corrida.await_count == 0
    despues = await _registro(factory, preview_id)
    assert (despues.score, despues.rules_version, despues.report_json) == foto
    assert foto[1] == current_rules_version() and foto[2]["rules_version"] == foto[1]


# ---------------------------------------------------------------------------
# I4 · el reporte del flujo sin preview se entrega


@pytest.mark.asyncio
async def test_el_reporte_sin_preview_nace_desbloqueado_y_el_sondeo_lo_entrega(factory) -> None:
    from app.api.payments import _make_polling_token

    pago_id = await _pago(factory, "sin-preview", listing_url=URL)
    with patch("app.services.report_generator.run_pipeline", new=AsyncMock(return_value=_reporte(83, RiskLevel.GREEN))):
        rep_id = await generate_report_for_payment(pago_id)
    assert (await _registro(factory, rep_id)).status == ReportStatus.UNLOCKED

    async def _sesion():
        async with factory() as s:
            yield s

    app.dependency_overrides[get_async_session] = _sesion
    try:
        with TestClient(app) as cliente:
            r = cliente.get(
                "/api/payments/sin-preview", params={"token": _make_polling_token(pago_id, "sin-preview")}
            )
    finally:
        app.dependency_overrides.pop(get_async_session, None)
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["report_status"] == "unlocked"
    assert cuerpo["report_json"]["score"] == 83


# ---------------------------------------------------------------------------
# I5 · recuperación tras reinicio del flujo scan-first


@pytest.mark.asyncio
async def test_tras_un_reinicio_se_reencola_el_pago_cuyo_preview_no_se_desbloqueo(factory) -> None:
    pago_id = await _pago(factory, "cortado", plate="HSA001A")
    async with factory() as s:
        s.add(ReportRecord(
            listing_hash="c" * 32, score=50, risk_level="yellow", status=ReportStatus.PREVIEW,
            plate="HSA001A", report_json={"preview": True},
            expires_at=datetime.now(UTC) + timedelta(hours=24), payment_id=pago_id,
        ))
        await s.commit()

    with (
        patch("app.services.report_generator.unlock_report_for_payment", new=AsyncMock()) as unlock,
        patch("app.services.report_generator.generate_report_for_payment", new=AsyncMock()) as generar,
    ):
        recuperados = await recover_orphan_paid_payments()
        await _drenar_tareas()

    assert recuperados == [pago_id]
    unlock.assert_awaited_once_with(pago_id)
    assert generar.await_count == 0


@pytest.mark.asyncio
async def test_tras_un_reinicio_no_se_reencola_el_pago_ya_desbloqueado(factory) -> None:
    pago_id = await _pago(factory, "completo", plate="HSA001A")
    async with factory() as s:
        s.add(ReportRecord(
            listing_hash="u" * 32, score=88, risk_level="green", status=ReportStatus.UNLOCKED,
            plate="HSA001A", report_json={"score": 88},
            expires_at=datetime.now(UTC) + timedelta(hours=24), payment_id=pago_id,
        ))
        await s.commit()
    assert await recover_orphan_paid_payments() == []


async def _drenar_tareas() -> None:
    """`recover_orphan_paid_payments` encola con `asyncio.create_task`: se deja correr el loop una vuelta."""
    import asyncio

    await asyncio.sleep(0)
    await asyncio.sleep(0)


def test_la_version_vigente_es_estable_en_el_proceso() -> None:
    assert current_rules_version() == rules_version.current_rules_version()
    assert len(current_rules_version()) == 16
