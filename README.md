# 🕵️ Bot Investigador - Ethical Trending Topics Aggregator

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![License](https://img.shields.io/badge/License-MIT-green)
![API](https://img.shields.io/badge/APIs-HackerNews%20%7C%20Dev.to-orange)

**Bot Investigador** es una herramienta CLI que busca **trending topics** sobre cualquier tema consultando APIs públicas gratuitas de forma ética y respetuosa. Obtiene resultados de HackerNews y Dev.to, los agrega y los ordena por popularidad.

## ✨ Características

-   **🔍 Búsqueda multi-fuente**: Consulta HackerNews y Dev.to en una sola ejecución
-   **⚡ Resultados agregados**: Combina y ordena por popularidad (puntos/reacciones)
-   **🤖 Ético por diseño**: Rate limiting, User-Agent identificativo, solo APIs autorizadas
-   **🎨 Salida coloreada**: Formato legible con colores ANSI para terminal
-   **📊 Métricas claras**: Puntos, reacciones, comentarios, tiempo de lectura
-   **🔧 Configurable**: Límite de resultados, modo verbose

## 🚀 Instalación

### Requisitos

-   Python 3.10 o superior
-   pip (gestor de paquetes de Python)

### Pasos

```bash
# 1. Clonar o copiar el proyecto
cd bots/bot_investigador

# 2. Instalar dependencias
pip install -r requirements.txt
```

## 📖 Uso

### Búsqueda básica

```bash
python main.py "machine learning"
```

### Más resultados por fuente

```bash
python main.py "web development" --limit 10
```

### Modo verbose (progreso detallado)

```bash
python main.py "rust programming" --verbose
```

### Ayuda

```bash
python main.py --help
```

### Ejemplos de temas

| Tema | Comando |
|------|---------|
| Machine Learning | `python main.py "machine learning"` |
| Desarrollo Web | `python main.py "web development"` |
| Rust | `python main.py "rust programming"` |
| Python | `python main.py "python"` |
| Inteligencia Artificial | `python main.py "artificial intelligence"` |

## 📋 Salida de ejemplo

```
=====  Trending Topics for: "machine learning"  =====

  #1  Machine Learning Crash Course
       [HackerNews] by google | 5y ago
       1926 points | 222 comments
       https://developers.google.com/machine-learning/crash-course

  #2  Machine Learning 101 slidedeck
       [HackerNews] by user123 | 3y ago
       1656 points | 120 comments
       https://example.com/ml-101

  #3  Build a Realtime Translation App with Gemini Live API
       [Dev.to] by devauthor | 2d ago  #ai #python #tutorial
       44 reactions | 8 min read | 4 comments
       https://dev.to/devauthor/build-realtime-translation-app
```

## 🧠 Arquitectura

```
bot_investigador/
├── main.py              # Punto de entrada, CLI, orquestación y presentación
├── requirements.txt     # Dependencias del proyecto
├── sources/
│   ├── hackernews.py    # Fuente HackerNews (Algolia API)
│   └── devto.py         # Fuente Dev.to (Forem API)
└── utils/
    └── http_client.py   # Cliente HTTP con rate limiting
```

Para más detalles, ver [ARCHITECTURE.md](ARCHITECTURE.md).

## 🌐 Fuentes de datos

| Fuente | API | Autenticación | Rate Limit |
|--------|-----|---------------|------------|
| [HackerNews](https://hn.algolia.com/api) | Algolia Search API | Ninguna | 10,000 req/hora |
| [Dev.to](https://developers.forem.com/api) | Forem API | Ninguna (solo lectura) | 10 req/30 segundos |

## 🤝 Ética y buenas prácticas

Este bot está diseñado siguiendo principios éticos de web scraping:

1.  **✅ Solo APIs autorizadas**: No scrapea HTML, solo consume APIs públicas
2.  **✅ Rate limiting**: Respeta los límites de cada API configurados individualmente
3.  **✅ Identificación clara**: User-Agent descriptivo con información de contacto
4.  **✅ Sin sobrecarga**: Mínimo delay configurable entre requests
5.  **✅ Manejo de errores**: Retry con exponential backoff ante errores

## 🛠️ Desarrollo

### Pruebas

```bash
# Probar con un tema específico
python main.py "tu tema" --verbose

# Probar con límite reducido
python main.py "tu tema" --limit 3
```

### Agregar una nueva fuente

1. Crear `sources/nueva_fuente.py` con una clase que tenga método `search(query, limit)`
2. La clase debe retornar una lista de dataclass con los campos relevantes
3. En `main.py`, agregar la fuente en `BotInvestigador.__init__()` y en `BotInvestigador.search()`

## 📄 Licencia

MIT - Proyecto educativo.

## ⚠️ Disclaimer

Este proyecto es educativo. No está afiliado ni respaldado por HackerNews, Algolia, Dev.to o Forem. Los datos se obtienen exclusivamente a través de las APIs públicas oficiales de cada plataforma, respetando sus términos de servicio y límites de uso.
