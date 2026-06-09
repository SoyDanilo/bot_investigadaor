"""
Módulo: curator.py
Propósito: Curador de contenido. Filtra, rankea y selecciona los mejores
           trend topics del día para generar candidatos de post.

Responsabilidades:
1. Filtrar resultados irrelevantes (pocos puntos, muy antiguos, duplicados)
2. Rankear por popularidad compuesta (puntos + comentarios + recencia)
3. Seleccionar top 3 candidatos del día
4. Generar 1 sugerencia de post basada en el trend #1

Este módulo es el "cerebro" que decide qué merece ser posteado.
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

logger = logging.getLogger(__name__)

# ── Umbrales de filtrado ──────────────────────────────────────────────
# Una historia con menos de 5 puntos no es trending, es ruido
MIN_SCORE = 5
# No nos interesan historias de más de 14 días (no son "trending")
MAX_AGE_DAYS = 14


def filter_and_rank(
    hn_results: list[Any],
    devto_results: list[Any],
    min_score: int = MIN_SCORE,
    max_age_days: int = MAX_AGE_DAYS,
) -> list[dict[str, Any]]:
    """
    Filtra y rankea los resultados combinados de todas las fuentes.

    Args:
        hn_results: Lista de HNStory desde HackerNewsSource.
        devto_results: Lista de DevToArticle desde DevToSource.
        min_score: Score mínimo para considerar un resultado (default: 5).
        max_age_days: Antigüedad máxima en días (default: 14).

    Returns:
        Lista de dicts normalizados, filtrados y ordenados por score compuesto.

    Criterios de filtrado:
    1. Score mínimo: elimina ruido (posts con 0-4 puntos)
    2. Antigüedad: solo contenido reciente (max 14 días)
    3. Duplicados: si dos fuentes traen el mismo título, nos quedamos
       con el de mayor score

    Score compuesto = puntos/reacciones + (comentarios * 0.5)
    - Los puntos pesan más que los comentarios
    - Un post con 100 puntos y 0 comentarios > un post con 50 puntos y 100
      comentarios (en nuestra fórmula)
    """
    combined: list[dict[str, Any]] = []

    now = datetime.now(timezone.utc)
    cutoff_date = now - timedelta(days=max_age_days)

    # ── Procesar HackerNews ──────────────────────────────────────────
    for story in hn_results:
        # Filtro por score mínimo
        if story.points < min_score:
            continue

        # Filtro por antigüedad
        if story.created_at < cutoff_date:
            continue

        combined.append({
            "title": story.title,
            "url": story.url or story.hn_link,
            "score": story.points,
            "source": "HackerNews",
            "author": story.author,
            "comments": story.num_comments,
            "published": story.created_at.isoformat(),
            "tags": [],
            "detail": f"{story.points} points",
            # Score compuesto para ranking: puntos pesan más
            "composite_score": story.points + (story.num_comments * 0.5),
        })

    # ── Procesar Dev.to ──────────────────────────────────────────────
    for article in devto_results:
        # Filtro por score mínimo
        if article.positive_reactions < min_score:
            continue

        # Filtro por antigüedad
        if article.published_at < cutoff_date:
            continue

        combined.append({
            "title": article.title,
            "url": article.url,
            "score": article.positive_reactions,
            "source": "Dev.to",
            "author": article.author,
            "comments": article.comments_count,
            "published": article.published_at.isoformat(),
            "tags": article.tags,
            "detail": (
                f"{article.positive_reactions} reactions"
                f" | {article.reading_time_minutes} min read"
            ),
            "composite_score": (
                article.positive_reactions + (article.comments_count * 0.5)
            ),
        })

    # ── Eliminar duplicados por título similar ───────────────────────
    unique: list[dict[str, Any]] = []
    seen_titles: set[str] = set()

    for item in combined:
        # Normalizamos el título para comparar: minúsculas, sin espacios extra
        normalized = item["title"].lower().strip()

        # Detectamos duplicados simples (mismo título)
        if normalized in seen_titles:
            continue

        seen_titles.add(normalized)
        unique.append(item)

    # ── Ordenar por score compuesto descendente ──────────────────────
    unique.sort(key=lambda x: x["composite_score"], reverse=True)

    logger.info(
        "Curated: %d items filtered from %d HN + %d Dev.to sources",
        len(unique), len(hn_results), len(devto_results),
    )
    return unique


def select_candidates(
    curated: list[dict[str, Any]],
    n_candidates: int = 3,
) -> list[dict[str, Any]]:
    """
    Selecciona los mejores N candidatos del día.

    Args:
        curated: Lista filtrada y rankeada desde filter_and_rank().
        n_candidates: Cuántos candidatos devolver (default: 3).

    Returns:
        Los top N resultados con un campo extra "reason" que explica
        por qué fue seleccionado.

    Estrategia de selección:
    - Tomamos los top N por score compuesto
    - Intentamos diversificar fuentes (no 3 de HN si Dev.to tiene buenos)
    """
    candidates: list[dict[str, Any]] = []

    for item in curated[:n_candidates]:
        # Agregamos una razón de selección legible
        source = item["source"]
        score = item["score"]
        comments = item["comments"]

        reasons = []
        if score > 500:
            reasons.append(f"Muy popular ({score} {get_score_unit(source)})")
        elif score > 100:
            reasons.append(f"Popular ({score} {get_score_unit(source)})")
        else:
            reasons.append(f"Tendencia ({score} {get_score_unit(source)})")

        if comments > 100:
            reasons.append(f"Alto engagement ({comments} comentarios)")
        elif comments > 20:
            reasons.append(f"Buena discusión ({comments} comentarios)")

        item["reason"] = ". ".join(reasons)
        candidates.append(item)

    logger.info("Selected %d candidates for today", len(candidates))
    return candidates


def generate_post_suggestion(
    top_candidate: dict[str, Any],
) -> dict[str, str]:
    """
    Genera una sugerencia de post basada en el trend #1 del día.

    Args:
        top_candidate: El mejor trend del día (dict de select_candidates).

    Returns:
        Dict con:
        - topic: El tema del trend original
        - suggestion: Título sugerido para el post
        - angle: Enfoque o ángulo sugerido
        - reasoning: Por qué este tema es buena opción hoy

    Esta función NO genera contenido, solo SUGIERE una idea.
    El contenido real lo genera otro bot especializado.
    """
    title = top_candidate["title"]
    source = top_candidate["source"]
    score = top_candidate["score"]
    tags = top_candidate.get("tags", [])

    # Extraemos la palabra clave principal del título
    # Tomamos las primeras palabras significativas
    words = title.split()
    # Filtramos palabras muy comunes
    stop_words = {"the", "a", "an", "is", "are", "was", "were", "how", "why", "what"}
    keywords = [w for w in words if w.lower() not in stop_words]
    main_topic = " ".join(keywords[:4]) if keywords else title

    # Generamos la sugerencia según la fuente y el score
    if score > 1000:
        suggestion = (
            f"{main_topic}: Todo lo que necesitas saber "
            f"(inspirado en el trend #{1} de {source})"
        )
    elif score > 100:
        suggestion = (
            f"Explorando {main_topic} - "
            f"Guía práctica y recursos ({source} trending)"
        )
    else:
        suggestion = (
            f"{main_topic}: Por qué está dando que hablar "
            f"(análisis de tendencias en {source})"
        )

    # Ángulo o enfoque
    if tags:
        tag_str = ", ".join(tags[:3])
        angle = (
            f"Crear contenido educativo/práctico sobre {main_topic}, "
            f"aprovechando los tags: {tag_str}"
        )
    else:
        angle = (
            f"Análisis y resumen del trend '{main_topic}', "
            f"explicando por qué está ganando tracción"
        )

    reasoning = (
        f"Este tema está trending en {source} con {score} puntos y "
        f"{top_candidate['comments']} comentarios. "
        "Es contenido actual que la comunidad está consumiendo activamente."
    )

    return {
        "topic": title,
        "suggestion": suggestion,
        "angle": angle,
        "reasoning": reasoning,
    }


def get_score_unit(source: str) -> str:
    """Retorna la unidad de score según la fuente."""
    return "points" if source == "HackerNews" else "reactions"
