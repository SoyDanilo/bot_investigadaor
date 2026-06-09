# 🏗️ Arquitectura de Bot Investigador

## 📋 Descripción General

**Bot Investigador** es un agregador de trending topics diseñado con una arquitectura modular y desacoplada. Sigue los principios SOLID y patrones de diseño que facilitan la extensión y el mantenimiento.

```
┌──────────────────────────────────────────────────────────────────┐
│                          main.py                                │
│  (CLI + Orquestacion + Presentacion)                             │
│                                                                  │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │                 BotInvestigador                          │   │
│  │  ┌──────────────┐  ┌──────────────┐                     │   │
│  │  │   HackerNews  │  │    Dev.to    │  ┌──────────────┐  │   │
│  │  │    Source     │  │    Source    │  │   Curator    │  │   │
│  │  └──────┬───────┘  └──────┬───────┘  │  (filtra,    │  │   │
│  │         │                 │          │   rankea,     │  │   │
│  │         ▼                 ▼          │   selecciona) │  │   │
│  │  ┌────────────────────────────────┐  └──────┬───────┘  │   │
│  │  │     RespectfulClient (utils)   │         │          │   │
│  │  │  - Rate limiting              │         ▼          │   │
│  │  │  - Retry logic                │  ┌──────────────────┐│   │
│  │  │  - Headers eticos             │  │    Storage       ││   │
│  │  └────────────────────────────────┘  │  - JSON (diario) ││   │
│  │                                     │  - SQLite (hist) ││   │
│  │                                     └──────────────────┘│   │
│  └──────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────┘
```

## 📁 Estructura de Archivos

```
bot_investigador/
│
├── main.py                  # Punto de entrada
├── curator.py               # Curador: filtra, rankea y selecciona trends
├── requirements.txt         # Dependencias
├── README.md                # Documentación principal
├── ARCHITECTURE.md          # Este archivo
│
├── data/                    # Datos persistentes (no se borran al reiniciar)
│   └── daily/               # JSON diarios: YYYY-MM-DD.json
│   └── history.db           # SQLite con histórico de trends
│
├── sources/                 # Paquete de fuentes de datos
│   ├── __init__.py
│   ├── hackernews.py        # Fuente: HackerNews (Algolia API)
│   └── devto.py             # Fuente: Dev.to (Forem API)
│
├── storage/                 # Paquete de persistencia
│   ├── __init__.py
│   ├── json_store.py        # JSON diario (data/daily/)
│   └── sqlite_store.py      # SQLite histórico (data/history.db)
│
└── utils/                   # Paquete de utilidades compartidas
    ├── __init__.py
    └── http_client.py        # Cliente HTTP respetuoso
```

## 🧩 Por qué está separado de esta forma

### 1. Separación por responsabilidades (SRP - Single Responsibility Principle)

Cada archivo tiene UNA razón para cambiar:

| Archivo | Responsabilidad | ¿Cuándo cambiaría? |
|---------|----------------|-------------------|
| `main.py` | Orquestación y presentación | Nuevo comando CLI o formato de salida |
| `curator.py` | Filtrar, rankear y seleccionar trends | Nuevos criterios de selección |
| `hackernews.py` | Obtener datos de HN | Cambia la API de HN |
| `devto.py` | Obtener datos de Dev.to | Cambia la API de Dev.to |
| `json_store.py` | Persistencia JSON diaria | Cambia formato de almacenamiento |
| `sqlite_store.py` | Persistencia SQLite histórica | Cambia esquema de base de datos |
| `http_client.py` | Comunicación HTTP ética | Cambia la política de rate limiting |

### 2. Patrón Adapter para normalización

Cada fuente (`HackerNewsSource`, `DevToSource`) actúa como un **Adapter** que convierte el formato específico de cada API en objetos Python uniformes. Luego `BotInvestigador` los normaliza a `AggregatedResult`.

**Ventaja**: Si agregamos RedditAPI como fuente, solo creamos `sources/reddit.py`. No modificamos nada existente (Open/Closed Principle).

### 3. Inyección de dependencias

Cada fuente recibe un `RespectfulClient` en su constructor. Esto:

-   Permite testear con mocks
-   Permite configurar rate limits diferentes por fuente
-   Desacopla la lógica HTTP de la lógica de negocio

## 📦 Descripción de cada archivo

### `main.py` — Punto de entrada y orquestador

**Propósito**: CLI, orquestación de fuentes y presentación de resultados.

**Componentes**:

| Componente | Tipo | Propósito |
|------------|------|-----------|
| `AggregatedResult` | Dataclass | Modelo de datos normalizado para resultados de cualquier fuente |
| `BotInvestigador` | Clase | Orquestador que consulta todas las fuentes y agrega resultados |
| `format_time_ago()` | Función | Convierte fechas a formato relativo humano |
| `display_results()` | Función | Renderiza los resultados en terminal con colores |
| `parse_args()` | Función | Configura y parsea argumentos CLI con argparse |
| `main()` | Función | Entry point que coordina todo el flujo |

**Flujo de `main()`**:

```
main()
  ├── sys.stdout.reconfigure()        # Unicode
  ├── parse_args()                     # Argumentos CLI
  ├── BotInvestigador()               # Crear orquestador
  ├── bot.search(topic)               # Buscar en todas las fuentes
  │     ├── HackerNewsSource.search()  # Consultar HN
  │     └── DevToSource.search()       # Consultar Dev.to
  ├── display_results()                # Mostrar resultados
  └── Manejo de errores (try/except)
```

### `sources/hackernews.py` — Fuente HackerNews

**Propósito**: Consultar la API de Algolia para HackerNews y devolver historias trending.

**Componentes**:

| Componente | Tipo | Propósito |
|------------|------|-----------|
| `HNStory` | Dataclass | Modelo de datos para una historia de HN |
| `HackerNewsSource` | Clase | Cliente de la API de Algolia para HN |

**API utilizada**: `https://hn.algolia.com/api/v1/search`
**Rate limit**: 10,000 requests/hora → `min_delay=0.5s` en el cliente
**Autenticación**: Ninguna (API pública)

**Detalles de implementación**:

-   Usa `tags=story` para filtrar solo historias (no comentarios)
-   Usa `numericFilters=points>1` para evitar posts spam con 0 puntos
-   Ordena resultados por puntos descendente (popularidad)
-   Si la historia no tiene URL externa, provee el link a la discusión en HN

### `sources/devto.py` — Fuente Dev.to

**Propósito**: Consultar la API pública de Dev.to y devolver artículos trending.

**Componentes**:

| Componente | Tipo | Propósito |
|------------|------|-----------|
| `DevToArticle` | Dataclass | Modelo de datos para un artículo de Dev.to |
| `DevToSource` | Clase | Cliente de la Forem API para Dev.to |

**API utilizada**: `https://dev.to/api/articles/search`
**Rate limit**: 10 requests/30 segundos → `min_delay=3.0s` en el cliente
**Autenticación**: Ninguna (solo lectura pública)

**Detalles de implementación**:

-   `min_delay=3.0s` es estricto para cumplir con el rate limit de 10 req/30s
-   Ordena por `positive_reactions_count` descendente (popularidad)
-   Incluye tags del artículo como metadato
-   Incluye tiempo de lectura estimado
-   Incluye `search_by_tag()` como método alternativo para búsqueda por etiquetas (actualmente no usado en producción)

### `curator.py` — Curador de contenido

**Proposito**: Filtra, rankea y selecciona los mejores trend topics del dia.
Es el "cerebro" que decide que merece ser posteado.

**Componentes**:

| Componente | Tipo | Proposito |
|------------|------|-----------|
| `filter_and_rank()` | Funcion | Filtra por score minimo (5), antiguedad (14 dias), elimina duplicados |
| `select_candidates()` | Funcion | Selecciona top 3 con razon de seleccion |
| `generate_post_suggestion()` | Funcion | Genera sugerencia de post basada en el trend #1 |

**Criterios de filtrado**:
- Score compuesto = `puntos + (comentarios * 0.5)`
- Minimo 5 puntos/reacciones (elimina ruido)
- Maximo 14 dias de antiguedad
- Deduplicacion por titulo normalizado

### `storage/json_store.py` — Persistencia JSON diaria

**Proposito**: Guardar los resultados de cada dia en archivos JSON legibles.
Los archivos se guardan en `data/daily/YYYY-MM-DD.json` y persisten
indefinidamente (no se borran al reiniciar el servidor).

**Componentes**:

| Componente | Tipo | Proposito |
|------------|------|-----------|
| `save_daily_results()` | Funcion | Guarda resultados del dia en JSON |
| `load_daily_results()` | Funcion | Carga resultados de un dia especifico |
| `list_available_days()` | Funcion | Lista todos los dias disponibles |
| `get_latest_results()` | Funcion | Obtiene resultados de los ultimos N dias |

### `storage/sqlite_store.py` — Base de datos SQLite historica

**Proposito**: Almacenar el historico completo de trends en SQLite para
consultas avanzadas (que temas se repiten, tendencias semanales, etc.).
La base de datos se guarda en `data/history.db`.

**Tablas**:

| Tabla | Proposito |
|-------|-----------|
| `daily_trends` | Un registro por dia de ejecucion |
| `trend_items` | Cada trend individual dentro de un dia |
| `trend_tags` | Tags asociados a cada trend (relacion N:M) |

**Funcionalidades**:
- `mark_as_candidate()`: Marca un trend como candidato (top 3)
- `mark_as_final()`: Marca un trend como el post final elegido
- `get_trends_by_date()`: Obtiene trends de una fecha
- `get_history()`: Historial de los ultimos N dias
- `get_most_trending_topics()`: Temas mas repetidos en el historico

### `utils/http_client.py` — Cliente HTTP respetuoso

**Propósito**: Proporcionar una capa de comunicación HTTP que respeta las normas de uso aceptable.

**Componentes**:

| Componente | Tipo | Propósito |
|------------|------|-----------|
| `RespectfulClient` | Clase | Cliente HTTP con rate limiting, retry y headers éticos |

**Características**:

-   **Rate limiting**: Delay mínimo configurable entre requests (cada fuente configura el suyo)
-   **User-Agent identificativo**: Incluye nombre del bot, propósito y email de contacto
-   **Retry con exponential backoff**: Reintenta hasta 3 veces con espera exponencial (2s, 4s, 8s)
-   **Manejo de 429/503**: Lee header `Retry-After` y espera el tiempo indicado
-   **Timeout**: 15 segundos máximo por request
-   **Sesión persistente**: Reutiliza conexiones TCP (más eficiente)

## 🔄 Flujo de datos completo

```
Usuario: python main.py "machine learning"
                │
                ▼
          parse_args()
          topic="machine learning", limit=15
                │
                ▼
          BotInvestigador.search("machine learning")
                │
        ┌───────┴───────┐
        ▼               ▼
  HackerNewsSource   DevToSource
   .search()          .search()
        │               │
        ▼               ▼
  List[HNStory]    List[DevToArticle]
        │               │
        └───────┬───────┘
                ▼
      Normalizar a AggregatedResult[]
                │
                ▼
      Sort by score (desc)
                │
                ▼
        display_results()
                │
                ▼
      Salida coloreada en terminal
```

## 🚀 Cómo agregar una nueva fuente

1.  Crear `sources/nueva_fuente.py`:

    ```python
    from dataclasses import dataclass
    from datetime import datetime
    from utils.http_client import RespectfulClient

    @dataclass
    class NuevaFuenteItem:
        title: str
        url: str
        score: int
        ...

    class NuevaFuenteSource:
        def __init__(self, client: RespectfulClient | None = None):
            self.client = client or RespectfulClient(min_delay=1.0)

        def search(self, query: str, limit: int = 15) -> list[NuevaFuenteItem]:
            # Implementar consulta a la API
            ...
    ```

2.  En `main.py`:
    -   Importar `NuevaFuenteSource`
    -   En `BotInvestigador.__init__()`: `self.nueva = NuevaFuenteSource()`
    -   En `BotInvestigador.search()`: agregar resultados normalizados

## ⚖️ Decisiones técnicas

### ¿Por qué no asyncio?

Actualmente las consultas a las fuentes son secuenciales. No usamos asyncio porque:

-   El cuello de botella son los rate limits (3s entre requests de Dev.to)
-   La concurrencia real no aceleraría significativamente
-   Simplifica el código y el debugging

**Futuro**: Se podría implementar con `concurrent.futures.ThreadPoolExecutor` para consultar fuentes en paralelo.

### ¿Por qué dataclasses en lugar de dicts?

-   Type hints explícitos (auto-documentación)
-   IDE autocompleta los campos
-   Inmutabilidad controlada
-   Serialización/deserialización más fácil

### ¿Por qué un cliente HTTP separado?

-   Centraliza la lógica de rate limiting (no replicarla en cada fuente)
-   Fácil de testear con mocks
-   Política de reintentos consistente
-   Separación de concerns: las fuentes solo se preocupan de parsear datos

### ¿Por qué colores ANSI en lugar de librerías (colorama, rich)?

-   Zero dependencias adicionales
-   Suficiente para la salida simple que necesitamos
-   `sys.stdout.reconfigure()` maneja la compatibilidad con Windows
-   Menor overhead de aprendizaje
