"""Tabla `reports` — cache de reportes generados por el pipeline.

El reporte completo se serializa como JSON en `report_json` (no se
normaliza en columnas porque la estructura de `Report` evoluciona — D5
agregó `photo_findings`, D6 agregó text findings, D7 agregó `vin_check`).
Mantener el JSON entero permite migraciones de schema sin tocar la DB.

Las columnas dedicadas son las que se usan para queries / analytics:
- `score`, `risk_level` para ranking
- `make`, `model`, `year` para búsqueda
- `source_url` para deduplicación (mismo URL → mismo reporte cacheado
  por 24h)

## Status (2026-05-01 scan-first rework)

`status` distingue dos fases del mismo registro:

- `preview` — generado al escanear placa, contiene solo score + verdict
  + REPUVE básico. Visible sin pagar.
- `unlocked` — tras Payment confirmado, el background task corre el
  pipeline completo y reescribe `report_json`.

Esto permite que el `report_id` sea estable desde el primer momento
(URL `/preview/{id}` no cambia tras el pago).
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class ReportStatus(str, enum.Enum):
    PREVIEW = "preview"
    UNLOCKED = "unlocked"


class ReportRecord(Base, TimestampMixin):
    """Reporte generado por `run_pipeline`. Cacheado 24h por URL."""

    __tablename__ = "reports"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    # Identificación del listing — si dos requests piden la misma URL
    # dentro de 24h, devolvemos el reporte cacheado.
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    listing_hash: Mapped[str] = mapped_column(
        String(64), nullable=False, index=True
    )

    # Datos rápidos para queries / analytics
    make: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    price_mxn: Mapped[float | None] = mapped_column(nullable=True)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False)

    # preview (gratis, solo placa + REPUVE) | unlocked (tras pago, full pipeline)
    status: Mapped[ReportStatus] = mapped_column(
        Enum(ReportStatus, native_enum=False, length=16),
        nullable=False, default=ReportStatus.PREVIEW,
    )

    # Datos del scan inicial (preview) — preservados al unlock
    plate: Mapped[str | None] = mapped_column(String(16), nullable=True)
    vin: Mapped[str | None] = mapped_column(String(24), nullable=True)

    # JSON completo del Report (Pydantic .model_dump(mode="json"))
    report_json: Mapped[dict] = mapped_column(JSON, nullable=False)

    # Cache expiration (24h por default, los precios y REPUVE cambian)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    # Vinculación con Payment cuando el reporte fue pagado. Un pago tiene a lo más UN reporte
    # (`uq_reports_payment_id`): dos entregas simultáneas del webhook de MP no pueden duplicarlo.
    payment_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("payments.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Versión del modelo de reglas que produjo `score` / `report_json` (huella del código de los
    # analizadores + modelo de visión, `app/analyzers/rules_version.py`). La caché de 24 h sólo reusa
    # reportes de la MISMA versión; un reporte entregado conserva la suya aunque las reglas cambien.
    # NULL = reporte anterior a la columna (nunca se reusa como caché).
    rules_version: Mapped[str | None] = mapped_column(String(32), nullable=True)

    __table_args__ = (
        Index("ix_reports_listing_hash_expires", "listing_hash", "expires_at"),
        Index("ix_reports_user_created", "user_id", "created_at"),
        Index("ix_reports_status", "status"),
        # Único sin filtro: PostgreSQL y SQLite tratan los NULL como distintos (previews sin pago).
        Index("uq_reports_payment_id", "payment_id", unique=True),
    )

    def __repr__(self) -> str:
        return (
            f"<Report id={self.id} status={self.status.value} "
            f"score={self.score} risk={self.risk_level}>"
        )
