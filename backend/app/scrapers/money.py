"""Lectura del precio escrito en un anuncio («$185,000.00», «185 mil a tratar», «US$ 12,500»).

Un solo intérprete para todos los marketplaces. Los anteriores borraban todo lo que no fuera dígito, así que
«$185,000.00» se leía como 18,500,000 (los centavos se volvían ceros), «185 mil» como 185 y un precio en
dólares entraba como si fueran pesos al cálculo del precio justo.

Reglas (variantes reales de cómo se escribe un precio en México):
- Separador de miles: coma, punto o espacio («185,000», «185.000», «185 000»); decimales: 1-2 dígitos tras
  el último separador («185,000.50»).
- Multiplicadores: «mil», «k», «millones», «mdp» («185 mil», «185k», «1.2 millones», «1.25 mdp»).
- Moneda: «US$», «USD», «dlls», «dólares» → USD; «$», «MXN», «pesos» o nada → MXN.
- «a tratar», «negociable» (y su falta común «negosiable»), «escucho ofertas» → negociable.
- En un texto con varios números se prefiere el que lleva moneda o multiplicador (el año del modelo no es
  el precio).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

_NEGOTIABLE = re.compile(
    r"\b(a\s*tratar|negoc?[iy]?able|negos[iy]able|platicable|escucho\s+ofertas|mejor\s+oferta)\b"
)
_USD = re.compile(r"(us\s*\$|\busd\b|\bu\.s\.d\b|\bdlls?\b|\bdls\b|\bdolar(es)?\b)")
_NUMBER = re.compile(
    r"(?P<moneda>\$\s*)?"
    r"(?P<entero>\d{1,3}(?:[.,\s]\d{3})+|\d+)"
    r"(?:[.,](?P<dec>\d{1,2}))?"
    r"(?!\d)"
    r"\s*(?P<mult>millones|millon|mdp|mil|k)?\b"
)
_MULTIPLIER = {"mil": 1_000, "k": 1_000, "millon": 1_000_000, "millones": 1_000_000, "mdp": 1_000_000}


@dataclass(frozen=True)
class ParsedPrice:
    amount: float | None
    currency: str | None  # "MXN" | "USD" | None (sin monto)
    negotiable: bool


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def parse_price_text(text: str | None) -> ParsedPrice:
    if not text or not text.strip():
        return ParsedPrice(amount=None, currency=None, negotiable=False)
    norm = _normalize(text)
    negotiable = bool(_NEGOTIABLE.search(norm))

    candidates = list(_NUMBER.finditer(norm))
    if not candidates:
        return ParsedPrice(amount=None, currency=None, negotiable=negotiable)
    # El precio lleva «$» o multiplicador; si ninguno lo lleva, el primer número.
    chosen = next((m for m in candidates if m.group("moneda") or m.group("mult")), candidates[0])

    entero = re.sub(r"[.,\s]", "", chosen.group("entero"))
    amount = float(entero)
    if chosen.group("dec"):
        amount += float(f"0.{chosen.group('dec')}")
    if chosen.group("mult"):
        amount *= _MULTIPLIER[chosen.group("mult")]

    currency = "USD" if _USD.search(norm) else "MXN"
    return ParsedPrice(amount=amount, currency=currency, negotiable=negotiable)


def mxn_amount(text: str | None) -> float | None:
    """Monto en pesos, o None si no hay monto o está en dólares (no se mezcla con precios en MXN)."""
    parsed = parse_price_text(text)
    if parsed.amount is None or parsed.currency != "MXN":
        return None
    return parsed.amount
