"""Normalización de texto compartida por el indexador y el buscador.

Regla clave: la normalización se aplica *token por token* (token = palabra
separada por espacios en el texto original). Así, el token i del texto
normalizado corresponde al token i del texto original (descartando los que
quedan vacíos), lo que permite resaltar la coincidencia en el texto original.
"""
import unicodedata


def normalizar_token(token: str) -> str:
    """Minúsculas, sin acentos y sin signos de puntuación."""
    token = unicodedata.normalize("NFD", token.lower())
    token = "".join(c for c in token if unicodedata.category(c) != "Mn")
    return "".join(c for c in token if c.isalnum())


def tokens_alineados(texto: str) -> tuple[list[str], list[str]]:
    """Devuelve (tokens originales, tokens normalizados), alineados 1 a 1.

    Los tokens que quedan vacíos tras normalizar (por ejemplo '-' o '...')
    se descartan en ambas listas.
    """
    originales, normalizados = [], []
    for tok in texto.split():
        norm = normalizar_token(tok)
        if norm:
            originales.append(tok)
            normalizados.append(norm)
    return originales, normalizados


def normalizar(texto: str) -> str:
    return " ".join(tokens_alineados(texto)[1])
