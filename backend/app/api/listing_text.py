"""Revisión gratis del texto de un anuncio: `POST /api/anuncio/revisar`.

Sirve para cualquier anuncio que se pueda copiar (Facebook, WhatsApp, un grupo), no sólo Mercado Libre. Son las mismas
reglas del reporte (`description_analyzer`): no sale a la red, no usa IA y no guarda el texto.
"""

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.analyzers import description_analyzer
from app.models.report import DescriptionFinding
from app.rate_limit import limiter

router = APIRouter(tags=["anuncio"])


class ListingTextRequest(BaseModel):
    texto: str = Field(min_length=1, max_length=6000)


class ListingTextResponse(BaseModel):
    alertas: list[DescriptionFinding]


@router.post("/anuncio/revisar", response_model=ListingTextResponse)
@limiter.limit("30/minute;300/hour")
async def review_listing_text(request: Request, body: ListingTextRequest) -> ListingTextResponse:
    return ListingTextResponse(alertas=description_analyzer.analyze(body.texto))
