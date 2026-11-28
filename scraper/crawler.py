import time
from collections import deque
from urllib.parse import urljoin, urldefrag, urlparse
import requests
from bs4 import BeautifulSoup
from database import get_connection
from scraper.downloader import descargar_pdf, HEADERS

EXTENSIONES_IGNORADAS = (
    ".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp",
    ".css", ".js", ".ico", ".mp4", ".mp3", ".zip", ".rar", ".docx", ".xlsx"
)


def _es_url_valida(url: str, dominio_permitido: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return False
    if parsed.netloc != dominio_permitido:
        return False
    if parsed.path.lower().endswith(EXTENSIONES_IGNORADAS):
        return False
    return True


def _es_pdf(url: str) -> bool:
    return urlparse(url).path.lower().endswith(".pdf")


def rastrear_fuente(url_semilla: str, max_depth: int = 2, pausa: float = 1.0) -> dict:
    """
    Recorre una URL semilla y sus páginas intermedias hasta `max_depth` niveles.
    Descarga todos los PDFs encontrados y retorna estadísticas de ejecución.
    """
    dominio = urlparse(url_semilla).netloc
    visitados = set()
    pdfs_vistos_en_corrida = set()
    cola = deque([(url_semilla, 0)])

    stats = {"descargados": 0, "omitidos": 0, "errores": 0, "paginas_visitadas": 0}

    while cola:
        url_actual, profundidad = cola.popleft()
        url_limpia, _ = urldefrag(url_actual)

        if url_limpia in visitados:
            continue
        visitados.add(url_limpia)

        try:
            resp = requests.get(url_limpia, headers=HEADERS, timeout=15)
            resp.raise_for_status()
            stats["paginas_visitadas"] += 1
        except requests.RequestException as e:
            print(f"[ERROR PÁGINA] Inaccesible {url_limpia}: {e}")
            stats["errores"] += 1
            continue

        # Pausa respetuosa tras cada petición HTTP
        time.sleep(pausa)

        soup = BeautifulSoup(resp.text, "html.parser")

        for tag in soup.find_all("a", href=True):
            href = tag["href"].strip()
            if not href or href.startswith(("mailto:", "tel:", "javascript:")):
                continue

            enlace_absoluto, _ = urldefrag(urljoin(url_limpia, href))
            texto_enlace = " ".join(tag.get_text().split())

            # Caso 1: El enlace apunta directamente a un PDF
            if _es_pdf(enlace_absoluto):
                if enlace_absoluto in pdfs_vistos_en_corrida:
                    continue
                pdfs_vistos_en_corrida.add(enlace_absoluto)

                resultado = descargar_pdf(enlace_absoluto, texto_enlace)
                if resultado == "descargado":
                    print(f"[NUEVO] {texto_enlace or enlace_absoluto}")
                    stats["descargados"] += 1
                elif resultado == "omitido":
                    stats["omitidos"] += 1
                else:
                    stats["errores"] += 1

                time.sleep(pausa * 0.5)

            # Caso 2: Es una página intermedia dentro del límite de profundidad
            elif profundidad < max_depth and _es_url_valida(enlace_absoluto, dominio):
                if enlace_absoluto not in visitados:
                    cola.append((enlace_absoluto, profundidad + 1))

    return stats


def ejecutar_recopilacion_completa(max_depth: int = 2, pausa: float = 1.0) -> dict:
    with get_connection() as conn:
        fuentes = conn.execute("SELECT url FROM fuentes WHERE activa = 1").fetchall()

    resumen_total = {"descargados": 0, "omitidos": 0, "errores": 0, "paginas_visitadas": 0}

    for fila in fuentes:
        print(f"\n--- Escaneando fuente: {fila['url']} ---")
        res = rastrear_fuente(fila["url"], max_depth=max_depth, pausa=pausa)
        for k in resumen_total:
            resumen_total[k] += res[k]

    return resumen_total