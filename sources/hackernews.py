"""
Módulo: sources/hackernews.py
Propósito: Fuente de datos que consulta HackerNews usando la API pública de Algolia.
           No requiere API key. Es completamente gratuita y pública.

API utilizada: Algolia HN Search API (https://hn.algolia.com/api)
Rate limit oficial: 10,000 requests/hora por IP (https://hn.algolia.com/api)

Nuestro bot usa min_delay=0.5s -> max ~7,200 requests/hora, muy por debajo del límite.
Usamos la API de Algolia porque permite búsqueda por texto y filtros,
mientras que la Firebase API oficial solo da acceso a items por ID.
"""

# Importamos logging para registrar actividad sin interrumpir la ejecución
import logging
# Importamos dataclass para crear estructuras de datos inmutables y auto-documentadas
from dataclasses import dataclass
# Importamos datetime para manejar fechas de publicación de forma precisa
from datetime import datetime
# Importamos Any para el tipado flexible de los parámetros de búsqueda
from typing import Any

# Importamos nuestro cliente HTTP respetuoso desde utils
from utils.http_client import RespectfulClient

# Logger específico de este módulo (sources.hackernews)
logger = logging.getLogger(__name__)

# URL base de la API de Algolia para HackerNews.
# Algolia es un motor de búsqueda que indexa HackerNews y provee una API pública.
BASE_URL = "https://hn.algolia.com/api/v1"


@dataclass
class HNStory:
    """
    Representa una historia (post) de HackerNews.

    Usamos dataclass porque:
    - Genera automáticamente __init__, __repr__, __eq__
    - Es inmutable si se usa frozen=True (aquí no por simplicidad)
    - Es auto-documentado: los tipos son explícitos

    Atributos:
        title: Título del post en HackerNews.
        url: URL externa del artículo (puede ser None si es un Ask HN o Show HN sin link).
        points: Puntos (upvotes) que ha recibido la historia. Indicador de popularidad.
        author: Usuario de HackerNews que publicó la historia.
        created_at: Fecha/hora exacta de publicación (con timezone).
        object_id: ID único de la historia en HackerNews.
        num_comments: Número de comentarios que tiene la historia.
    """
    title: str
    url: str | None         # Puede ser None para Ask HN sin enlace externo
    points: int
    author: str
    created_at: datetime
    object_id: int
    num_comments: int

    @property
    def hn_link(self) -> str:
        """
        Genera el enlace directo a la discusión en HackerNews.

        Este enlace se usa cuando la historia no tiene URL externa (url es None).
        Ejemplo: https://news.ycombinator.com/item?id=12345678
        """
        return f"https://news.ycombinator.com/item?id={self.object_id}"


class HackerNewsSource:
    """
    Fuente de datos para HackerNews.

    Esta clase se encarga de:
    1. Tomar un tema de búsqueda
    2. Consultar la API de Algolia
    3. Parsear los resultados como HNStory
    4. Ordenarlos por puntos (popularidad)

    Es una clase separada para:
    - Mantener la responsabilidad única (Single Responsibility Principle)
    - Poder testearla de forma aislada
    - Poder reemplazar la implementación sin afectar al resto del sistema
    """

    def __init__(self, client: RespectfulClient | None = None):
        """
        Inicializa la fuente de HackerNews.

        Args:
            client: Instancia de RespectfulClient (opcional).
                    Si no se provee, crea una con min_delay=0.5s.
                    0.5s entre requests = 2 requests/segundo = 7,200 requests/hora.
                    El límite de Algolia es 10,000 requests/hora, así que estamos seguros.

        Por qué permitir inyectar el cliente:
        - Facilita los tests (inyectar un mock)
        - Permite compartir cliente entre fuentes si es necesario
        """
        self.client = client or RespectfulClient(min_delay=0.5)

    def search(self, query: str, limit: int = 15) -> list[HNStory]:
        """
        Busca historias trending en HackerNews sobre un tema.

        Args:
            query: Tema a buscar (ej: "machine learning", "rust programming").
            limit: Máximo de resultados a retornar (default: 15).

        Returns:
            Lista de HNStory ordenadas por puntos (más popular primero).
            Vacía si no hay resultados o si hay error de conexión.

        Cómo funciona la API de Algolia:
        - Endpoint: /search
        - Parámetros:
          * query: texto a buscar
          * tags: filtro por tipo ('story' = solo historias, no comentarios)
          * hitsPerPage: resultados por página (máximo 1000)
          * numericFilters: filtro numérico (ej: points>1 para evitar posts sin votos)

        El filtro 'points>1' elimina:
        - Historias con 0 o 1 puntos (spam, posts nuevos sin relevancia)
        - Esto mejora la calidad de los resultados
        """
        # Construimos los parámetros de búsqueda para Algolia
        params: dict[str, Any] = {
            "query": query,                     # Término de búsqueda
            "tags": "story",                    # Solo historias (no comentarios)
            "hitsPerPage": limit,               # Resultados por página
            "numericFilters": "points>1",       # Solo historias con >1 puntos
        }

        # Log de la búsqueda (útil para debugging)
        logger.info("Searching HackerNews for: '%s'", query)

        # Hacemos la petición GET con rate limiting automático
        # Usamos f-string para construir la URL completa
        resp = self.client.get(f"{BASE_URL}/search", params=params)

        # Si no hay respuesta (todos los reintentos fallaron), retornamos vacío
        if resp is None:
            logger.warning("No response from HackerNews API")
            return []

        # Parseamos la respuesta JSON de Algolia
        data = resp.json()

        # La respuesta de Algolia tiene esta estructura:
        # {
        #   "hits": [
        #     {
        #       "title": "...",
        #       "url": "...",
        #       "points": 123,
        #       ...
        #     }
        #   ],
        #   ...
        # }
        # Extraemos los hits (resultados) o lista vacía si no hay
        hits = data.get("hits", [])

        # Convertimos cada hit (dict) en un objeto HNStory (dataclass)
        stories: list[HNStory] = []
        for hit in hits:
            # Parseamos la fecha ISO 8601 a datetime de Python
            # Algolia devuelve fechas como "2024-01-15T10:30:00Z"
            # Reemplazamos Z (Zulu/UTC) por +00:00 para que fromisoformat() lo entienda
            created_at = datetime.fromisoformat(
                hit.get("created_at", "2000-01-01T00:00:00Z").replace("Z", "+00:00")
            )

            # Construimos el objeto HNStory con valores por defecto seguros
            story = HNStory(
                title=hit.get("title", "Untitled"),           # Título del post
                url=hit.get("url"),                           # URL externa (puede ser None)
                points=hit.get("points", 0),                  # Puntos (upvotes)
                author=hit.get("author", "unknown"),           # Autor del post
                created_at=created_at,                        # Fecha de publicación
                object_id=hit.get("objectID", 0),             # ID único en HN
                num_comments=hit.get("num_comments", 0),      # Número de comentarios
            )
            stories.append(story)

        # Ordenamos por puntos descendente (más popular primero)
        # Esto es útil porque Algolia no siempre ordena por puntos
        stories.sort(key=lambda s: s.points, reverse=True)

        logger.info("Found %d stories from HackerNews", len(stories))
        return stories

    def get_trending(self, limit: int = 10) -> list[HNStory]:
        """
        Obtiene las historias más trending del momento en HackerNews
        sin necesidad de un tema específico.

        Args:
            limit: Máximo de resultados (default: 10).

        Returns:
            Lista de HNStory ordenadas por puntos.

        Útil para el modo --daily donde no buscamos un tema concreto,
        sino que queremos ver "qué está trending hoy".
        """
        # Llamamos a search() con query vacío.
        # Algolia interpreta query="" como "todo", y al tener
        # tags=story y numericFilters=points>1, devuelve las
        # historias más populares del momento.
        return self.search("", limit=limit)
