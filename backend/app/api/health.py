import asyncio
import os
import time
from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app import __version__
from app.config import Settings, get_settings
from app.services.sat_verify import verify_cfdi

router = APIRouter(tags=["health"])

SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.get("/health")
async def health() -> dict:
    # Render pone RENDER_GIT_COMMIT: con él, el humo sabe si ya contesta la versión recién publicada.
    commit = os.environ.get("RENDER_GIT_COMMIT", "")[:7]
    return {"status": "ok", "version": __version__, "service": "verificarro", "commit": commit}


_SAT_TTL_SEC = 600.0
_sat_lock = asyncio.Lock()
_sat_last: dict[str, float | bool] = {}


@router.get("/health/sat")
async def health_sat(response: Response) -> dict:
    """¿Este servidor puede preguntarle al SAT?

    Pregunta por un folio inventado con el RFC genérico: «no encontrado» es la respuesta sana. Existe porque la consulta
    estuvo rota sin que nada avisara. Se pregunta a lo más una vez cada 10 minutos, la pidan cuantos la pidan.
    """
    async with _sat_lock:
        if not _sat_last or time.monotonic() - _sat_last["at"] > _SAT_TTL_SEC:
            result = await verify_cfdi("11111111-2222-3333-4444-555555555555", "XAXX010101000", "XAXX010101000", 1.0)
            _sat_last.update(at=time.monotonic(), ok=result.status == "no_encontrado")
    if not _sat_last["ok"]:
        response.status_code = 503
    return {"sat": "ok" if _sat_last["ok"] else "sin respuesta"}


@router.get("/api/config")
async def public_config(settings: SettingsDep) -> dict:
    """Configuración pública del servicio que el frontend consume.

    Solo expone toggles y datos no-secretos. El frontend lo usa para
    decidir qué CTAs mostrar (e.g., botón WhatsApp solo si hay número
    configurado).
    """
    wa_number = settings.whatsapp_support_number.strip()
    return {
        "whatsapp_enabled": bool(wa_number),
        "whatsapp_number": wa_number if wa_number else None,
        "pricing": {
            "basic_mxn": settings.price_basic_mxn,
            "premium_mxn": settings.price_premium_mxn,
            "search_mxn": settings.price_search_mxn,
            "dealer_mxn": settings.price_dealer_mxn,
        },
    }
