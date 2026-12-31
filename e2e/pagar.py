"""Paga (en la base desechable del E2E) el reporte de una visita y lo entrega con el código real.

Sustituye a Mercado Pago y a las páginas de precios (contestan «nada»). Con RUN_LIVE_SAT=1 pregunta al SAT de verdad; si
no, contesta un doble «Vigente».
Imprime la referencia del pago y su token de sondeo, que es lo que el navegador guarda al comprar.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy import select  # noqa: E402

from app.api.payments import make_polling_token  # noqa: E402
from app.db.models import Payment, PaymentStatus, ReportRecord  # noqa: E402
from app.db.session import get_session_factory  # noqa: E402
from app.services.report_generator import unlock_report_for_payment  # noqa: E402
from app.scrapers.multi_marketplace import CrossListingResult  # noqa: E402
from app.services.sat_verify import SatVerifyResult  # noqa: E402


async def pagar(report_id: str) -> dict:
    ref = f"e2e-{report_id[:12]}"
    async with get_session_factory()() as s:
        reporte = (await s.execute(select(ReportRecord).where(ReportRecord.id == report_id))).scalar_one()
        pago = Payment(amount_mxn=49.0, tier="basic", status=PaymentStatus.PAID, mp_external_reference=ref,
                       plate=reporte.plate, vin=reporte.vin, paid_at=datetime.now(UTC))
        s.add(pago)
        await s.flush()
        reporte.payment_id = pago.id
        await s.commit()
        pago_id = pago.id
    dobles = {
        "app.services.pipeline.steps.ml_search.find_comparables": [],
        "app.services.pipeline.steps.find_cross_listings": CrossListingResult(),
        "app.analyzers.vin_check.nhtsa_decode": None,
    }
    if os.environ.get("RUN_LIVE_SAT") != "1":
        dobles["app.services.pipeline.invoice.verify_cfdi"] = SatVerifyResult(queried=True, status="vigente")
    with ExitStack() as pila:
        for nombre, respuesta in dobles.items():
            pila.enter_context(patch(nombre, new=AsyncMock(return_value=respuesta)))
        await unlock_report_for_payment(pago_id)
    return {"ref": ref, "token": make_polling_token(pago_id, ref)}


if __name__ == "__main__":
    if not os.environ.get("DATABASE_URL", "").startswith("sqlite+aiosqlite:///"):
        raise SystemExit("Sólo paga en una base SQLite desechable")
    print("PAGO " + json.dumps(asyncio.run(pagar(sys.argv[1]))))
