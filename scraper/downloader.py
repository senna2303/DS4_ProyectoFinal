import hashlib
import os
import re
from pathlib import Path
from urllib.parse import urlparse
import requests
from database import get_connection

PDF_DIR = Path("data/pdfs")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; BuscadorActasAcademico/1.0)"
}


def _generar_nombre_seguro(url_pdf: str) -> str:
    parsed = urlparse(url_pdf)
    nombre_base = os.path.basename(parsed.path) or "acta.pdf"
    nombre, ext = os.path.splitext(nombre_base)
    if ext.lower() != ".pdf":
        ext = ".pdf"

    nombre_limpio = re.sub(r"[^a-zA-Z0-9_-]", "_", nombre).strip("_")[:50] or "acta"
    hash_url = hashlib.sha256(url_pdf.encode("utf-8")).hexdigest()[:8]
    return f"{nombre_limpio}_{hash_url}{ext}"


def descargar_pdf(url_pdf: str, texto_enlace: str, timeout: int = 20) -> str:
    """
    Descarga un PDF si no existe localmente ni en BD.
    Retorna: 'descargado', 'omitido' o 'error'.
    """
    PDF_DIR.mkdir(parents=True, exist_ok=True)

    with get_connection() as conn:
        existente = conn.execute(
            "SELECT id, ruta_local FROM documentos WHERE url_origen = ?",
            (url_pdf,)
        ).fetchone()

        if existente and Path(existente["ruta_local"]).exists():
            return "omitido"

    ruta_destino = (
        Path(existente["ruta_local"])
        if existente
        else PDF_DIR / _generar_nombre_seguro(url_pdf)
    )

    try:
        resp = requests.get(url_pdf, headers=HEADERS, timeout=timeout, stream=True)
        resp.raise_for_status()

        contenido = resp.content
        # Verificar firma mágica de PDF para evitar guardar HTML de error
        if not contenido.startswith(b"%PDF"):
            print(f"[AVISO] El enlace no devolvió un PDF válido: {url_pdf}")
            return "error"

        ruta_destino.write_bytes(contenido)
        hash_archivo = hashlib.sha256(contenido).hexdigest()
        nombre_acta = texto_enlace.strip() or ruta_destino.stem

        with get_connection() as conn:
            if existente:
                conn.execute(
                    """UPDATE documentos
                       SET hash_archivo = ?, fecha_descarga = CURRENT_TIMESTAMP
                       WHERE id = ?""",
                    (hash_archivo, existente["id"])
                )
            else:
                conn.execute(
                    """INSERT INTO documentos (url_origen, texto_enlace, ruta_local, hash_archivo)
                       VALUES (?, ?, ?, ?)""",
                    (url_pdf, nombre_acta, str(ruta_destino), hash_archivo)
                )

        return "descargado"

    except requests.RequestException as e:
        print(f"[ERROR DE RED] No se pudo descargar {url_pdf}: {e}")
        return "error"
    except OSError as e:
        print(f"[ERROR DE DISCO] No se pudo guardar {ruta_destino}: {e}")
        return "error"