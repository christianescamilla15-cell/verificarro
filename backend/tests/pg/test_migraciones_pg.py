"""Migraciones de Alembic contra PostgreSQL real.

Razones (la capa de pruebas que más defectos atrapa en un sistema con base de datos):
- Producción arranca con `alembic upgrade head` (Dockerfile): si la cadena no llega de cero a la última, el
  contenedor no levanta. El resto de la suite crea el esquema con `create_all`, que esconde cualquier deriva
  entre modelos y migraciones.
- La reversa del RUNBOOK es `alembic downgrade -1`: se prueba de verdad, con datos donde la migración los toca.
"""

from __future__ import annotations

import asyncio

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

import app.db.models  # noqa: F401  (registra todas las tablas en la metadata)
from app.db.base import Base
from app.db.models import Payment

from .conftest import BASE_MIGRACIONES, entorno_alembic, recrear_y_migrar

pytestmark = pytest.mark.pg


async def _diferencias_con_modelos(url: str) -> list:
    engine = create_async_engine(url, poolclass=NullPool)
    async with engine.connect() as conn:
        def comparar(sync_conn):
            ctx = MigrationContext.configure(sync_conn, opts={"compare_type": True})
            return compare_metadata(ctx, Base.metadata)

        diferencias = await conn.run_sync(comparar)
    await engine.dispose()
    return diferencias


async def _consulta(url: str, sql: str, **params):
    engine = create_async_engine(url, poolclass=NullPool)
    async with engine.connect() as conn:
        filas = (await conn.execute(text(sql), params)).mappings().all()
    await engine.dispose()
    return filas


async def _ejecutar(url: str, sql: str, **params) -> None:
    engine = create_async_engine(url, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.execute(text(sql), params)
    await engine.dispose()


def _revisiones_de_head_a_base(cfg) -> list[str]:
    script = ScriptDirectory.from_config(cfg)
    return [rev.revision for rev in script.walk_revisions("base", "heads")]


def test_de_cero_a_head_el_esquema_es_el_de_los_modelos() -> None:
    """La cadena completa corre en PostgreSQL y el resultado no difiere de los modelos (tipos incluidos)."""
    url = recrear_y_migrar(BASE_MIGRACIONES)
    assert asyncio.run(_diferencias_con_modelos(url)) == []


def test_cada_migracion_baja_y_vuelve_a_subir() -> None:
    """Desde head, cada `downgrade -1` corre hasta base y la subida posterior deja el mismo esquema."""
    url = recrear_y_migrar(BASE_MIGRACIONES)
    with entorno_alembic(url) as cfg:
        revisiones = _revisiones_de_head_a_base(cfg)
        assert len(revisiones) >= 6, revisiones
        for _ in revisiones:
            command.downgrade(cfg, "-1")
        assert asyncio.run(_consulta(url, "SELECT version_num FROM alembic_version")) == []
        command.upgrade(cfg, "head")
    assert asyncio.run(_diferencias_con_modelos(url)) == []


def test_cifrado_de_pii_con_datos_reales_ida_y_vuelta() -> None:
    """d8e2a5c91f0b cifra placa, VIN y correo de los pagos existentes; su downgrade los devuelve en claro.

    Placa con el formato de la NOM-001-SCT-2-2016 (entidad federativa, AAA-000-A) y el VIN de ejemplo de
    49 CFR 565.15(c): el dato que llega a esa tabla en producción.
    """
    url = recrear_y_migrar(BASE_MIGRACIONES, "b6c9f1d4e3a2")
    asyncio.run(
        _ejecutar(
            url,
            "INSERT INTO payments (id, amount_mxn, tier, status, mp_external_reference, plate, vin, "
            "payer_email, created_at, updated_at) VALUES ('p-1', 49, 'basic', 'PENDING', 'ext-1', "
            "'HSA001A', '1G4AH59H45G118341', 'comprador@example.com', now(), now())",
        )
    )

    with entorno_alembic(url) as cfg:
        command.upgrade(cfg, "d8e2a5c91f0b")
        crudo = asyncio.run(_consulta(url, "SELECT plate, vin, payer_email FROM payments"))[0]
        assert all(str(v).startswith("gAAAAA") for v in crudo.values()), "quedó PII en claro"

        async def leer_por_orm():
            engine = create_async_engine(url, poolclass=NullPool)
            async with async_sessionmaker(engine)() as s:
                pago = (await s.execute(select(Payment))).scalar_one()
                valores = (pago.plate, pago.vin, pago.payer_email)
            await engine.dispose()
            return valores

        assert asyncio.run(leer_por_orm()) == ("HSA001A", "1G4AH59H45G118341", "comprador@example.com")

        command.downgrade(cfg, "-1")
        en_claro = asyncio.run(_consulta(url, "SELECT plate, vin, payer_email FROM payments"))[0]
        assert dict(en_claro) == {
            "plate": "HSA001A",
            "vin": "1G4AH59H45G118341",
            "payer_email": "comprador@example.com",
        }

