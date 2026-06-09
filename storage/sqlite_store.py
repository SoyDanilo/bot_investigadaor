"""
Módulo: storage/sqlite_store.py
Propósito: Base de datos SQLite para almacenar el histórico de trends.

SQLite es ideal porque:
- Viene incluido en Python (módulo sqlite3)
- No requiere servidor (archivo .db local)
- Permite consultas SQL para analizar tendencias pasadas
- Es rápido y confiable

Tablas:
- daily_trends: Un registro por día con los trends encontrados
- trend_items: Cada item individual dentro de un día
- tags: Tags asociados a cada trend item
"""

import json
import logging
import sqlite3
from datetime import date, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Ruta al archivo de la base de datos SQLite
# Se guarda en: bot_investigador/data/history.db
DB_PATH = Path(__file__).resolve().parent.parent / "data" / "history.db"


def get_connection() -> sqlite3.Connection:
    """
    Obtiene una conexión a la base de datos SQLite.

    Returns:
        Conexión SQLite con row_factory configurado para acceder
        a las columnas por nombre (diccionarios).

    Importante:
    - Crea el directorio data/ si no existe (para evitar errores
      cuando se ejecuta por primera vez).
    - row_factory = sqlite3.Row permite acceder a columnas por nombre.
    """
    # Aseguramos que el directorio data/ existe antes de crear el .db
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row  # Acceso tipo dict: row["column"]
    conn.execute("PRAGMA journal_mode=WAL")  # Write-Ahead Logging: mejor concurrencia
    conn.execute("PRAGMA foreign_keys=ON")   # Activar claves foráneas
    return conn


def initialize_database() -> None:
    """
    Crea las tablas de la base de datos si no existen.
    Es seguro llamarlo múltiples veces (IF NOT EXISTS).

    Tablas:
    1. daily_trends: Resumen de cada día de ejecución
    2. trend_items: Cada trend individual del día
    3. trend_tags: Tags asociados a cada trend (relación N:M)
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()

        # Tabla: daily_trends (un registro POR DÍA de ejecución)
        # Guarda metadatos de la ejecución diaria
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS daily_trends (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                date        TEXT    NOT NULL UNIQUE,
                total_items INTEGER NOT NULL DEFAULT 0,
                top_score   INTEGER NOT NULL DEFAULT 0,
                generated_at TEXT   NOT NULL,
                -- Resumen en JSON: { "top_source": "HackerNews",
                --                     "avg_score": 45,
                --                     "suggestion": "..." }
                summary     TEXT,
                created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
            )
        """)

        # Tabla: trend_items (cada item individual del día)
        # Relación 1:N con daily_trends
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS trend_items (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                trend_id    INTEGER NOT NULL,
                title       TEXT    NOT NULL,
                url         TEXT,
                score       INTEGER NOT NULL DEFAULT 0,
                source      TEXT    NOT NULL,
                author      TEXT,
                comments    INTEGER NOT NULL DEFAULT 0,
                published   TEXT,
                detail      TEXT,
                -- Ranking interno (1 = mejor del día)
                rank        INTEGER,
                -- Flag: fue seleccionado como candidato (top 3)
                was_candidate INTEGER NOT NULL DEFAULT 0,
                -- Flag: fue el post final elegido
                was_final     INTEGER NOT NULL DEFAULT 0,
                created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (trend_id) REFERENCES daily_trends(id)
                    ON DELETE CASCADE
            )
        """)

        # Tabla: trend_tags (tags de cada trend item)
        # Relación N:M entre trend_items y tags
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS trend_tags (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                trend_item_id INTEGER NOT NULL,
                tag         TEXT    NOT NULL,
                FOREIGN KEY (trend_item_id) REFERENCES trend_items(id)
                    ON DELETE CASCADE
            )
        """)

        # Índices para búsquedas rápidas
        # Sin índices, SQLite escanea toda la tabla
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_trend_items_trend_id
            ON trend_items(trend_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_trend_items_score
            ON trend_items(score DESC)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_trend_tags_tag
            ON trend_tags(tag)
        """)

        conn.commit()
        logger.info("Database initialized at %s", DB_PATH)
    finally:
        conn.close()


def save_daily_trends(
    date_key: date,
    results: list[dict[str, Any]],
    summary: dict[str, Any] | None = None,
) -> int:
    """
    Guarda los trends del día en la base de datos SQLite.

    Args:
        date_key: Fecha del día.
        results: Lista de resultados normalizados (dicts de AggregatedResult).
        summary: Resumen opcional con métricas.

    Returns:
        ID del registro daily_trends creado.

    Flujo:
    1. Inserta o reemplaza el registro del día en daily_trends
    2. Inserta cada item en trend_items
    3. Inserta los tags en trend_tags
    """
    # Aseguramos que las tablas existen
    initialize_database()

    conn = get_connection()
    try:
        cursor = conn.cursor()

        # Calculamos el top_score del día
        scores = [r.get("score", 0) for r in results]
        top_score = max(scores) if scores else 0

        # 1. Insertar o reemplazar el registro del día
        # INSERT OR REPLACE: si ya existe ese día, lo actualiza
        cursor.execute("""
            INSERT OR REPLACE INTO daily_trends
                (date, total_items, top_score, generated_at, summary)
            VALUES (?, ?, ?, ?, ?)
        """, (
            date_key.isoformat(),
            len(results),
            top_score,
            datetime.now().isoformat(timespec="seconds"),
            json.dumps(summary or {}, ensure_ascii=False),
        ))

        # Obtenemos el ID del registro recién insertado
        trend_id = cursor.lastrowid

        # 2. Insertar cada trend item
        for rank, item in enumerate(results, 1):
            cursor.execute("""
                INSERT INTO trend_items
                    (trend_id, title, url, score, source,
                     author, comments, published, detail, rank)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                trend_id,
                item.get("title", "Untitled"),
                item.get("url"),
                item.get("score", 0),
                item.get("source", "unknown"),
                item.get("author"),
                item.get("comments", 0),
                item.get("published"),
                item.get("detail"),
                rank,
            ))

            # 3. Insertar tags si existen
            item_id = cursor.lastrowid
            tags = item.get("tags", [])
            if tags:
                for tag in tags[:6]:  # Limitamos a 6 tags por item
                    cursor.execute(
                        "INSERT INTO trend_tags (trend_item_id, tag) VALUES (?, ?)",
                        (item_id, tag)
                    )

        conn.commit()
        logger.info("Saved %d trends to SQLite for %s", len(results), date_key)
        return trend_id

    finally:
        conn.close()


def mark_as_candidate(trend_item_id: int) -> None:
    """
    Marca un trend item como candidato (top 3 del día).

    Args:
        trend_item_id: ID del trend_item en la base de datos.
    """
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE trend_items SET was_candidate = 1 WHERE id = ?",
            (trend_item_id,),
        )
        conn.commit()
        logger.info("Marked trend item %d as candidate", trend_item_id)
    finally:
        conn.close()


def mark_as_final(trend_item_id: int) -> None:
    """
    Marca un trend item como el post final elegido para publicar.

    Args:
        trend_item_id: ID del trend_item en la base de datos.
    """
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE trend_items SET was_final = 1 WHERE id = ?",
            (trend_item_id,),
        )
        conn.commit()
        logger.info("Marked trend item %d as final post", trend_item_id)
    finally:
        conn.close()


def get_trends_by_date(date_key: date) -> list[dict[str, Any]]:
    """
    Obtiene los trends de un día específico desde SQLite.

    Args:
        date_key: Fecha a consultar.

    Returns:
        Lista de trends con sus tags incluidos.
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()

        # Obtenemos el ID del día
        cursor.execute(
            "SELECT id FROM daily_trends WHERE date = ?",
            (date_key.isoformat(),),
        )
        row = cursor.fetchone()
        if not row:
            return []

        trend_id = row["id"]

        # Obtenemos los items de ese día
        cursor.execute("""
            SELECT * FROM trend_items
            WHERE trend_id = ?
            ORDER BY rank ASC
        """, (trend_id,))

        items = []
        for item_row in cursor.fetchall():
            item = dict(item_row)

            # Obtenemos los tags de cada item
            cursor.execute(
                "SELECT tag FROM trend_tags WHERE trend_item_id = ?",
                (item["id"],),
            )
            item["tags"] = [t["tag"] for t in cursor.fetchall()]
            items.append(item)

        return items
    finally:
        conn.close()


def get_history(limit_days: int = 30) -> list[dict[str, Any]]:
    """
    Obtiene el historial de trends de los últimos N días.

    Args:
        limit_days: Cantidad de días hacia atrás (default: 30).

    Returns:
        Lista con los resúmenes de cada día (sin items individuales).
        Ordenada del más reciente al más antiguo.
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM daily_trends
            ORDER BY date DESC
            LIMIT ?
        """, (limit_days,))

        return [dict(row) for row in cursor.fetchall()]
    finally:
        conn.close()


def get_most_trending_topics(limit: int = 20) -> list[dict[str, Any]]:
    """
    Encuentra los temas más repetidos en el histórico.

    Args:
        limit: Cantidad máxima de resultados (default: 20).

    Returns:
        Lista de títulos con su frecuencia de aparición en el histórico.
        Ordenada por frecuencia descendente.

    Útil para ver qué temas son consistentemente populares.
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT title, source, COUNT(*) as frequency,
                   AVG(score) as avg_score
            FROM trend_items
            GROUP BY title
            ORDER BY frequency DESC, avg_score DESC
            LIMIT ?
        """, (limit,))

        return [dict(row) for row in cursor.fetchall()]
    finally:
        conn.close()
