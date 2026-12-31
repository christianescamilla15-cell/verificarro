"""Marcas de auto: comparar como las escribe la gente («VW», «Mercedes Benz», «NISSAN MEXICANA») con el NIV o la factura.

Un mismo auto puede salir de la planta de una marca y venderse con el nombre de otra. En México es común: el Dodge
Attitude lo hizo Hyundai y luego Mitsubishi, y Chrysler, Dodge, Ram, Jeep y Fiat comparten el inicio del NIV. Acusar a
esos autos de «otra marca» asusta a compradores de autos honestos.
"""

from __future__ import annotations

import re
import unicodedata

# Marcas que comparten planta o inicio de NIV. Dos marcas son compatibles si están juntas en algún grupo.
_FAMILIES: tuple[frozenset[str], ...] = (
    frozenset({"chrysler", "dodge", "ram", "jeep", "fiat"}),
    frozenset({"dodge", "hyundai"}),
    frozenset({"dodge", "ram", "mitsubishi"}),
    frozenset({"chevrolet", "gmc", "buick", "cadillac", "pontiac"}),
    frozenset({"ford", "lincoln", "mercury"}),
    frozenset({"nissan", "infiniti"}),
    frozenset({"toyota", "lexus"}),
    frozenset({"honda", "acura"}),
    frozenset({"bmw", "mini"}),
    frozenset({"seat", "cupra"}),
    frozenset({"chirey", "omoda", "jaecoo", "exeed"}),
)
_ALIASES = {
    "vw": "volkswagen", "mercedes": "mercedes benz", "chevy": "chevrolet", "general motors": "chevrolet",
    "gm": "chevrolet", "fca": "chrysler", "chery": "chirey",
}
_OTHERS = (
    "volkswagen", "mercedes benz", "alfa romeo", "audi", "baic", "byd", "changan", "citroen", "geely", "great wall",
    "isuzu", "jac", "jaguar", "jetour", "kia", "land rover", "mazda", "mg", "peugeot", "porsche", "renault", "saab",
    "smart", "subaru", "suzuki", "tesla", "volvo",
)
_KNOWN = {name: name for name in (*_OTHERS, *(m for family in _FAMILIES for m in family))} | _ALIASES
_KNOWN_RE = re.compile(rf"\b({'|'.join(sorted(_KNOWN, key=len, reverse=True))})\b")


def plain(text: str | None) -> str:
    """Minúsculas, sin acentos ni signos: «Mercedes-Benz» → «mercedes benz», «León» → «leon»."""
    decomposed = unicodedata.normalize("NFKD", (text or "").lower())
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in decomposed if not unicodedata.combining(c))).strip()


def same_make(a: str, b: str) -> bool | None:
    """True si son la misma marca o marcas hermanas, False si son otras, None si alguna no se reconoce."""
    x, y = plain(a), plain(b)
    if not x or not y:
        return None
    if x in y or y in x:
        return True
    makes_x, makes_y = ({_KNOWN[m] for m in _KNOWN_RE.findall(text)} for text in (x, y))
    if not makes_x or not makes_y:
        return None
    return any(m == n or any({m, n} <= family for family in _FAMILIES) for m in makes_x for n in makes_y)
