# Observatório Orçamentário Cidadão (Federal, Estadual e Municipal)

Painel público e apartidário de transparência orçamentária, contratações públicas e emendas parlamentares, com **atualização diária automática**, **análises cruzadas multi-fonte** e **repositório histórico de relatórios executivos diários** para controle social e accountability.

## Objetivo

Democratizar o acompanhamento das contas públicas nas três esferas da Federação (**União, Estados/DF e Municípios**), traduzindo dados técnicos em linguagem acessível para a população local, sem crítica política ou partidária, com foco estritamente técnico.

## Fontes de Dados Integradas

1. **SICONFI / Tesouro Nacional** (`apidatalake.tesouro.gov.br`): Execução orçamentária (RREO) — Dotação Inicial, Dotação Atualizada, Empenhado, Liquidado e Pago por esfera, órgão, unidade orçamentária e função/ação.
2. **PNCP — Portal Nacional de Contratações Públicas** (`pncp.gov.br`): Editais, modalidades (Pregão, Dispensa, Inexigibilidade), favorecidos (fornecedores/CNPJs) e valores contratados nas esferas Federal, Estadual e Municipal.
3. **Emendas Parlamentares** (Portal da Transparência / Dados Abertos): Acompanhamento técnico por modalidade (RP6, RP7, RP8, Transferência Especial), localidade beneficiada e execução financeira.

## Análises Cruzadas e Checagem de Inconsistências

O script [`scripts/fetch_and_analyze.py`](scripts/fetch_and_analyze.py) executa diariamente:
- **Execução Orçamentária:** Identificação de órgãos/funções com baixa relação `Liquidado / Empenhado` ou suplementações expressivas sobre a LOA inicial.
- **Contratações Diretas:** Verificação de concentração de Dispensas e Inexigibilidades por UF e esfera.
- **Emendas × Execução Local:** Cruzamento entre emendas destinadas a estados/municípios e contratações/execuções locais.
- **Relatório Executivo Diário:** Geração automática de relatório em `reports/YYYY-MM-DD.md` e indexação em `data/reports_index.json` com link permanente no painel (`#relatorio/YYYY-MM-DD`).

## Automação Diária (GitHub Actions + GitHub Pages)

O workflow [`.github/workflows/daily-update.yml`](.github/workflows/daily-update.yml) executa todos os dias às **09:00 UTC (06:00 BRT)**:
- Coleta dados atualizados das APIs públicas;
- Roda o motor de análises cruzadas;
- Gera e arquiva o relatório executivo do dia;
- Publica automaticamente no GitHub Pages.

> **Opcional:** Para enriquecer a aba de Emendas com a API autenticada da CGU, configure o secret `PORTAL_TRANSPARENCIA_API_KEY` em *Settings → Secrets and variables → Actions*.
