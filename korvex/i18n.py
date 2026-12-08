"""Idioma de la interfaz.

Los textos se escriben en español en el código, dentro de ``tr()``:

    tr("Canal borrado")
    tr("Ajustes guardados en:\\n{path}", path=ruta)

Con otro idioma, ``tr`` busca la traducción en ``korvex/locale/<idioma>.py``.
Si falta una, se ve el texto en español (y la prueba tests/test_i18n.py falla,
así que no se escapa ninguna). El registro (log) no se traduce: es para
diagnosticar.

El idioma se elige al arrancar (Ajustes → Idioma; por defecto, el del
sistema: español si el sistema está en español y, si no, inglés) y cambiarlo
requiere reiniciar la app."""

import importlib
import os

# (código, nombre en su propio idioma). "es" es el del código; cada uno de los
# demás tiene su catálogo en korvex/locale/<código>.py (un dict en MAYÚSCULAS)
LANGUAGES = (("auto", None), ("es", "Español"), ("en", "English"))
CODES = tuple(code for code, _name in LANGUAGES if code != "auto")

_lang = "es"
_catalog: dict = {}


def system_language() -> str:
    """El idioma del sistema si la app lo tiene; si no, inglés."""
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        val = os.environ.get(var, "")
        if val:
            code = val.split(":")[0].split("_")[0].split(".")[0].lower()
            return code if code in CODES else "en"
    return "en"


def resolve(pref: str) -> str:
    return pref if pref in CODES else system_language()


def set_language(lang: str):
    global _lang, _catalog
    _lang = lang if lang in CODES else "es"
    _catalog = {}
    if _lang != "es":
        mod = importlib.import_module(f"korvex.locale.{_lang}")
        _catalog = getattr(mod, _lang.upper())


def language() -> str:
    return _lang


def tr(text: str, **fmt) -> str:
    if _catalog:
        text = _catalog.get(text, text)
    return text.format(**fmt) if fmt else text


def N_(text: str) -> str:
    """Marca un texto para traducir sin traducirlo aún (constantes que se crean
    al importar, antes de elegir idioma). Se traduce después con tr(texto)."""
    return text
