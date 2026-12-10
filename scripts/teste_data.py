"""Mostra os metadados de data de uma notícia do PCI.

Uso: python scripts/teste_data.py [URL_DA_NOTICIA]
"""

import sys

import requests
from bs4 import BeautifulSoup

URL = sys.argv[1] if len(sys.argv) > 1 else "https://www.pciconcursos.com.br/noticias/autarquia-municipal-de-saude-de-itapecerica-da-serra-sp-abre-concurso-publico-com-salarios-de-ate-11576"

resposta = requests.get(
    URL,
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=30
)

resposta.raise_for_status()

soup = BeautifulSoup(resposta.text, "html.parser")

print("=" * 80)
print("META TAGS")
print("=" * 80)

for meta in soup.find_all("meta"):

    atributos = meta.attrs

    texto = str(atributos).lower()

    if any(palavra in texto for palavra in [
        "date",
        "publish",
        "published",
        "article",
        "modified",
        "update",
        "time"
    ]):

        print(atributos)


print()
print("=" * 80)
print("JSON-LD")
print("=" * 80)

for script in soup.find_all(
    "script",
    type="application/ld+json"
):

    print(script.get_text(strip=True))


print()
print("=" * 80)
print("ATRIBUTOS COM DATA")
print("=" * 80)

for elemento in soup.find_all(True):

    for atributo, valor in elemento.attrs.items():

        texto = f"{atributo} {valor}".lower()

        if any(palavra in texto for palavra in [
            "date",
            "publish",
            "published",
            "modified",
            "update",
            "2026"
        ]):

            print(
                elemento.name,
                atributo,
                valor
            )
