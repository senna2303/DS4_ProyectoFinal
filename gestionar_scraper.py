import argparse
import sqlite3
from database import get_connection, init_db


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


def mostrar_fallidos() -> None:
    from indexer.indexador import listar_fallidos
    filas = listar_fallidos()
    if not filas:
        print("Ningún PDF con problemas de extracción.")
        return
    print(f"PDFs cuyo texto no pudo extraerse: {len(filas)}\n")
    for f in filas:
        print(f"- {f['texto_enlace'][:60]} | {f['motivo']}\n  {f['url_origen']}")


if __name__ == "__main__":
    init_db()
    parser = argparse.ArgumentParser(description="Gestor de recopilación e indexación de actas en PDF")
    subparsers = parser.add_subparsers(dest="comando", required=True)

    p_add = subparsers.add_parser("agregar", help="Registrar una nueva URL para escanear")
    p_add.add_argument("url", help="URL completa de la página de actas")

    subparsers.add_parser("listar", help="Mostrar URLs configuradas")

    p_run = subparsers.add_parser("ejecutar", help="Iniciar descarga de PDFs")
    p_run.add_argument("--profundidad", type=int, default=2, help="Niveles de enlace a seguir")
    p_run.add_argument("--pausa", type=float, default=1.0, help="Segundos entre peticiones")

    p_idx = subparsers.add_parser("indexar", help="Extraer texto e indexar los PDFs pendientes")
    p_idx.add_argument("--reindexar", action="store_true",
                       help="Volver a procesar todos los PDFs, incluso los ya indexados")

    subparsers.add_parser("fallidos", help="Listar PDFs de los que no se pudo extraer texto")

    args = parser.parse_args()

    if args.comando == "agregar":
        agregar_url(args.url)
    elif args.comando == "listar":
        listar_urls()
    elif args.comando == "ejecutar":
        from scraper.crawler import ejecutar_recopilacion_completa
        totales = ejecutar_recopilacion_completa(max_depth=args.profundidad, pausa=args.pausa)
        print("\n=== Resumen de ejecución ===")
        print(f"Páginas visitadas : {totales['paginas_visitadas']}")
        print(f"PDFs descargados  : {totales['descargados']}")
        print(f"PDFs omitidos     : {totales['omitidos']} (ya existían)")
        print(f"Errores manejados : {totales['errores']}")
    elif args.comando == "indexar":
        from indexer.indexador import indexar_pendientes
        t = indexar_pendientes(reindexar=args.reindexar)
        print("\n=== Resumen de indexación ===")
        print(f"Documentos pendientes : {t['pendientes']}")
        print(f"Indexados             : {t['indexados']}")
        print(f"Sin texto extraíble   : {t['sin_texto']}")
        print(f"Con error             : {t['errores']}")
        if t["sin_texto"] or t["errores"]:
            print("Usa 'python gestionar_scraper.py fallidos' para ver cuáles.")
    elif args.comando == "fallidos":
        mostrar_fallidos()
