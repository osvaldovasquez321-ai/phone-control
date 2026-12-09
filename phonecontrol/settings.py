"""Configuración persistente de phone-control."""

from __future__ import annotations

from pathlib import Path

CONFIG_PATH = Path.home() / ".config" / "phone-control" / "config.env"


def load_config(path: Path | None = None) -> dict[str, str]:
    """Lee claves `clave=valor` de ~/.config/phone-control/config.env."""
    path = Path(path) if path else CONFIG_PATH
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return values
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip().lower()] = value.strip().strip("'\"")
    return values
