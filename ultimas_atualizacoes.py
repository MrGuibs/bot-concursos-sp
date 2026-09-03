import requests
from bs4 import BeautifulSoup
import json
import os
from datetime import datetime


# ============================================================
# CONFIGURAÇÕES
# ============================================================

URL = "https://www.pciconcursos.com.br/concursos/sudeste/"
ARQUIVO_VISTOS = "sp_vistos.json"

TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = "688863045"

TELEGRAM_URL = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

HEADERS = {
    "User-Agent": "Mozilla/5.0"
}


# ============================================================
# BUSCAR PÁGINA DO PCI
# ============================================================

def buscar_pagina(url):

    resposta = requests.get(
        url,
        headers=HEADERS,
        timeout=30
    )

    resposta.raise_for_status()

    return BeautifulSoup(
        resposta.text,
        "html.parser"
    )


# ============================================================
# COLETAR NOTÍCIAS DE SÃO PAULO
# ============================================================

def coletar_noticias_sp(soup):

    sp = soup.find(
        "div",
        class_="ua",
        id="SP"
    )

    if not sp:
        raise Exception(
            "Bloco de São Paulo não encontrado."
        )

    proximo_estado = sp.find_next(
        "div",
        class_="ua"
    )

    if not proximo_estado:
        raise Exception(
            "Próximo estado não encontrado."
        )

    noticias = []
    urls_vistas = set()

    for elemento in sp.find_all_next():

        if elemento == proximo_estado:
            break

        if elemento.name != "a":
            continue

        url = elemento.get("href")

        if not url:
            continue

        if "/noticias/" not in url:
            continue

        titulo = elemento.get_text(
            " ",
            strip=True
        )

        if not titulo:
            continue

        if url in urls_vistas:
            continue

        urls_vistas.add(url)

        noticias.append({
            "titulo": titulo,
            "url": url
        })

    return noticias


# ============================================================
# BUSCAR DATA DA NOTÍCIA
# ============================================================

def obter_dados_noticia(url):

    soup = buscar_pagina(url)

    data_publicacao = None
    data_modificacao = None

    # --------------------------------------------------------
    # Primeiro tenta JSON-LD
    # --------------------------------------------------------

    for script in soup.find_all(
        "script",
        type="application/ld+json"
    ):

        try:

            dados = json.loads(
                script.get_text(strip=True)
            )

        except Exception:
            continue

        # JSON-LD pode ser uma lista ou objeto
        objetos = []

        if isinstance(dados, list):
            objetos = dados

        elif isinstance(dados, dict):

            if "@graph" in dados:
                objetos = dados["@graph"]

            else:
                objetos = [dados]

        for objeto in objetos:

            if not isinstance(objeto, dict):
                continue

            if objeto.get("@type") == "NewsArticle":

                data_publicacao = objeto.get(
                    "datePublished"
                )

                data_modificacao = objeto.get(
                    "dateModified"
                )

                break

        if data_publicacao:
            break


    # --------------------------------------------------------
    # Fallback: <abbr class="published">
    # --------------------------------------------------------

    if not data_publicacao:

        publicado = soup.find(
            "abbr",
            class_="published"
        )

        if publicado:

            data_publicacao = publicado.get(
                "title"
            )


    return {
        "data_publicacao": data_publicacao,
        "data_modificacao": data_modificacao
    }


# ============================================================
# FORMATAR DATA
# ============================================================

def formatar_data(data):

    if not data:
        return "Não informado"

    try:

        # Exemplo:
        # 2026-08-04T19:13:29-03:00

        data_obj = datetime.fromisoformat(
            data
        )

        return data_obj.strftime(
            "%d/%m/%Y às %H:%M"
        )

    except Exception:

        return data


# ============================================================
# ENVIAR TELEGRAM
# ============================================================

def enviar_telegram(
    titulo,
    url,
    data_publicacao,
    data_modificacao
):

    agora = datetime.now()

    data_detectado = agora.strftime(
        "%d/%m/%Y às %H:%M"
    )

    publicado = formatar_data(
        data_publicacao
    )

    modificado = formatar_data(
        data_modificacao
    )

    mensagem = (
        "🆕 <b>NOVA ATUALIZAÇÃO — SÃO PAULO</b>\n\n"

        f"🏛️ <b>{titulo}</b>\n\n"

        f"📅 <b>Publicado no PCI:</b>\n"
        f"{publicado}\n\n"

        f"✏️ <b>Última alteração:</b>\n"
        f"{modificado}\n\n"

        f"🕐 <b>Detectado pelo bot:</b>\n"
        f"{data_detectado}\n\n"

        f"🔗 <a href=\"{url}\">Ver notícia</a>"
    )

    dados = {
        "chat_id": CHAT_ID,
        "text": mensagem,
        "parse_mode": "HTML",
        "disable_web_page_preview": False
    }

    resposta = requests.post(
        TELEGRAM_URL,
        data=dados,
        timeout=30
    )

    resposta.raise_for_status()

    resultado = resposta.json()

    if not resultado.get("ok"):
        raise Exception(
            f"Erro retornado pelo Telegram: {resultado}"
        )


# ============================================================
# CARREGAR HISTÓRICO
# ============================================================

def carregar_historico():

    if not os.path.exists(
        ARQUIVO_VISTOS
    ):
        return set()

    with open(
        ARQUIVO_VISTOS,
        "r",
        encoding="utf-8"
    ) as arquivo:

        return set(
            json.load(arquivo)
        )


# ============================================================
# SALVAR HISTÓRICO
# ============================================================

def salvar_historico(vistos):

    with open(
        ARQUIVO_VISTOS,
        "w",
        encoding="utf-8"
    ) as arquivo:

        json.dump(
            list(vistos),
            arquivo,
            ensure_ascii=False,
            indent=2
        )


# ============================================================
# PROGRAMA PRINCIPAL
# ============================================================

def main():

    print("==========================================")
    print(" BOT PCI CONCURSOS — SÃO PAULO")
    print("==========================================")

    print("\nConsultando PCI...")

    soup = buscar_pagina(URL)

    noticias = coletar_noticias_sp(
        soup
    )

    print(
        f"Notícias de SP encontradas: "
        f"{len(noticias)}"
    )

    vistos = carregar_historico()

    novas = [
        noticia
        for noticia in noticias
        if noticia["url"] not in vistos
    ]

    print(
        f"Notícias novas: {len(novas)}"
    )

    # --------------------------------------------------------
    # Processa somente notícias novas
    # --------------------------------------------------------

    for noticia in novas:

        print()
        print("-" * 70)
        print(
            f"Nova notícia: "
            f"{noticia['titulo']}"
        )

        try:

            print(
                "Consultando data de publicação..."
            )

            dados = obter_dados_noticia(
                noticia["url"]
            )

            print(
                "Publicação:",
                formatar_data(
                    dados["data_publicacao"]
                )
            )

            enviar_telegram(
                noticia["titulo"],
                noticia["url"],
                dados["data_publicacao"],
                dados["data_modificacao"]
            )

            # Só registra depois do envio
            vistos.add(
                noticia["url"]
            )

            print(
                "✅ Enviado para o Telegram."
            )

        except Exception as erro:

            print(
                "❌ Erro ao processar notícia:"
            )

            print(erro)

    salvar_historico(
        vistos
    )

    print()
    print("Histórico atualizado.")
    print("==========================================")


# ============================================================
# EXECUTAR
# ============================================================

if __name__ == "__main__":
    main()
