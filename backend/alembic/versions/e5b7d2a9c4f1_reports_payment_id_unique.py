"""reports.payment_id único

Revision ID: e5b7d2a9c4f1
Revises: d8e2a5c91f0b
Create Date: 2026-11-25 10:00:00.000000

Un pago tiene a lo más un reporte. Sin este índice, dos entregas simultáneas del webhook de Mercado Pago
(MP reintenta y manda `payment.created` y `payment.updated` casi juntos) encolaban dos veces el pipeline y,
en el flujo sin preview, insertaban dos reportes para el mismo pago: después `/api/payments/{ref}` fallaba con
`MultipleResultsFound` (500) para ese comprador.

Si producción ya tiene duplicados la migración NO los borra ni los desliga en silencio: se detiene con la lista
para decidir a mano (el reporte que se conserva es el que vio el comprador). Render deja corriendo la versión
anterior mientras tanto.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'e5b7d2a9c4f1'
down_revision: Union[str, None] = 'd8e2a5c91f0b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    duplicados = op.get_bind().execute(
        sa.text(
            "SELECT payment_id, count(*) AS n FROM reports WHERE payment_id IS NOT NULL "
            "GROUP BY payment_id HAVING count(*) > 1"
        )
    ).fetchall()
    if duplicados:
        lista = ", ".join(f"{fila.payment_id} ({fila.n})" for fila in duplicados[:20])
        raise RuntimeError(
            f"{len(duplicados)} pago(s) con más de un reporte: {lista}. Revisa cada uno con "
            "`SELECT id, status, created_at FROM reports WHERE payment_id = '<pago>' ORDER BY created_at`, "
            "deja ligado el reporte que vio el comprador (UPDATE reports SET payment_id = NULL en los demás) "
            "y vuelve a desplegar."
        )
    op.create_index('uq_reports_payment_id', 'reports', ['payment_id'], unique=True)


def downgrade() -> None:
    op.drop_index('uq_reports_payment_id', table_name='reports')
