"""Un solo lugar para aplicar lo que dice Mercado Pago, y la conciliación que rescata pagos sin aviso.

Mercado Pago avisa por webhook. Si ese aviso se pierde (servidor caído, consulta fallida, aviso agotado), el comprador
pagó y nadie se entera. Por eso además se pregunta: al arrancar, cada `INTERVALO_SEG` y cuando el propio comprador
está esperando en la página de su pago.

Webhook y conciliación pasan por `apply_payment_info`: misma máquina de estados, misma verificación de monto y el mismo
compare-and-set, así que aunque coincidan sólo una de las dos entrega.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models import Payment, PaymentStatus, ReportRecord, ReportStatus
from app.db.models.payment import can_transition, transition_if_unchanged
from app.db.session import get_session_factory
from app.services import report_generator
from app.services.mercadopago import MpPaymentInfo, search_payments
from app.services.seguimiento import avisar

logger = logging.getLogger(__name__)

INTERVALO_SEG = 600
EDAD_MINIMA = timedelta(minutes=5)  # antes de eso, el webhook normal todavía puede llegar
EDAD_MAXIMA = timedelta(days=7)  # OXXO y SPEI pueden tardar días en acreditarse
FRENO_COMPRADOR_SEG = 20.0
TIERS_CON_REPORTE = ("basic", "premium")


@dataclass(frozen=True)
class Aplicado:
    """Qué pasó con el estado que reportó Mercado Pago."""

    ignored: str | None = None
    status: PaymentStatus | None = None
    payment_id: str | None = None
    has_preview: bool = False

    @property
    def entregar(self) -> bool:
        return self.status == PaymentStatus.PAID

    def respuesta(self) -> dict[str, Any]:
        if self.ignored:
            return {"ok": True, "ignored": self.ignored}
        return {"ok": True, "status": self.status.value if self.status else None}


def map_mp_status(mp_status: str) -> PaymentStatus:
    """Mapea estados de MP → `PaymentStatus` interno.

    MP devuelve: approved, pending, in_process, rejected, refunded,
    cancelled, charged_back. Consolidamos en 4 estados internos.
    """
    if mp_status == "approved":
        return PaymentStatus.PAID
    if mp_status in {"refunded", "charged_back"}:
        return PaymentStatus.REFUNDED
    if mp_status in {"rejected", "cancelled"}:
        return PaymentStatus.FAILED
    return PaymentStatus.PENDING


async def apply_payment_info(session: AsyncSession, info: MpPaymentInfo, *, via: str) -> Aplicado:
    """Aplica `info` al pago local y GUARDA antes de regresar.

    Quien llama encola la entrega cuando `entregar` es True. El commit va aquí a propósito: la entrega abre su propia
    sesión y, si el pago aún no está guardado, lo ve en `pending` y se retira sin generar nada.
    """
    if not info.external_reference:
        logger.warning("Payment %s no tiene external_reference, ignorando", info.payment_id)
        return Aplicado(ignored="no-external-reference")

    payment = (
        await session.execute(select(Payment).where(Payment.mp_external_reference == info.external_reference))
    ).scalar_one_or_none()
    if not payment:
        logger.warning("external_reference %s no existe en DB", info.external_reference)
        return Aplicado(ignored="unknown-external-reference")

    new_status = map_mp_status(info.status)
    if new_status == payment.status:
        return Aplicado(ignored="idempotent-duplicate", payment_id=payment.id)

    # Máquina de estados: un webhook atrasado (p. ej. la ficha OXXO pendiente de un intento previo) no puede regresar
    # un pago acreditado. Se contesta 200 para que MP no reintente.
    if not can_transition(payment.status, new_status):
        logger.warning(
            "Payment %s: transición inválida %s → %s (mp_payment=%s) ignorada",
            payment.id, payment.status.value, new_status.value, info.payment_id,
        )
        return Aplicado(ignored="invalid-transition", payment_id=payment.id)

    # M-3: amount verification antes de aceptar PAID. Si el `transaction_amount` que MP reporta NO coincide con lo que
    # cobramos en checkout, alguien creó una preferencia barata con nuestro `external_reference` para desbloquear un
    # reporte caro. Tolerancia 0.01 para evitar floating-point edge cases.
    if (
        new_status == PaymentStatus.PAID
        and info.transaction_amount is not None
        and abs(info.transaction_amount - payment.amount_mxn) > 0.01
    ):
        logger.warning(
            "Payment %s rechazado por amount mismatch: esperado=%s MP-reportado=%s — posible intento de fraude",
            payment.id, payment.amount_mxn, info.transaction_amount,
        )
        return Aplicado(ignored="amount-mismatch", payment_id=payment.id)

    payment_id, monto, referencia = payment.id, payment.amount_mxn, payment.mp_external_reference
    extra: dict[str, Any] = {"mp_payment_id": info.payment_id}
    if new_status == PaymentStatus.PAID:
        extra["paid_at"] = datetime.now(UTC)
    if not await transition_if_unchanged(session, payment, new_status, **extra):
        # Otra entrega del mismo aviso ya movió el pago: ella encola el pipeline, ésta no.
        logger.info("Payment %s: otra entrega ya aplicó %s; no se re-encola", payment_id, new_status.value)
        return Aplicado(ignored="concurrent-duplicate", payment_id=payment_id)

    has_preview = new_status == PaymentStatus.PAID and await payment_has_preview(session, payment_id)
    await session.commit()
    if new_status == PaymentStatus.PAID:
        logger.info("Payment %s confirmado por %s", payment_id, via)
        avisar("pago_ok", visitante=info.visitante, monto=monto, moneda="MXN", referencia=referencia, via=via)
    return Aplicado(status=new_status, payment_id=payment_id, has_preview=has_preview)


async def payment_has_preview(session: AsyncSession, payment_id: str) -> bool:
    """True si el Payment tiene un ReportRecord preview enlazado."""
    result = await session.execute(
        select(ReportRecord.id).where(
            ReportRecord.payment_id == payment_id,
            ReportRecord.status == ReportStatus.PREVIEW,
        )
    )
    return result.scalar_one_or_none() is not None


# ---------------------------------------------------------------------------
# Conciliación

_ultima_consulta: dict[str, float] = {}
_tareas: set[asyncio.Task] = set()


def _apartar(payment_id: str, intervalo: float) -> bool:
    """True si toca consultar este pago; deja anotado que ya se consultó.

    Revisar y anotar ocurren sin `await` en medio: dos corrutinas del mismo proceso no pueden pasar las dos.
    """
    ahora = time.monotonic()
    ultima = _ultima_consulta.get(payment_id)
    if ultima is not None and ahora - ultima < intervalo:
        return False
    _ultima_consulta[payment_id] = ahora
    return True


def _intervalo_por_edad(edad: timedelta) -> float:
    """Los pagos recientes se preguntan en cada vuelta; los viejos, menos (la mayoría son compras abandonadas)."""
    if edad < timedelta(hours=1):
        return INTERVALO_SEG * 0.9
    if edad < timedelta(days=1):
        return 55 * 60
    return 350 * 60


_PRECEDENCIA = (PaymentStatus.PAID, PaymentStatus.REFUNDED, PaymentStatus.PENDING, PaymentStatus.FAILED)


def choose_payment(infos: list[MpPaymentInfo]) -> MpPaymentInfo | None:
    """De varios intentos con la misma referencia, el que manda: acreditado > devuelto > pendiente > rechazado."""
    return min(infos, key=lambda i: _PRECEDENCIA.index(map_mp_status(i.status)), default=None)


async def reconcile_payment(payment_id: str, external_reference: str, *, via: str = "conciliacion") -> str:
    """Pregunta a Mercado Pago por un pago y aplica la respuesta. Devuelve qué pasó; no lanza por fallas de MP."""
    try:
        infos = await search_payments(external_reference)
    except RuntimeError as exc:
        logger.warning("Conciliación: Mercado Pago no contestó por %s: %s", payment_id, exc)
        return "sin-respuesta"
    info = choose_payment([i for i in infos if i.external_reference == external_reference])
    if info is None:
        return "sin-pagos"
    async with get_session_factory()() as session:
        aplicado = await apply_payment_info(session, info, via=via)
    if aplicado.entregar:
        logger.warning("Conciliación: se rescató el pago %s, que no tenía aviso", payment_id)
        entrega = (
            report_generator.unlock_report_for_payment if aplicado.has_preview
            else report_generator.generate_report_for_payment
        )
        _en_segundo_plano(entrega(payment_id))
    return aplicado.ignored or (aplicado.status.value if aplicado.status else "")


async def reconcile_pending_payments() -> dict[str, str]:
    """Pasa por los pagos sin acreditar de entre 5 minutos y 7 días. Devuelve {payment_id: resultado}.

    Incluye los `failed`: una tarjeta rechazada y luego otra aprobada comparten referencia, y puede faltar el segundo
    aviso.
    """
    ahora = datetime.now(UTC)
    async with get_session_factory()() as session:
        filas = (
            await session.execute(
                select(Payment.id, Payment.mp_external_reference, Payment.created_at)
                .where(
                    Payment.status.in_((PaymentStatus.PENDING, PaymentStatus.FAILED)),
                    Payment.tier.in_(TIERS_CON_REPORTE),
                    Payment.created_at >= ahora - EDAD_MAXIMA,
                    Payment.created_at <= ahora - EDAD_MINIMA,
                )
                .order_by(Payment.created_at.desc())
            )
        ).all()
    vigentes = {f.id for f in filas}
    for viejo in [k for k in _ultima_consulta if k not in vigentes]:
        if time.monotonic() - _ultima_consulta[viejo] > INTERVALO_SEG:
            del _ultima_consulta[viejo]

    resultados: dict[str, str] = {}
    for fila in filas:
        creado = fila.created_at if fila.created_at.tzinfo else fila.created_at.replace(tzinfo=UTC)
        if _apartar(fila.id, _intervalo_por_edad(ahora - creado)):
            resultados[fila.id] = await reconcile_payment(fila.id, fila.mp_external_reference)
    return resultados


def reconcile_while_buyer_waits(payment_id: str, external_reference: str) -> bool:
    """El comprador está viendo «Confirmando pago…»: pregunta ya, a lo más una vez cada 20 s, sin hacerlo esperar."""
    if not get_settings().mp_access_token or not _apartar(payment_id, FRENO_COMPRADOR_SEG):
        return False
    _en_segundo_plano(reconcile_payment(payment_id, external_reference, via="consulta_del_comprador"))
    return True


async def reconciliation_loop() -> None:
    """Corre mientras viva el servidor: concilia y reintenta entregas que se quedaron a medias."""
    while True:
        try:
            resultados = await reconcile_pending_payments()
            rescatados = sum(r == PaymentStatus.PAID.value for r in resultados.values())
            if rescatados:
                logger.warning("Conciliación: %d pagos rescatados de %d consultados", rescatados, len(resultados))
            await report_generator.recover_orphan_paid_payments(min_age=timedelta(minutes=3))
        except Exception:  # noqa: BLE001 — una vuelta fallida no apaga las siguientes
            logger.exception("Conciliación: la vuelta falló; se intenta en la siguiente")
        await asyncio.sleep(INTERVALO_SEG)


def _en_segundo_plano(corrutina) -> None:
    tarea = asyncio.get_running_loop().create_task(corrutina)
    _tareas.add(tarea)
    tarea.add_done_callback(_tareas.discard)
