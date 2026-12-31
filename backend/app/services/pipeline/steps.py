"""I/O step runners del pipeline completo — paralelizables vía asyncio.gather.

Cada `_resolve_*` resuelve UN aspecto del reporte (listing scrape, REPUVE,
precio, fotos, EXIF, cross-listings) y es failure-tolerant: si falla, log
+ retorna un valor vacío/sentinel en lugar de tumbar todo el pipeline.

`run_pipeline` (orchestrator.py) los corre en paralelo con `asyncio.gather`
y compone el `Report` final con los resultados.
"""

import logging

from app.analyzers import (
    exif_analyzer,
    photo_analyzer,
    price_estimator,
)
from app.config import get_settings
from app.models.report import (
    AnalyzeRequest,
    CrossListingModel,
    ExifFindingModel,
    ListingData,
    PhotoFinding,
    PriceEstimate,
    RepuveResult,
    Source,
)
from app.scrapers import mercadolibre, ml_search, repuve
from app.scrapers.multi_marketplace import find_cross_listings
from app.services.photo_fetcher import fetch_photos
from app.services.pipeline._preview import pending_repuve

logger = logging.getLogger(__name__)


async def resolve_listing(req: AnalyzeRequest) -> ListingData:
    """Devuelve el ListingData a partir de la liga, de lo que pegó el comprador (`manual_listing`), o de los dos.

    Con liga de Mercado Libre manda lo que dice la liga y lo pegado llena lo que falte. Si la liga no se puede leer
    (otro dominio, Mercado Libre no contesta, «verifica que eres humano»), se usa lo pegado. Sólo es error si no hay
    absolutamente nada que revisar.
    """
    typed = _from_manual(req)
    if req.url is None or req.source != Source.MERCADOLIBRE:
        if typed is None:
            raise ValueError("Se requiere `url` (Mercado Libre) o `manual_listing` (Facebook).")
        return typed

    try:
        read = await mercadolibre.scrape(str(req.url))
    except Exception as exc:  # noqa: BLE001
        logger.warning("No se pudo leer el anuncio de Mercado Libre: %s", exc)
        read = None
    if read is not None and (read.price_mxn or read.description or read.photo_urls):
        return _complete(read, typed) if typed else read

    if typed is None or not (typed.make or typed.description or req.plate or req.vin or req.invoice_extra):
        raise ValueError("No pude leer el anuncio de Mercado Libre.")
    return typed if typed.make else typed.model_copy(update={"title": "(no pudimos abrir la liga del anuncio)"})


def _from_manual(req: AnalyzeRequest) -> ListingData | None:
    ml = req.manual_listing
    if ml is None:
        return None
    return ListingData(
        source=req.source,
        source_url=str(req.url) if req.url else None,
        title=ml.title,
        price_mxn=ml.price_mxn,
        year=ml.year,
        make=ml.make,
        model=ml.model,
        kilometers=ml.kilometers,
        location=ml.location,
        description=ml.description,
        seller_name=ml.seller_name,
        photo_urls=[str(u) for u in ml.photo_urls],
    )


def _complete(read: ListingData, typed: ListingData) -> ListingData:
    """Lo leído en la liga, con los huecos llenos de lo pegado y los dos textos: pueden decir cosas distintas."""
    fields = ("price_mxn", "year", "make", "model", "kilometers", "location", "seller_name")
    filled: dict[str, object] = {f: getattr(typed, f) for f in fields if not getattr(read, f)}
    if " ".join(typed.description.split()) not in " ".join(read.description.split()):
        filled["description"] = f"{read.description}\n\n{typed.description}".strip()
    return read.model_copy(update=filled)


async def resolve_repuve(req: AnalyzeRequest) -> RepuveResult:
    """Consulta REPUVE oficial. Failure tolerant.

    Tres modos:
    1. `repuve_manual` set → usuario ya consultó manual, eso gana
    2. Sin plate ni VIN → no podemos consultar, retorna queried=False
    3. Default: scrape repuve.gob.mx con captcha-aware fallback
    """
    if req.repuve_manual is not None:
        seen = req.repuve_manual if req.repuve_manual.source == "captura" else req
        return RepuveResult(
            queried=True,
            plate=seen.plate,
            vin=seen.vin,
            is_stolen=req.repuve_manual.is_stolen,
            has_legal_status=req.repuve_manual.has_legal_status,
            source=req.repuve_manual.source,
            raw_status="manual",
        )

    if not req.plate and not req.vin:
        return RepuveResult(queried=False, error="Sin placa ni NIV")
    if not get_settings().repuve_auto:
        return pending_repuve(req.plate, req.vin)

    try:
        return await repuve.query(plate=req.plate, vin=req.vin)
    except Exception as exc:  # noqa: BLE001
        logger.exception("REPUVE query falló")
        return RepuveResult(
            queried=False,
            plate=req.plate,
            vin=req.vin,
            error=f"Error inesperado en REPUVE: {exc}",
        )


async def resolve_price(listing: ListingData) -> PriceEstimate:
    """Trae comparables de ML Motors search y calcula precio justo.

    Sin marca, modelo, año o precio no hay con qué comparar: el reporte dice cuál falta (`unreviewed_parts`).
    """
    if not (listing.make and listing.model and listing.year and listing.price_mxn):
        return PriceEstimate(comparables_count=0, sources=[])

    try:
        comparables = await ml_search.find_comparables(
            listing.make, listing.model, limit=50
        )
    except Exception:  # noqa: BLE001
        logger.exception("ML search comparables falló")
        return PriceEstimate(comparables_count=0, sources=[])

    return price_estimator.estimate(
        listing, comparables, sources=["mercadolibre"]
    )


async def resolve_photos(listing: ListingData) -> list[PhotoFinding] | None:
    """Analiza las primeras N fotos con Claude visión. None si no se pudo revisar ninguna: no es lo mismo que «limpias»."""
    if not listing.photo_urls:
        return None
    try:
        return await photo_analyzer.analyze_photos(listing.photo_urls)
    except Exception:  # noqa: BLE001
        logger.exception("Photo analyzer falló")
        return None


async def resolve_cross_listings(listing: ListingData) -> list[CrossListingModel]:
    """Busca el mismo make+model+year en otros marketplaces MX.

    Solo corre si tenemos make/model — sin eso no podemos buscar.
    Si todos los providers fallan, devuelve lista vacía sin tumbar
    el pipeline.
    """
    if not listing.make or not listing.model:
        return []

    try:
        result = await find_cross_listings(
            make=listing.make,
            model=listing.model,
            year=listing.year if listing.year > 0 else None,
        )
    except Exception:  # noqa: BLE001
        logger.exception("Multi-marketplace search falló")
        return []

    return [
        CrossListingModel(
            marketplace=cl.marketplace,
            title=cl.title,
            price_mxn=cl.price_mxn,
            url=cl.url,
            location=cl.location,
            photos=cl.photos,
            seller_name=cl.seller_name,
            notes=cl.notes,
        )
        for cl in result.listings
    ]


async def resolve_exif(listing: ListingData) -> list[ExifFindingModel]:
    """Descarga las fotos y extrae EXIF para detectar edición/duplicados.

    En la práctica las fotos de ML Motors vienen sin EXIF (el CDN la
    quita), entonces esto rinde más en upload manual. Si todas las
    descargas fallan, regresa lista vacía sin tumbar el pipeline.

    MOD-016: el analyzer regresa directamente `ExifFindingModel` (Pydantic).
    Antes había un mapper inline aquí que duplicaba campos del dataclass
    al espejo Pydantic — ya no es necesario.
    """
    if not listing.photo_urls:
        return []
    try:
        bytes_list = await fetch_photos(listing.photo_urls[:6])
        metadatas = [exif_analyzer.extract_metadata(b) for b in bytes_list]
        return exif_analyzer.analyze_batch(
            metadatas, listing_year=listing.year
        )
    except Exception:  # noqa: BLE001
        logger.exception("EXIF analyzer falló")
        return []
