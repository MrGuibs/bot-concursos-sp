#!/usr/bin/env python3
"""
Bot PCI Concursos SP
====================

Monitora o PCI Concursos e envia ao Telegram:

* toda notícia do bloco de um estado (por padrão, São Paulo);
* notícias cujo título contém algum termo de interesse.

As fontes e os termos ficam em ``config.json``. Os históricos ficam em
``historico/`` (no GitHub Actions, essa pasta é o branch ``data``).

Variáveis de ambiente:

    TELEGRAM_TOKEN     token do bot (obrigatória, exceto em DRY_RUN)
    TELEGRAM_CHAT_ID   chat/grupo que recebe os alertas (obrigatória, exceto em DRY_RUN)
    DRY_RUN=1          imprime as mensagens em vez de enviar
    HISTORICO_DIR      pasta dos históricos (padrão: ./historico)
    BOT_CONFIG         caminho do config (padrão: ./config.json)
"""

from __future__ import annotations

import html
import json
import os
import re
import sys
import time
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Iterable, Iterator
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup


# ============================================================
# CONFIGURAÇÕES
# ============================================================

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = Path(os.getenv("BOT_CONFIG", BASE_DIR / "config.json"))
HISTORICO_DIR = Path(os.getenv("HISTORICO_DIR", BASE_DIR / "historico"))

# Antes, os históricos ficavam na raiz do repositório. Se ainda não existirem
# em HISTORICO_DIR, são lidos de lá uma única vez (migração automática).
LEGADO_DIR = BASE_DIR

ARQUIVO_ENVIADOS = "enviados_vistos.json"
ARQUIVO_FALHAS = "falhas.json"
ARQUIVO_ESTADO = "estado.json"

TOKEN = os.getenv("TELEGRAM_TOKEN", "").strip()
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()
DRY_RUN = os.getenv("DRY_RUN", "").strip().lower() in {"1", "true", "sim", "yes"}

HEADERS = {"User-Agent": "Mozilla/5.0"}
FUSO_HORARIO = ZoneInfo("America/Sao_Paulo")
TIMEOUT = 30

INTERVALO_ENTRE_ENVIOS = 1.0         # segundos entre mensagens (limite do Telegram)
MAX_TENTATIVAS_DATA = 3              # execuções tentando abrir a notícia antes de enviar sem datas
MAX_TENTATIVAS_ENVIO = 6             # execuções tentando enviar uma mensagem recusada antes de desistir
EXECUCOES_ATE_ALERTAR = 3            # falhas seguidas antes de avisar no Telegram
REPETIR_ALERTA_A_CADA = timedelta(hours=6)


class ErroTelegram(Exception):
    """Falha ao falar com o Telegram.

    ``por_mensagem=True`` indica que o problema é daquela mensagem específica
    (ex.: HTML inválido). Caso contrário, é um problema geral (token, chat_id,
    rede) e não adianta continuar tentando outras mensagens nesta execução.
    """

    def __init__(self, mensagem: str, por_mensagem: bool = False):
        super().__init__(mensagem)
        self.por_mensagem = por_mensagem


def log(*partes) -> None:
    print(*partes, flush=True)


# ============================================================
# TEXTO E TERMOS
# ============================================================

def normalizar(texto: str) -> str:
    """Minúsculas, sem acentos e com pontuação virando espaço.

    "TJ-SP", "TJ SP" e "TJ - SP" viram "tj sp"; "Polícia" vira "policia";
    "TRT 2ª Região" vira "trt 2 regiao".
    """
    decomposto = unicodedata.normalize("NFKD", re.sub("[ªº°]", " ", texto))
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^0-9a-z]+", " ", sem_acento.casefold()).split())


Termos = list[tuple[str, str]]  # (termo original, termo normalizado)


def preparar_termos(termos: Iterable[str]) -> Termos:
    unicos: dict[str, str] = {}
    for termo in termos:
        chave = normalizar(termo)
        if chave and chave not in unicos:
            unicos[chave] = termo
    return [(termo, chave) for chave, termo in unicos.items()]


def encontrar_termos(titulo: str, termos: Termos) -> list[str]:
    """Termos presentes no título, comparando palavras inteiras.

    "TRT-2" casa com "TRT-2" mas não com "TRT-22". Se um termo encontrado está
    contido em outro também encontrado ("SEFAZ" dentro de "SEFAZ-SP"), só o
    mais específico é mantido.
    """
    alvo = f" {normalizar(titulo)} "
    achados = [(termo, chave) for termo, chave in termos if f" {chave} " in alvo]
    return [
        termo
        for termo, chave in achados
        if not any(chave != outra and f" {chave} " in f" {outra} " for _, outra in achados)
    ]


# ============================================================
# CONFIG
# ============================================================

def carregar_config(caminho: Path = CONFIG_PATH) -> dict:
    with open(caminho, encoding="utf-8") as arquivo:
        bruto = json.load(arquivo)

    termos = bruto.get("termos_interesse", [])
    if isinstance(termos, dict):  # agrupados por categoria
        termos = [termo for grupo in termos.values() for termo in grupo]

    destaque = bruto.get("destaque", {})

    return {
        "fontes": [f for f in bruto.get("fontes", []) if f.get("ativa", True)],
        "termos": preparar_termos(termos),
        "destaque_termos": preparar_termos(destaque.get("termos", [])),
        "destaque_rotulo": destaque.get("rotulo", "DESTAQUE"),
    }


# ============================================================
# COLETA
# ============================================================

def criar_sessao() -> requests.Session:
    sessao = requests.Session()
    sessao.headers.update(HEADERS)
    return sessao


def buscar_pagina(sessao: requests.Session, url: str) -> BeautifulSoup:
    resposta = sessao.get(url, timeout=TIMEOUT)
    resposta.raise_for_status()
    return BeautifulSoup(resposta.text, "html.parser")


def extrair_links(elementos: Iterable, base_url: str, filtro_href: str) -> Iterator[tuple[str, str]]:
    """(título, url absoluta) de cada <a> único cujo href contém filtro_href."""
    urls_vistas: set[str] = set()
    for elemento in elementos:
        if getattr(elemento, "name", None) != "a":
            continue
        href = elemento.get("href")
        if not href or filtro_href not in href:
            continue
        titulo = elemento.get_text(" ", strip=True)
        if not titulo:
            continue
        url = urljoin(base_url, href)
        if url in urls_vistas:
            continue
        urls_vistas.add(url)
        yield titulo, url


def coletar_bloco_estado(soup: BeautifulSoup, fonte: dict) -> list[dict]:
    """Links entre <div class="ua" id="UF"> e o próximo <div class="ua">."""
    uf = fonte.get("estado", "SP")
    bloco = soup.find("div", class_="ua", id=uf)
    if not bloco:
        raise RuntimeError(
            f"Bloco do estado {uf} (div.ua#{uf}) não encontrado. O layout do PCI pode ter mudado."
        )

    proximo = bloco.find_next("div", class_="ua")
    if not proximo:
        raise RuntimeError(f"Não achei onde termina o bloco do estado {uf} (próximo div.ua).")

    def ate_o_proximo_estado():
        for elemento in bloco.find_all_next():
            if elemento is proximo:
                return
            yield elemento

    return [
        {"titulo": titulo, "url": url, "motivo": fonte["motivo"]}
        for titulo, url in extrair_links(ate_o_proximo_estado(), fonte["url"], fonte["filtro_href"])
    ]


def coletar_por_termos(soup: BeautifulSoup, fonte: dict, termos: Termos) -> list[dict]:
    noticias = []
    for titulo, url in extrair_links(soup.find_all("a"), fonte["url"], fonte["filtro_href"]):
        encontrados = encontrar_termos(titulo, termos)
        if encontrados:
            noticias.append({
                "titulo": titulo,
                "url": url,
                "motivo": f"{fonte['motivo']}: {', '.join(encontrados)}",
            })
    return noticias


COLETORES: dict[str, Callable[[BeautifulSoup, dict, dict], list[dict]]] = {
    "bloco_estado": lambda soup, fonte, config: coletar_bloco_estado(soup, fonte),
    "termos": lambda soup, fonte, config: coletar_por_termos(soup, fonte, config["termos"]),
}


# ============================================================
# DATAS DA NOTÍCIA
# ============================================================

def _objetos_json_ld(dados) -> list:
    if isinstance(dados, list):
        return [o for item in dados for o in _objetos_json_ld(item)]
    if isinstance(dados, dict):
        if "@graph" in dados:
            return _objetos_json_ld(dados["@graph"])
        return [dados]
    return []


def extrair_datas(soup: BeautifulSoup) -> dict:
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            dados = json.loads(script.get_text(strip=True))
        except ValueError:
            continue
        for objeto in _objetos_json_ld(dados):
            tipo = objeto.get("@type")
            tipos = tipo if isinstance(tipo, list) else [tipo]
            if "NewsArticle" in tipos and objeto.get("datePublished"):
                return {
                    "data_publicacao": objeto.get("datePublished"),
                    "data_modificacao": objeto.get("dateModified"),
                }

    publicado = soup.find("abbr", class_="published")
    return {
        "data_publicacao": publicado.get("title") if publicado else None,
        "data_modificacao": None,
    }


def obter_dados_noticia(sessao: requests.Session, url: str) -> dict:
    return extrair_datas(buscar_pagina(sessao, url))


def formatar_data(valor) -> str:
    if not valor:
        return "Não informado"
    try:
        data = datetime.fromisoformat(str(valor).strip().replace("Z", "+00:00"))
    except ValueError:
        return str(valor)
    if data.tzinfo:
        data = data.astimezone(FUSO_HORARIO)
    return data.strftime("%d/%m/%Y às %H:%M")


# ============================================================
# TELEGRAM
# ============================================================

def _esc(texto) -> str:
    return html.escape(str(texto), quote=False)


def montar_mensagem(noticia: dict, dados: dict, config: dict, agora: datetime | None = None) -> str:
    agora = agora or datetime.now(FUSO_HORARIO)

    if encontrar_termos(noticia["titulo"], config["destaque_termos"]):
        cabecalho = f"🚨 <b>{_esc(config['destaque_rotulo'])}</b>"
    else:
        cabecalho = "🆕 <b>NOVA ATUALIZAÇÃO</b>"

    return (
        f"{cabecalho}\n\n"
        f"🏛️ <b>{_esc(noticia['titulo'])}</b>\n\n"
        f"🎯 <b>Motivo do alerta:</b>\n{_esc(noticia['motivo'])}\n\n"
        f"📅 <b>Publicado no PCI:</b>\n{formatar_data(dados.get('data_publicacao'))}\n\n"
        f"✏️ <b>Última alteração:</b>\n{formatar_data(dados.get('data_modificacao'))}\n\n"
        f"🕐 <b>Detectado pelo bot:</b>\n{agora.strftime('%d/%m/%Y às %H:%M')}\n\n"
        f"🔗 <a href=\"{html.escape(noticia['url'], quote=True)}\">Ver notícia</a>"
    )


def enviar_telegram(sessao: requests.Session, texto: str, tentativas: int = 3) -> None:
    if DRY_RUN:
        log("\n[DRY_RUN] Mensagem que seria enviada:\n" + texto)
        return

    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": texto,
        "parse_mode": "HTML",
        "disable_web_page_preview": False,
    }
    ultimo_erro = "sem resposta"

    for tentativa in range(1, tentativas + 1):
        try:
            resposta = sessao.post(url, data=payload, timeout=TIMEOUT)
        except requests.RequestException as erro:
            ultimo_erro = f"erro de rede: {type(erro).__name__}"
            time.sleep(2 * tentativa)
            continue

        try:
            corpo = resposta.json()
        except ValueError:
            corpo = {}

        if resposta.status_code == 429:
            espera = int(corpo.get("parameters", {}).get("retry_after", 5))
            log(f"⏳ Telegram pediu para esperar {espera}s (limite de envio).")
            time.sleep(min(espera, 60) + 1)
            ultimo_erro = "429 Too Many Requests"
            continue

        if resposta.status_code >= 500:
            ultimo_erro = f"{resposta.status_code} no servidor do Telegram"
            time.sleep(2 * tentativa)
            continue

        if resposta.ok and corpo.get("ok"):
            time.sleep(INTERVALO_ENTRE_ENVIOS)
            return

        descricao = corpo.get("description", resposta.text[:200])
        # 400 genérico = problema desta mensagem (ex.: HTML inválido).
        # 400 "chat not found", 401, 403, 404 = configuração errada.
        por_mensagem = resposta.status_code == 400 and "chat not found" not in descricao.lower()
        raise ErroTelegram(f"Telegram {resposta.status_code}: {descricao}", por_mensagem=por_mensagem)

    raise ErroTelegram(f"Telegram indisponível após {tentativas} tentativas ({ultimo_erro})")


# ============================================================
# HISTÓRICOS
# ============================================================

def ler_json(nome: str, padrao):
    """Retorna (conteúdo, existia). Procura em HISTORICO_DIR e depois no legado."""
    for pasta in dict.fromkeys([HISTORICO_DIR, LEGADO_DIR]):
        caminho = pasta / nome
        if caminho.exists():
            try:
                with open(caminho, encoding="utf-8") as arquivo:
                    return json.load(arquivo), True
            except ValueError as erro:
                raise RuntimeError(f"{caminho} está corrompido: {erro}") from erro
    return padrao, False


def gravar_json(nome: str, dados) -> None:
    """Grava de forma determinística (ordenado) e atômica."""
    HISTORICO_DIR.mkdir(parents=True, exist_ok=True)
    caminho = HISTORICO_DIR / nome
    temporario = caminho.with_name(caminho.name + ".tmp")
    with open(temporario, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=2, sort_keys=True)
        arquivo.write("\n")
    os.replace(temporario, caminho)


def carregar_historico(nome: str) -> tuple[set[str], bool]:
    dados, existia = ler_json(nome, [])
    return set(dados), existia


def salvar_historico(nome: str, vistos: set[str]) -> None:
    gravar_json(nome, sorted(vistos))


# ============================================================
# PROCESSAMENTO
# ============================================================

def processar_noticias(
    noticias: list[dict],
    vistos: set[str],
    enviados: set[str],
    falhas: dict[str, int],
    config: dict,
    sessao: requests.Session,
    nome_fonte: str,
) -> None:
    """Envia as notícias novas. Altera vistos/enviados/falhas no lugar."""
    novas = [n for n in noticias if n["url"] not in vistos and n["url"] not in enviados]
    log(f"{nome_fonte}: {len(novas)} notícia(s) nova(s)")

    for noticia in novas:
        url = noticia["url"]
        tentativas = falhas.get(url, 0)

        log("\n" + "-" * 70)
        log(f"Nova notícia: {noticia['titulo']}")
        log(f"Motivo: {noticia['motivo']}")

        try:
            dados = obter_dados_noticia(sessao, url)
            log("Publicação:", formatar_data(dados["data_publicacao"]))
        except Exception as erro:  # noqa: BLE001 - qualquer falha ao abrir a notícia
            if tentativas + 1 < MAX_TENTATIVAS_DATA:
                falhas[url] = tentativas + 1
                log(f"⚠️ Não consegui abrir a notícia ({erro}). "
                    f"Tento de novo na próxima execução ({tentativas + 1}/{MAX_TENTATIVAS_DATA}).")
                continue
            log(f"⚠️ Notícia continua inacessível ({erro}). Enviando sem as datas.")
            dados = {"data_publicacao": None, "data_modificacao": None}

        try:
            enviar_telegram(sessao, montar_mensagem(noticia, dados, config))
        except ErroTelegram as erro:
            if not erro.por_mensagem:
                raise  # problema geral: aborta e avisa
            falhas[url] = tentativas + 1
            if falhas[url] >= MAX_TENTATIVAS_ENVIO:
                log(f"❌ Telegram recusou esta mensagem {falhas[url]} vezes ({erro}). Desistindo dela.")
                vistos.add(url)
                falhas.pop(url, None)
            else:
                log(f"❌ Telegram recusou a mensagem ({erro}). "
                    f"Tento de novo depois ({falhas[url]}/{MAX_TENTATIVAS_ENVIO}).")
            continue

        vistos.add(url)
        enviados.add(url)
        falhas.pop(url, None)
        log("✅ Enviado para o Telegram.")


def processar_fonte(fonte: dict, config: dict, enviados: set[str], falhas: dict[str, int],
                    sessao: requests.Session) -> None:
    arquivo = fonte["arquivo_historico"]
    vistos, existia = carregar_historico(arquivo)
    pode_salvar = existia  # nunca grava histórico vazio de uma fonte que falhou antes de inicializar

    try:
        soup = buscar_pagina(sessao, fonte["url"])
        noticias = COLETORES[fonte["tipo"]](soup, fonte, config)
        log(f"Encontradas: {len(noticias)}")

        if not existia:
            vistos.update(n["url"] for n in noticias)
            pode_salvar = True
            log(f"Primeira execução desta fonte: {len(noticias)} notícia(s) "
                "existente(s) registrada(s) sem envio.")
        else:
            processar_noticias(noticias, vistos, enviados, falhas, config, sessao, fonte["nome"])
    finally:
        if pode_salvar:
            salvar_historico(arquivo, vistos)


# ============================================================
# ALERTA DE PROBLEMAS
# ============================================================

def link_dos_logs() -> str | None:
    servidor = os.getenv("GITHUB_SERVER_URL")
    repo = os.getenv("GITHUB_REPOSITORY")
    run_id = os.getenv("GITHUB_RUN_ID")
    if servidor and repo and run_id:
        return f"{servidor}/{repo}/actions/runs/{run_id}"
    return None


def gerenciar_alerta(erros: list[tuple[str, Exception]], estado: dict,
                     sessao: requests.Session, agora: datetime) -> bool:
    """Avisa no Telegram quando o bot falha repetidamente e quando volta ao normal.

    Retorna True se o problema já é persistente (a execução deve ficar vermelha).
    """
    if not erros:
        if estado.get("ultimo_alerta"):
            try:
                enviar_telegram(sessao, "✅ <b>Bot de concursos voltou ao normal.</b>")
            except ErroTelegram as erro:
                log(f"Não consegui avisar a recuperação: {erro}")
        estado.clear()
        return False

    estado["execucoes_com_erro"] = estado.get("execucoes_com_erro", 0) + 1
    persistente = estado["execucoes_com_erro"] >= EXECUCOES_ATE_ALERTAR
    assinatura = " | ".join(sorted(f"{fonte}: {type(erro).__name__}" for fonte, erro in erros))

    ultimo = estado.get("ultimo_alerta")
    tempo_desde_ultimo = agora - datetime.fromisoformat(ultimo) if ultimo else None
    deve_avisar = persistente and (
        assinatura != estado.get("assinatura_alerta")
        or tempo_desde_ultimo is None
        or tempo_desde_ultimo >= REPETIR_ALERTA_A_CADA
    )

    if deve_avisar:
        linhas = [
            "⚠️ <b>BOT DE CONCURSOS COM PROBLEMA</b>",
            "",
            f"Falhou em {estado['execucoes_com_erro']} execuções seguidas:",
            "",
            *(f"• <b>{_esc(fonte)}</b>: {_esc(str(erro))[:300]}" for fonte, erro in erros),
        ]
        logs = link_dos_logs()
        if logs:
            linhas += ["", f"🔗 <a href=\"{html.escape(logs, quote=True)}\">Ver logs</a>"]
        try:
            enviar_telegram(sessao, "\n".join(linhas))
            estado["assinatura_alerta"] = assinatura
            estado["ultimo_alerta"] = agora.isoformat(timespec="minutes")
        except ErroTelegram as erro:
            log(f"Não consegui enviar o alerta de problema: {erro}")

    return persistente


# ============================================================
# PROGRAMA PRINCIPAL
# ============================================================

def main() -> int:
    log("==========================================")
    log(" BOT PCI CONCURSOS — SÃO PAULO")
    log("==========================================")

    if DRY_RUN:
        log("Modo DRY_RUN: nada será enviado ao Telegram.")
    elif not TOKEN or not CHAT_ID:
        log("❌ Defina TELEGRAM_TOKEN e TELEGRAM_CHAT_ID (ou use DRY_RUN=1 para testar).")
        return 2

    config = carregar_config()
    sessao = criar_sessao()
    agora = datetime.now(FUSO_HORARIO)

    enviados, _ = carregar_historico(ARQUIVO_ENVIADOS)
    falhas, _ = ler_json(ARQUIVO_FALHAS, {})
    estado, _ = ler_json(ARQUIVO_ESTADO, {})
    log(f"\nHistórico global de enviados: {len(enviados)} notícia(s)")

    erros: list[tuple[str, Exception]] = []

    for fonte in config["fontes"]:
        log(f"\n{fonte.get('emoji', '•')} Consultando {fonte['nome']}...")
        try:
            processar_fonte(fonte, config, enviados, falhas, sessao)
        except ErroTelegram as erro:
            log(f"❌ Telegram indisponível: {erro}")
            erros.append(("Telegram", erro))
            break  # as outras fontes também não conseguiriam enviar
        except Exception as erro:  # noqa: BLE001 - uma fonte não derruba as outras
            log(f"❌ Erro em {fonte['nome']}: {type(erro).__name__}: {erro}")
            erros.append((fonte["nome"], erro))

    salvar_historico(ARQUIVO_ENVIADOS, enviados)
    gravar_json(ARQUIVO_FALHAS, falhas)

    persistente = gerenciar_alerta(erros, estado, sessao, agora)
    gravar_json(ARQUIVO_ESTADO, estado)

    log(f"\nHistórico global atualizado: {len(enviados)} notícia(s) enviadas.")
    if falhas:
        log(f"Pendentes para nova tentativa: {len(falhas)}")
    log("==========================================")

    return 1 if persistente else 0


if __name__ == "__main__":
    sys.exit(main())
