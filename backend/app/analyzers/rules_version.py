"""Versión del modelo de reglas con la que se calcula un reporte.

Es la huella (SHA-256 truncado) del código que decide el contenido del reporte —los analizadores y la
composición del pipeline— más el modelo de visión configurado. No hay que acordarse de subir un número: si
cambia una regla, un umbral, un patrón o el modelo, cambia la versión.

Para qué sirve:
- La caché de 24 h por anuncio (`report_generator`) sólo reusa reportes de la MISMA versión: un cambio de
  reglas no sigue sirviendo puntajes viejos durante un día.
- Cada reporte guarda la suya (`reports.rules_version` y `report_json.rules_version`): un reporte entregado
  no se recalcula con reglas nuevas en silencio y siempre se sabe con qué reglas se hizo.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path

from app.config import get_settings

_APP_DIR = Path(__file__).resolve().parents[1]
# Directorios cuyo código decide el puntaje, las banderas y el precio justo.
_RULE_DIRS: tuple[str, ...] = ("analyzers", "services/pipeline")


def fingerprint(sources: Iterable[tuple[str, bytes]], vision_model: str) -> str:
    """Huella estable de (nombre, contenido) de cada fuente + el modelo de visión. No depende del orden."""
    digest = hashlib.sha256()
    for name, content in sorted(sources):
        digest.update(name.encode("utf-8") + b"\0" + content + b"\0")
    digest.update(vision_model.encode("utf-8"))
    return digest.hexdigest()[:16]


def rule_sources() -> list[tuple[str, bytes]]:
    files = sorted(p for d in _RULE_DIRS for p in (_APP_DIR / d).glob("*.py"))
    return [(p.relative_to(_APP_DIR).as_posix(), p.read_bytes()) for p in files]


@lru_cache
def current_rules_version() -> str:
    """Versión vigente en este proceso (el código no cambia mientras corre)."""
    return fingerprint(rule_sources(), get_settings().claude_vision_model)
