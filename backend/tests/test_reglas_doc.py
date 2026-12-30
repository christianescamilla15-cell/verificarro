"""docs/reglas.md es la compuerta «una prueba por regla»: esta prueba evita
que la tabla mienta. Cada `ruta.py::prueba` citado (relativo a la raíz del repo:
backend/tests/, backend/tests/pg/ o e2e/) debe existir como función de prueba,
y cada regla debe citar al menos una.
"""

from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
DOC = RAIZ / "docs" / "reglas.md"

_REF = re.compile(r"`((?:backend/tests/(?:pg/)?|e2e/)test_[a-z0-9_]+\.py)::(test_[A-Za-z0-9_]+)`")
_FILA_REGLA = re.compile(r"^\|\s*([A-Z]\d+)\s*\|")


def _referencias() -> list[tuple[str, str]]:
    return _REF.findall(DOC.read_text(encoding="utf-8"))


def test_reglas_doc_cites_tests() -> None:
    assert len(_referencias()) >= 80, "la tabla perdió referencias"


def test_every_cited_test_exists() -> None:
    faltantes = []
    for archivo, prueba in _referencias():
        ruta = RAIZ / archivo
        texto = ruta.read_text(encoding="utf-8") if ruta.exists() else ""
        if not re.search(rf"^(async )?def {prueba}\(", texto, re.MULTILINE):
            faltantes.append(f"{archivo}::{prueba}")
    assert faltantes == []


def test_every_rule_row_cites_at_least_one_test() -> None:
    sin_prueba = []
    for linea in DOC.read_text(encoding="utf-8").splitlines():
        fila = _FILA_REGLA.match(linea)
        if fila and not _REF.search(linea):
            sin_prueba.append(fila.group(1))
    assert sin_prueba == []
