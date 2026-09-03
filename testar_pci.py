import requests
from bs4 import BeautifulSoup

URL = "https://www.pciconcursos.com.br/concursos/sudeste/"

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
