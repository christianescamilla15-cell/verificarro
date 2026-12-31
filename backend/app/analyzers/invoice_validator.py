"""Cross-validación de datos de factura vs listing.

Cuando el smart scanner extrae datos de una factura (CFDI), comparamos
contra el listing del anuncio. Discrepancias = bandera roja:

- Otra marca → high; si alguna no se reconoce, medium
- Otro modelo → medium: el mismo auto se escribe de muchas formas (Chevy / Pop, 320i / Serie 3)
- Año con más de 1 de diferencia → medium, más de 3 → high
- NIV en factura ≠ NIV de los papeles → high; con una o dos letras distintas, medium
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.analyzers.makes import plain, same_make
from app.analyzers.vin_decoder import compare_vins, normalize_vin


@dataclass(frozen=True)
class InvoiceValidationFinding:
    severity: Literal["low", "medium", "high"]
    message: str


def validate_invoice_against_listing(
    invoice_extra: dict,
    listing_make: str = "",
    listing_model: str = "",
    listing_year: int | None = None,
    scanned_vin: str | None = None,
) -> list[InvoiceValidationFinding]:
    """Compara los datos extraídos de la factura vs el listing.

    `invoice_extra` es el dict que devuelve el smart scanner para
    `type=invoice`, ej:

        {
            "folio_fiscal_uuid": "...",
            "rfc_emisor": "AAA010101AAA",
            "rfc_receptor": "BBB020202BBB",
            "fecha": "2018-03-15",
            "total": 280000,
            "marca": "HONDA",
            "modelo": "Civic",
            "año": 2018,
            "niv": "19XFC2F58JE000001",
        }

    Devuelve lista de findings — vacía si todo cuadra.
    """
    findings: list[InvoiceValidationFinding] = []
    if not invoice_extra:
        return findings

    inv_make = str(invoice_extra.get("marca") or "").strip()
    inv_model = str(invoice_extra.get("modelo") or "").strip()
    inv_year_raw = invoice_extra.get("año") or invoice_extra.get("ano")
    inv_year = _coerce_year(inv_year_raw)
    inv_vin = normalize_vin(str(invoice_extra.get("niv") or invoice_extra.get("vin") or ""))

    same = same_make(inv_make, listing_make)
    if plain(inv_make) and plain(listing_make) and not same:
        findings.append(InvoiceValidationFinding(
            severity="medium" if same is None else "high",
            message=(
                f"La factura dice marca {inv_make} y el anuncio dice {listing_make}. Compara la factura con el auto: "
                "puede ser de otro."
            ),
        ))

    # Sin espacios: «CR-V», «CR V» y «CRV» son el mismo.
    a, b = (plain(m).replace(" ", "") for m in (inv_model, listing_model))
    if a and b and a not in b and b not in a:
        findings.append(InvoiceValidationFinding(
            severity="medium",
            message=(
                f"La factura dice modelo {inv_model} y el anuncio dice {listing_model}. Pregunta por qué y compara la "
                "factura con el auto."
            ),
        ))

    # Año (tolera ±1 por modelo año vs año fabricación)
    if inv_year and listing_year and listing_year > 1990:
        diff = abs(inv_year - listing_year)
        if diff > 1:
            severity: Literal["medium", "high"] = "medium" if diff <= 3 else "high"
            findings.append(InvoiceValidationFinding(
                severity=severity,
                message=(
                    f"La factura es de un auto {inv_year} y el anuncio dice {listing_year}. El año cambia mucho el "
                    "precio: aclara cuál es."
                ),
            ))

    difference = compare_vins(inv_vin, scanned_vin) if inv_vin and scanned_vin else "igual"
    if difference != "igual":
        findings.append(InvoiceValidationFinding(
            severity="medium" if difference == "casi" else "high",
            message=(
                f"La factura trae el NIV {inv_vin} y el que nos diste es {scanned_vin}. Compáralos letra por letra: si "
                "no son iguales, no pagues."
            ),
        ))

    return findings


def _coerce_year(raw) -> int | None:
    """Convierte el campo año (puede venir como int o string) a int.

    Valida que esté en rango plausible (1900-2099) — `2200` o `1850`
    se devuelven como None (probablemente OCR error).
    """
    if raw is None:
        return None
    try:
        if isinstance(raw, int):
            y = raw
        else:
            s = str(raw).strip()
            if not s.isdigit():
                return None
            y = int(s)
        if 1900 < y < 2100:
            return y
    except (TypeError, ValueError):
        pass
    return None
