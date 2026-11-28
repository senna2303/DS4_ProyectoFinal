import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin
from scraper.downloader import HEADERS

URL = "https://fi-ing.unison.mx/actas/"
html = requests.get(URL, headers=HEADERS, timeout=20).text
soup = BeautifulSoup(html, "html.parser")

with open("enlaces.txt", "w", encoding="utf-8") as f:
    for a in soup.find_all("a", href=True):
        padres = []
        for p in a.parents:
            if p.name in ("nav", "header", "footer", "aside", "main", "article", "section", "div"):
                ident = p.get("id") or " ".join(p.get("class", []))
                if ident:
                    padres.append(f"{p.name}.{ident}")
            if len(padres) == 2:
                break
        texto = a.get_text(" ", strip=True)[:50]
        f.write(f"{urljoin(URL, a['href'])} | {texto} | {' < '.join(padres)}\n")

print("Listo: se creó enlaces.txt")