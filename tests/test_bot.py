"""Testes do bot. Rodam sem internet: rede e Telegram são simulados."""

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ultimas_atualizacoes as bot  # noqa: E402

PCI = "https://www.pciconcursos.com.br"

# Estrutura real da página /concursos/sudeste/ (resumida)
HTML_SUDESTE = f"""
<html><body>
<div id="RJ" class="ua"><div class="uf">RIO DE JANEIRO</div></div>
<a href="{PCI}/noticias/prefeitura-do-rio-abre-concurso">Prefeitura do Rio abre concurso</a>
<div id="SP" class="ua"><div class="uf">SÃO PAULO</div><div class="uc">Inscrição até:</div><div class="ud"></div></div>
<div class="ca"><a href="{PCI}/noticias/cetesb-sp-abre-concursos">CETESB SP abre concursos</a></div>
<div class="ca"><a href="{PCI}/noticias/cetesb-sp-abre-concursos">CETESB SP abre concursos</a></div>
<div class="ca"><a href="/noticias/sefaz-sp-abre-concurso">SEFAZ-SP abre concurso para auditor</a></div>
<div class="ca"><a href="{PCI}/concursos/outra-coisa">Não é notícia</a></div>
<div id="MG" class="ua"><div class="uf">MINAS GERAIS</div></div>
<a href="{PCI}/noticias/prefeitura-de-bh-abre-concurso">Prefeitura de BH abre concurso</a>
</body></html>
"""

HTML_NOTICIAS = f"""
<html><body>
<a href="{PCI}/noticias/trt-2-abre-concurso">TRT-2 abre concurso para analista</a>
<a href="{PCI}/noticias/trt-22-abre-concurso">TRT 22 abre concurso no Piauí</a>
<a href="{PCI}/noticias/pf-sem-acento">Policia Federal divulga edital</a>
<a href="{PCI}/noticias/sefaz-sp">SEFAZ - SP & Planejamento <abre> concurso</a>
<a href="{PCI}/noticias/padaria">Padaria do bairro contrata</a>
</body></html>
"""

HTML_NOTICIA_JSON_LD = """
<html><head><script type="application/ld+json">
{"@context":"https://schema.org","@graph":[
  {"@type":"WebPage","@id":"x"},
  {"@type":"NewsArticle","datePublished":"2026-11-10T17:42:44-03:00","dateModified":"2026-11-11T09:00:00-03:00"}
]}
</script></head><body></body></html>
"""

FONTE_SP = {
    "chave": "sp", "nome": "Notícias de SP", "tipo": "bloco_estado", "estado": "SP",
    "url": f"{PCI}/concursos/sudeste/", "filtro_href": "/noticias/",
    "motivo": "Notícia classificada em SÃO PAULO", "arquivo_historico": "sp_vistos.json",
}
FONTE_TERMOS = {
    "chave": "interesse", "nome": "Interesse", "tipo": "termos",
    "url": f"{PCI}/noticias/", "filtro_href": "/noticias/",
    "motivo": "Concurso/área de interesse", "arquivo_historico": "palavras_vistas.json",
}


@pytest.fixture
def config():
    return bot.carregar_config(Path(bot.BASE_DIR) / "config.json")


@pytest.fixture
def pasta(tmp_path, monkeypatch):
    """Isola os históricos numa pasta temporária."""
    monkeypatch.setattr(bot, "HISTORICO_DIR", tmp_path / "historico")
    monkeypatch.setattr(bot, "LEGADO_DIR", tmp_path / "legado")
    (tmp_path / "legado").mkdir()
    return tmp_path


@pytest.fixture
def telegram(monkeypatch):
    """Captura as mensagens em vez de enviar."""
    enviadas = []
    monkeypatch.setattr(bot, "enviar_telegram", lambda sessao, texto: enviadas.append(texto))
    return enviadas


# ------------------------------------------------------------------ termos

def test_normalizar_remove_acentos_e_pontuacao():
    assert bot.normalizar("TJ - SP") == "tj sp"
    assert bot.normalizar("Polícia  Federal!") == "policia federal"
    assert bot.normalizar("Auditor-Fiscal") == "auditor fiscal"


def test_termo_casa_palavra_inteira():
    termos = bot.preparar_termos(["TRT-2"])
    assert bot.encontrar_termos("TRT-2 abre concurso", termos) == ["TRT-2"]
    assert bot.encontrar_termos("TRT 2ª Região abre concurso", termos) == ["TRT-2"]
    assert bot.encontrar_termos("TRT-22 abre concurso", termos) == []
    assert bot.encontrar_termos("TRT-21 abre concurso", termos) == []


def test_siglas_nao_casam_dentro_de_palavras():
    termos = bot.preparar_termos(["CGU", "TCU", "CVM"])
    assert bot.encontrar_termos("Concurso CGU 2026", termos) == ["CGU"]
    assert bot.encontrar_termos("Acguaba abre seleção", termos) == []


def test_termo_mais_especifico_vence():
    termos = bot.preparar_termos(["SEFAZ-SP", "SEFAZ"])
    assert bot.encontrar_termos("SEFAZ SP abre concurso", termos) == ["SEFAZ-SP"]
    assert bot.encontrar_termos("SEFAZ AL abre concurso", termos) == ["SEFAZ"]


def test_variacoes_de_grafia_viram_um_termo():
    termos = bot.preparar_termos(["TJ-SP", "TJ SP", "TJ - SP"])
    assert len(termos) == 1


def test_config_real_carrega_e_ignora_fontes_inativas(config):
    chaves = [f["chave"] for f in config["fontes"]]
    assert "previstos" not in chaves
    assert {"sp", "interesse"} <= set(chaves)
    assert config["termos"]


# ------------------------------------------------------------------ coleta

def test_coleta_apenas_bloco_sp_sem_duplicatas():
    soup = BeautifulSoup(HTML_SUDESTE, "html.parser")
    noticias = bot.coletar_bloco_estado(soup, FONTE_SP)
    assert [n["url"] for n in noticias] == [
        f"{PCI}/noticias/cetesb-sp-abre-concursos",
        f"{PCI}/noticias/sefaz-sp-abre-concurso",  # link relativo vira absoluto
    ]


def test_bloco_ausente_gera_erro_claro():
    soup = BeautifulSoup("<html><body></body></html>", "html.parser")
    with pytest.raises(RuntimeError, match="div.ua#SP"):
        bot.coletar_bloco_estado(soup, FONTE_SP)


def test_coleta_por_termos(config):
    soup = BeautifulSoup(HTML_NOTICIAS, "html.parser")
    urls = {n["url"].rsplit("/", 1)[1] for n in bot.coletar_por_termos(soup, FONTE_TERMOS, config["termos"])}
    assert urls == {"trt-2-abre-concurso", "pf-sem-acento", "sefaz-sp"}


def test_extrai_datas_do_json_ld_com_graph():
    datas = bot.extrair_datas(BeautifulSoup(HTML_NOTICIA_JSON_LD, "html.parser"))
    assert datas["data_publicacao"] == "2026-11-10T17:42:44-03:00"
    assert bot.formatar_data(datas["data_modificacao"]) == "11/11/2026 às 09:00"


def test_formatar_data_converte_para_horario_de_brasilia():
    assert bot.formatar_data("2026-11-10T20:00:00Z") == "10/11/2026 às 17:00"
    assert bot.formatar_data(None) == "Não informado"
    assert bot.formatar_data("ontem") == "ontem"


# ------------------------------------------------------------------ mensagem

def test_mensagem_escapa_html(config):
    noticia = {"titulo": "A & B <abre> concurso", "url": f"{PCI}/noticias/x?a=1&b=2", "motivo": "Teste <x>"}
    texto = bot.montar_mensagem(noticia, {}, config)
    assert "A &amp; B &lt;abre&gt; concurso" in texto
    assert "Teste &lt;x&gt;" in texto
    assert 'href="https://www.pciconcursos.com.br/noticias/x?a=1&amp;b=2"' in texto
    assert "<abre>" not in texto


def test_cabecalho_destaque_sefaz_sp(config):
    noticia = {"titulo": "SEFAZ SP abre concurso", "url": "u", "motivo": "m"}
    assert bot.montar_mensagem(noticia, {}, config).startswith("🚨 <b>SEFAZ-SP</b>")
    noticia["titulo"] = "SEFAZ-AL abre concurso"
    assert bot.montar_mensagem(noticia, {}, config).startswith("🆕")


# ------------------------------------------------------------------ históricos

def test_historico_salvo_ordenado_e_estavel(pasta):
    bot.salvar_historico("h.json", {"c", "a", "b"})
    primeiro = (pasta / "historico" / "h.json").read_text(encoding="utf-8")
    bot.salvar_historico("h.json", {"b", "c", "a"})
    assert (pasta / "historico" / "h.json").read_text(encoding="utf-8") == primeiro
    assert json.loads(primeiro) == ["a", "b", "c"]


def test_migra_historico_legado(pasta):
    (pasta / "legado" / "sp_vistos.json").write_text('["x"]', encoding="utf-8")
    vistos, existia = bot.carregar_historico("sp_vistos.json")
    assert existia and vistos == {"x"}


def test_historico_corrompido_para_com_erro(pasta):
    (pasta / "legado" / "sp_vistos.json").write_text("[quebrado", encoding="utf-8")
    with pytest.raises(RuntimeError, match="corrompido"):
        bot.carregar_historico("sp_vistos.json")


# ------------------------------------------------------------------ processamento

def _fake_pagina(monkeypatch, paginas):
    def buscar(sessao, url):
        if url not in paginas:
            raise RuntimeError(f"404 {url}")
        return BeautifulSoup(paginas[url], "html.parser")
    monkeypatch.setattr(bot, "buscar_pagina", buscar)


def test_primeira_execucao_nao_envia_nada(pasta, monkeypatch, telegram, config):
    _fake_pagina(monkeypatch, {FONTE_SP["url"]: HTML_SUDESTE})
    bot.processar_fonte(FONTE_SP, config, set(), {}, None)
    assert telegram == []
    salvos = json.loads((pasta / "historico" / "sp_vistos.json").read_text(encoding="utf-8"))
    assert len(salvos) == 2


def test_fonte_fora_do_ar_nao_cria_historico_vazio(pasta, monkeypatch, telegram, config):
    _fake_pagina(monkeypatch, {})
    with pytest.raises(RuntimeError):
        bot.processar_fonte(FONTE_SP, config, set(), {}, None)
    assert not (pasta / "historico" / "sp_vistos.json").exists()


def test_envia_somente_novas_e_respeita_historico_global(pasta, monkeypatch, telegram, config):
    (pasta / "legado" / "sp_vistos.json").write_text(
        json.dumps([f"{PCI}/noticias/cetesb-sp-abre-concursos"]), encoding="utf-8")
    _fake_pagina(monkeypatch, {
        FONTE_SP["url"]: HTML_SUDESTE,
        f"{PCI}/noticias/sefaz-sp-abre-concurso": HTML_NOTICIA_JSON_LD,
    })
    enviados = set()
    bot.processar_fonte(FONTE_SP, config, enviados, {}, None)
    assert len(telegram) == 1 and "SEFAZ-SP abre concurso" in telegram[0]
    assert enviados == {f"{PCI}/noticias/sefaz-sp-abre-concurso"}

    telegram.clear()
    bot.processar_fonte(FONTE_SP, config, enviados, {}, None)
    assert telegram == []  # já enviada


def test_noticia_inacessivel_tenta_de_novo_e_depois_envia_sem_data(pasta, monkeypatch, telegram, config):
    _fake_pagina(monkeypatch, {})  # nenhuma notícia abre
    noticia = {"titulo": "T", "url": "u1", "motivo": "m"}
    vistos, enviados, falhas = set(), set(), {}

    for _ in range(bot.MAX_TENTATIVAS_DATA - 1):
        bot.processar_noticias([noticia], vistos, enviados, falhas, config, None, "x")
        assert telegram == []
    assert falhas == {"u1": bot.MAX_TENTATIVAS_DATA - 1}

    bot.processar_noticias([noticia], vistos, enviados, falhas, config, None, "x")
    assert len(telegram) == 1 and "Não informado" in telegram[0]
    assert falhas == {} and "u1" in enviados


def test_mensagem_recusada_desiste_depois_do_limite(pasta, monkeypatch, config):
    _fake_pagina(monkeypatch, {"u1": HTML_NOTICIA_JSON_LD})

    def recusa(sessao, texto):
        raise bot.ErroTelegram("Telegram 400: can't parse entities", por_mensagem=True)
    monkeypatch.setattr(bot, "enviar_telegram", recusa)

    noticia = {"titulo": "T", "url": "u1", "motivo": "m"}
    vistos, enviados, falhas = set(), set(), {}
    for _ in range(bot.MAX_TENTATIVAS_ENVIO):
        bot.processar_noticias([noticia], vistos, enviados, falhas, config, None, "x")
    assert "u1" in vistos and "u1" not in enviados and falhas == {}


def test_erro_geral_do_telegram_aborta_sem_contar_falha(pasta, monkeypatch, config):
    _fake_pagina(monkeypatch, {"u1": HTML_NOTICIA_JSON_LD})

    def sem_token(sessao, texto):
        raise bot.ErroTelegram("Telegram 401: Unauthorized")
    monkeypatch.setattr(bot, "enviar_telegram", sem_token)

    falhas = {}
    with pytest.raises(bot.ErroTelegram):
        bot.processar_noticias([{"titulo": "T", "url": "u1", "motivo": "m"}],
                               set(), set(), falhas, config, None, "x")
    assert falhas == {}


# ------------------------------------------------------------------ alertas

def test_alerta_so_depois_de_falhas_seguidas_e_sem_spam(telegram):
    estado = {}
    agora = datetime(2026, 12, 10, 12, 0, tzinfo=bot.FUSO_HORARIO)
    erro = [("Notícias de SP", RuntimeError("layout mudou"))]

    for i in range(bot.EXECUCOES_ATE_ALERTAR - 1):
        assert bot.gerenciar_alerta(erro, estado, None, agora) is False
    assert telegram == []

    assert bot.gerenciar_alerta(erro, estado, None, agora) is True
    assert len(telegram) == 1 and "layout mudou" in telegram[0]

    bot.gerenciar_alerta(erro, estado, None, agora + timedelta(minutes=10))
    assert len(telegram) == 1  # mesmo erro, pouco tempo depois: não repete

    bot.gerenciar_alerta(erro, estado, None, agora + bot.REPETIR_ALERTA_A_CADA)
    assert len(telegram) == 2  # lembrete depois de 6 h

    bot.gerenciar_alerta([], estado, None, agora + timedelta(hours=7))
    assert "voltou ao normal" in telegram[-1] and estado == {}


def test_erro_passageiro_nao_gera_alerta(telegram):
    estado = {}
    agora = datetime(2026, 12, 10, 12, 0, tzinfo=bot.FUSO_HORARIO)
    bot.gerenciar_alerta([("SP", TimeoutError("timeout"))], estado, None, agora)
    bot.gerenciar_alerta([], estado, None, agora)
    assert telegram == [] and estado == {}
