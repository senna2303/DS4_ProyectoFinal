from database import get_connection

with get_connection() as conn:
    filas = conn.execute(
        "SELECT texto_enlace, url_origen FROM documentos ORDER BY id"
    ).fetchall()

print(f"Total de documentos: {len(filas)}\n")
for f in filas[:15]:
    print(f"- {f['texto_enlace'][:60]}  |  {f['url_origen']}")