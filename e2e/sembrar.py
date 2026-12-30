"""Siembra la base del E2E: migra con Alembic (como producción) y carga datos conocidos por rol.

    python e2e/sembrar.py --estado /tmp/estado.json        (con DATABASE_URL=sqlite+aiosqlite:///<archivo>)

Los reportes se arman con las ENTRADAS de casos del oráculo (backend/tests/golden/score_golden.json) y se
califican con el código real: la pantalla debe mostrar el puntaje que el oráculo dice. El archivo de estado
lleva las sesiones por rol (JWT) y los tokens de sondeo de los pagos; nunca sale de la máquina.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
BACKEND = RAIZ / "backend"
sys.path.insert(0, str(BACKEND))

from app.analyzers import scoring  # noqa: E402
from app.api.payments import _make_polling_token  # noqa: E402
from app.db.models import Payment, PaymentStatus, ReportRecord, ReportStatus, User  # noqa: E402
from app.db.session import get_session_factory  # noqa: E402
from app.models.report import (  # noqa: E402
    DescriptionFinding,
    ListingData,
    PhotoFinding,
    PriceEstimate,
    Report,
    RepuveResult,
    RiskLevel,
    SellerFinding,
    Source,
)
from app.services.auth import create_session_token  # noqa: E402

ORACULO = json.loads((BACKEND / "tests" / "golden" / "score_golden.json").read_text(encoding="utf-8"))
CASOS = {c["id"]: c for c in ORACULO["casos"]}


def _reporte(caso_id: str, placa: str) -> Report:
    """Traduce las entradas del caso al modelo (sin calcular nada) y lo califica con las reglas reales."""
    entrada = CASOS[caso_id]["entrada"]
    precio = entrada.get("precio")
    reporte = Report(
        score=0, risk_level=RiskLevel.RED, summary="",
        listing=ListingData(
            source=Source.MERCADOLIBRE, title=f"Auto de prueba {placa}", price_mxn=180_000, year=2018,
            make="Nissan", model="Versa", kilometers=70_000, location="Guadalajara, Jalisco",
        ),
        repuve=RepuveResult(**(entrada.get("repuve") or {"queried": False}), plate=placa),
        price=(PriceEstimate(fair_price_mxn=precio["fair"], delta_pct=precio["delta_pct"], comparables_count=8)
               if precio else PriceEstimate(comparables_count=0)),
        photo_findings=[PhotoFinding(photo_index=i, issue="other", severity=s, note="hallazgo sembrado")
                        for i, s in enumerate(entrada.get("fotos", []))],
        description_findings=[DescriptionFinding(flag="other", severity=s, excerpt="texto sembrado")
                              for s in entrada.get("descripcion", [])],
        seller_findings=[SellerFinding(flag="other", severity=s, note="vendedor sembrado")
                         for s in entrada.get("vendedor", [])],
    )
    scoring.populate(reporte)
    esperado = CASOS[caso_id]["esperado"]
    if (reporte.score, reporte.risk_level.value) != (esperado["score"], esperado["riesgo"]):
        raise SystemExit(f"{caso_id}: el código ya no coincide con el oráculo; corre test_paridad_golden.py")
    return reporte


def _registro(reporte: Report, placa: str, *, usuario: str | None, pago: str | None,
              status: ReportStatus = ReportStatus.UNLOCKED) -> ReportRecord:
    return ReportRecord(
        user_id=usuario, listing_hash=f"e2e-{placa}", plate=placa, make="Nissan", model="Versa", year=2018,
        score=reporte.score, risk_level=reporte.risk_level.value, status=status,
        report_json=reporte.model_dump(mode="json"), expires_at=datetime.now(UTC) + timedelta(hours=24),
        payment_id=pago,
    )


async def sembrar() -> dict:
    ahora = datetime.now(UTC)
    async with get_session_factory()() as s:
        comprador = User(email="comprador@example.com", last_login_at=ahora)
        lotero = User(email="lotero@example.com", last_login_at=ahora)
        s.add_all([comprador, lotero])
        await s.flush()

        pagado = Payment(user_id=comprador.id, amount_mxn=49.0, tier="basic", status=PaymentStatus.PAID,
                         mp_external_reference="e2e-pagado", plate="RKA001A", paid_at=ahora)
        otro = Payment(user_id=comprador.id, amount_mxn=49.0, tier="basic", status=PaymentStatus.PAID,
                       mp_external_reference="e2e-otro", plate="JHS123A", paid_at=ahora)
        pendiente = Payment(amount_mxn=49.0, tier="basic", status=PaymentStatus.PENDING,
                            mp_external_reference="e2e-pendiente", plate="UKA001A")
        dealer = Payment(user_id=lotero.id, amount_mxn=1499.0, tier="dealer", status=PaymentStatus.PAID,
                         mp_external_reference="e2e-dealer", paid_at=ahora - timedelta(days=5))
        s.add_all([pagado, otro, pendiente, dealer])
        await s.flush()

        s.add_all([
            _registro(_reporte("G01-limpio", "HSA001A"), "HSA001A", usuario=comprador.id, pago=None),
            _registro(_reporte("G06-robado", "JHS123A"), "JHS123A", usuario=comprador.id, pago=otro.id),
            _registro(_reporte("G24-estafa-clasica-sin-robo", "RKA001A"), "RKA001A", usuario=comprador.id,
                      pago=pagado.id),
            _registro(_reporte("G05-frontera-rojo-39", "PFA001A"), "PFA001A", usuario=comprador.id, pago=None,
                      status=ReportStatus.PREVIEW),
            _registro(_reporte("G01-limpio", "WXA001A"), "WXA001A", usuario=lotero.id, pago=None),
        ])
        await s.commit()
        return {
            "sesiones": {
                "comprador": create_session_token(comprador.id),
                "lotero": create_session_token(lotero.id),
            },
            "sondeo": {
                "e2e-pagado": _make_polling_token(pagado.id, "e2e-pagado"),
                "e2e-pendiente": _make_polling_token(pendiente.id, "e2e-pendiente"),
            },
        }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--estado", required=True, type=Path)
    args = parser.parse_args()
    if not os.environ.get("DATABASE_URL", "").startswith("sqlite+aiosqlite:///"):
        raise SystemExit("El E2E sólo siembra una base SQLite desechable (DATABASE_URL=sqlite+aiosqlite:///…)")
    # El esquema sale de las migraciones, como en el arranque del contenedor de producción.
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, check=True)
    estado = asyncio.run(sembrar())
    args.estado.write_text(json.dumps(estado), encoding="utf-8")
    print(f"sembrado: 2 usuarios, 4 pagos, 5 reportes → {args.estado}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
