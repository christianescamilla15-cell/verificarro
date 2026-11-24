"""reports.rules_version

Revision ID: f2c8a6d1b3e7
Revises: e5b7d2a9c4f1
Create Date: 2026-11-25 10:30:00.000000

Versión del modelo de reglas (huella del código de los analizadores + modelo de visión) con la que se calculó
cada reporte. La caché de 24 h por anuncio sólo reusa reportes de la misma versión: antes, un cambio de reglas
seguía sirviendo durante un día puntajes calculados con las reglas viejas. Los reportes existentes quedan en
NULL y nunca se reusan como caché; su contenido no se toca.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'f2c8a6d1b3e7'
down_revision: Union[str, None] = 'e5b7d2a9c4f1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('reports', sa.Column('rules_version', sa.String(length=32), nullable=True))


def downgrade() -> None:
    op.drop_column('reports', 'rules_version')
