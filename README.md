# Observatório Orçamentário Federal (2020–2026)

Painel público e apartidário de transparência do **Orçamento Federal Brasileiro (União)** no padrão oficial do **SIOP**, integrando contratações públicas federais, convênios, diárias, consultorias e emendas parlamentares, com **atualização diária automática**, **análises cruzadas multi-fonte (SIOP × SICONFI União × PNCP)** e **repositório histórico de relatórios executivos diários** para controle social e accountability.

- **URL ao vivo:** https://welles-abreu.github.io/observatorio-orcamento-cidadao/
- **Infográfico:** https://welles-abreu.github.io/observatorio-orcamento-cidadao/infografico.html
- **Vídeo Tutorial:** https://welles-abreu.github.io/observatorio-orcamento-cidadao/tutorial.html
- **Repositório:** https://github.com/welles-abreu/observatorio-orcamento-cidadao

## Objetivo

Democratizar o acompanhamento das contas públicas da **União (Orçamento Geral da União)** na série histórica **2020–2026**, traduzindo dados técnicos do padrão **SIOP** (PLOA, Dotação Inicial, Dotação Atualizada, Empenhado, Liquidado e Pago, por Órgão Orçamentário, Unidade Orçamentária, Ação, Função, Subfunção, Resultado Primário e GND) em linguagem acessível à sociedade, sem crítica política ou partidária.

## Estrutura do Painel (7 Abas Federais)

1. **Visão Geral (2020–2026):** KPIs (`PLOA`, `Dotação Inicial`, `Dotação Atualizada`, `Empenhado`, `Liquidado`, `Pago`), gráfico de evolução anual 2020–2026, Top Órgãos Federais e link oficial para a fonte (`https://www1.siop.planejamento.gov.br/sparql/`).
2. **Detalhamento Orçamentário:** Tabela completa com filtro por Órgão Federal e exportação CSV.
3. **Consolidado por Função & Subfunção:** Alternância exclusiva entre `Por Função` e `Por Subfunção` (evitando dupla contagem), com KPIs, gráfico e exportação CSV.
4. **Contratações Federais, Convênios, Diárias & Consultorias:** Monitoramento alinhado aos parâmetros do SIOP com mascaramento de CPF (LGPD) em `niFornecedor`.
5. **Emendas Parlamentares Federais (RP6/RP7/RP8):** Acompanhamento por `Ano`, `Cód. RP`, `Resultado Primário`, `Cód. Função`, `Função`, `UF Destino`, `Empenhado`, `Liquidado` e `Pago`.
6. **Análises Cruzadas & Auditoria de Fontes:** Achados técnicos federais e tabela comparativa entre fontes oficiais (**SIOP × SICONFI União**).
7. **Relatório Executivo Diário (7 Seções) & Repositório:** Leitura e arquivamento diário em `reports/YYYY-MM-DD.md` com link permanente (`#relatorio/YYYY-MM-DD`).

## Stack e Estrutura

- **Frontend:** HTML5 semântico acessível, CSS3 (`styles.css`), JavaScript Vanilla (`app.js`), Chart.js `4.4.4` (com SRI).
- **Pipeline ETL & Análise:** Python (`scripts/fetch_and_analyze.py`) com mascaramento LGPD de CPFs.
- **Automação:** GitHub Actions (`.github/workflows/daily-update.yml`) às **09:00 UTC (06:00 BRT)** + GitHub Pages.

## Fontes de Dados Integradas

1. **SIOP — Sistema Integrado de Planejamento e Orçamento (MPO)** (`https://www1.siop.planejamento.gov.br/sparql/`)
2. **SICONFI / Tesouro Nacional — União** (`apidatalake.tesouro.gov.br`)
3. **PNCP — Portal Nacional de Contratações Públicas** (`pncp.gov.br`) e **Transferegov / Portal da Transparência**
4. **Emendas Parlamentares Federais (RP6, RP7, RP8)**

> **Opcional:** Para enriquecer a aba de Emendas e Viagens/Convênios com a API autenticada da CGU, configure o secret `PORTAL_TRANSPARENCIA_API_KEY` em *Settings → Secrets and variables → Actions*.

## Licença

Distribuído sob a licença MIT. Consulte o arquivo [LICENSE](LICENSE) para mais detalhes.
