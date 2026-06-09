"""
Módulo: sources/devto.py
Propósito: Fuente de datos que consulta Dev.to usando su API pública.
           No requiere API key para acceso de solo lectura.

API utilizada: Forem API (https://developers.forem.com/api)
Rate limit oficial: 10 requests por 30 segundos (1 request cada 3 segundos)

¡ATENCIÓN! Este rate limit es mucho más restrictivo que el de HackerNews.
Por eso usamos min_delay=3.0 en el cliente HTTP para cumplir estrictamente.
"""

# Importamos logging para registrar actividad
import logging
# Importamos dataclass para estructuras de datos auto-documentadas
from dataclasses import dataclass
# Importamos datetime para manejar fechas de publicación
from datetime import datetime
# Importamos Any para tipado flexible de parámetros de búsqueda
from typing import Any

# Importamos nuestro cliente HTTP respetuoso
from utils.http_client import RespectfulClient

# Logger específico de este módulo (sources.devto)
logger = logging.getLogger(__name__)

# URL base de la API pública de Dev.to (Forem API)
# Forem es el motor open-source que usa Dev.to
BASE_URL = "https://dev.to/api"


@dataclass
class DevToArticle:
    """
    Representa un artículo de Dev.to.

    Atributos:
        title: Título del artículo.
        url: URL completa del artículo en dev.to.
        positive_reactions: Número de "me gusta"/reacciones positivas.
                            Principal indicador de popularidad en Dev.to.
        comments_count: Número de comentarios en el artículo.
        author: Nombre del autor del artículo.
        tags: Lista de tags/etiquetas del artículo (ej: ["python", "tutorial"]).
        published_at: Fecha y hora de publicación (con timezone).
        reading_time_minutes: Tiempo estimado de lectura en minutos.
        cover_image: URL de la imagen de portada (puede ser None).
    """
    title: str
    url: str
    positive_reactions: int
    comments_count: int
    author: str
    tags: list[str]
    published_at: datetime
    reading_time_minutes: int
    cover_image: str | None


class DevToSource:
    """
    Fuente de datos para Dev.to.

    Se encarga de:
    1. Tomar un tema de búsqueda
    2. Consultar la API de Dev.to (con rate limiting estricto de 3s entre requests)
    3. Parsear los resultados como DevToArticle
    4. Ordenarlos por reacciones positivas (popularidad)

    Separada como clase propia porque:
    - Cada fuente tiene su propio rate limit y endpoint
    - Sigue el principio de Responsabilidad Única
    - Permite añadir más fuentes sin modificar código existente (OCP)
    """

    def __init__(self, client: RespectfulClient | None = None):
        """
        Inicializa la fuente de Dev.to.

        Args:
            client: Instancia de RespectfulClient (opcional).
                    Si no se provee, crea una con min_delay=3.0s.
                    3.0 segundos entre requests = 10 requests/30 segundos.
                    Esto cumple EXACTAMENTE con el rate limit oficial de Dev.to.

        Por qué 3.0s:
        - Rate limit oficial: 10 requests por 30 segundos
        - 30 segundos / 10 requests = 3 segundos por request
        - Usar un delay menor violaría los términos de uso
        """
        # Dev.to API rate limit: 10 requests per 30 seconds = 1 req / 3s minimum
        # min_delay=3.0 ensures we stay within the official limit.
        self.client = client or RespectfulClient(min_delay=3.0)

    def search(self, query: str, limit: int = 15) -> list[DevToArticle]:
        """
        Busca artículos trending en Dev.to sobre un tema.

        Args:
            query: Tema a buscar (ej: "machine learning", "web development").
            limit: Máximo de resultados a retornar (default: 15).
                   Limitado a 100 internamente porque la API de Dev.to no acepta más.

        Returns:
            Lista de DevToArticle ordenadas por reacciones positivas (más popular primero).
            Vacía si no hay resultados o error de conexión.

        Endpoint: GET /articles/search?q={query}&per_page={limit}
        La API de Dev.to permite búsqueda por texto completo y por tag.
        """
        # Construimos parámetros de búsqueda
        # min(limit, 100) porque Dev.to no acepta per_page > 100
        params: dict[str, Any] = {
            "q": query,                              # Término de búsqueda
            "per_page": min(limit, 100),              # Resultados por página (max 100)
        }

        logger.info("Searching Dev.to for: '%s'", query)

        # Realizamos la petición GET con rate limiting automático
        resp = self.client.get(f"{BASE_URL}/articles/search", params=params)

        # Si no hay respuesta, retornamos lista vacía
        if resp is None:
            logger.warning("No response from Dev.to API")
            return []

        # Parseamos la respuesta JSON
        # Dev.to devuelve un array directo de artículos (no un objeto con "hits")
        data = resp.json()

        # Convertimos cada artículo en un objeto DevToArticle
        articles: list[DevToArticle] = []
        for item in data:
            # Parseamos la fecha ISO 8601
            # Dev.to devuelve fechas como "2024-01-15T10:30:00.000Z"
            # El replace("Z", "+00:00") es necesario para Windows/Python 3.11+
            published_at = datetime.fromisoformat(
                item.get("published_at", "2000-01-01T00:00:00Z").replace("Z", "+00:00")
            )

            # Extraemos los tags del artículo
            # La API los devuelve como lista de strings en "tag_list"
            # Aplicamos strip() por si hay espacios alrededor
            tags = [t.strip() for t in item.get("tag_list", [])]

            # Extraemos el nombre del autor desde el objeto "user" anidado
            # item["user"]["name"]
            author = item.get("user", {}).get("name", "unknown")

            # Construimos el objeto DevToArticle
            article = DevToArticle(
                title=item.get("title", "Untitled"),
                url=item.get("url", ""),
                positive_reactions=item.get("positive_reactions_count", 0),
                comments_count=item.get("comments_count", 0),
                author=author,
                tags=tags,
                published_at=published_at,
                reading_time_minutes=item.get("reading_time_minutes", 0),
                cover_image=item.get("cover_image"),
            )
            articles.append(article)

        # Ordenamos por reacciones positivas descendente (más popular primero)
        articles.sort(key=lambda a: a.positive_reactions, reverse=True)

        logger.info("Found %d articles from Dev.to", len(articles))
        return articles

    def get_trending(self, limit: int = 10) -> list[DevToArticle]:
        """
        Obtiene los artículos más trending del momento en Dev.to
        sin necesidad de un tema específico.

        Args:
            limit: Máximo de resultados (default: 10).

        Returns:
            Lista de DevToArticle ordenadas por reacciones.

        Endpoint: GET /api/articles (sin búsqueda) -> artículos trending.
        Útil para el modo --daily.
        """
        # Endpoint /articles sin query devuelve los artículos trending
        params: dict[str, Any] = {"per_page": min(limit, 100)}

        logger.info("Getting trending from Dev.to")
        resp = self.client.get(f"{BASE_URL}/articles", params=params)

        if resp is None:
            logger.warning("No response from Dev.to API")
            return []

        data = resp.json()

        articles: list[DevToArticle] = []
        for item in data:
            published_at = datetime.fromisoformat(
                item.get("published_at", "2000-01-01T00:00:00Z").replace("Z", "+00:00")
            )
            tags = [t.strip() for t in item.get("tag_list", [])]
            author = item.get("user", {}).get("name", "unknown")

            article = DevToArticle(
                title=item.get("title", "Untitled"),
                url=item.get("url", ""),
                positive_reactions=item.get("positive_reactions_count", 0),
                comments_count=item.get("comments_count", 0),
                author=author,
                tags=tags,
                published_at=published_at,
                reading_time_minutes=item.get("reading_time_minutes", 0),
                cover_image=item.get("cover_image"),
            )
            articles.append(article)

        articles.sort(key=lambda a: a.positive_reactions, reverse=True)
        logger.info("Found %d trending articles from Dev.to", len(articles))
        return articles

    def search_by_tag(self, tag: str, limit: int = 15) -> list[DevToArticle]:
        """
        Alternativa de búsqueda: busca artículos por tag en lugar de texto libre.

        Args:
            tag: Tag a buscar (ej: "python", "react", "webdev").
            limit: Máximo de resultados.

        Returns:
            Lista de DevToArticle con ese tag, ordenadas por popularidad.

        Por qué existe este método:
        - La búsqueda por tag suele dar resultados más relevantes que texto libre
        - Útil para temas amplios donde el texto libre no funciona bien
        - Endpoint diferente: GET /articles?tag={tag}

        Nota: Actualmente no se usa desde main.py, pero se mantiene como
        utilidad para futuras integraciones o testing.
        """
        # Construimos parámetros para búsqueda por tag
        params: dict[str, Any] = {
            "tag": tag,                                # Tag exacto a buscar
            "per_page": min(limit, 100),               # Resultados por página
        }

        logger.info("Searching Dev.to by tag: '%s'", tag)

        # Endpoint diferente: /articles (no /articles/search)
        resp = self.client.get(f"{BASE_URL}/articles", params=params)

        if resp is None:
            logger.warning("No response from Dev.to API")
            return []

        data = resp.json()

        # Parseamos de forma idéntica a search()
        articles: list[DevToArticle] = []
        for item in data:
            published_at = datetime.fromisoformat(
                item.get("published_at", "2000-01-01T00:00:00Z").replace("Z", "+00:00")
            )
            tags = [t.strip() for t in item.get("tag_list", [])]
            author = item.get("user", {}).get("name", "unknown")

            article = DevToArticle(
                title=item.get("title", "Untitled"),
                url=item.get("url", ""),
                positive_reactions=item.get("positive_reactions_count", 0),
                comments_count=item.get("comments_count", 0),
                author=author,
                tags=tags,
                published_at=published_at,
                reading_time_minutes=item.get("reading_time_minutes", 0),
                cover_image=item.get("cover_image"),
            )
            articles.append(article)

        articles.sort(key=lambda a: a.positive_reactions, reverse=True)
        logger.info("Found %d articles from Dev.to by tag", len(articles))
        return articles
