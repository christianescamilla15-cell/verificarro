"""Placas mexicanas: normalización y validación ÚNICAS para el escáner, la captura manual y REPUVE.

Fuente: NOM-001-SCT-2-2016 (DOF 24-jun-2016), Apéndice B Tabla C «Conformación de los caracteres de
identificación» y Apéndice C «Asignación de series por entidad federativa». Las configuraciones de los
vehículos que se compran usados tienen de 5 a 7 caracteres sin guiones:

- automóvil particular, entidades federativas: AAA-000-A (7) · Ciudad de México: A00-AAA (6)
- camión particular, entidades: AA-0000-A (7) · Ciudad de México: A-000-AA (6)
- motocicleta particular: 0A0AA / A0AA0 (5)
- público local (taxi) entidades: A-000-AAA (7) · Ciudad de México: A-0000-A (6)
- fronterizo automóvil: A00-AAA-0 (7)

Fuera del rango queda, por decisión, el auto antiguo de entidades (AA-0-A, 4 caracteres): una lectura
parcial de la cámara también da 4 caracteres y consultar REPUVE con ella podría responder «sin reporte» de
otra placa. Las letras I, Ñ, O y Q no se usan en las series (nota del Apéndice C); la Ñ desaparece al
normalizar.
"""

from __future__ import annotations

import re

PLATE_MIN_LEN = 5
PLATE_MAX_LEN = 7
_NOT_ALNUM = re.compile(r"[^A-Z0-9]")


def normalize_plate(raw: str | None) -> str:
    """Mayúsculas, sin guiones, espacios ni otros símbolos («jhs-123-a» → «JHS123A»)."""
    return _NOT_ALNUM.sub("", (raw or "").upper())


def is_valid_plate(plate: str | None) -> bool:
    """La placa YA normalizada tiene una de las longitudes de la NOM (5-7) y sólo letras/dígitos ASCII."""
    return bool(plate) and PLATE_MIN_LEN <= len(plate) <= PLATE_MAX_LEN and plate.isascii() and plate.isalnum()
