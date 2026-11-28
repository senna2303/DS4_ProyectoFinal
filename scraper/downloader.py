import hashlib
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from database import get_connection

PDF_DIR = Path("data/pdfs")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; BuscadorActasAcademico/1.0)"
}


def _crear_sesion() -> requests.Session:
    """Sesión con reintentos para fallos temporales de red o del servidor."""
    sesion = requests.Session()
    sesion.headers.update(HEADERS)
    reintentos = Retry(
        total=3,
        backoff_factor=1,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
    )
    adaptador = HTTPAdapter(max_retries=reintentos)
    sesion.mount("http://", adaptador)
    sesion.mount("https://", adaptador)
    return sesion


SESION = _crear_sesion()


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

    try:
        with closing(get_connection()) as conn:
            existente = conn.execute(
                "SELECT id, ruta_local FROM documentos WHERE url_origen = ?",
                (url_pdf,)
            ).fetchone()
    except sqlite3.Error as e:
        print(f"[ERROR DE BD] No se pudo consultar {url_pdf}: {e}")
        return "error"

    if existente and Path(existente["ruta_local"]).exists():
        return "omitido"

    ruta_destino = (
        Path(existente["ruta_local"])
        if existente
        else PDF_DIR / _generar_nombre_seguro(url_pdf)
    )

    try:
        resp = SESION.get(url_pdf, timeout=timeout)
        resp.raise_for_status()

        contenido = resp.content
        # Verificar firma mágica de PDF para evitar guardar HTML de error
        if not contenido.startswith(b"%PDF"):
            print(f"[AVISO] El enlace no devolvió un PDF válido: {url_pdf}")
            return "error"

        # Escribir a un temporal y renombrar: nunca queda un PDF a medias
        temporal = ruta_destino.with_suffix(".tmp")
        temporal.write_bytes(contenido)
        os.replace(temporal, ruta_destino)

        hash_archivo = hashlib.sha256(contenido).hexdigest()
        nombre_acta = texto_enlace.strip() or ruta_destino.stem

        with closing(get_connection()) as conn:
            with conn:  # commit al terminar el bloque
                if existente:
                    # El archivo se volvió a descargar: hay que reindexarlo
                    conn.execute(
                        "DELETE FROM fragmentos WHERE documento_id = ?",
                        (existente["id"],)
                    )
                    conn.execute(
                        """UPDATE documentos
                        SET hash_archivo = ?, indexado = 0,
                        fecha_descarga = CURRENT_TIMESTAMP
                        WHERE id = ?""",
                        (hash_archivo, existente["id"])
                    )
                else:
                    conn.execute(
                        """INSERT INTO documentos
                        (url_origen, texto_enlace, ruta_local, hash_archivo)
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
    except sqlite3.Error as e:
        print(f"[ERROR DE BD] No se pudo registrar {url_pdf}: {e}")
        return "error"