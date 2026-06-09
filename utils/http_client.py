"""
Módulo: utils/http_client.py
Propósito: Cliente HTTP respetuoso con rate limiting, retry logic y headers éticos.
           Todas las peticiones se identifican claramente para permitir
           a los administradores contactarnos si hay algún problema.

Este cliente es la capa base de comunicación con APIs externas.
Garantiza que NO sobrecargamos los servidores que consultamos.
"""

# Importamos time para controlar los delays entre requests (rate limiting)
import time
# Importamos logging para registrar eventos y errores sin romper la ejecución
import logging

# Importamos requests, la librería HTTP estándar de Python
import requests

# Creamos un logger específico para este módulo.
# __name__ es 'utils.http_client', lo que permite identificar el origen de los logs.
logger = logging.getLogger(__name__)


class RespectfulClient:
    """
    Cliente HTTP que respeta:
    - robots.txt (convención): solo accede a endpoints de API, no fuerza acceso.
    - Rate limits: delay mínimo configurable entre requests.
    - Identificación clara: User-Agent descriptivo con información de contacto.

    Esta clase es la base de toda la comunicación con APIs externas.
    Cada fuente (HackerNews, Dev.to) crea su propia instancia con su rate limit específico.
    """

    def __init__(
        self,
        min_delay: float = 1.0,
        max_retries: int = 3,
        user_agent: str | None = None,
    ):
        """
        Inicializa el cliente HTTP respetuoso.

        Args:
            min_delay: Segundos mínimos entre requests (default: 1.0s).
                       Cada fuente establece su propio delay según su rate limit.
            max_retries: Número máximo de reintentos ante fallos (default: 3).
                         Usa exponential backoff entre reintentos.
            user_agent: String personalizado para el header User-Agent.
                        Si es None, usa uno por defecto que identifica al bot.
        """
        # Guardamos la configuración de rate limiting
        self.min_delay = min_delay
        self.max_retries = max_retries
        # Inicializamos el timestamp del último request en 0 (nunca se ha hecho uno)
        self._last_request_time: float = 0.0

        # Creamos una sesión HTTP persistente.
        # Reutiliza la conexión TCP, es más eficiente que crear una nueva cada vez.
        self.session = requests.Session()

        # Configuramos headers que identifican claramente quién hace la petición.
        # Incluimos email de contacto por si los administradores necesitan contactarnos.
        self.session.headers.update({
            "User-Agent": user_agent or (
                "BotInvestigador/1.0 "
                "(Educational project; contact: bot@example.com) "
                "RespectfulScraper/1.0"
            ),
            # Solo aceptamos JSON, no HTML ni otros formatos
            "Accept": "application/json",
            # Preferimos inglés para respuestas consistentes
            "Accept-Language": "en-US,en;q=0.9",
        })

    def _wait_if_needed(self) -> None:
        """
        Espera si es necesario para respetar el rate limit.

        Calcula cuánto tiempo ha pasado desde el último request.
        Si no ha pasado suficiente tiempo (min_delay), duerme el tiempo restante.
        Esto aplica aunque sean requests a diferentes endpoints del mismo host.
        """
        # Calculamos el tiempo transcurrido desde el último request
        elapsed = time.time() - self._last_request_time

        # Si ha pasado menos tiempo que el delay mínimo, esperamos
        if elapsed < self.min_delay:
            wait = self.min_delay - elapsed
            logger.debug("Rate limiting: waiting %.2fs", wait)
            time.sleep(wait)

        # Actualizamos el timestamp del último request AHORA
        # (incluso si no esperamos, para mantener el intervalo)
        self._last_request_time = time.time()

    def get(self, url: str, **kwargs) -> requests.Response | None:
        """
        Realiza una petición GET con rate limiting y retry logic.

        Args:
            url: La URL a consultar.
            **kwargs: Argumentos adicionales para requests.Session.get()
                     (ej: params para query strings, headers adicionales).

        Returns:
            Response de requests si la petición fue exitosa.
            None si fallaron todos los reintentos.

        Comportamiento:
            1. Espera el tiempo necesario para respetar el rate limit.
            2. Hace la petición con timeout de 15 segundos.
            3. Si recibe 429 (Too Many Requests) o 503 (Service Unavailable):
               Espera el tiempo indicado en Retry-After y reintenta.
            4. Si hay timeout o error de red: espera con exponential backoff.
            5. Si fallan todos los intentos: retorna None.
        """
        # Iteramos desde el intento 1 hasta max_retries (inclusive)
        for attempt in range(1, self.max_retries + 1):
            # Respetamos el rate limit antes de cada intento
            self._wait_if_needed()

            try:
                # Hacemos la petición GET con timeout de 15s
                # timeout evita que el programa se cuelgue si el servidor no responde
                resp = self.session.get(url, timeout=15, **kwargs)

                # 429 = Too Many Requests (excedimos rate limit del servidor)
                # 503 = Service Unavailable (servidor temporalmente sobrecargado)
                if resp.status_code == 429 or resp.status_code == 503:
                    # Intentamos leer el header Retry-After (segundos a esperar)
                    # Si no está presente, esperamos 5 segundos por defecto
                    retry_after = int(resp.headers.get("Retry-After", 5))
                    logger.warning(
                        "Rate limited (attempt %d/%d). Retrying in %ds...",
                        attempt, self.max_retries, retry_after,
                    )
                    time.sleep(retry_after)
                    # Continuamos con el siguiente intento
                    continue

                # Si no es 429/503, lanzamos excepción para códigos 4xx/5xx
                # raise_for_status() lanza HTTPError si status_code >= 400
                resp.raise_for_status()

                # Si llegamos aquí, la petición fue exitosa
                return resp

            # Capturamos específicamente Timeout para dar un mensaje claro
            except requests.exceptions.Timeout:
                logger.warning(
                    "Timeout (attempt %d/%d): %s", attempt, self.max_retries, url
                )
                # Exponential backoff: 2^1=2s, 2^2=4s, 2^3=8s
                # No dormimos en el último intento porque ya no reintentaremos
                if attempt < self.max_retries:
                    time.sleep(2 ** attempt)

            # Capturamos cualquier otro error de requests (conexión, HTTP, etc.)
            except requests.exceptions.RequestException as e:
                logger.error(
                    "Request failed (attempt %d/%d): %s",
                    attempt, self.max_retries, e
                )
                # Exponential backoff igual que en timeout
                if attempt < self.max_retries:
                    time.sleep(2 ** attempt)
                else:
                    # En el último intento, retornamos None en lugar de relanzar
                    return None

        # Si llegamos aquí, todos los intentos fallaron
        return None
