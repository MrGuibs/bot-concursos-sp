"""Verifica se uma página do PCI está acessível.

Uso: python scripts/testar_pci.py [URL]
"""

import sys

import requests
from bs4 import BeautifulSoup

URL = sys.argv[1] if len(sys.argv) > 1 else "https://www.pciconcursos.com.br/concursos/sudeste/"

resposta = requests.get(
    URL,
    headers={
        "User-Agent": "Mozilla/5.0"
    },
    timeout=30
)

print("Status:", resposta.status_code)

soup = BeautifulSoup(resposta.text, "html.parser")

print("Título:", soup.title.get_text(strip=True))

print("Tamanho da página:", len(resposta.text), "caracteres")
