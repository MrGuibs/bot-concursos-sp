import requests
from bs4 import BeautifulSoup
import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo


# ============================================================
# CONFIGURAÇÕES
# ============================================================

URL_SP = "https://www.pciconcursos.com.br/concursos/sudeste/"
URL_NOTICIAS = "https://www.pciconcursos.com.br/noticias/"
URL_PREVISTOS = "https://www.pciconcursos.com.br/previstos/"

ARQUIVO_VISTOS_SP = "sp_vistos.json"
ARQUIVO_VISTOS_INTERESSE = "palavras_vistas.json"
ARQUIVO_VISTOS_PREVISTOS = "previstos_vistos.json"
ARQUIVO_VISTOS_ENVIADOS = "enviados_vistos.json"

TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = "688863045"

TELEGRAM_URL = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

HEADERS = {
    "User-Agent": "Mozilla/5.0"
}

FUSO_HORARIO = ZoneInfo("America/Sao_Paulo")


# ============================================================
# TERMOS DE INTERESSE
# ============================================================

TERMOS_INTERESSE = [

    # --------------------------------------------------------
    # RECEITA FEDERAL / ÁREA FISCAL
    # --------------------------------------------------------

    "Receita Federal",

    "Auditor-Fiscal",
    "Auditor Fiscal",
    "Auditoria Fiscal",

    "Auditor Estadual de Finanças Públicas",

    "Analista-Tributário",
    "Analista Tributário",

    "Fiscal de Tributos",
    "Fiscal Tributário",

    # --------------------------------------------------------
    # SEFAZ
    # --------------------------------------------------------

    "SEFAZ-SP",
    "SEFAZ SP",
    "SEFAZ - SP",

    "Secretaria da Fazenda e Planejamento de São Paulo",
    "Secretaria da Fazenda de São Paulo",

    "SEFAZ",

    # --------------------------------------------------------
    # CONTROLE
    # --------------------------------------------------------

    "Controle Interno",
    "Controladoria",

    "TCE-SP",
    "TCE SP",

    "CGE-SP",
    "CGE SP",

    "Controladoria-Geral da União",
    "CGU",

    "Tribunal de Contas da União",
    "TCU",

    # --------------------------------------------------------
    # ÓRGÃOS DE SÃO PAULO
    # --------------------------------------------------------

    "Prefeitura de São Paulo",

    "TJ-SP",
    "TJ SP",

    "MP-SP",
    "MP SP",

    "DPE-SP",
    "DPE SP",

    "TRF-3",
    "TRF 3",

    "TRT-2",
    "TRT 2",

    "TRE-SP",
    "TRE SP",

    # --------------------------------------------------------
    # ÓRGÃOS FEDERAIS
    # --------------------------------------------------------

    "Polícia Federal",
    "Polícia Rodoviária Federal",

    "Banco Central",

    "CVM",

    "Tesouro Nacional",
]


# ============================================================
# BUSCAR PÁGINA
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
            "url": url,
            "motivo": "Notícia classificada em SÃO PAULO"
        })

    return noticias


# ============================================================
# COLETAR NOTÍCIAS DE INTERESSE
# ============================================================

def coletar_noticias_interesse(soup):

    noticias = []
    urls_vistas = set()

    for elemento in soup.find_all("a"):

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

        titulo_normalizado = titulo.casefold()

        encontrados = []

        for termo in TERMOS_INTERESSE:

            if termo.casefold() in titulo_normalizado:

                encontrados.append(termo)

        if not encontrados:
            continue

        urls_vistas.add(url)

        noticias.append({
            "titulo": titulo,
            "url": url,
            "motivo": (
                "Concurso/área de interesse: "
                + ", ".join(encontrados)
            )
        })

    return noticias


# ============================================================
# COLETAR CONCURSOS PREVISTOS
# ============================================================

def coletar_concursos_previstos(soup):

    noticias = []
    urls_vistas = set()

    for elemento in soup.find_all("a"):

        url = elemento.get("href")

        if not url:
            continue

        if "/previstos/" not in url:
            continue

        titulo = elemento.get_text(
            " ",
            strip=True
        )

        if not titulo:
            continue

        if url in urls_vistas:
            continue

        titulo_normalizado = titulo.casefold()

        encontrados = []

        for termo in TERMOS_INTERESSE:

            if termo.casefold() in titulo_normalizado:

                encontrados.append(termo)

        if not encontrados:
            continue

        urls_vistas.add(url)

        noticias.append({
            "titulo": titulo,
            "url": url,
            "motivo": (
                "Concurso previsto de interesse: "
                + ", ".join(encontrados)
            )
        })

    return noticias


# ============================================================
# IDENTIFICAR SEFAZ-SP
# ============================================================

def identificar_sefaz_sp(titulo):

    titulo_normalizado = titulo.casefold()

    termos = [
        "sefaz-sp",
        "sefaz sp",
        "sefaz - sp",
        "secretaria da fazenda e planejamento de são paulo",
        "secretaria da fazenda de são paulo"
    ]

    return any(
        termo in titulo_normalizado
        for termo in termos
    )


# ============================================================
# BUSCAR DATA DA NOTÍCIA
# ============================================================

def obter_dados_noticia(url):

    soup = buscar_pagina(url)

    data_publicacao = None
    data_modificacao = None

    # --------------------------------------------------------
    # JSON-LD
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

            tipo = objeto.get("@type")

            if tipo == "NewsArticle":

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
    # FALLBACK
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
    data_modificacao,
    motivo
):

    agora = datetime.now(
        FUSO_HORARIO
    )

    data_detectado = agora.strftime(
        "%d/%m/%Y às %H:%M"
    )

    publicado = formatar_data(
        data_publicacao
    )

    modificado = formatar_data(
        data_modificacao
    )

    # --------------------------------------------------------
    # CABEÇALHO ESPECIAL SEFAZ-SP
    # --------------------------------------------------------

    if identificar_sefaz_sp(titulo):

        cabecalho = "🚨 <b>SEFAZ-SP</b>\n\n"

    else:

        cabecalho = "🆕 <b>NOVA ATUALIZAÇÃO</b>\n\n"

    mensagem = (
        cabecalho
        + f"🏛️ <b>{titulo}</b>\n\n"

        f"🎯 <b>Motivo do alerta:</b>\n"
        f"{motivo}\n\n"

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

def carregar_historico(arquivo):

    if not os.path.exists(arquivo):

        return set()

    with open(
        arquivo,
        "r",
        encoding="utf-8"
    ) as arquivo_json:

        return set(
            json.load(arquivo_json)
        )


# ============================================================
# SALVAR HISTÓRICO
# ============================================================

def salvar_historico(
    vistos,
    arquivo
):

    with open(
        arquivo,
        "w",
        encoding="utf-8"
    ) as arquivo_json:

        json.dump(
            list(vistos),
            arquivo_json,
            ensure_ascii=False,
            indent=2
        )


# ============================================================
# PROCESSAR NOTÍCIAS
# ============================================================

def processar_noticias(
    noticias,
    vistos,
    enviados,
    nome_tipo
):

    novas = [
        noticia
        for noticia in noticias
        if noticia["url"] not in vistos
        and noticia["url"] not in enviados
    ]

    print(
        f"{nome_tipo}: {len(novas)} notícia(s) nova(s)"
    )

    for noticia in novas:

        print()
        print("-" * 70)

        print(
            f"Nova notícia: {noticia['titulo']}"
        )

        print(
            f"Motivo: {noticia['motivo']}"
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
                dados["data_modificacao"],
                noticia["motivo"]
            )

            vistos.add(
                noticia["url"]
            )

            enviados.add(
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

    return vistos, enviados


# ============================================================
# PROGRAMA PRINCIPAL
# ============================================================

def main():

    print("==========================================")
    print(" BOT PCI CONCURSOS — SÃO PAULO")
    print("==========================================")

    # ========================================================
    # CARREGAR HISTÓRICO GLOBAL
    # ========================================================

    enviados = carregar_historico(
        ARQUIVO_VISTOS_ENVIADOS
    )

    print(
        f"\nHistórico global de enviados: "
        f"{len(enviados)} notícia(s)"
    )

    # ========================================================
    # 1. NOTÍCIAS DE SÃO PAULO
    # ========================================================

    print(
        "\n🇸🇵 Consultando notícias de SÃO PAULO..."
    )

    soup_sp = buscar_pagina(
        URL_SP
    )

    noticias_sp = coletar_noticias_sp(
        soup_sp
    )

    print(
        f"Notícias de SP encontradas: "
        f"{len(noticias_sp)}"
    )

    vistos_sp = carregar_historico(
        ARQUIVO_VISTOS_SP
    )

    vistos_sp, enviados = processar_noticias(
        noticias_sp,
        vistos_sp,
        enviados,
        "Notícias de SP"
    )

    salvar_historico(
        vistos_sp,
        ARQUIVO_VISTOS_SP
    )

    # ========================================================
    # 2. ÚLTIMAS NOTÍCIAS / ÁREA DE INTERESSE
    # ========================================================

    print(
        "\n🎯 Consultando concursos/áreas de interesse..."
    )

    soup_noticias = buscar_pagina(
        URL_NOTICIAS
    )

    noticias_interesse = coletar_noticias_interesse(
        soup_noticias
    )

    print(
        f"Notícias de interesse encontradas: "
        f"{len(noticias_interesse)}"
    )

    vistos_interesse = carregar_historico(
        ARQUIVO_VISTOS_INTERESSE
    )

    if not os.path.exists(
        ARQUIVO_VISTOS_INTERESSE
    ):

        print(
            "\nInicializando histórico "
            "de interesses..."
        )

        for noticia in noticias_interesse:

            vistos_interesse.add(
                noticia["url"]
            )

        print(
            f"{len(noticias_interesse)} notícia(s) "
            "existente(s) registrada(s) sem envio."
        )

    else:

        vistos_interesse, enviados = processar_noticias(
            noticias_interesse,
            vistos_interesse,
            enviados,
            "Concursos/áreas de interesse"
        )

    salvar_historico(
        vistos_interesse,
        ARQUIVO_VISTOS_INTERESSE
    )

    # ========================================================
    # 3. CONCURSOS PREVISTOS
    # ========================================================

    print(
        "\n🔮 Consultando concursos previstos..."
    )

    soup_previstos = buscar_pagina(
        URL_PREVISTOS
    )

    noticias_previstas = coletar_concursos_previstos(
        soup_previstos
    )

    print(
        f"Concursos previstos de interesse encontrados: "
        f"{len(noticias_previstas)}"
    )

    vistos_previstos = carregar_historico(
        ARQUIVO_VISTOS_PREVISTOS
    )

    if not os.path.exists(
        ARQUIVO_VISTOS_PREVISTOS
    ):

        print(
            "\nInicializando histórico "
            "de concursos previstos..."
        )

        for noticia in noticias_previstas:

            vistos_previstos.add(
                noticia["url"]
            )

        print(
            f"{len(noticias_previstas)} notícia(s) "
            "existente(s) registrada(s) sem envio."
        )

    else:

        vistos_previstos, enviados = processar_noticias(
            noticias_previstas,
            vistos_previstos,
            enviados,
            "Concursos previstos"
        )

    salvar_historico(
        vistos_previstos,
        ARQUIVO_VISTOS_PREVISTOS
    )

    # ========================================================
    # SALVAR HISTÓRICO GLOBAL
    # ========================================================

    salvar_historico(
        enviados,
        ARQUIVO_VISTOS_ENVIADOS
    )

    # ========================================================
    # FINAL
    # ========================================================

    print()
    print(
        f"Histórico global atualizado: "
        f"{len(enviados)} notícia(s) enviadas."
    )

    print(
        "Históricos atualizados."
    )

    print("==========================================")


# ============================================================
# EXECUTAR
# ============================================================

if __name__ == "__main__":
    main()
