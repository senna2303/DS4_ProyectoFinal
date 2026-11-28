"""Extracción de texto de PDFs y creación del índice en SQLite."""
import sqlite3
from contextlib import closing
from pathlib import Path

from pypdf import PdfReader

from database import get_connection
from indexer.normalizador import tokens_alineados

# Fragmentos de ~80 palabras con traslape de 20: una frase que cae en el
# límite de un fragmento sigue apareciendo completa en el siguiente.
PALABRAS_POR_FRAGMENTO = 80
TRASLAPE = 20
MIN_CARACTERES_PDF = 30  # menos que esto en todo el PDF => se considera sin texto


def _extraer_paginas(ruta: Path) -> list[tuple[int, str]]:
    """Lista de (número_de_página, texto). Lanza excepción si el PDF es ilegible."""
    lector = PdfReader(str(ruta))
    if lector.is_encrypted:
        # Muchos PDFs "cifrados" solo tienen contraseña de propietario vacía
        if not lector.decrypt(""):
            raise ValueError("PDF protegido con contraseña")
    paginas = []
    for i, pagina in enumerate(lector.pages, start=1):
        try:
            texto = pagina.extract_text() or ""
        except Exception:  # una página dañada no debe tirar todo el documento
            texto = ""
        paginas.append((i, texto))
    return paginas


def _fragmentar(texto: str) -> list[tuple[str, str]]:
    """Divide una página en fragmentos. Devuelve (original, normalizado)."""
    originales, normalizados = tokens_alineados(texto)
    if not normalizados:
        return []
    paso = PALABRAS_POR_FRAGMENTO - TRASLAPE
    fragmentos = []
    for ini in range(0, len(normalizados), paso):
        fin = ini + PALABRAS_POR_FRAGMENTO
        fragmentos.append((" ".join(originales[ini:fin]), " ".join(normalizados[ini:fin])))
        if fin >= len(normalizados):
            break
    return fragmentos


def _indexar_documento(conn: sqlite3.Connection, doc: sqlite3.Row) -> tuple[str, str]:
    """Indexa un documento. Retorna ('ok'|'sin_texto'|'error', detalle)."""
    ruta = Path(doc["ruta_local"])
    if not ruta.exists():
        return "error", "el archivo ya no existe en disco"

    try:
        paginas = _extraer_paginas(ruta)
    except Exception as e:
        return "error", f"no se pudo leer el PDF: {e}"

    filas = []
    for num, texto in paginas:
        for original, normalizado in _fragmentar(texto):
            filas.append((doc["id"], num, original, normalizado))

    total_chars = sum(len(f[3]) for f in filas)
    if total_chars < MIN_CARACTERES_PDF:
        return "sin_texto", "no se extrajo texto (¿PDF escaneado? requeriría OCR)"

    with conn:
        # Borrar antes de insertar hace la operación idempotente: nunca duplica
        conn.execute("DELETE FROM fragmentos WHERE documento_id = ?", (doc["id"],))
        conn.executemany(
            """INSERT INTO fragmentos
               (documento_id, numero_pagina, texto_original, texto_normalizado)
               VALUES (?, ?, ?, ?)""",
            filas,
        )
    return "ok", f"{len(paginas)} páginas, {len(filas)} fragmentos"


def indexar_pendientes(reindexar: bool = False) -> dict:
    """Indexa los documentos con indexado = 0 (o todos si reindexar=True)."""
    totales = {"indexados": 0, "sin_texto": 0, "errores": 0, "pendientes": 0}

    with closing(get_connection()) as conn:
        if reindexar:
            with conn:
                conn.execute("UPDATE documentos SET indexado = 0")
        docs = conn.execute(
            "SELECT id, texto_enlace, ruta_local FROM documentos WHERE indexado = 0 ORDER BY id"
        ).fetchall()
        totales["pendientes"] = len(docs)

        for n, doc in enumerate(docs, start=1):
            estado, detalle = _indexar_documento(conn, doc)
            nombre = doc["texto_enlace"][:50]
            with conn:
                conn.execute("DELETE FROM errores_indexado WHERE documento_id = ?", (doc["id"],))
                if estado == "ok":
                    conn.execute("UPDATE documentos SET indexado = 1 WHERE id = ?", (doc["id"],))
                    totales["indexados"] += 1
                else:
                    # indexado = 2 evita reintentar en cada ejecución; 'reindexar' lo reintenta
                    conn.execute("DELETE FROM fragmentos WHERE documento_id = ?", (doc["id"],))
                    conn.execute("UPDATE documentos SET indexado = 2 WHERE id = ?", (doc["id"],))
                    conn.execute(
                        "INSERT INTO errores_indexado (documento_id, motivo) VALUES (?, ?)",
                        (doc["id"], detalle),
                    )
                    totales["sin_texto" if estado == "sin_texto" else "errores"] += 1
            marca = "OK" if estado == "ok" else "AVISO"
            print(f"[{marca}] ({n}/{len(docs)}) {nombre}: {detalle}")

    return totales


def listar_fallidos() -> list[sqlite3.Row]:
    with closing(get_connection()) as conn:
        return conn.execute(
            """SELECT d.texto_enlace, d.url_origen, e.motivo
               FROM errores_indexado e JOIN documentos d ON d.id = e.documento_id
               ORDER BY d.id"""
        ).fetchall()
