"""Regla operativa: producción no arranca con secretos de ejemplo (H-3).

`Settings` aborta el arranque con ENV=production si JWT_SECRET es el
valor de desarrollo (público en el repo) o mide < 32 caracteres, si falta
FERNET_KEY (cifrado de PII) o si falta MP_WEBHOOK_SECRET (el webhook de
pagos aceptaría firmas sin verificar). Fuera de producción no exige nada.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from app.config import _JWT_SECRET_PLACEHOLDER, Settings

# Producción tal como la declara render.yaml (los valores literales del Blueprint) más secretos de prueba en
# lugar de los que se cargan en el panel. Así la prueba falla si el Blueprint trae un valor que Settings
# rechazaría al arrancar.
_RENDER = yaml.safe_load((Path(__file__).resolve().parents[2] / "render.yaml").read_text(encoding="utf-8"))
_BLUEPRINT = {
    v["key"]: str(v["value"])
    for v in next(s for s in _RENDER["services"] if s["name"] == "verificarro-api")["envVars"]
    if "value" in v
}
_OK = {
    **_BLUEPRINT,
    "DATABASE_URL": "postgresql://verificarro@db.interna:5432/verificarro",
    "JWT_SECRET": "x" * 64,
    "FERNET_KEY": "clave-fernet-de-prueba",
    "MP_WEBHOOK_SECRET": "secreto-webhook-de-prueba",
    "MP_ACCESS_TOKEN": "APP_USR-credencial-de-produccion-ficticia",
}


def _settings(monkeypatch, **cambios: str) -> Settings:
    for clave in {**_OK, **cambios}:
        monkeypatch.delenv(clave, raising=False)
    for clave, valor in {**_OK, **cambios}.items():
        monkeypatch.setenv(clave, valor)
    return Settings(_env_file=None)


def test_production_with_real_secrets_boots(monkeypatch) -> None:
    assert _BLUEPRINT["ENV"] == "production"
    assert _settings(monkeypatch).is_production is True


@pytest.mark.parametrize(
    ("clave", "valor"),
    [
        ("CORS_ORIGINS", "https://verificarro.mx,http://localhost:5173"),   # se coló el origen de desarrollo
        ("CORS_ORIGINS", "https://*.vercel.app"),                            # comodín: cualquier preview
        ("MAGIC_LINK_BASE_URL", "http://localhost:5173/auth/verify"),         # el correo mandaría a localhost
        ("MP_SUCCESS_URL", "http://verificarro.mx/checkout/success"),         # sin TLS
        ("DATABASE_URL", "sqlite+aiosqlite:///./verificarro.db"),
        ("MP_ACCESS_TOKEN", "TEST-1234"),                                     # credencial de prueba de MP
    ],
)
def test_production_rejects_development_destinations(monkeypatch, clave: str, valor: str) -> None:
    """Configuración por ambiente: un valor de desarrollo en producción aborta el arranque."""
    with pytest.raises(ValidationError, match=clave):
        _settings(monkeypatch, **{clave: valor})


@pytest.mark.parametrize(
    ("clave", "valor", "mensaje"),
    [
        ("JWT_SECRET", _JWT_SECRET_PLACEHOLDER, "placeholder"),
        ("JWT_SECRET", "corto-de-31-caracteres-xxxxxxxx", "demasiado corto"),
        ("JWT_SECRET", "", "ausente"),
        ("FERNET_KEY", "", "FERNET_KEY"),
        ("MP_WEBHOOK_SECRET", "", "MP_WEBHOOK_SECRET"),
    ],
)
def test_production_rejects_missing_or_placeholder_secrets(
    monkeypatch, clave: str, valor: str, mensaje: str,
) -> None:
    with pytest.raises(ValidationError, match=mensaje):
        _settings(monkeypatch, **{clave: valor})


def test_non_production_does_not_require_secrets(monkeypatch) -> None:
    s = _settings(
        monkeypatch, ENV="development", JWT_SECRET=_JWT_SECRET_PLACEHOLDER,
        FERNET_KEY="", MP_WEBHOOK_SECRET="",
    )
    assert s.is_production is False


@pytest.mark.parametrize(
    ("cadena", "esperada"),
    [
        ("postgres://u:c@dpg-1/verificarro", "postgresql+asyncpg://u:c@dpg-1/verificarro"),
        # Como la copia Neon: conexión compartida y opciones que asyncpg no conoce.
        (
            "postgresql://u:c@ep-x-1-pooler.us-west-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require",
            "postgresql+asyncpg://u:c@ep-x-1.us-west-2.aws.neon.tech/neondb?ssl=require",
        ),
        ("sqlite+aiosqlite:///./x.db", "sqlite+aiosqlite:///./x.db"),
    ],
)
def test_la_cadena_de_conexion_se_acepta_como_la_entrega_cada_proveedor(cadena: str, esperada: str) -> None:
    assert Settings(DATABASE_URL=cadena, _env_file=None).database_url_async == esperada
