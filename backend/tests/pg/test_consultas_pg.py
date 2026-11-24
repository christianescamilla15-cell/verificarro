"""Consultas y columnas que pasan en SQLite y fallan (o cambian) en PostgreSQL.

Cada prueba corre una ruta ya cubierta en la suite de SQLite, ahora contra el motor de producción:
- SQLite no hace cumplir VARCHAR(n): un valor largo sin validar entra en las pruebas y truena en producción.
- `avg`/`sum` devuelven Decimal en PostgreSQL y float/int en SQLite.
- `timestamptz` y `NOT IN (subconsulta)` se comportan distinto con zonas horarias y NULL.
- BIGINT con signo: el pHash de 64 bits sin signo debe convertirse antes de guardarse.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from sqlalchemy import select

from app.db.models import Payment, PaymentStatus, PhotoHash, ReportRecord, ReportStatus, User
from app.main import app
from app.models.report import RiskLevel
from app.services import photo_dedup
from app.services.auth import create_session_token
from app.services.mercadopago import CheckoutPreference
from app.services.report_generator import recover_orphan_paid_payments

pytestmark = [pytest.mark.pg, pytest.mark.asyncio]


def _cliente() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba")


_PREFERENCIA = CheckoutPreference(
    preference_id="pref-1", init_point="https://mp.example/checkout", sandbox_init_point="https://mp.example/sb",
    external_reference="ext",
)


# ---------------------------------------------------------------------------
# Longitudes de columna


async def test_correo_del_comprador_demasiado_largo_se_rechaza_con_422_y_no_con_500(pg_factory) -> None:
    """`payer_email` no tenía validación: un valor de 330+ caracteres cifrado con Fernet excede VARCHAR(500).
    SQLite lo guarda; PostgreSQL lanzaba StringDataRightTruncation y el checkout respondía 500."""
    correo = "a" * 330 + "@example.com"
    with patch("app.api.payments.create_preference", new=AsyncMock(return_value=_PREFERENCIA)):
        async with _cliente() as cliente:
            r = await cliente.post("/api/payments/checkout", json={"tier": "basic", "payer_email": correo})
    assert r.status_code == 422
    async with pg_factory() as s:
        assert (await s.execute(select(Payment))).first() is None


async def test_el_correo_valido_mas_largo_cabe_cifrado_en_su_columna(pg_factory) -> None:
    """RFC 5321 §4.5.3.1: ruta de hasta 254 caracteres (local ≤ 64). Cifrada debe caber en VARCHAR(500)."""
    local = "c" * 64
    dominio = ".".join(["d" * 60, "e" * 60, "f" * 60, "g" * 3]) + ".mx"
    correo = f"{local}@{dominio}"[:254]
    assert len(correo) == 254
    with patch("app.api.payments.create_preference", new=AsyncMock(return_value=_PREFERENCIA)):
        async with _cliente() as cliente:
            r = await cliente.post("/api/payments/checkout", json={"tier": "basic", "payer_email": correo})
    assert r.status_code == 200, r.text
    async with pg_factory() as s:
        assert (await s.execute(select(Payment))).scalar_one().payer_email == correo


# ---------------------------------------------------------------------------
# Agregados del tablero


async def test_tablero_cuenta_por_nivel_de_riesgo_con_los_valores_del_pipeline(pg_factory) -> None:
    async with pg_factory() as s:
        usuario = User(email="lotero@example.com")
        s.add(usuario)
        await s.flush()
        for score, nivel in ((92, RiskLevel.GREEN), (55, RiskLevel.YELLOW), (20, RiskLevel.RED), (35, RiskLevel.RED)):
            s.add(ReportRecord(
                user_id=usuario.id, listing_hash=f"h{score}", score=score, risk_level=nivel.value,
                status=ReportStatus.UNLOCKED, report_json={}, expires_at=datetime.now(UTC) + timedelta(hours=1),
            ))
        s.add(Payment(user_id=usuario.id, amount_mxn=49.0, status=PaymentStatus.PAID,
                      mp_external_reference="ext-t1", paid_at=datetime.now(UTC)))
        await s.commit()
        token = create_session_token(usuario.id)

    async with _cliente() as cliente:
        r = await cliente.get("/api/auth/me/dashboard", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    resumen = r.json()["summary"]
    assert (resumen["high_risk_count"], resumen["medium_risk_count"], resumen["low_risk_count"]) == (2, 1, 1)
    assert resumen["avg_score"] == 50.5  # Decimal en PostgreSQL, convertido a float
    assert resumen["spent_mxn"] == 49.0


# ---------------------------------------------------------------------------
# Recuperación tras reinicio


async def test_recuperacion_tras_reinicio_con_timestamptz_y_not_in(pg_factory) -> None:
    async with pg_factory() as s:
        reciente = Payment(amount_mxn=49.0, status=PaymentStatus.PAID, mp_external_reference="r1",
                           paid_at=datetime.now(UTC) - timedelta(minutes=10))
        viejo = Payment(amount_mxn=49.0, status=PaymentStatus.PAID, mp_external_reference="r2",
                        paid_at=datetime.now(UTC) - timedelta(minutes=45))
        completo = Payment(amount_mxn=49.0, status=PaymentStatus.PAID, mp_external_reference="r3",
                           paid_at=datetime.now(UTC) - timedelta(minutes=5))
        s.add_all([reciente, viejo, completo])
        await s.flush()
        # Un preview SIN pago (payment_id NULL) en la subconsulta: con NOT IN y un NULL, nada coincidiría.
        s.add(ReportRecord(listing_hash="sin-pago", score=50, risk_level="yellow", report_json={},
                           expires_at=datetime.now(UTC) + timedelta(hours=1)))
        s.add(ReportRecord(listing_hash="completo", score=80, risk_level="green", status=ReportStatus.UNLOCKED,
                           report_json={}, expires_at=datetime.now(UTC) + timedelta(hours=1), payment_id=completo.id))
        await s.commit()
        esperado = reciente.id

    with (
        patch("app.services.report_generator.generate_report_for_payment", new=AsyncMock()),
        patch("app.services.report_generator.unlock_report_for_payment", new=AsyncMock()),
    ):
        assert await recover_orphan_paid_payments() == [esperado]


# ---------------------------------------------------------------------------
# pHash en BIGINT con signo


async def test_phash_de_64_bits_se_guarda_en_bigint_y_se_encuentra(pg_factory) -> None:
    """Un pHash con el bit 63 encendido no cabe en BIGINT sin la conversión a entero con signo; se prueba
    en los dos extremos y que la búsqueda por distancia de Hamming lo encuentra desde otro anuncio."""
    alto = photo_dedup._to_signed_64(2**64 - 1)          # 0xFFFF…FFFF → -1
    frontera = photo_dedup._to_signed_64(2**63)          # → -2**63, el mínimo de BIGINT
    async with pg_factory() as s:
        await photo_dedup.store_photo_hashes(s, "anuncio-a", [(alto, None), (frontera, None), (2**63 - 1, None)])
        await s.commit()
    async with pg_factory() as s:
        guardados = sorted((await s.execute(select(PhotoHash.phash))).scalars().all())
        assert guardados == [-(2**63), -1, 2**63 - 1]
        coincidencias = await photo_dedup.find_recycled_photos(s, [alto ^ 0b111], "anuncio-b")
    assert [(i, m["hamming"], m["listing_hash"]) for i, m in coincidencias] == [(0, 3, "anuncio-a")]
