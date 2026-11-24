"""Enlace mágico contra PostgreSQL real: alta concurrente del usuario y consumo único del token.

Mismo método que `test_concurrencia_pg.py`: una tercera sesión toma un candado y la prueba espera en
`pg_stat_activity` a que las dos peticiones estén bloqueadas antes de su escritura.
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import func, select, text

from app.db.models import User
from app.services import auth as auth_service

from .test_concurrencia_pg import _cliente, _esperar_bloqueadas

pytestmark = [pytest.mark.pg, pytest.mark.asyncio]


async def test_dos_solicitudes_de_enlace_de_un_correo_nuevo_no_dan_500(pg_factory, pg_engine) -> None:
    """Doble toque en «Enviarme el enlace» con el servidor dormido (Render tarda 30-60 s en despertar): las dos
    peticiones ven que el usuario no existe y lo insertan. Antes la segunda respondía 500 (UniqueViolation)."""
    candado = pg_factory()
    # SHARE bloquea INSERT pero no SELECT: las dos peticiones leen «no existe» y se detienen al insertar.
    await candado.execute(text("LOCK TABLE users IN SHARE MODE"))

    enviar = AsyncMock()
    with patch("app.api.auth.send_magic_link_email", new=enviar):
        async with _cliente() as cliente:
            peticiones = [
                asyncio.create_task(cliente.post("/api/auth/request-link", json={"email": "nueva@example.com"}))
                for _ in range(2)
            ]
            await _esperar_bloqueadas(pg_engine, 2)
            await candado.commit()
            codigos = sorted([(await p).status_code for p in peticiones])
    await candado.close()

    assert codigos == [200, 200]
    async with pg_factory() as s:
        usuarios = (await s.execute(select(func.count()).select_from(User))).scalar_one()
    assert usuarios == 1
    assert enviar.await_count == 1  # la segunda cae en el enfriamiento: no manda otro correo


async def test_el_enlace_magico_se_consume_una_sola_vez_aunque_lleguen_dos_a_la_vez(pg_factory, pg_engine) -> None:
    """Regla P5 en el motor real: dos verificaciones simultáneas del mismo token → un JWT y un 401."""
    enlace = auth_service.generate_magic_link()
    async with pg_factory() as s:
        usuario = User(
            email="dueno@example.com", magic_link_hash=enlace["token_hash"], magic_link_expires_at=enlace["expires_at"]
        )
        s.add(usuario)
        await s.commit()
        usuario_id = usuario.id

    candado = pg_factory()
    await candado.execute(text("UPDATE users SET email = email WHERE id = :id"), {"id": usuario_id})
    cuerpo = {"email": "dueno@example.com", "token": enlace["token"]}
    async with _cliente() as cliente:
        peticiones = [asyncio.create_task(cliente.post("/api/auth/verify", json=cuerpo)) for _ in range(2)]
        await _esperar_bloqueadas(pg_engine, 2)
        await candado.commit()
        codigos = sorted([(await p).status_code for p in peticiones])
    await candado.close()
    assert codigos == [200, 401]
