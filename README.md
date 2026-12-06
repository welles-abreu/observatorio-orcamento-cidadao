# Observatório do Orçamento Federal — Padrão SIOP (2020–2026)

Painel público e apartidário de transparência do **Orçamento Federal Brasileiro (União)** no padrão oficial do **SIOP**, integrando contratações públicas federais, convênios, diárias, consultorias e emendas parlamentares, com **atualização diária automática**, **análises cruzadas multi-fonte (SIOP × SICONFI União × PNCP)** e **repositório histórico de relatórios executivos diários** para controle social e accountability.

## Objetivo

Democratizar o acompanhamento das contas públicas da **União (Orçamento Geral da União)** na série histórica **2020–2026**, traduzindo dados técnicos do padrão **SIOP** (PLOA, Dotação Inicial, Dotação Atualizada, Empenhado, Liquidado e Pago, por Órgão Orçamentário, Unidade Orçamentária, Ação, Função, Subfunção, Resultado Primário e GND) em linguagem acessível à sociedade, sem crítica política ou partidária.

## Estrutura do Painel (7 Abas Federais)

1. **Visão Geral (SIOP 2020–2026):** KPIs (`PLOA`, `Dotação Inicial`, `Dotação Atualizada`, `Empenhado`, `Liquidado`, `Pago`), gráfico de evolução anual 2020–2026, Top Órgãos Federais e link oficial para o endpoint SPARQL do SIOP (`https://www1.siop.planejamento.gov.br/sparql/`).
2. **Detalhamento Padrão SIOP:** Tabela completa com `Ano`, `Temática`, `Cód. Órgão`, `Órgão Orçamentário`, `Cód. UO`, `Unidade Orçamentária`, `Cód. Ação`, `Ação Orçamentária`, `Cód. Função`, `Função`, `Cód. Subfunção`, `Subfunção`, `Cód. RP`, `Resultado Primário`, `Cód. GND`, `GND`, `PLOA`, `Dotação Atualizada`, `Empenhado`, `Liquidado`, `Pago` e `Fonte Oficial`, com filtro por Órgão Federal e exportação CSV.
3. **Consolidado por Função & Subfunção (SIOP):** Alternância exclusiva entre `Por Função (SIOP)` e `Por Subfunção (SIOP)` (evitando dupla contagem), com KPIs, gráfico e exportação CSV.
4. **Contratações Federais, Convênios, Diárias & Consultorias:** Monitoramento alinhado aos parâmetros do SIOP (`Cód. Órgão`, `Órgão`, `Instrumento`, `Temática`, `Favorecido`, `Valor`, `Fonte`).
5. **Emendas Parlamentares Federais (RP6/RP7/RP8):** Acompanhamento por `Ano`, `Cód. RP`, `Resultado Primário`, `Cód. Função`, `Função`, `UF Destino`, `Empenhado`, `Liquidado` e `Pago`.
6. **Análises Cruzadas & Auditoria (SIOP × SICONFI × PNCP):** Achados técnicos federais e tabela comparativa **SIOP vs. SICONFI (União)**.
7. **Relatório Executivo Diário (7 Seções) & Repositório:** Leitura e arquivamento diário em `reports/YYYY-MM-DD.md` com link permanente (`#relatorio/YYYY-MM-DD`).

## Fontes de Dados Integradas

1. **SIOP — Sistema Integrado de Planejamento e Orçamento (MPO)** (`https://www1.siop.planejamento.gov.br/sparql/`): Classificação orçamentária e execução federal (PLOA, Dotação, Empenhado, Liquidado e Pago).
2. **SICONFI / Tesouro Nacional — União** (`apidatalake.tesouro.gov.br`): RREO da União para conferência e auditoria cruzada com o SIOP.
3. **PNCP — Portal Nacional de Contratações Públicas** (`pncp.gov.br`) e **Transferegov / Portal da Transparência**: Contratações federais, convênios, diárias e consultorias.
4. **Emendas Parlamentares Federais (RP6, RP7, RP8)**: Acompanhamento técnico por Resultado Primário, Função e UF de destino.

## Automação Diária (GitHub Actions + GitHub Pages)

O workflow [`.github/workflows/daily-update.yml`](.github/workflows/daily-update.yml) executa todos os dias às **09:00 UTC (06:00 BRT)**:
- Coleta dados atualizados das APIs públicas federais;
- Roda o motor de análises cruzadas e conferência SIOP × SICONFI União;
- Gera e arquiva o relatório executivo do dia em `reports/YYYY-MM-DD.md`;
- Publica automaticamente no GitHub Pages.

> **Opcional:** Para enriquecer a aba de Emendas e Viagens/Convênios com a API autenticada da CGU, configure o secret `PORTAL_TRANSPARENCIA_API_KEY` em *Settings → Secrets and variables → Actions*.
