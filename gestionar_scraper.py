import argparse
import sqlite3
from database import get_connection, init_db
from scraper.crawler import ejecutar_recopilacion_completa


def agregar_url(url: str) -> None:
    try:
        with get_connection() as conn:
            conn.execute("INSERT INTO fuentes (url) VALUES (?)", (url.strip(),))
        print(f"[OK] URL registrada permanentemente: {url}")
    except sqlite3.IntegrityError:
        print(f"[AVISO] La URL ya estaba registrada: {url}")


def listar_urls() -> None:
    with get_connection() as conn:
        filas = conn.execute("SELECT id, url, activa FROM fuentes").fetchall()
    if not filas:
        print("No hay URLs registradas.")
        return
    for f in filas:
        estado = "Activa" if f["activa"] else "Inactiva"
        print(f"[{f['id']}] ({estado}) {f['url']}")


if __name__ == "__main__":
    init_db()
    parser = argparse.ArgumentParser(description="Gestor de recopilación de actas en PDF")
    subparsers = parser.add_subparsers(dest="comando", required=True)

    p_add = subparsers.add_parser("agregar", help="Registrar una nueva URL para escanear")
    p_add.add_argument("url", help="URL completa de la página de actas")

    subparsers.add_parser("listar", help="Mostrar URLs configuradas")

    p_run = subparsers.add_parser("ejecutar", help="Iniciar descarga de PDFs")
    p_run.add_argument("--profundidad", type=int, default=2, help="Niveles de enlace a seguir")
    p_run.add_argument("--pausa", type=float, default=1.0, help="Segundos entre peticiones")

    args = parser.parse_args()

    if args.comando == "agregar":
        agregar_url(args.url)
    elif args.comando == "listar":
        listar_urls()
    elif args.comando == "ejecutar":
        totales = ejecutar_recopilacion_completa(max_depth=args.profundidad, pausa=args.pausa)
        print("\n=== Resumen de ejecución ===")
        print(f"Páginas visitadas : {totales['paginas_visitadas']}")
        print(f"PDFs descargados  : {totales['descargados']}")
        print(f"PDFs omitidos     : {totales['omitidos']} (ya existían)")
        print(f"Errores manejados : {totales['errores']}")