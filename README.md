# 🤖 Bot Concursos SP

> Monitor automático do **PCI Concursos** que avisa no **Telegram** sobre notícias de concursos em São Paulo e sobre concursos das áreas que você acompanha (fiscal, controle, tribunais, órgãos federais…).

![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/roda%20no-GitHub%20Actions-2088FF?logo=githubactions&logoColor=white)
![Telegram](https://img.shields.io/badge/alertas-Telegram-26A5E4?logo=telegram&logoColor=white)
![Custo](https://img.shields.io/badge/custo-R%24%200-success)
[![Bot PCI Concursos SP](https://github.com/MrGuibs/bot-concursos-sp/actions/workflows/bot.yml/badge.svg)](https://github.com/MrGuibs/bot-concursos-sp/actions/workflows/bot.yml)

Sem servidor, sem banco de dados e sem custo: o bot roda no **GitHub Actions**, lê as páginas públicas do PCI e guarda o que já foi enviado em arquivos JSON num branch separado do repositório.

---

## 📑 Sumário

- [Destaques](#-destaques)
- [O que o bot monitora](#-o-que-o-bot-monitora)
- [Como funciona](#️-como-funciona)
- [Exemplo de alerta](#-exemplo-de-alerta)
- [Estrutura do projeto](#-estrutura-do-projeto)
- [Como usar (seu próprio bot em 5 minutos)](#-como-usar-seu-próprio-bot-em-5-minutos)
- [Rodando localmente](#-rodando-localmente)
- [Configuração (`config.json`)](#️-configuração-configjson)
- [Históricos e o branch `data`](#️-históricos-e-o-branch-data)
- [Alertas de problema](#-alertas-de-problema)
- [Solução de problemas](#-solução-de-problemas)
- [Limitações conhecidas](#️-limitações-conhecidas)
- [Roadmap](#️-roadmap)
- [Aviso](#️-aviso)

---

## ✨ Destaques

- **Fontes independentes.** Se uma página do PCI sair do ar ou mudar de layout, as outras continuam funcionando.
- **Busca inteligente de termos.** Ignora acentos, hífens e maiúsculas (`TJ-SP` = `TJ SP` = `tj - sp`) e compara **palavras inteiras**, então `TRT-2` não dispara para `TRT-22`.
- **Sem spam.** Nada é enviado duas vezes, e a primeira execução de cada fonte apenas registra o que já existe.
- **Tolerante a falhas.** Notícias que não abrem são tentadas de novo. O limite de envio do Telegram (429) é respeitado e títulos com `&`, `<` ou `>` não quebram a mensagem.
- **Avisa quando quebra.** Depois de 3 falhas seguidas, você recebe um alerta no Telegram com o link dos logs, e outro quando o bot volta ao normal.
- **Histórico limpo.** Os históricos ficam no branch `data`, gravados em ordem fixa: só há commit quando surge notícia nova.
- **Configurável sem mexer no código.** Fontes, termos e destaque ficam em `config.json`.
- **Testado.** 24 testes automatizados rodam antes de cada execução.

---

## 🎯 O que o bot monitora

| Fonte | O que é enviado | Status |
|-------|-----------------|--------|
| [`/concursos/sudeste/`](https://www.pciconcursos.com.br/concursos/sudeste/) → bloco **São Paulo** | **Toda** notícia listada no bloco de SP | ✅ ativa |
| [`/noticias/`](https://www.pciconcursos.com.br/noticias/) | Notícias (de qualquer estado) cujo título contém um **termo de interesse** | ✅ ativa |
| `/previstos/` | Concursos previstos com termo de interesse | ⏸️ desativada: o PCI removeu essa seção (404 desde nov/2026) |

Uma notícia que aparece em mais de uma fonte é enviada **uma única vez** (histórico global).

### Destaque para SEFAZ-SP 🚨

Notícias sobre a **SEFAZ-SP** ou a Secretaria da Fazenda de São Paulo chegam com o cabeçalho `🚨 SEFAZ-SP`, em vez de `🆕 NOVA ATUALIZAÇÃO`. O rótulo e os termos do destaque podem ser trocados no `config.json`.

---

## ⚙️ Como funciona

```mermaid
flowchart TD
    A[⏰ GitHub Actions<br/>agendado ou manual] --> T[🧪 Testes]
    T --> D[📂 Baixa históricos<br/>do branch data]
    D --> B[ultimas_atualizacoes.py]
    B --> C1[Bloco SP<br/>/concursos/sudeste/]
    B --> C2[Últimas notícias<br/>/noticias/]
    C2 --> F{Título contém<br/>termo de interesse?}
    F -- não --> X[descarta]
    C1 --> G{Já vista ou<br/>já enviada?}
    F -- sim --> G
    G -- sim --> X
    G -- não --> H[Abre a notícia e lê<br/>as datas via JSON-LD]
    H --> I[📲 Envia ao Telegram]
    I --> J[Atualiza históricos]
    J --> K[💾 commit + push<br/>no branch data]
    B -. 3 falhas seguidas .-> W[⚠️ Alerta de problema<br/>no Telegram]
```

1. **Agendamento.** O workflow `.github/workflows/bot.yml` está agendado a cada 10 minutos e também pode ser disparado manualmente. Só roda uma execução por vez (`concurrency`).
2. **Testes.** A suíte do `pytest` roda primeiro. Se algo quebrar, o bot nem chega a rodar.
3. **Coleta.** `requests` + `BeautifulSoup` baixam cada fonte ativa do `config.json`.
4. **Filtro.** Títulos e termos são normalizados (sem acentos, sem pontuação, minúsculos) e comparados por palavra inteira.
5. **Deduplicação.** Cada URL é comparada com o histórico da fonte e com o histórico global.
6. **Enriquecimento.** O bot abre cada notícia nova e lê `datePublished` e `dateModified` do JSON-LD (`NewsArticle`), convertendo para o horário de Brasília.
7. **Envio.** Mensagem em HTML (com escape) pela API do Telegram, com 1 s de intervalo entre mensagens.
8. **Persistência.** Os JSONs são gravados em ordem fixa e commitados no branch `data`, mesmo se alguma etapa anterior falhar.

---

## 📲 Exemplo de alerta

```text
🚨 SEFAZ-SP

🏛️ SEFAZ-SP abre concurso para Auditor Fiscal

🎯 Motivo do alerta:
Concurso/área de interesse: SEFAZ-SP, Auditor Fiscal

📅 Publicado no PCI:
10/12/2026 às 14:32

✏️ Última alteração:
10/12/2026 às 15:05

🕐 Detectado pelo bot:
10/12/2026 às 14:40

🔗 Ver notícia
```

---

## 📁 Estrutura do projeto

```text
bot-concursos-sp/                 (branch main)
├── .github/workflows/bot.yml     # Agendamento, testes, execução e commit dos históricos
├── ultimas_atualizacoes.py       # ⭐ Bot principal
├── config.json                   # Fontes, termos de interesse e destaque
├── requirements.txt
├── tests/
│   └── test_bot.py               # Testes (sem internet: rede e Telegram simulados)
└── scripts/                      # Utilitários de diagnóstico
    ├── testar_pci.py             #   a página está acessível?
    ├── listar_concursos.py       #   lista todos os links de uma página
    └── teste_data.py             #   mostra os metadados de data de uma notícia

bot-concursos-sp/                 (branch data, mantido pelo bot)
├── sp_vistos.json                # URLs do bloco SP já tratadas
├── palavras_vistas.json          # URLs da busca por termos já tratadas
├── enviados_vistos.json          # Todas as URLs já enviadas (histórico global)
├── falhas.json                   # Notícias aguardando nova tentativa
└── estado.json                   # Controle dos alertas de problema
```

---

## 🚀 Como usar (seu próprio bot em 5 minutos)

### 1. Crie o bot no Telegram

1. Abra uma conversa com [@BotFather](https://t.me/BotFather) e envie `/newbot`.
2. Escolha um nome e um *username*. O BotFather devolve um **token** (algo como `123456789:AAH...`).
3. Mande qualquer mensagem (ex.: `/start`) para o seu bot novo.

### 2. Descubra o seu `chat_id`

Abra no navegador, trocando `<TOKEN>`:

```text
https://api.telegram.org/bot<TOKEN>/getUpdates
```

Procure por `"chat":{"id": 123456789 ...}`. Esse número é o seu `chat_id`.
Para enviar a um **grupo**, adicione o bot ao grupo, mande uma mensagem lá e repita (IDs de grupo começam com `-`).

### 3. Faça um fork e cadastre os secrets

Em **Settings → Secrets and variables → Actions → New repository secret**:

| Secret | Valor |
|--------|-------|
| `TELEGRAM_TOKEN` | o token do BotFather |
| `TELEGRAM_CHAT_ID` | o seu `chat_id` |

> Em um fork, apague também os arquivos `*_vistos.json` da raiz para começar com o histórico zerado.

### 4. Ative o GitHub Actions

1. Em **Settings → Actions → General → Workflow permissions**, marque **Read and write permissions**.
2. Na aba **Actions**, habilite os workflows.
3. Abra **Bot PCI Concursos SP** → **Run workflow** para testar na hora.

Na primeira execução, o workflow cria o branch `data` sozinho. Se houver históricos antigos na raiz do repositório, eles são migrados automaticamente.

---

## 💻 Rodando localmente

```bash
git clone https://github.com/MrGuibs/bot-concursos-sp.git
cd bot-concursos-sp

python -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Teste sem enviar nada ao Telegram (as mensagens aparecem no terminal)
DRY_RUN=1 python ultimas_atualizacoes.py

# Execução real
export TELEGRAM_TOKEN="seu_token"
export TELEGRAM_CHAT_ID="seu_chat_id"
python ultimas_atualizacoes.py
```

> No Windows (PowerShell), use `$env:DRY_RUN="1"`, `$env:TELEGRAM_TOKEN="..."` etc.

Localmente, os históricos ficam na pasta `historico/`, que é ignorada pelo git.

| Variável | Para que serve | Padrão |
|----------|----------------|--------|
| `TELEGRAM_TOKEN` | Token do bot | obrigatória (exceto em `DRY_RUN`) |
| `TELEGRAM_CHAT_ID` | Chat ou grupo que recebe os alertas | obrigatória (exceto em `DRY_RUN`) |
| `DRY_RUN` | `1` = imprime as mensagens em vez de enviar | desligado |
| `HISTORICO_DIR` | Pasta dos históricos | `./historico` |
| `BOT_CONFIG` | Caminho do arquivo de configuração | `./config.json` |

### Testes

```bash
pip install pytest
python -m pytest -q
```

### Utilitários

```bash
python scripts/testar_pci.py [URL]        # status HTTP e título da página
python scripts/listar_concursos.py [URL]  # todos os links da página
python scripts/teste_data.py [URL]        # meta tags e JSON-LD de datas de uma notícia
```

---

## 🎛️ Configuração (`config.json`)

### Termos de interesse

Ficam agrupados por categoria. Os nomes das categorias servem só para organizar:

```json
"termos_interesse": {
  "Controle": ["Controle Interno", "CGU", "TCU"],
  "Órgãos de São Paulo": ["TJ-SP", "TRT-2"]
}
```

- **Não precisa cadastrar variações.** `TJ-SP` já cobre `TJ SP`, `tj - sp` e `TJ–SP`, e `Polícia` já cobre `Policia`.
- **A comparação é por palavra inteira.** `TRT-2` casa com "TRT-2" e "TRT 2ª Região", mas não com "TRT-22". `CGU` não casa dentro de outras palavras.
- **O termo mais específico vence.** Se o título casar com `SEFAZ-SP` e com `SEFAZ`, o motivo mostra apenas `SEFAZ-SP`.
- Ao adicionar um termo novo, notícias que **ainda estão na página** e batem com ele são enviadas na próxima execução.

### Fontes

Cada fonte tem um `tipo`:

| `tipo` | Comportamento | Campos extras |
|--------|---------------|---------------|
| `bloco_estado` | Envia tudo do bloco `<div class="ua" id="UF">` da página | `estado` (ex.: `"SP"`, `"RJ"`) |
| `termos` | Envia só os links cujo título contém um termo de interesse | — |

Para desligar uma fonte sem apagá-la, use `"ativa": false`. Para monitorar também o Rio de Janeiro, por exemplo, copie a fonte `sp` e troque `chave`, `nome`, `estado` (`"RJ"`), `motivo` e `arquivo_historico`.

### Destaque

```json
"destaque": {
  "rotulo": "SEFAZ-SP",
  "termos": ["SEFAZ-SP", "Secretaria da Fazenda de São Paulo"]
}
```

---

## 🗂️ Históricos e o branch `data`

Os históricos não ficam mais no `main`: o workflow os guarda no branch **`data`**. Assim o histórico do código fica limpo, e só há commit quando aparece notícia nova (antes, a ordem dos arquivos mudava a cada execução e gerava commits sem novidade).

| Arquivo | Para que serve |
|---------|----------------|
| `sp_vistos.json` / `palavras_vistas.json` | URLs já tratadas em cada fonte |
| `enviados_vistos.json` | Todas as URLs já enviadas, de qualquer fonte |
| `falhas.json` | Contador de tentativas das notícias pendentes |
| `estado.json` | Controle do alerta de problema (vazio quando está tudo bem) |

**Regras de tentativa:**

| Situação | O que o bot faz |
|----------|-----------------|
| A notícia não abre | Tenta de novo nas próximas execuções. Na 3ª, envia mesmo assim, com as datas como "Não informado". |
| O Telegram recusa **aquela** mensagem | Tenta de novo. Na 6ª recusa, desiste dela e registra no log. |
| Token ou `chat_id` errado, ou Telegram fora do ar | Para a execução sem marcar nada como enviado, para não perder notícias. |

**Operações comuns** (no branch `data`):

- **Reenviar** uma notícia: remova a URL de `enviados_vistos.json` **e** do histórico da fonte.
- **Resetar** uma fonte: apague o arquivo dela. Na próxima execução, ela registra o que já existe sem enviar nada.

---

## 🚨 Alertas de problema

Quando alguma fonte falha em **3 execuções seguidas**, você recebe:

```text
⚠️ BOT DE CONCURSOS COM PROBLEMA

Falhou em 3 execuções seguidas:

• Notícias de SP: Bloco do estado SP (div.ua#SP) não encontrado. O layout do PCI pode ter mudado.

🔗 Ver logs
```

- O mesmo erro só é repetido a cada **6 horas**. Um erro diferente gera alerta na hora.
- Quando tudo volta a funcionar, chega `✅ Bot de concursos voltou ao normal.`
- Falhas passageiras (um timeout isolado) não geram alerta.
- A execução também fica **vermelha** no Actions, e o GitHub manda e-mail.

---

## 🩺 Solução de problemas

| Sintoma | Causa provável | O que fazer |
|---------|----------------|-------------|
| `Defina TELEGRAM_TOKEN e TELEGRAM_CHAT_ID` | Falta um dos secrets | Cadastre os dois secrets ([passo 3](#3-faça-um-fork-e-cadastre-os-secrets)) |
| `Telegram 401: Unauthorized` | Token errado | Confira o secret `TELEGRAM_TOKEN` |
| `Telegram 400: chat not found` | `chat_id` errado, ou você nunca falou com o bot | Mande `/start` ao bot e confira o ID |
| `Bloco do estado SP ... não encontrado` | O PCI mudou o HTML | Rode `scripts/listar_concursos.py` e ajuste `coletar_bloco_estado` |
| `404 Client Error` em uma fonte | A página mudou de endereço ou foi removida | Corrija a `url` ou use `"ativa": false` no `config.json` |
| Push rejeitado | Actions sem permissão de escrita | *Settings → Actions → Workflow permissions → Read and write* |
| O bot roda bem menos que a cada 10 min | O GitHub atrasa ou pula agendamentos em horários de pico | Veja a dica abaixo |

> 💡 **Execuções mais frequentes:** o cron do GitHub Actions é "melhor esforço" e pode passar horas sem rodar. Para algo mais pontual, use um agendador externo gratuito (ex.: cron-job.org) que chame o `workflow_dispatch` pela API do GitHub com um token de acesso pessoal (*fine-grained*, permissão **Actions: write** só neste repositório).

---

## ⚠️ Limitações conhecidas

- **Depende do HTML do PCI Concursos.** Mudanças de layout quebram a coleta, mas agora você é avisado.
- **O cron do GitHub não é pontual** (veja a dica acima).
- **`SEFAZ` casa com a SEFAZ de qualquer estado.** É proposital: tire o termo se quiser só a de SP.
- **Os históricos crescem indefinidamente.** Hoje somam algumas centenas de KB, o que não é problema.

---

## 🗺️ Roadmap

- [x] Escapar HTML nas mensagens do Telegram
- [x] Salvar os históricos em ordem fixa (sem commits vazios)
- [x] Mover o `CHAT_ID` para um secret
- [x] Busca por palavra inteira, sem acentos e sem pontuação
- [x] Falha de uma fonte não derruba as outras
- [x] Alerta no Telegram quando o bot quebra e quando volta
- [x] Respeitar o limite do Telegram (429) e repetir notícias com falha
- [x] `requirements.txt`, testes e utilitários em `scripts/`
- [x] Fontes e termos em `config.json`
- [x] Históricos no branch `data` e execução sem sobreposição (`concurrency`)
- [ ] Substituir a fonte de previstos, caso o PCI publique uma nova seção
- [ ] Limpar entradas antigas dos históricos (ex.: mais de 1 ano)
- [ ] Comandos no Telegram (`/termos`, `/status`)

---

## ⚖️ Aviso

Projeto pessoal, sem vínculo com o **PCI Concursos**. Os dados pertencem aos seus respectivos autores: o bot apenas lê páginas públicas em intervalos moderados e envia o link original. Sempre confirme as informações no **edital oficial** do concurso.

---

<p align="center">Feito com ☕ e foco na aprovação por <a href="https://github.com/MrGuibs">@MrGuibs</a></p>
