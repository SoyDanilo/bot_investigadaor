#!/usr/bin/env python3
"""
Bot Investigador - Ethical Trending Topics Aggregator.

BUSCA TRENDS SOBRE UN TEMA ESPECÍFICO, los guarda en JSON + SQLite
y sugiere los 3 mejores candidatos para crear contenido.

Uso:
    python main.py "machine learning"       # Buscar, curar, guardar
    python main.py "machine learning" --limit 5
    python main.py --history                # Ver histórico guardado
    python main.py --history --days 30
"""

import argparse
import logging
import sys
from datetime import date
from sources.hackernews import HackerNewsSource
from sources.devto import DevToSource
from curator import filter_and_rank, select_candidates, generate_post_suggestion
from storage import json_store
from storage.sqlite_store import (
    initialize_database,
    save_daily_trends,
    get_history,
    get_most_trending_topics,
)

GREEN = "\033[92m"
CYAN = "\033[96m"
YELLOW = "\033[93m"
MAGENTA = "\033[95m"
BOLD = "\033[1m"
RESET = "\033[0m"
GRAY = "\033[90m"
RED = "\033[91m"


def display_results(topic: str, candidates: list[dict], suggestion: dict, saved_json: str) -> None:
    """Muestra los resultados guardados: top 3 candidatos + sugerencia."""
    print()
    print(f"{BOLD}{GREEN}{'=' * 5}  TRENDING TOPICS: '{topic}'  {'=' * 5}{RESET}")
    print(f"{GRAY}Data saved to: {saved_json}{RESET}\n")

    # ── Top 3 candidatos ────────────────────────────────────────────
    source_colors = {"HackerNews": CYAN, "Dev.to": MAGENTA}

    print(f"{BOLD}{YELLOW}RECOMENDACIONES DEL DIA{'>' * 5}{RESET}\n")

    for i, item in enumerate(candidates, 1):
        color = source_colors.get(item["source"], YELLOW)
        badge = f"{color}[{item['source']}]{RESET}"

        print(f"  {BOLD}{GREEN}Opcion #{i}{RESET}")
        print(f"  {BOLD}{item['title']}{RESET}")
        print(f"  {badge}  Score: {item['score']}  "
              f"Comentarios: {item['comments']}")
        print(f"  {GRAY}Por que: {item.get('reason', 'Tema popular')}{RESET}")

        if item.get("tags"):
            tags = " ".join(f"#{t}" for t in item["tags"][:4])
            print(f"  {GRAY}{tags}{RESET}")
        if item.get("url"):
            print(f"  {GRAY}{item['url'][:90]}{RESET}")
        print()

    # ── Sugerencia de post ──────────────────────────────────────────
    print(f"  {BOLD}{MAGENTA}SUGERENCIA DE POST{'*' * 5}{RESET}\n")
    print(f"  {BOLD}Tema:{RESET} {suggestion['topic']}")
    print(f"  {BOLD}Titulo sugerido:{RESET} {CYAN}{suggestion['suggestion']}{RESET}")
    print(f"  {BOLD}Enfoque:{RESET} {suggestion['angle']}")
    print(f"  {BOLD}Por que este tema:{RESET} {suggestion['reasoning']}")
    print()


def show_history(days: int = 7) -> None:
    """Muestra el historial de trends guardados en SQLite."""
    initialize_database()
    history = get_history(limit_days=days)

    print()
    print(f"{BOLD}{GREEN}{'=' * 5}  HISTORIAL (ultimos {days} dias)  {'=' * 5}{RESET}\n")

    if not history:
        print(f"{YELLOW}No hay datos guardados. Ejecuta: investigador.ps1 \"tema\"{RESET}")
        return

    for entry in history:
        fecha = entry.get("date", "?")
        total = entry.get("total_items", 0)
        top_score = entry.get("top_score", 0)
        print(f"  {BOLD}{fecha}{RESET}  "
              f"{GRAY}{total} trends, mejor score: {top_score}{RESET}")

    print()
    print(f"{BOLD}{YELLOW}Temas mas repetidos:{RESET}\n")

    trending = get_most_trending_topics(limit=10)
    if trending:
        for item in trending[:5]:
            title = item.get("title", "?")
            freq = item.get("frequency", 0)
            avg = item.get("avg_score", 0)
            print(f"  {GRAY}#{title}{RESET}  "
                  f"(aparecio {freq} veces, score: {avg or 0:.0f})")

    available = json_store.list_available_days()
    if available:
        print(f"\n{GRAY}Archivos JSON: {len(available)}{RESET}")
        for d in available[:5]:
            print(f"  {GRAY}data/daily/{d.isoformat()}.json{RESET}")
    print()


def run_investigation(topic: str, limit: int = 10, verbose: bool = False) -> None:
    """
    FLUJO PRINCIPAL: busca trends sobre UN TEMA, curate, guarda y muestra.

    1. Busca en HackerNews + Dev.to (2 requests HTTP)
    2. Filtra y rankea (elimina scores bajos, duplicados, antiguos)
    3. Selecciona top 3 candidatos + genera sugerencia de post
    4. Guarda TODO en JSON + SQLite
    5. Muestra resultados
    """
    hn = HackerNewsSource()
    devto = DevToSource()
    today = date.today()

    if verbose:
        print(f"{GRAY}[+] Buscando trends sobre '{topic}'...{RESET}")

    # ── 1. Buscar en fuentes ────────────────────────────────────────
    hn_stories = hn.search(topic, limit=limit)
    devto_articles = devto.search(topic, limit=limit)

    # ── 2. Curar: filtrar, rankear, seleccionar ─────────────────────
    curated = filter_and_rank(hn_stories, devto_articles)
    if not curated:
        print(f"\n{YELLOW}No se encontraron trends para '{topic}'. "
              f"Intenta con otro tema.{RESET}")
        return

    candidates = select_candidates(curated, n_candidates=3)
    suggestion = generate_post_suggestion(candidates[0])

    # ── 3. Guardar en JSON + SQLite ─────────────────────────────────
    initialize_database()

    saved_path = json_store.save_daily_results(today, curated, {
        "topic": topic,
        "top_score": curated[0]["score"] if curated else 0,
        "top_source": curated[0]["source"] if curated else "",
        "top_title": curated[0]["title"] if curated else "",
        "suggestion_title": suggestion["suggestion"],
    })

    save_daily_trends(today, curated, {
        "topic": topic,
        "suggestion": suggestion["suggestion"],
    })

    # ── 4. Mostrar resultados ───────────────────────────────────────
    display_results(topic, candidates, suggestion, saved_path)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Bot Investigador - Busca trends sobre un tema y sugiere contenido",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ejemplos:
  investigador.ps1 "machine learning"        Buscar y guardar trends
  investigador.ps1 "python" --limit 5        Buscar con limite
  investigador.ps1 --history                 Ver historial guardado
        """,
    )
    parser.add_argument(
        "topic", type=str, nargs="?", default=None,
        help="Tema a investigar (ej: 'machine learning')",
    )
    parser.add_argument("--limit", type=int, default=10,
                        help="Resultados por fuente (default: 10)")
    parser.add_argument("--history", action="store_true",
                        help="Ver historial de busquedas guardadas")
    parser.add_argument("--days", type=int, default=7,
                        help="Dias hacia atras en el historial (default: 7)")
    parser.add_argument("--verbose", "-v", action="store_true",
                        help="Mostrar progreso detallado")
    return parser.parse_args()


def main() -> None:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')

    args = parse_args()
    log_level = logging.DEBUG if args.verbose else logging.WARNING
    logging.basicConfig(level=log_level, format="%(levelname)s: %(message)s")

    try:
        # ── MODO HISTORIAL ──────────────────────────────────────────
        if args.history:
            show_history(days=args.days)
            return

        # ── MODO BUSQUEDA POR TEMA ──────────────────────────────────
        if not args.topic:
            print(f"{YELLOW}Error: Especifica un tema o usa --history.{RESET}")
            print(f"  investigador.ps1 \"machine learning\"")
            print(f"  investigador.ps1 --history")
            sys.exit(1)

        run_investigation(args.topic, limit=args.limit, verbose=args.verbose)

    except KeyboardInterrupt:
        print(f"\n{YELLOW}Busqueda cancelada.{RESET}")
        sys.exit(1)
    except Exception as e:
        print(f"\n{RED}Error: {e}{RESET}")
        if args.verbose:
            raise
        sys.exit(1)


if __name__ == "__main__":
    main()
