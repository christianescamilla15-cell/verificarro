"""Invoice / CFDI helpers para el pipeline.

Tres fases:
- **A** (declarativa): el comprador escribe el `invoice_number` que el
  vendedor le dijo. Reporte muestra "pídela y compárala con este folio".
- **B** (smart scanner): si el smart scanner extrajo `invoice_extra`
  del CFDI, se enriquece el `InvoiceData` con folio_fiscal_uuid, RFCs,
  fecha, total. Cross-validación contra listing detecta discrepancias.
- **C** (SAT verify): si hay UUID + RFCs + total, se pregunta al SAT y se
  guarda `sat_status` (vigente / cancelado / no_coincide / no_encontrado).
  `sat_finding` lo traduce a bandera según qué tan exactos son los datos.
"""

import logging
import re
from datetime import UTC, datetime

from app.models.report import AnalyzeRequest, DescriptionFinding, InvoiceData
from app.services.sat_verify import RFC_RE, UUID_RE, verify_cfdi

logger = logging.getLogger(__name__)

_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


def build_invoice_data(req: AnalyzeRequest) -> InvoiceData | None:
    """Construye `InvoiceData` desde el AnalyzeRequest (Fases A + B).

    Devuelve None si no hay invoice_number ni invoice_extra (caso normal
    cuando el comprador no declaró factura).
    """
    invoice_number = req.invoice_number.strip() if req.invoice_number else None
    invoice_extra = req.invoice_extra or {}

    if not invoice_number and not invoice_extra:
        return None

    # Si invoice_extra tiene folio_fiscal_uuid, lo preferimos como
    # invoice_number (es el campo más autoritativo).
    extra_uuid = invoice_extra.get("folio_fiscal_uuid")
    if extra_uuid and not invoice_number:
        invoice_number = extra_uuid

    # Detección rudimentaria: si parece UUID v4, lo marcamos como folio
    # fiscal CFDI; si no, como invoice_number genérico.
    folio_fiscal_uuid = None
    if invoice_number and _UUID_RE.match(invoice_number):
        folio_fiscal_uuid = invoice_number
    if extra_uuid:
        # El folio leído viene con SU total y SUS RFC. Mezclarlo con otro escrito a mano haría que el SAT conteste
        # «no coincide» sobre una factura buena.
        folio_fiscal_uuid = extra_uuid

    fecha_dt = None
    fecha_raw = invoice_extra.get("fecha")
    if fecha_raw:
        try:
            fecha_dt = datetime.fromisoformat(str(fecha_raw))
        except (ValueError, TypeError):
            pass

    total_raw = invoice_extra.get("total")
    total_mxn = None
    if total_raw is not None:
        try:
            total_mxn = float(total_raw)
        except (TypeError, ValueError):
            pass

    return InvoiceData(
        invoice_number=invoice_number,
        folio_fiscal_uuid=folio_fiscal_uuid,
        rfc_emisor=invoice_extra.get("rfc_emisor"),
        rfc_receptor=invoice_extra.get("rfc_receptor"),
        fecha=fecha_dt,
        total_mxn=total_mxn,
        marca=invoice_extra.get("marca"),
        modelo=invoice_extra.get("modelo"),
        ano=invoice_extra.get("ano"),
        niv=invoice_extra.get("niv"),
        leido_de=invoice_extra.get("leido_de"),
        notes=(
            "Pide la factura ORIGINAL y compara el folio, los RFC y el total "
            "impresos con los de este reporte. Revisa que marca, modelo, año "
            "y NIV sean los del auto que ves. Si quien vende no es a quien se "
            "le facturó, pide los endosos. El SAT confirma que la factura "
            "existe; no confirma quién es hoy el dueño ni si el auto debe algo."
        ),
    )


async def build_invoice_data_with_verification(
    req: AnalyzeRequest,
) -> InvoiceData | None:
    """Construye `InvoiceData` y, si hay datos suficientes, consulta SAT (Fase C).

    Si el invoice_extra trae folio_fiscal_uuid + RFCs + total, dispara
    SAT verify y enriquece el InvoiceData con `sat_status` y
    `sat_checked_at`.

    Failure tolerant: SAT no responde → seguimos con sat_status=None
    (educativo en lugar de validado).
    """
    invoice_data = build_invoice_data(req)
    return await ask_sat(invoice_data) if invoice_data and can_ask_sat(invoice_data) else invoice_data


def can_ask_sat(invoice: InvoiceData) -> bool:
    """¿Están, y con la forma que piden, los cuatro datos que lleva la consulta al SAT?"""
    rfcs = (invoice.rfc_emisor, invoice.rfc_receptor)
    return bool(
        invoice.total_mxn and UUID_RE.fullmatch(invoice.folio_fiscal_uuid or "")
        and all(RFC_RE.fullmatch((rfc or "").strip().upper()) for rfc in rfcs)
    )


async def ask_sat(invoice: InvoiceData) -> InvoiceData:
    """La factura con lo que contestó el SAT, o igual que llegó si no contestó."""
    try:
        sat = await verify_cfdi(
            invoice.folio_fiscal_uuid or "", invoice.rfc_emisor or "", invoice.rfc_receptor or "",
            float(invoice.total_mxn or 0),
        )
    except Exception:  # noqa: BLE001
        logger.exception("SAT verify falló")
        return invoice
    if not sat.queried or sat.status in (None, "error"):
        return invoice
    return invoice.model_copy(update={"sat_status": sat.status, "sat_checked_at": datetime.now(UTC)})


def sat_finding(invoice: InvoiceData) -> DescriptionFinding | None:
    """Bandera según lo que contestó el SAT. Vigente o sin respuesta: ninguna.

    Si los datos salieron de una foto o se escribieron a mano, «no encontrada» y «no coincide» también pueden ser un
    carácter mal leído. Con el QR no: son los datos exactos, y sólo entonces la bandera es grave.
    """
    exact = invoice.leido_de == "qr"
    recheck = "" if exact else " Puede ser un carácter mal leído: escanea el código QR de la factura para confirmarlo."
    if invoice.sat_status == "cancelado":
        severity, text = "high", (
            f"El SAT dice que la factura {invoice.folio_fiscal_uuid} está CANCELADA. Una factura cancelada no "
            "respalda la venta: pide la que la sustituye antes de pagar."
        )
    elif invoice.sat_status == "no_coincide":
        severity, text = "high" if exact else "medium", (
            f"El SAT sí tiene el folio {invoice.folio_fiscal_uuid}, pero con otro RFC u otro total. Así se ve una "
            f"factura real a la que le cambiaron datos.{recheck}"
        )
    elif invoice.sat_status == "no_encontrado":
        severity, text = "high" if exact else "medium", (
            f"El SAT no tiene ninguna factura con el folio {invoice.folio_fiscal_uuid}. No pagues hasta que el "
            f"vendedor lo aclare.{recheck}"
        )
    else:
        return None
    return DescriptionFinding(flag="vague_history", severity=severity, excerpt=text)


def build_questions_for_seller(
    invoice_data: InvoiceData | None,
) -> list[str]:
    """3-4 preguntas clave que el comprador debe hacer al vendedor.

    Si el comprador conoce el invoice_number, lo incluimos en una pregunta
    específica para que pida ver la factura física y compare folio.
    """
    base = [
        "¿Tienes la factura original y el endoso completo? Quiero verla "
        "antes de pagar cualquier cosa.",
        "¿Me dejas verificarlo en una agencia o con mi mecánico de confianza?",
        "¿Por qué lo vendes y desde cuándo lo tienes? "
        "(Si la respuesta es vaga o cambian la historia → bandera)",
    ]
    if invoice_data and invoice_data.invoice_number:
        base.insert(0, (
            f"Necesito ver la factura original con folio "
            f"{invoice_data.invoice_number}. Si no coincide, no compro."
        ))
    return base
