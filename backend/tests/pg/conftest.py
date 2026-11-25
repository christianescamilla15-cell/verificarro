"""Integración contra PostgreSQL real (el motor de producción en Render).

Por qué existe: el resto de la suite usa SQLite en memoria, que NO hace cumplir longitudes de VARCHAR, no tiene
candados de fila ni el nivel de aislamiento READ COMMITTED de PostgreSQL, y crea el esquema con
`Base.metadata.create_all` en lugar de las migraciones. Las trampas que viven en esa diferencia sólo se ven
aquí.

- `VERIFICARRO_PG_URL` apunta a la base administrativa (`postgresql+asyncpg://usuario@host:puerto/base`); el
  usuario debe poder crear bases (el `POSTGRES_USER` del contenedor oficial puede).
- Se crean dos bases desechables: `vf_pruebas` (migrada UNA vez a `head` con Alembic y vaciada antes de cada
  prueba) y `vf_migraciones` (cada prueba de migraciones la recrea desde cero).
- El esquema SIEMPRE sale de las migraciones, nunca de `create_all`: así se prueba lo que corre en producción.

Correr local:

    docker run -d --name vf-pg -e POSTGRES_USER=verificarro -e POSTGRES_DB=verificarro \
        -e POSTGRES_HOST_AUTH_METHOD=trust -p 127.0.0.1:55439:5432 postgres:16
    VERIFICARRO_PG_URL=postgresql+asyncpg://verificarro@127.0.0.1:55439/verificarro pytest -m pg tests/pg

(Base efímera con autenticación «trust», como en el CI: ninguna cadena de conexión lleva contraseña.)
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import get_settings
from app.db import session as db_session

BACKEND = Path(__file__).resolve().parents[2]
BASE_PRUEBAS = "vf_pruebas"
BASE_MIGRACIONES = "vf_migraciones"


def _url_admin() -> str:
    url = os.environ.get("VERIFICARRO_PG_URL", "").strip()
    if not url:
        # Sin base no hay prueba: falla en vez de saltarse (un job verde sin analizar nada no es verde).
        raise pytest.UsageError(
            "Las pruebas `pg` necesitan VERIFICARRO_PG_URL (postgresql+asyncpg://...). Ver tests/pg/conftest.py"
        )
    return url


def url_de(base: str) -> str:
    return make_url(_url_admin()).set(database=base).render_as_string(hide_password=False)


async def _recrear_base(base: str) -> None:
    admin = create_async_engine(_url_admin(), poolclass=NullPool, isolation_level="AUTOCOMMIT")
    async with admin.connect() as conn:
        await conn.execute(text(f'DROP DATABASE IF EXISTS "{base}" WITH (FORCE)'))
        await conn.execute(text(f'CREATE DATABASE "{base}"'))
    await admin.dispose()


@contextmanager
def entorno_alembic(url: str) -> Iterator[Config]:
    """Alembic lee la URL de `get_settings()` (con caché): se apunta a `url` mientras dura el bloque.

    `Config()` sin archivo evita que `env.py` llame a `fileConfig` y reconfigure el logging de pytest.
    """
    anterior = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    get_settings.cache_clear()
    cfg = Config()
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    try:
        yield cfg
    finally:
        if anterior is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = anterior
        get_settings.cache_clear()


def recrear_y_migrar(base: str, revision: str = "head") -> str:
    """Base vacía y migrada hasta `revision`. Devuelve su URL. Llamar desde código síncrono."""
    asyncio.run(_recrear_base(base))
    url = url_de(base)
    with entorno_alembic(url) as cfg:
        command.upgrade(cfg, revision)
    return url


@pytest.fixture(scope="session")
def url_pruebas() -> str:
    return recrear_y_migrar(BASE_PRUEBAS)


async def _vaciar(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        tablas = (
            await conn.execute(
                text(
                    "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
                    "AND tablename <> 'alembic_version'"
                )
            )
        ).scalars().all()
        if tablas:
            lista = ", ".join(f'"{t}"' for t in tablas)
            await conn.execute(text(f"TRUNCATE {lista} RESTART IDENTITY CASCADE"))


@pytest_asyncio.fixture
async def pg_engine(url_pruebas: str) -> AsyncIterator[AsyncEngine]:
    """Engine sobre la base migrada, vacía al empezar la prueba.

    NullPool: cada conexión es nueva y vive en el event loop de la prueba (asyncpg no comparte conexiones
    entre loops).
    """
    engine = create_async_engine(url_pruebas, poolclass=NullPool)
    await _vaciar(engine)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def pg_factory(pg_engine: AsyncEngine) -> AsyncIterator[async_sessionmaker]:
    """Session factory inyectada en el singleton de la app (las funciones bajo prueba abren sus sesiones)."""
    factory = async_sessionmaker(pg_engine, expire_on_commit=False)
    db_session._set_engine_for_tests(pg_engine, factory)
    yield factory
    db_session.reset_engine_for_tests()
