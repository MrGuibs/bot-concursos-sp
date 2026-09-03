import requests
from bs4 import BeautifulSoup

URL = "https://www.pciconcursos.com.br/concursos/sudeste/"

resposta = requests.get(
    URL,
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=30
)

soup = BeautifulSoup(resposta.text, "html.parser")

print("\nCONCURSOS ENCONTRADOS:\n")

for link in soup.find_all("a", href=True):
    texto = link.get_text(" ", strip=True)

    if texto:
        print(texto)
