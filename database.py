import sqlite3
from pathlib import Path

DB_PATH = Path("data/actas.db")


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_db() -> None:
    with get_connection() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS fuentes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT UNIQUE NOT NULL,
                activa INTEGER DEFAULT 1,
                fecha_registro TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            -- indexado: 0 = pendiente, 1 = indexado con éxito, 2 = sin texto / error
            CREATE TABLE IF NOT EXISTS documentos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url_origen TEXT UNIQUE NOT NULL,
                texto_enlace TEXT NOT NULL,
                ruta_local TEXT UNIQUE NOT NULL,
                hash_archivo TEXT NOT NULL,
                indexado INTEGER DEFAULT 0,
                fecha_descarga TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS fragmentos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                documento_id INTEGER NOT NULL,
                numero_pagina INTEGER,
                texto_original TEXT NOT NULL,
                texto_normalizado TEXT NOT NULL,
                FOREIGN KEY (documento_id) REFERENCES documentos(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_fragmentos_doc
                ON fragmentos(documento_id);

            -- PDFs cuyo texto no pudo extraerse (escaneados, dañados, cifrados...)
            CREATE TABLE IF NOT EXISTS errores_indexado (
                documento_id INTEGER PRIMARY KEY,
                motivo TEXT NOT NULL,
                fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (documento_id) REFERENCES documentos(id) ON DELETE CASCADE
            );
        """)
