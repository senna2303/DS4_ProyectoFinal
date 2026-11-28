"""Motor de búsqueda aproximada sobre el índice SQLite.

Criterio de similitud (documentado también en el README):

1. La consulta y los fragmentos se normalizan igual (minúsculas, sin acentos,
   sin puntuación). Así "Sesión" y "sesion" son equivalentes.
2. Si la consulta normalizada aparece tal cual dentro del fragmento
   -> coincidencia exacta, puntuación 1.00.
3. Si no, se recorre el fragmento con una "ventana deslizante" de palabras
   (de n-1, n y n+1 palabras, donde n = palabras de la consulta) y se calcula
   Levenshtein.ratio(consulta, ventana) para cada una. La puntuación del
   fragmento es la mejor ventana. ratio = 1 - distancia/(len_a + len_b), por lo
   que va de 0.0 a 1.0 y tolera errores de escritura ("aprobasion" ~ "aprobacion").
4. Se descartan los fragmentos con puntuación menor a UMBRAL (0.75 por defecto).
5. Orden: mayor puntuación primero; en empate, por nombre de acta y página.
"""
import threading
import time
from contextlib import closing

from Levenshtein import ratio

from database import get_connection
from indexer.normalizador import normalizar, tokens_alineados

UMBRAL = 0.75
LIMITE = 50
CONTEXTO = 20  # palabras de contexto a cada lado de la coincidencia

_lock = threading.Lock()
_cache = {"version": None, "fragmentos": []}


def _cargar_indice() -> list[tuple]:
    """Carga los fragmentos en memoria; se recarga solo si el índice cambió."""
    with closing(get_connection()) as conn:
        version = tuple(conn.execute(
            "SELECT COUNT(*), COALESCE(MAX(id), 0) FROM fragmentos").fetchone())
        with _lock:
            if _cache["version"] == version:
                return _cache["fragmentos"]
        filas = conn.execute(
            """SELECT f.documento_id, f.numero_pagina, f.texto_original,
                      f.texto_normalizado, d.texto_enlace, d.url_origen
               FROM fragmentos f JOIN documentos d ON d.id = f.documento_id
               ORDER BY f.id"""
        ).fetchall()
    fragmentos = [
        (r["documento_id"], r["numero_pagina"], r["texto_original"],
         r["texto_normalizado"], r["texto_normalizado"].split(),
         r["texto_enlace"], r["url_origen"])
        for r in filas
    ]
    with _lock:
        _cache["version"] = version
        _cache["fragmentos"] = fragmentos
    return fragmentos


def estadisticas() -> dict:
    with closing(get_connection()) as conn:
        docs = conn.execute("SELECT COUNT(*) FROM documentos WHERE indexado = 1").fetchone()[0]
        frags = conn.execute("SELECT COUNT(*) FROM fragmentos").fetchone()[0]
        fallidos = conn.execute("SELECT COUNT(*) FROM errores_indexado").fetchone()[0]
    return {"documentos": docs, "fragmentos": frags, "fallidos": fallidos}


def _mejor_ventana(q_norm: str, n: int, tokens: list[str]) -> tuple[float, int, int]:
    """Mejor (puntuación, inicio, fin) de ventanas de palabras contra la consulta."""
    mejor = (0.0, 0, 0)
    for tam in {max(1, n - 1), n, n + 1}:
        if tam > len(tokens):
            continue
        for ini in range(len(tokens) - tam + 1):
            r = ratio(q_norm, " ".join(tokens[ini:ini + tam]))
            if r > mejor[0]:
                mejor = (r, ini, ini + tam)
    return mejor


def _armar_fragmento_visible(texto_original: str, ini: int, fin: int) -> dict:
    """Texto original dividido en (antes, coincidencia, después) con contexto."""
    originales, _ = tokens_alineados(texto_original)
    a = max(0, ini - CONTEXTO)
    b = min(len(originales), fin + CONTEXTO)
    return {
        "antes": ("… " if a > 0 else "") + " ".join(originales[a:ini]),
        "coincidencia": " ".join(originales[ini:fin]),
        "despues": " ".join(originales[fin:b]) + (" …" if b < len(originales) else ""),
    }


def buscar(consulta: str, umbral: float = UMBRAL, limite: int = LIMITE) -> dict:
    inicio = time.perf_counter()
    q_norm = normalizar(consulta)
    if not q_norm:
        return {"resultados": [], "total": 0, "segundos": 0.0}

    n = len(q_norm.split())
    candidatos = []
    vistos = set()

    for (doc_id, pagina, original, normalizado, tokens, nombre, url) in _cargar_indice():
        pos = normalizado.find(q_norm)
        if pos != -1:
            puntuacion = 1.0
            ini = normalizado.count(" ", 0, pos)
            fin = ini + n
            ventana = q_norm
        else:
            puntuacion, ini, fin = _mejor_ventana(q_norm, n, tokens)
            if puntuacion < umbral:
                continue
            ventana = " ".join(tokens[ini:fin])

        # Los fragmentos se traslapan: evita mostrar la misma coincidencia dos veces
        clave = (doc_id, pagina, ventana)
        if clave in vistos:
            continue
        vistos.add(clave)
        candidatos.append((puntuacion, nombre, pagina, original, ini, fin, url))

    candidatos.sort(key=lambda c: (-c[0], c[1], c[2]))
    total = len(candidatos)

    resultados = []
    for puntuacion, nombre, pagina, original, ini, fin, url in candidatos[:limite]:
        resultados.append({
            "nombre": nombre,
            "pagina": pagina,
            "url": url,
            "puntuacion": puntuacion,
            "exacta": puntuacion == 1.0,
            "fragmento": _armar_fragmento_visible(original, ini, fin),
        })

    return {
        "resultados": resultados,
        "total": total,
        "segundos": time.perf_counter() - inicio,
    }
