"""Avisos de seguimiento a la base común (la «máquina»): quién llegó, quién pagó y a quién se le entregó.

Apagado mientras `MAQUINA_URL` esté vacía. Reglas que no se negocian:

- Nunca frena ni rompe el cobro: se manda en una tarea aparte, con tope de 2 segundos, y cualquier error sólo se anota.
- Nunca lleva datos del comprador ni del auto: ni correo, ni placa, ni VIN, ni texto del anuncio. `DATOS_PERMITIDOS`
  es la lista cerrada de lo que puede salir; lo demás se descarta aquí aunque alguien lo pase por error.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

APUESTA = "verificarro"
TOPE_SEG = 2.0
DATOS_PERMITIDOS = frozenset({"monto", "moneda", "referencia", "via", "motivo"})

# asyncio sólo guarda referencias débiles: sin esto el recolector puede llevarse un aviso a medio enviar.
_tareas: set[asyncio.Task] = set()


def avisar(tipo: str, *, visitante: str | None = None, **datos: Any) -> None:
    """Programa el aviso y regresa de inmediato. No lanza nunca."""
    try:
        s = get_settings()
        url = s.maquina_url.strip().rstrip("/")
        if not url:
            return
        if s.is_production and not url.startswith("https://"):
            logger.warning("Seguimiento apagado: MAQUINA_URL no usa https en producción")
            return
        cuerpo = {
            "apuesta": APUESTA,
            "tipo": tipo,
            "visitante": visitante or "servidor",
            "pagina": "servidor",
            "origen": "servidor",
            "datos": {k: v for k, v in datos.items() if k in DATOS_PERMITIDOS},
        }
        tarea = asyncio.get_running_loop().create_task(_enviar(url, s.maquina_clave, cuerpo))
        _tareas.add(tarea)
        tarea.add_done_callback(_tareas.discard)
    except Exception as exc:  # noqa: BLE001 — el seguimiento jamás interrumpe un pago
        logger.warning("Seguimiento: no se pudo programar %s (%s)", tipo, type(exc).__name__)


async def _enviar(url: str, clave: str, cuerpo: dict[str, Any]) -> None:
    try:
        async with asyncio.timeout(TOPE_SEG), httpx.AsyncClient() as cliente:
            res = await cliente.post(f"{url}/api/eventos", json=cuerpo, headers={"X-Clave": clave})
        if res.status_code >= 400:
            logger.warning("Seguimiento: %s contestó %s", cuerpo["tipo"], res.status_code)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Seguimiento: %s no salió (%s)", cuerpo["tipo"], type(exc).__name__)
