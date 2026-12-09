"""Elige entre ADB y la app de accesibilidad sin ADB.

Las funciones se delegan al módulo correspondiente, así el resto del código
sigue llamando `status()`, `screenshot()`, `tap()`, etc. sin cambios.
"""

from __future__ import annotations

import os

from . import adb, localapi
from .settings import load_config

AdbError = adb.AdbError

_ACCESS_NAMES = {
    "accessibility",
    "access",
    "local",
    "app",
    "sin-adb",
    "sin_adb",
}


def mode() -> str:
    raw = os.environ.get("PHONECTL_BACKEND")
    if raw:
        raw = raw.strip().lower()
        return "accessibility" if raw in _ACCESS_NAMES else "adb"
    # Los tests usan un adb falso: no mezclar con la config real.
    if os.environ.get("PHONECTL_ADB"):
        return "adb"
    raw = (load_config().get("backend") or "adb").strip().lower()
    return "accessibility" if raw in _ACCESS_NAMES else "adb"


def implementation():
    return localapi if mode() == "accessibility" else adb


def __getattr__(name: str):
    return getattr(implementation(), name)
