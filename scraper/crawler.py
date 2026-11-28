import re
import time
from collections import deque
from urllib.parse import urljoin, urlparse, urldefrag

import requests
from bs4 import BeautifulSoup

from database import get_connection
from scraper.downloader import descargar_pdf, HEADERS

EXTENSIONES_IGNORADAS = (
    ".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".ico",
    ".zip", ".rar", ".7z", ".mp3", ".mp4", ".avi",
    ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".css", ".js",
)
ESQUEMAS_VALIDOS = ("http", "https")
MAX_PAGINAS_POR_FUENTE = 200

# Una página solo se sigue si su texto o URL contienen alguna de estas palabras
PALABRAS_CLAVE = ("acta", "acuerdo", "historial", "sesion", "sesión")
REGEX_ANIO = re.compile(r"\b(19|20)\d{2}\b")

# Zonas de la página que son navegación y no contenido
ETIQUETAS_IGNORADAS = ("nav", "header", "footer", "aside")
CLASES_IGNORADAS = ()


def _limpiar_url(url: str) -> str:
    return urldefrag(url.strip())[0]


def _es_pdf(url: str) -> bool:
    return urlparse(url).path.lower().endswith(".pdf")


def _dominio(url: str) -> str:
    return urlparse(url).netloc.lower().removeprefix("www.")


def _texto_enlace(a_tag) -> str:
    texto = a_tag.get_text(" ", strip=True)
    if not texto:
        texto = (a_tag.get("title") or "").strip()
    if not texto:
        img = a_tag.find("img")
        texto = (img.get("alt") or "").strip() if img else ""
    return " ".join(texto.split())


def _es_relevante(enlace: str, texto: str) -> bool:
    """True si el enlace parece llevar a actas/acuerdos o a un año."""
    muestra = f"{texto} {urlparse(enlace).path}".lower()
    return any(p in muestra for p in PALABRAS_CLAVE) or bool(REGEX_ANIO.search(muestra))


def _quitar_navegacion(soup: BeautifulSoup) -> None:
    """Elimina menús, encabezado, pie y barras laterales del árbol HTML."""
    a_borrar = []
    for tag in soup.find_all(True):
        clases = " ".join(tag.get("class", [])).lower()
        ident = (tag.get("id") or "").lower()
        if tag.name in ETIQUETAS_IGNORADAS or any(
            c in clases or c in ident for c in CLASES_IGNORADAS
        ):
            a_borrar.append(tag)
    for tag in a_borrar:
        if not getattr(tag, "decomposed", False):
            tag.decompose()


def _obtener_html(url: str, timeout: int = 20) -> str | None:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout)
        resp.raise_for_status()
        if "html" not in resp.headers.get("Content-Type", "").lower():
            return None
        return resp.text
    except requests.RequestException as e:
        print(f"[ERROR DE RED] No se pudo abrir {url}: {e}")
        raise


def _obtener_fuentes_activas() -> list[str]:
    with get_connection() as conn:
        filas = conn.execute("SELECT url FROM fuentes WHERE activa = 1").fetchall()
    return [f["url"] for f in filas]


def _recorrer_fuente(url_inicial: str, max_depth: int, pausa: float,
                    totales: dict, pdfs_vistos: set) -> None:
    dominio_base = _dominio(url_inicial)
    cola = deque([(_limpiar_url(url_inicial), 0)])
    encolados = {_limpiar_url(url_inicial)}
    visitadas = 0

    while cola and visitadas < MAX_PAGINAS_POR_FUENTE:
        url, profundidad = cola.popleft()

        try:
            html = _obtener_html(url)
        except requests.RequestException:
            totales["errores"] += 1
            time.sleep(pausa)
            continue
        time.sleep(pausa)

        visitadas += 1
        if html is None:
            continue
        totales["paginas_visitadas"] += 1
        print(f"[PÁGINA] (nivel {profundidad}) {url}")

        soup = BeautifulSoup(html, "html.parser")
        _quitar_navegacion(soup)

        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            if href.lower().startswith(("mailto:", "tel:", "javascript:")):
                continue

            enlace = _limpiar_url(urljoin(url, href))
            if urlparse(enlace).scheme not in ESQUEMAS_VALIDOS:
                continue
            if _dominio(enlace) != dominio_base:
                continue

            texto = _texto_enlace(a)

            if _es_pdf(enlace):
                if enlace in pdfs_vistos:
                    continue
                pdfs_vistos.add(enlace)
                resultado = descargar_pdf(enlace, texto)
                if resultado == "descargado":
                    totales["descargados"] += 1
                    print(f"[PDF NUEVO] {texto[:60]} -> {enlace}")
                    time.sleep(pausa)
                elif resultado == "omitido":
                    totales["omitidos"] += 1
                else:
                    totales["errores"] += 1
                    time.sleep(pausa)
            elif (profundidad < max_depth
                    and enlace not in encolados
                    and not urlparse(enlace).path.lower().endswith(EXTENSIONES_IGNORADAS)
                    and _es_relevante(enlace, texto)):
                encolados.add(enlace)
                cola.append((enlace, profundidad + 1))


def ejecutar_recopilacion_completa(max_depth: int = 2, pausa: float = 1.0) -> dict:
    totales = {"paginas_visitadas": 0, "descargados": 0, "omitidos": 0, "errores": 0}
    pdfs_vistos: set = set()

    fuentes = _obtener_fuentes_activas()
    if not fuentes:
        print("[AVISO] No hay URLs activas. Usa: python gestionar_scraper.py agregar <url>")
        return totales

    for url in fuentes:
        print(f"\n=== Fuente: {url} ===")
        _recorrer_fuente(url, max_depth, pausa, totales, pdfs_vistos)

    return totales