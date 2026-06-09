"""
Módulo: storage/json_store.py
Propósito: Guardar y cargar los resultados diarios en archivos JSON.

Cada día se guarda un archivo como: data/daily/2026-01-15.json
Esto permite:
- Tener un histórico legible sin necesidad de SQL
- Poder versionar los archivos (git)
- Leer tendencias pasadas rápidamente
- Backup sencillo (solo copiar data/daily/)
"""

import json
import logging
import os
from datetime import date, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Directorio donde se guardan los JSON diarios
# Path relativo al proyecto: bot_investigador/data/daily/
DAILY_DIR = Path(__file__).resolve().parent.parent / "data" / "daily"


def _ensure_daily_dir() -> None:
    """
    Asegura que el directorio data/daily/ existe.
    Si no existe, lo crea (incluyendo todos los padres).
    Esto es importante la primera vez que se ejecuta el bot.
    """
    DAILY_DIR.mkdir(parents=True, exist_ok=True)


def _serialize_for_json(obj: Any) -> Any:
    """
    Serializa objetos que no son serializables por defecto en JSON.
    Python no puede serializar datetimes a JSON automáticamente.

    Convierte:
    - datetime → string ISO 8601 (ej: "2026-01-15T10:30:00")
    - date → string ISO (ej: "2026-01-15")

    Si encuentra un tipo que no sabe serializar, lanza TypeError.
    """
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj)} is not JSON serializable")


def save_daily_results(
    date_key: date,
    results: list[dict],
    summary: dict | None = None,
) -> str:
    """
    Guarda los resultados del día en un archivo JSON.

    Args:
        date_key: Fecha del día (ej: date(2026, 1, 15)).
        results: Lista de resultados (ya convertidos a dict).
        summary: Resumen opcional con métricas del día (total encontrados,
                 top score, etc.).

    Returns:
        Ruta completa al archivo guardado.

    Formato del archivo:
    {
        "date": "2026-01-15",
        "generated_at": "2026-01-15T10:30:00",
        "total_results": 10,
        "summary": { ... },
        "results": [ ... ]
    }
    """
    _ensure_daily_dir()

    # Construimos el nombre del archivo: YYYY-MM-DD.json
    filename = f"{date_key.isoformat()}.json"
    filepath = DAILY_DIR / filename

    # Estructura del archivo JSON diario
    data = {
        "date": date_key.isoformat(),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "total_results": len(results),
        "summary": summary or {},
        "results": results,
    }

    # Guardamos con formato legible (indent=2)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, default=_serialize_for_json, ensure_ascii=False)

    logger.info("Daily results saved to %s (%d items)", filepath, len(results))
    return str(filepath)


def load_daily_results(date_key: date) -> dict | None:
    """
    Carga los resultados de un día específico.

    Args:
        date_key: Fecha a cargar.

    Returns:
        Dict con el contenido del archivo, o None si no existe.
    """
    _ensure_daily_dir()

    filename = f"{date_key.isoformat()}.json"
    filepath = DAILY_DIR / filename

    if not filepath.exists():
        logger.warning("No daily file found for %s", date_key)
        return None

    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)

    logger.info("Loaded %d results from %s", data.get("total_results", 0), filepath)
    return data


def list_available_days() -> list[date]:
    """
    Lista todos los días que tienen archivos guardados.

    Returns:
        Lista de fechas ordenadas descendente (más reciente primero).
    """
    _ensure_daily_dir()

    days: list[date] = []
    for f in DAILY_DIR.glob("*.json"):
        try:
            # El nombre del archivo es YYYY-MM-DD.json
            day = date.fromisoformat(f.stem)
            days.append(day)
        except ValueError:
            # Ignoramos archivos que no sigan el formato esperado
            logger.warning("Skipping invalid filename: %s", f.name)
            continue

    # Ordenamos descendente (más reciente primero)
    days.sort(reverse=True)
    return days


def get_latest_results(n_days: int = 7) -> list[dict]:
    """
    Obtiene los resultados de los últimos N días.

    Args:
        n_days: Cantidad de días hacia atrás (default: 7).

    Returns:
        Lista plana de resultados de todos los días.
        Útil para ver tendencias semanales.
    """
    results: list[dict] = []
    available = list_available_days()

    for day in available[:n_days]:
        data = load_daily_results(day)
        if data and "results" in data:
            results.extend(data["results"])

    return results
