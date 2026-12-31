"""La cadena de conexión tal como la entrega un proveedor externo (Neon), y una base que se duerme."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from app.config import Settings
from app.db.session import create_engine_for_url

pytestmark = pytest.mark.pg


@pytest.mark.asyncio
async def test_conecta_con_las_opciones_de_neon_y_sobrevive_a_que_la_base_cierre(url_pruebas: str) -> None:
    # `disable` porque la base de pruebas no usa TLS; lo que se prueba es que las opciones no truenen al conectar.
    cadena = url_pruebas.replace("+asyncpg", "") + "?sslmode=disable&channel_binding=prefer"
    url = Settings(DATABASE_URL=cadena).database_url_async
    engine, vigilante = create_engine_for_url(url), create_engine_for_url(url)
    try:
        async with engine.connect() as conn:
            guardada = (await conn.execute(text("SELECT pg_backend_pid()"))).scalar_one()
        async with vigilante.connect() as conn:  # la base se durmió: cierra la conexión que quedó guardada
            await conn.execute(text("SELECT pg_terminate_backend(:pid)"), {"pid": guardada})
        async with engine.connect() as conn:
            assert (await conn.execute(text("SELECT pg_backend_pid()"))).scalar_one() != guardada
    finally:
        await engine.dispose()
        await vigilante.dispose()
