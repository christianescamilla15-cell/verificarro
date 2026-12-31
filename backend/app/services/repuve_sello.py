"""Sello de lo que se leyó en la captura de REPUVE que sube el comprador.

El resultado vive en su teléfono hasta que paga. Al volver, el servidor necesita saber que es el mismo que leyó: sin
sello, cualquiera podría mandar «sin reporte de robo» y sacar un reporte limpio, con nuestra marca, de un auto robado.

El sello sólo lleva la placa o el NIV que se vio en la captura: el que no se vio no queda respaldado.

El sello prueba que nosotros leímos eso de una captura; no prueba que la captura sea auténtica. Por eso el reporte
siempre dice «según la captura que subiste».
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta

import jwt

from app.analyzers.plates import normalize_plate
from app.config import get_settings
from app.models.report import RepuveResult

_DAYS = 7
_FIELDS = ("is_stolen", "has_legal_status", "raw_status")


def _key() -> bytes:
    # Llave propia: un sello nunca debe servir como sesión, ni al revés.
    return hashlib.sha256(b"sello-repuve:" + get_settings().jwt_secret.encode()).digest()


def _id(value: str | None) -> str:
    return normalize_plate(value or "")


def seal(result: RepuveResult) -> str:
    now = datetime.now(UTC)
    claims = {field: getattr(result, field) for field in _FIELDS}
    claims |= {"plate": _id(result.plate), "vin": _id(result.vin), "iat": now, "exp": now + timedelta(days=_DAYS)}
    return jwt.encode(claims, _key(), algorithm="HS256")


def unseal(token: str | None, *, plate: str | None, vin: str | None) -> RepuveResult | None:
    """El resultado sellado, si es nuestro, no caducó y es de ESTE auto. Si no, None."""
    if not token:
        return None
    try:
        claims = jwt.decode(token, _key(), algorithms=["HS256"], options={"require": ["exp"]})
    except jwt.PyJWTError:
        return None
    pairs = {"plate": (claims.get("plate"), plate), "vin": (claims.get("vin"), vin)}
    if any(sealed and asked and sealed != _id(asked) for sealed, asked in pairs.values()):
        return None  # misma placa con otro NIV, o al revés: ya no es el auto de la captura
    same = {name: asked for name, (sealed, asked) in pairs.items() if sealed and asked}
    if not same:
        return None
    return RepuveResult(queried=True, source="captura", **same, **{field: claims.get(field) for field in _FIELDS})
