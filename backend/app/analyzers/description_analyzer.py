"""Análisis de la descripción del anuncio buscando red flags de estafa.

100% local — sin red, sin Claude API. Es regex + diccionarios sobre la
descripción del listing. Diseñado para correr en milisegundos por
reporte (cero costo marginal).

## Categorías de red flag (matchean el Literal de `DescriptionFinding`)

| Flag                     | Qué busca                                                    |
| ------------------------ | ------------------------------------------------------------ |
| urgency                  | "urge", "vendo hoy", "necesito venderlo ya"                  |
| seller_abroad            | "estoy en el extranjero", "vivo en USA", "me mudo a..."      |
| advance_payment_request  | "anticipo de", "aparta con", "me depositas la mitad"         |
| no_inspection_allowed    | "no permito ver", "no se puede revisar", "solo whatsapp"     |
| vague_history            | "no recuerdo", "no sé cuántos dueños", "fue de mi compadre"  |
| other                    | flags adicionales genéricos                                  |

## Severidad

- `high`: combinación clara de estafa (vendedor en extranjero +
  pago por adelantado, no permite revisión)
- `medium`: flag aislado pero relevante (urgencia + descripción vaga)
- `low`: indicio leve (urgencia sola en auto barato puede ser legítimo)

## False positives

Los patrones son intencionalmente conservadores. Frases como "no recuerdo
si tiene aire" no caen en `vague_history` porque el patrón requiere
contexto sobre dueños/historial. Cuando dudo prefiero falso negativo —
mejor que el reporte no asuste por nada.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

from app.models.report import DescriptionFinding


@dataclass(frozen=True)
class _Pattern:
    """Patrón compilado con metadata."""

    flag: Literal[
        "urgency",
        "no_inspection_allowed",
        "seller_abroad",
        "advance_payment_request",
        "vague_history",
        "other",
    ]
    severity: Literal["low", "medium", "high"]
    regex: re.Pattern[str]
    excerpt_label: str
    # Si esto queda justo antes de lo encontrado, no cuenta: «No acepto ofertas sin ver antes el auto».
    unless_after: re.Pattern[str] | None = None


# «5 mil», «$5,000», «3000 pesos». No es dinero lo que sigue siendo tiempo, distancia o capacidad («garantía de 180 días»,
# «depósito de 60 litros»); el tope de 6 cifras deja fuera los teléfonos.
# Los `++` no retroceden: con miles de cifras seguidas la búsqueda no se alarga.
_UNIT = r"(?:km|kms|kilometros|l|lts?|litros?|galones|dias?|semanas?|mes(?:es)?|anos?)\b"
_MONEY = (
    r"(?:\$\s*\d[\d.,]*+|\d[\d.,]*+\s*(?:mil|k|pesos|mxn)\b|\d{1,3}(?:[.,]\d{3})++|\d{3,6}+(?!\d))"
    rf"(?!\s*{_UNIT})"
)
_NOT_ASKING = re.compile(
    r"\b(?:no|nunca|sin)\s+(?:(?:pido|pedimos|acepto|aceptamos|requiero|requerimos|manejo|manejamos|mandes?|deposites?|des"
    r"|es\s+necesario|hace\s+falta|se\s+(?:pide|acepta|requiere|necesita))\s+)?(?:(?:el|ningun|un|que|dar|pedir)\s+)*$"
)


# El input se normaliza con `_normalize` (lowercase + sin acentos) antes de
# matchear, así que los patrones aquí asumen ASCII lowercase.
_PATTERNS: tuple[_Pattern, ...] = (
    # --- Urgencia ---
    _Pattern(
        "urgency", "medium",
        re.compile(r"\b(ur[gj]e\s+vender|ur[gj]e\s+venderlo|ur[gj]e\s+venta)\b"),
        "mete prisa para vender",
    ),
    _Pattern(
        "urgency", "low",
        re.compile(r"\b(ur[gj]e|ur[gj]ente|hoy\s+mismo|cuanto\s+antes)\b"),
        "habla de urgencia",
    ),
    _Pattern(
        "urgency", "medium",
        re.compile(r"\b(necesito\s+(?:venderlo|venderla|el\s+dinero|liquidar))\b"),
        "dice que necesita el dinero",
    ),
    _Pattern(
        "urgency", "low",
        re.compile(r"\b(no\s+puedo\s+esperar|tengo\s+que\s+viajar|me\s+voy\s+(?:del\s+pais|del\s+país|maniana|manana))\b"),
        "mete presión con el tiempo",
    ),
    # --- Vendedor en el extranjero ---
    _Pattern(
        "seller_abroad", "high",
        re.compile(r"\b(estoy\s+en\s+(?:el\s+)?e[xs]tran[jg]ero|[vb]ivo\s+en\s+(?:usa|estados\s+unidos|canada|espana))\b"),
        "dice que está en el extranjero",
    ),
    _Pattern(
        "seller_abroad", "high",
        re.compile(r"\b(me\s+mude\s+a|me\s+mudo\s+a)\s+(?:usa|texas|california|chicago|miami|nueva\s+york|canada|espana)\b"),
        "dice que se mudó al extranjero",
    ),
    _Pattern(
        "seller_abroad", "high",
        re.compile(r"\b(envio|enviare|mando|mandare)\s+(?:el\s+)?(?:auto|carro|coche|vehiculo)\s+(?:desde|por)\b"),
        "ofrece mandarte el auto desde otro lugar",
    ),
    # --- Pago por adelantado ---
    _Pattern(
        "advance_payment_request", "high",
        re.compile(
            rf"\b(?:(?:deposito|anticipo)\s+de\s+\$?\s*\d[\d.,]*+(?!\s*{_UNIT})"
            r"|(?:deposito|anticipo|enganche)\s+(?:por\s+adelantado|para\s+(?:apartar|separar))\w*"
            rf"|{_MONEY}\s+de\s+(?:adelanto|anticipo)\b)"
        ),
        "pide depósito o anticipo",
        _NOT_ASKING,
    ),
    _Pattern(
        # «Aparta con $5,000», «sepáralo con 3 mil».
        "advance_payment_request", "high",
        re.compile(
            r"\b(?:apart|separ)(?:a|e|as|ar|alo|ala|arlo|arla|elo|ela)\s+(?:(?:el|tu|este|su)\s+)?"
            r"(?:(?:auto|carro|coche|vehiculo)\s+)?(?:con|dando|depositando)\s+(?:solo\s+|un\s+minimo\s+de\s+)?"
            rf"(?:{_MONEY}|(?:el\s+)?\d+\s*%)"
        ),
        "pide dinero para apartarlo",
        _NOT_ASKING,
    ),
    _Pattern(
        # «Me depositas la mitad», «mándame 3000 para separártelo».
        "advance_payment_request", "high",
        re.compile(
            r"\b(?:me\s+(?:deposit|transfier|mand|envi|pas|adelant)(?:es|as|a|e|en|an)"
            r"|(?:deposit|transfier|mand|envi|pas|adelant)[ae]me)\s+"
            r"(?:(?:con|unos|solo|nada\s+mas|aunque\s+sea|primero|antes|al\s+menos|los|las)\s+)*"
            rf"(?:{_MONEY}|\d+\s*%|la\s+mitad|una\s+parte|(?:el|un)\s+(?:anticipo|adelanto|enganche|deposito))"
        ),
        "pide que le mandes dinero",
        _NOT_ASKING,
    ),
    _Pattern(
        # «Enganche de $40,000» es un auto a crédito, no un fraude.
        "advance_payment_request", "low",
        re.compile(r"\benganche\s+(?:de|desde)\s+\$?\s*\d"),
        "lo vende a crédito: pide el contrato por escrito",
    ),
    _Pattern(
        "advance_payment_request", "high",
        re.compile(r"\b(transferencia|deposita)\s+(?:primero|antes|para\s+(?:apartar|separar)\w*)\b"),
        "pide transferencia antes de ver el auto",
    ),
    _Pattern(
        "advance_payment_request", "high",
        re.compile(
            r"\b(?:cuando|en\s+cuanto)\s+(?:me\s+|tu\s+|usted\s+)?"
            r"(?:deposites|deposite|depositas|deposita|transfieras|transfiera)\b"
        ),
        "primero pagas y después entrega",
        # Entregar los papeles contra el pago es lo normal.
        re.compile(r"\b(?:factura|papeles|documentos|endos\w+)\b[^.,;]*$"),
    ),
    _Pattern(
        # «Cuando pagues» solo es una venta cualquiera; con el auto por enviar, no.
        "advance_payment_request", "high",
        re.compile(
            r"\b(?:(?:te|le|se)\s+(?:(?:lo|la)\s+)?(?:mand|envi)\w*|envio)\b[^.;]{0,60}"
            r"\b(?:cuando|en\s+cuanto)\s+(?:me\s+|tu\s+|usted\s+)?(?:pagues|pague|hagas\s+el\s+pago)\b"
        ),
        "primero pagas y después entrega",
    ),
    _Pattern(
        "advance_payment_request", "high",
        re.compile(rf"\b(senal|garantia)\s+de\s+{_MONEY}"),
        "pide dinero como garantía",
    ),
    _Pattern(
        "advance_payment_request", "medium",
        re.compile(r"\b(western?\s+union|paypal\s+amigos|moneygram|bitcoin|cripto)\b"),
        "pide un pago que no se puede rastrear",
    ),
    # --- No permite inspección ---
    _Pattern(
        "no_inspection_allowed", "high",
        re.compile(r"\b(no\s+(?:se\s+)?(?:permite|permiten|permitido|a[cs]eptan)\s+(?:revi[scz]ion(?:es)?|verificacion(?:es)?|mecanico|inspeccion(?:es)?))\b"),
        "no deja que lo revise un mecánico",
    ),
    _Pattern(
        # Lo pone casi todo el mundo: sirve de contexto, no de alarma.
        "no_inspection_allowed", "low",
        re.compile(r"\b(solo\s+whatsapp|no\s+llamadas|sin\s+llamadas)\b"),
        "sólo atiende por chat",
    ),
    _Pattern(
        "no_inspection_allowed", "high",
        re.compile(r"\b(no\s+se\s+entrega\s+antes\s+de|sin\s+ver(?:lo)?\s+antes)\b"),
        "no deja verlo antes",
        re.compile(r"\bno\s+(?:\w+\s+){1,4}$"),
    ),
    # --- Historial vago ---
    _Pattern(
        "vague_history", "medium",
        re.compile(r"\b(no\s+(?:s(?:e|é)|recuerdo))\s+(?:cu(?:a|á)ntos\s+due(?:n|ñ)os|el\s+kilometraje\s+real)\b"),
        "no conoce la historia del auto",
    ),
    _Pattern(
        "vague_history", "low",
        re.compile(r"\b(lo\s+compre\s+(?:usado|asi)|fue\s+(?:de\s+)?mi\s+(?:compadre|primo|amigo))\b"),
        "no queda claro quién era el dueño",
    ),
    _Pattern(
        "vague_history", "medium",
        re.compile(r"\b(sin\s+factura|no\s+tengo\s+factura|sin\s+papeles)\b"),
        "no tiene factura o papeles",
    ),
    # --- Otros flags genéricos pero importantes ---
    _Pattern(
        "other", "medium",
        re.compile(r"\bno\s+es\s+robado\b"),
        "aclara que no es robado sin que nadie pregunte",
    ),
    _Pattern(
        # Lo dice casi cualquier anuncio honesto: no es sospecha, es algo por comprobar.
        "other", "low",
        re.compile(r"\b(no\s+(?:tiene|debe)\s+adeudos?|sin\s+adeudos?)\b"),
        "dice que no debe nada: pide los comprobantes",
    ),
    _Pattern(
        "other", "medium",
        re.compile(r"\b(precio\s+negociable\s+pero|acepto\s+cambio\s+(?:de|por)\s+cualquier\s+cosa)\b"),
        "acepta casi cualquier trato",
    ),
)


def analyze(description: str) -> list[DescriptionFinding]:
    """Devuelve los red flags detectados en la descripción.

    Función pura: sin estado, sin red, sin I/O. Idempotente.
    """
    if not description or not description.strip():
        return []

    normalized = _normalize(description)
    seen: set[tuple[str, str]] = set()
    findings: list[DescriptionFinding] = []

    for pat in _PATTERNS:
        match = next(
            (m for m in pat.regex.finditer(normalized)
             if not (pat.unless_after and pat.unless_after.search(normalized[max(0, m.start() - 80):m.start()]))),
            None,
        )
        if not match:
            continue
        # Dedup: una sola finding por (flag, severity).
        key = (pat.flag, pat.severity)
        if key in seen:
            continue
        seen.add(key)
        excerpt = _build_excerpt(description, normalized, match.span(), pat.excerpt_label)
        findings.append(
            DescriptionFinding(
                flag=pat.flag,
                severity=pat.severity,
                excerpt=excerpt,
            )
        )

    return findings


def _normalize(text: str) -> str:
    """Lowercase + remueve acentos para matching consistente."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    no_accents = "".join(c for c in decomposed if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", no_accents)


def _build_excerpt(
    original: str, normalized: str, span: tuple[int, int], label: str
) -> str:
    """Devuelve `<label>: '<fragment>'` con ~30 caracteres antes y después.

    El excerpt se toma del `original` para que conserve mayúsculas y
    acentos al mostrarlo en el reporte.
    """
    # `normalized` puede tener distinto length que `original` por colapso
    # de whitespace; aplicamos un mapeo conservador usando el rango.
    start, end = span
    # Buscamos el fragmento en el original (case-insensitive) como
    # aproximación: tomamos las palabras matched y las localizamos.
    matched_text = normalized[start:end].strip()
    pivot = original.lower().find(matched_text[:20]) if matched_text else -1
    if pivot < 0:
        # Fallback: usa el normalizado.
        return f"{label}: '{matched_text}'"[:200]
    pad = 30
    s = max(0, pivot - pad)
    e = min(len(original), pivot + len(matched_text) + pad)
    fragment = original[s:e].strip()
    if s > 0:
        fragment = "…" + fragment
    if e < len(original):
        fragment = fragment + "…"
    fragment = re.sub(r"\s+", " ", fragment)
    return f"{label}: '{fragment}'"[:200]
