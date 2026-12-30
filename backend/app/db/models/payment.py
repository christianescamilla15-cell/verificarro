"""Tabla `payments` — registro de cada intento de pago vía Mercado Pago.

Flow de estados (pago único; tabla completa en `PAYMENT_TRANSITIONS`):
  pending → paid (webhook MP confirma) → refunded (raro)
  pending → failed (timeout, cancelación) → pending | paid (reintento)
  paid nunca regresa a pending/failed; refunded es terminal.

`mp_preference_id` es el ID de la Preference que crea el checkout.
`mp_payment_id` se popula cuando el webhook llega con el pago real.
`external_reference` es nuestro UUID local — lo enviamos a MP como
identificador opaco para que en el webhook podamos linkar.
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, ForeignKey, String, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.db.types import EncryptedString


class PaymentStatus(str, enum.Enum):
    PENDING = "pending"
    PAID = "paid"
    FAILED = "failed"
    REFUNDED = "refunded"


# Transiciones válidas de un pago único (webhook topic=payment).
#
# Un mismo `external_reference` puede recibir varios pagos de MP (tarjeta
# rechazada y reintento; ficha OXXO pendiente y luego tarjeta) y MP no
# garantiza el orden de los webhooks. De ahí las reglas:
# - failed → pending | paid: reintento legítimo del comprador.
# - paid → pending | failed: NO. Un webhook atrasado de otro intento no puede
#   desmarcar un pago acreditado cuyo reporte ya se desbloqueó (y al volver a
#   «paid» se re-encolaría el pipeline, cobrando otra vez el análisis IA).
# - refunded: terminal.
PAYMENT_TRANSITIONS: dict[PaymentStatus, frozenset[PaymentStatus]] = {
    PaymentStatus.PENDING: frozenset(
        {PaymentStatus.PAID, PaymentStatus.FAILED, PaymentStatus.REFUNDED}
    ),
    PaymentStatus.FAILED: frozenset({PaymentStatus.PENDING, PaymentStatus.PAID}),
    PaymentStatus.PAID: frozenset({PaymentStatus.REFUNDED}),
    PaymentStatus.REFUNDED: frozenset(),
}

# Suscripciones (webhook topic=preapproval): authorized → PAID,
# paused/pending → PENDING, cancelled → FAILED. La cancelación de un
# preapproval en MP es definitiva, así que FAILED es terminal; una pausa
# (PAID → PENDING) sí puede reanudarse.
SUBSCRIPTION_TRANSITIONS: dict[PaymentStatus, frozenset[PaymentStatus]] = {
    PaymentStatus.PENDING: frozenset({PaymentStatus.PAID, PaymentStatus.FAILED}),
    PaymentStatus.PAID: frozenset({PaymentStatus.PENDING, PaymentStatus.FAILED}),
    PaymentStatus.FAILED: frozenset(),
    PaymentStatus.REFUNDED: frozenset(),
}


def can_transition(
    current: PaymentStatus, new: PaymentStatus, *, subscription: bool = False,
) -> bool:
    """True si el webhook puede mover el pago de `current` a `new`.

    El mismo estado no es transición (los webhooks duplicados se atienden
    antes como no-op idempotente).
    """
    table = SUBSCRIPTION_TRANSITIONS if subscription else PAYMENT_TRANSITIONS
    return new in table[current]


async def transition_if_unchanged(
    session: AsyncSession,
    payment: "Payment",
    new: PaymentStatus,
    **values: object,
) -> bool:
    """Aplica `payment.status → new` sólo si en la base sigue en el estado que se leyó (compare-and-set).

    Devuelve True si ESTA llamada hizo la transición. Mercado Pago manda varias notificaciones del mismo pago
    casi juntas; con una asignación simple del ORM, dos entregas que leyeron `pending` a la vez escribían las
    dos `paid` y las dos encolaban el pipeline (doble costo de IA y, sin preview, dos reportes del mismo pago).
    En PostgreSQL (READ COMMITTED) el UPDATE de la segunda espera a la primera y, al reevaluar su WHERE,
    ya no encuentra la fila en `pending`: afecta 0 filas.
    """
    result = await session.execute(
        update(Payment)
        .where(Payment.id == payment.id, Payment.status == payment.status)
        .values(status=new, **values)
    )
    return result.rowcount == 1


class Payment(Base, TimestampMixin):
    __tablename__ = "payments"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    # Detalles del cobro
    amount_mxn: Mapped[float] = mapped_column(Float, nullable=False)
    tier: Mapped[str] = mapped_column(String(16), nullable=False, default="basic")
    status: Mapped[PaymentStatus] = mapped_column(
        Enum(PaymentStatus, native_enum=False, length=16),
        nullable=False, default=PaymentStatus.PENDING,
    )

    # Mercado Pago IDs
    mp_preference_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True, index=True
    )
    mp_payment_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True, index=True
    )
    mp_external_reference: Mapped[str] = mapped_column(
        String(36), nullable=False, unique=True
    )

    # Datos del listing que se va a analizar (snapshot del momento del checkout)
    listing_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    # MOD-032: PII encriptada at-rest con Fernet. Length 200 cubre el
    # plaintext típico (16 chars plate / 24 VIN / 100 char emails)
    # con el overhead de Fernet (~4× plaintext: IV + HMAC + base64).
    plate: Mapped[str | None] = mapped_column(EncryptedString(200), nullable=True)
    vin: Mapped[str | None] = mapped_column(EncryptedString(200), nullable=True)
    # Número de factura del auto (folio o UUID CFDI). Opcional al checkout.
    # Si se provee, el reporte incluye instrucciones explícitas para que el
    # comprador pida ver la factura física con ese folio. Fase B agregará
    # OCR + cross-validation; Fase C verificación SAT.
    invoice_number: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    # Email del comprador — encriptado at-rest. Si Postgres se filtra,
    # los emails NO quedan expuestos.
    payer_email: Mapped[str | None] = mapped_column(
        EncryptedString(500), nullable=True
    )

    paid_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    def __repr__(self) -> str:
        return (
            f"<Payment id={self.id} status={self.status.value} "
            f"amount=${self.amount_mxn} MXN>"
        )
