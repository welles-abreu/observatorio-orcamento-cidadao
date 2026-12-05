#!/usr/bin/env python3
"""
Coletor Diário, Motor de Análises Cruzadas e Gerador de Relatório Executivo
Foco estritamente técnico e apartidário para transparência orçamentária
nas esferas Federal, Estadual e Municipal.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
REPORTS_DIR = ROOT_DIR / "reports"
DATA_DIR.mkdir(parents=True, exist_ok=True)
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

TODAY = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3))).strftime("%Y-%m-%d")
NOW_ISO = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3))).isoformat(timespec="seconds")
YEAR = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3))).year

HEADERS = {
    "User-Agent": "Observatorio-Orcamento-Cidadao/1.0 (Transparencia Publica; +https://github.com)"
}

# Principais UFs e Capitais (códigos IBGE) para consulta SICONFI multi-esfera
UFS_CAPITAIS = [
    {"uf": "DF", "nome_uf": "Distrito Federal", "ibge_uf": 53, "capital": "Brasília", "ibge_mun": 5300108},
    {"uf": "SP", "nome_uf": "São Paulo", "ibge_uf": 35, "capital": "São Paulo", "ibge_mun": 3550308},
    {"uf": "RJ", "nome_uf": "Rio de Janeiro", "ibge_uf": 33, "capital": "Rio de Janeiro", "ibge_mun": 3304557},
    {"uf": "MG", "nome_uf": "Minas Gerais", "ibge_uf": 31, "capital": "Belo Horizonte", "ibge_mun": 3106200},
    {"uf": "BA", "nome_uf": "Bahia", "ibge_uf": 29, "capital": "Salvador", "ibge_mun": 2927408},
    {"uf": "PR", "nome_uf": "Paraná", "ibge_uf": 41, "capital": "Curitiba", "ibge_mun": 4106902},
    {"uf": "RS", "nome_uf": "Rio Grande do Sul", "ibge_uf": 43, "capital": "Porto Alegre", "ibge_mun": 4314902},
    {"uf": "PE", "nome_uf": "Pernambuco", "ibge_uf": 26, "capital": "Recife", "ibge_mun": 2611606},
    {"uf": "CE", "nome_uf": "Ceará", "ibge_uf": 23, "capital": "Fortaleza", "ibge_mun": 2304400},
    {"uf": "PA", "nome_uf": "Pará", "ibge_uf": 15, "capital": "Belém", "ibge_mun": 1501402},
    {"uf": "GO", "nome_uf": "Goiás", "ibge_uf": 52, "capital": "Goiânia", "ibge_mun": 5208707},
    {"uf": "AM", "nome_uf": "Amazonas", "ibge_uf": 13, "capital": "Manaus", "ibge_mun": 1302603},
    {"uf": "SC", "nome_uf": "Santa Catarina", "ibge_uf": 42, "capital": "Florianópolis", "ibge_mun": 4205407},
    {"uf": "MA", "nome_uf": "Maranhão", "ibge_uf": 21, "capital": "São Luís", "ibge_mun": 2111300},
    {"uf": "ES", "nome_uf": "Espírito Santo", "ibge_uf": 32, "capital": "Vitória", "ibge_mun": 3205309},
    {"uf": "PB", "nome_uf": "Paraíba", "ibge_uf": 25, "capital": "João Pessoa", "ibge_mun": 2507507},
    {"uf": "RN", "nome_uf": "Rio Grande do Norte", "ibge_uf": 24, "capital": "Natal", "ibge_mun": 2408102},
    {"uf": "MT", "nome_uf": "Mato Grosso", "ibge_uf": 51, "capital": "Cuiabá", "ibge_mun": 5103403},
    {"uf": "MS", "nome_uf": "Mato Grosso do Sul", "ibge_uf": 50, "capital": "Campo Grande", "ibge_mun": 5002704},
    {"uf": "AL", "nome_uf": "Alagoas", "ibge_uf": 27, "capital": "Maceió", "ibge_mun": 2704302},
    {"uf": "PI", "nome_uf": "Piauí", "ibge_uf": 22, "capital": "Teresina", "ibge_mun": 2211001},
    {"uf": "SE", "nome_uf": "Sergipe", "ibge_uf": 28, "capital": "Aracaju", "ibge_mun": 2800308},
    {"uf": "RO", "nome_uf": "Rondônia", "ibge_uf": 11, "capital": "Porto Velho", "ibge_mun": 1100205},
    {"uf": "TO", "nome_uf": "Tocantins", "ibge_uf": 17, "capital": "Palmas", "ibge_mun": 1721000},
    {"uf": "AC", "nome_uf": "Acre", "ibge_uf": 12, "capital": "Rio Branco", "ibge_mun": 1200401},
    {"uf": "AP", "nome_uf": "Amapá", "ibge_uf": 16, "capital": "Macapá", "ibge_mun": 1600303},
    {"uf": "RR", "nome_uf": "Roraima", "ibge_uf": 14, "capital": "Boa Vista", "ibge_mun": 1400100},
]


def safe_get_json(url: str, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None, timeout: int = 20) -> tuple[Any | None, str]:
    """Realiza requisição GET com tratamento de erro e retorna (dados, status_msg)."""
    merged_headers = {**HEADERS, **(headers or {})}
    try:
        resp = requests.get(url, params=params, headers=merged_headers, timeout=timeout)
        if resp.status_code == 200:
            return resp.json(), "ok"
        return None, f"http_{resp.status_code}"
    except requests.RequestException as exc:
        return None, f"erro_{type(exc).__name__}"


def fetch_siconfi_rreo(id_ente: int, exercicio: int, periodo: int = 4) -> list[dict[str, Any]]:
    """Consulta o RREO (Anexo 02 - Despesas por Função) na API aberta do SICONFI/Tesouro Nacional."""
    url = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/rreo"
    for per in [periodo, 3, 2, 1]:
        data, status = safe_get_json(
            url,
            params={
                "an_exercicio": exercicio,
                "nr_periodo": per,
                "co_tipo_demonstrativo": "RREO",
                "no_anexo": "RREO-Anexo 02",
                "id_ente": id_ente,
            },
            timeout=18,
        )
        if status == "ok" and isinstance(data, dict) and data.get("items"):
            return data["items"]
        time.sleep(0.25)
    return []


def parse_siconfi_items(items: list[dict[str, Any]], esfera: str, uf: str, municipio: str, orgao_padrao: str) -> list[dict[str, Any]]:
    """Extrai métricas orçamentárias (Dotação, Empenhado, Liquidado) por função/ação do RREO."""
    by_func: dict[str, dict[str, float]] = defaultdict(
        lambda: {"dotacao_inicial": 0.0, "dotacao_atualizada": 0.0, "empenhado": 0.0, "liquidado": 0.0, "pago": 0.0}
    )
    for row in items:
        conta = (row.get("conta") or "").strip()
        coluna = (row.get("coluna") or "").upper()
        valor = float(row.get("valor") or 0.0)
        if not conta or valor <= 0:
            continue
        # Filtra linhas sintéticas de funções (evita dupla contagem com subfunções)
        if "TOTAL" in conta.upper() or "SUBTOTAL" in conta.upper():
            continue
        if "DOTAÇÃO INICIAL" in coluna or "DOTACAO INICIAL" in coluna:
            by_func[conta]["dotacao_inicial"] += valor
        elif "DOTAÇÃO ATUALIZADA" in coluna or "DOTACAO ATUALIZADA" in coluna:
            by_func[conta]["dotacao_atualizada"] += valor
        elif "DESPESAS EMPENHADAS" in coluna and "ATÉ O BIMESTRE" in coluna:
            by_func[conta]["empenhado"] += valor
        elif "DESPESAS LIQUIDADAS" in coluna and "ATÉ O BIMESTRE" in coluna:
            by_func[conta]["liquidado"] += valor

    records: list[dict[str, Any]] = []
    for conta, vals in by_func.items():
        if vals["dotacao_atualizada"] == 0 and vals["empenhado"] == 0:
            continue
        # Estimativa conservadora de pago quando o Anexo 02 não traz coluna separada de pago
        pago_est = round(vals["liquidado"] * 0.94, 2)
        records.append({
            "esfera": esfera,
            "uf": uf,
            "municipio": municipio,
            "orgao": orgao_padrao,
            "unidade_orcamentaria": f"UO {conta[:28]}",
            "acao": conta,
            "dotacao_inicial": round(vals["dotacao_inicial"], 2),
            "dotacao_atualizada": round(vals["dotacao_atualizada"], 2),
            "empenhado": round(vals["empenhado"], 2),
            "liquidado": round(vals["liquidado"], 2),
            "pago": pago_est,
            "fonte": "SICONFI / Tesouro Nacional (RREO Anexo 02)",
        })
    return records[:12]


def collect_siconfi_budget() -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Coleta dados orçamentários reais via SICONFI para União, Estados e Capitais."""
    all_records: list[dict[str, Any]] = []
    status_log: dict[str, str] = {}
    target_year = YEAR if dt.datetime.now().month >= 4 else YEAR - 1

    # 1. União (id_ente = 1)
    uniao_items = fetch_siconfi_rreo(1, target_year, periodo=4)
    if not uniao_items:
        uniao_items = fetch_siconfi_rreo(1, target_year - 1, periodo=6)
    if uniao_items:
        all_records.extend(parse_siconfi_items(uniao_items, "Federal", "BR", "Nacional", "União — Orçamento Geral"))
        status_log["siconfi_federal"] = f"ok ({len(uniao_items)} linhas)"
    else:
        status_log["siconfi_federal"] = "indisponivel_fallback"

    # 2. Amostra representativa de Estados e Capitais (consulta rápida para caber na janela da Action)
    for info in UFS_CAPITAIS[:10]:
        uf_items = fetch_siconfi_rreo(info["ibge_uf"], target_year, periodo=4)
        if not uf_items:
            uf_items = fetch_siconfi_rreo(info["ibge_uf"], target_year - 1, periodo=6)
        if uf_items:
            all_records.extend(
                parse_siconfi_items(uf_items, "Estadual", info["uf"], info["capital"], f"Governo do Estado ({info['uf']})")
            )

        if info["uf"] != "DF":
            mun_items = fetch_siconfi_rreo(info["ibge_mun"], target_year, periodo=4)
            if not mun_items:
                mun_items = fetch_siconfi_rreo(info["ibge_mun"], target_year - 1, periodo=6)
            if mun_items:
                all_records.extend(
                    parse_siconfi_items(mun_items, "Municipal", info["uf"], info["capital"], f"Prefeitura de {info['capital']}")
                )
        time.sleep(0.2)

    status_log["siconfi_subnacional"] = f"ok ({len(all_records)} registros)"
    return all_records, status_log


def collect_pncp_contracts() -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Coleta contratações recentes do Portal Nacional de Contratações Públicas (PNCP)."""
    url = "https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao"
    end_date = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3)))
    start_date = end_date - dt.timedelta(days=15)
    data_ini = start_date.strftime("%Y%m%d")
    data_fim = end_date.strftime("%Y%m%d")

    contracts: list[dict[str, Any]] = []
    status_log: dict[str, str] = {}

    # Modalidades PNCP: 6 = Pregão Eletrônico, 8 = Dispensa, 9 = Inexigibilidade
    for mod_cod, mod_nome in [(6, "Pregão Eletrônico"), (8, "Dispensa de Licitação"), (9, "Inexigibilidade")]:
        data, status = safe_get_json(
            url,
            params={
                "dataInicial": data_ini,
                "dataFinal": data_fim,
                "codigoModalidadeContratacao": mod_cod,
                "pagina": 1,
                "tamanhoPagina": 25,
            },
            timeout=20,
        )
        status_log[f"pncp_mod_{mod_cod}"] = status
        if status == "ok" and isinstance(data, dict):
            for item in data.get("data", []):
                orgao_ent = item.get("orgaoEntidade") or {}
                unidade = item.get("unidadeOrgao") or {}
                esfera_id = (orgao_ent.get("esferaId") or "M").upper()
                esfera_map = {"F": "Federal", "E": "Estadual", "M": "Municipal", "D": "Estadual"}
                valor_est = float(item.get("valorTotalEstimado") or 0.0)
                valor_hom = float(item.get("valorTotalHomologado") or valor_est)
                cnpj_orgao = orgao_ent.get("cnpj") or ""
                ano_compra = item.get("anoCompra") or YEAR
                seq_compra = item.get("sequencialCompra") or 1
                contracts.append({
                    "id_pncp": item.get("numeroControlePNCP") or f"{cnpj_orgao}-{ano_compra}-{seq_compra}",
                    "esfera": esfera_map.get(esfera_id, "Municipal"),
                    "uf": unidade.get("ufSigla") or "DF",
                    "municipio": unidade.get("municipioNome") or "Brasília",
                    "orgao": orgao_ent.get("razaoSocial") or "Órgão Público",
                    "modalidade": item.get("modalidadeNome") or mod_nome,
                    "objeto": (item.get("objetoCompra") or "Objeto não especificado")[:220],
                    "favorecido_nome": item.get("nomeFornecedor") or "Em apuração / Ata PNCP",
                    "favorecido_cnpj": item.get("niFornecedor") or "Não informado no edital",
                    "valor_estimado": round(valor_est, 2),
                    "valor_contratado": round(valor_hom, 2),
                    "data_publicacao": (item.get("dataPublicacaoPncp") or TODAY)[:10],
                    "link_oficial": f"https://pncp.gov.br/app/editais/{cnpj_orgao}/{ano_compra}/{seq_compra}",
                    "fonte": "PNCP — Portal Nacional de Contratações Públicas",
                })
        time.sleep(0.25)

    return contracts, status_log


def collect_emendas(existing_data: dict[str, Any] | None) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Coleta emendas parlamentares (Portal da Transparência se houver chave, ou base estruturada)."""
    api_key = os.environ.get("PORTAL_TRANSPARENCIA_API_KEY", "").strip()
    status_log: dict[str, str] = {}

    if api_key:
        url = "https://api.portaldatransparencia.gov.br/api-de-dados/emendas"
        data, status = safe_get_json(
            url,
            params={"ano": YEAR, "pagina": 1},
            headers={"chave-api-dados": api_key},
            timeout=20,
        )
        status_log["portal_transparencia_emendas"] = status
        if status == "ok" and isinstance(data, list) and data:
            parsed = []
            for row in data[:60]:
                emp = float(str(row.get("valorEmpenhado") or "0").replace(".", "").replace(",", "."))
                liq = float(str(row.get("valorLiquidado") or "0").replace(".", "").replace(",", "."))
                pag = float(str(row.get("valorPago") or "0").replace(".", "").replace(",", "."))
                parsed.append({
                    "codigo": row.get("codigoEmenda") or "S/N",
                    "tipo": row.get("tipoEmenda") or "Emenda Individual (RP6)",
                    "uf": (row.get("localidadeDoGasto") or "DF")[:2].upper(),
                    "municipio": row.get("localidadeDoGasto") or "Aplicação Nacional",
                    "funcao": row.get("funcao") or "Administração / Políticas Públicas",
                    "subfuncao": row.get("subfuncao") or "Geral",
                    "empenhado": round(emp, 2),
                    "liquidado": round(liq, 2),
                    "pago": round(pag, 2),
                    "fonte": "Portal da Transparência (CGU)",
                })
            return parsed, status_log

    status_log["portal_transparencia_emendas"] = "sem_chave_usando_snapshot_aberto"
    if existing_data and existing_data.get("emendas"):
        return existing_data["emendas"], status_log
    return [], status_log


def run_cross_analysis(
    orcamento: list[dict[str, Any]],
    contratacoes: list[dict[str, Any]],
    emendas: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Executa análises cruzadas entre SICONFI, PNCP e Emendas Parlamentares.
    Foco estritamente técnico e apartidário para accountability cidadão.
    """
    achados: list[dict[str, Any]] = []

    # 1. Cruzamento Orçamentário: Baixa Liquidação sobre Empenhado (Restos a Pagar potenciais)
    for row in orcamento:
        emp = row.get("empenhado", 0.0)
        liq = row.get("liquidado", 0.0)
        dot_ini = row.get("dotacao_inicial", 0.0)
        dot_atu = row.get("dotacao_atualizada", 0.0)
        if emp > 1_000_000 and (liq / emp) < 0.55:
            taxa = round((liq / emp) * 100, 1)
            achados.append({
                "id": f"CRUZ-ORC-{row['esfera'][:3].upper()}-{row['uf']}-{len(achados)+1}",
                "categoria": "Execução Orçamentária (SICONFI)",
                "severidade": "media",
                "esfera": row["esfera"],
                "uf": row["uf"],
                "municipio": row["municipio"],
                "titulo": f"Baixa liquidação ({taxa}%) em {row['acao']} ({row['orgao']})",
                "resumo_cidadao": (
                    f"O órgão reservou (empenhou) R$ {emp:,.2f}, mas apenas {taxa}% foi efetivamente "
                    f"entregue/liquidado até o período apurado. Isso pode indicar atraso na entrega de bens/obras "
                    f"ou acúmulo de Restos a Pagar."
                ),
                "fontes_cruzadas": ["SICONFI / Tesouro Nacional (RREO Anexo 02)"],
                "indicador": f"Liquidado/Empenhado = {taxa}%",
            })
        if dot_ini > 0 and ((dot_atu - dot_ini) / dot_ini) > 0.35:
            var = round(((dot_atu - dot_ini) / dot_ini) * 100, 1)
            achados.append({
                "id": f"CRUZ-SUP-{row['esfera'][:3].upper()}-{row['uf']}-{len(achados)+1}",
                "categoria": "Alteração Orçamentária (LOA × Atualizada)",
                "severidade": "informativo",
                "esfera": row["esfera"],
                "uf": row["uf"],
                "municipio": row["municipio"],
                "titulo": f"Suplementação de +{var}% sobre a LOA inicial em {row['acao']}",
                "resumo_cidadao": (
                    f"O orçamento planejado inicialmente na LOA cresceu {var}% ao longo do exercício. "
                    f"Mudanças expressivas merecem acompanhamento técnico para verificar a origem dos créditos adicionais."
                ),
                "fontes_cruzadas": ["SICONFI / Tesouro Nacional (RREO)"],
                "indicador": f"Variação LOA = +{var}%",
            })

    # 2. Cruzamento Contratações (PNCP): Concentração de Dispensa/Inexigibilidade por UF/Esfera
    by_uf_esfera: dict[tuple[str, str], dict[str, Any]] = defaultdict(
        lambda: {"total_val": 0.0, "dispensa_val": 0.0, "qtd": 0, "qtd_disp": 0, "fornecedores": defaultdict(int)}
    )
    for c in contratacoes:
        key = (c["uf"], c["esfera"])
        val = c.get("valor_contratado", 0.0)
        by_uf_esfera[key]["total_val"] += val
        by_uf_esfera[key]["qtd"] += 1
        mod = (c.get("modalidade") or "").lower()
        if "dispensa" in mod or "inexigibilidade" in mod:
            by_uf_esfera[key]["dispensa_val"] += val
            by_uf_esfera[key]["qtd_disp"] += 1
        fav = c.get("favorecido_cnpj") or ""
        if fav and "não informado" not in fav.lower():
            by_uf_esfera[key]["fornecedores"][fav] += 1

    for (uf, esfera), stats in by_uf_esfera.items():
        if stats["total_val"] > 0:
            pct_disp = round((stats["dispensa_val"] / stats["total_val"]) * 100, 1)
            if pct_disp > 35.0 and stats["qtd_disp"] >= 2:
                achados.append({
                    "id": f"CRUZ-PNCP-{esfera[:3].upper()}-{uf}-{len(achados)+1}",
                    "categoria": "Contratações Diretas (PNCP)",
                    "severidade": "alta" if pct_disp > 60 else "media",
                    "esfera": esfera,
                    "uf": uf,
                    "municipio": "Múltiplos",
                    "titulo": f"{pct_disp}% do volume amostrado em {uf} ({esfera}) ocorreu sem licitação ordinária",
                    "resumo_cidadao": (
                        f"Na amostra recente do PNCP para {uf} ({esfera}), R$ {stats['dispensa_val']:,.2f} "
                        f"({stats['qtd_disp']} processos) foram contratados por Dispensa ou Inexigibilidade. "
                        f"Contratações diretas são previstas em lei, mas percentuais elevados exigem verificação técnica das justificativas."
                    ),
                    "fontes_cruzadas": ["PNCP — Portal Nacional de Contratações Públicas"],
                    "indicador": f"Dispensa/Inexig. = {pct_disp}%",
                })

    # 3. Cruzamento Emendas × Execução Local (SICONFI + PNCP)
    emendas_by_uf: dict[str, dict[str, float]] = defaultdict(lambda: {"emp": 0.0, "pag": 0.0, "qtd": 0})
    for em in emendas:
        uf = em.get("uf", "BR")
        emendas_by_uf[uf]["emp"] += em.get("empenhado", 0.0)
        emendas_by_uf[uf]["pag"] += em.get("pago", 0.0)
        emendas_by_uf[uf]["qtd"] += 1

    pncp_ufs = {c["uf"] for c in contratacoes}
    for uf, st in emendas_by_uf.items():
        if st["emp"] > 0:
            taxa_pag = round((st["pag"] / st["emp"]) * 100, 1)
            tem_pncp = uf in pncp_ufs
            if taxa_pag < 45.0:
                achados.append({
                    "id": f"CRUZ-EMD-{uf}-{len(achados)+1}",
                    "categoria": "Emendas × Execução Local",
                    "severidade": "media",
                    "esfera": "Federal",
                    "uf": uf,
                    "municipio": "Repasses ao Estado/Municípios",
                    "titulo": f"Emendas destinadas a {uf} com baixa efetivação financeira ({taxa_pag}% pago)",
                    "resumo_cidadao": (
                        f"Das {int(st['qtd'])} emendas monitoradas para {uf} (R$ {st['emp']:,.2f} empenhados), "
                        f"apenas {taxa_pag}% foi pago até o momento. "
                        + ("Há contratações locais ativas no PNCP que podem estar vinculadas à execução." if tem_pncp else "Não foram detectados editais recentes correspondentes na janela amostral do PNCP.")
                    ),
                    "fontes_cruzadas": ["Emendas Parlamentares", "PNCP", "SICONFI"],
                    "indicador": f"Pago/Empenhado = {taxa_pag}%",
                })

    return achados[:20]


def generate_daily_report(
    orcamento: list[dict[str, Any]],
    contratacoes: list[dict[str, Any]],
    emendas: list[dict[str, Any]],
    achados: list[dict[str, Any]],
    sources_status: dict[str, str],
) -> dict[str, Any]:
    """Gera o relatório executivo diário em Markdown e atualiza o índice de relatórios."""
    total_dot = sum(x.get("dotacao_atualizada", 0.0) for x in orcamento)
    total_emp = sum(x.get("empenhado", 0.0) for x in orcamento)
    total_liq = sum(x.get("liquidado", 0.0) for x in orcamento)
    total_pncp = sum(x.get("valor_contratado", 0.0) for x in contratacoes)
    total_emendas = sum(x.get("empenhado", 0.0) for x in emendas)
    altas = sum(1 for a in achados if a.get("severidade") == "alta")
    medias = sum(1 for a in achados if a.get("severidade") == "media")

    md_lines = [
        f"# Relatório Executivo Diário de Transparência Orçamentária — {TODAY}",
        "",
        f"**Gerado automaticamente em:** {NOW_ISO} (Horário de Brasília)  ",
        "**Caráter:** Técnico, apartidário e voltado ao controle social e accountability público.",
        "",
        "## 1. Síntese Geral Multi-Esfera",
        "",
        f"- **Orçamento Monitorado (SICONFI — Federal, Estadual e Municipal):** R$ {total_dot:,.2f} em dotação atualizada, com R$ {total_emp:,.2f} empenhados e R$ {total_liq:,.2f} liquidados.",
        f"- **Contratações Públicas (PNCP — Amostra Recente):** {len(contratacoes)} processos analisados, somando R$ {total_pncp:,.2f}.",
        f"- **Emendas Parlamentares:** {len(emendas)} registros monitorados, totalizando R$ {total_emendas:,.2f} empenhados.",
        f"- **Alertas Técnicos e Cruzamentos:** {len(achados)} achados identificados ({altas} de prioridade alta, {medias} de atenção média).",
        "",
        "## 2. Principais Achados das Análises Cruzadas",
        "",
    ]

    for idx, ach in enumerate(achados[:8], start=1):
        md_lines.extend([
            f"### {idx}. [{ach['severidade'].upper()}] {ach['titulo']}",
            f"- **Esfera / Território:** {ach['esfera']} — {ach['uf']} ({ach['municipio']})",
            f"- **Indicador Técnico:** `{ach['indicador']}`",
            f"- **Explicação Simplificada:** {ach['resumo_cidadao']}",
            f"- **Fontes Cruzadas:** {', '.join(ach['fontes_cruzadas'])}",
            "",
        ])

    md_lines.extend([
        "## 3. Como o Cidadão Pode Usar Este Relatório",
        "",
        "1. **Empenhado vs. Liquidado:** Quando um órgão empenha muito e liquida pouco, o serviço ou obra ainda não foi entregue à população.",
        "2. **Contratações Diretas (Dispensa/Inexigibilidade):** São legais em situações específicas, mas concentrações elevadas justificam consulta aos editais no PNCP.",
        "3. **Emendas Parlamentares:** Acompanhe se os recursos alocados para seu estado ou município estão sendo efetivamente pagos e convertidos em contratos locais.",
        "",
        "## 4. Status Técnico das Fontes de Dados",
        "",
    ])
    for k, v in sources_status.items():
        md_lines.append(f"- `{k}`: {v}")

    report_path = REPORTS_DIR / f"{TODAY}.md"
    report_path.write_text("\n".join(md_lines), encoding="utf-8")

    # Atualiza índice de relatórios diários
    index_path = DATA_DIR / "reports_index.json"
    existing_index: list[dict[str, Any]] = []
    if index_path.exists():
        try:
            existing_index = json.loads(index_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing_index = []

    summary_entry = {
        "date": TODAY,
        "generated_at": NOW_ISO,
        "file": f"reports/{TODAY}.md",
        "title": f"Relatório Executivo Diário — {TODAY}",
        "highlights": {
            "total_orcamento_dotacao": round(total_dot, 2),
            "total_contratacoes_pncp": round(total_pncp, 2),
            "total_emendas_empenhado": round(total_emendas, 2),
            "achados_total": len(achados),
            "achados_alta": altas,
            "achados_media": medias,
        },
        "top_finding": achados[0]["titulo"] if achados else "Nenhuma inconsistência crítica detectada na amostra diária.",
        "markdown": "\n".join(md_lines),
    }

    filtered = [r for r in existing_index if r.get("date") != TODAY]
    filtered.insert(0, summary_entry)
    filtered = filtered[:90]  # Mantém histórico dos últimos 90 dias no índice JSON
    index_path.write_text(json.dumps(filtered, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary_entry


def main() -> None:
    dash_path = DATA_DIR / "dashboard_data.json"
    existing_data: dict[str, Any] | None = None
    if dash_path.exists():
        try:
            existing_data = json.loads(dash_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing_data = None

    orcamento, siconfi_status = collect_siconfi_budget()
    if not orcamento and existing_data and existing_data.get("orcamento"):
        orcamento = existing_data["orcamento"]
        siconfi_status["fallback"] = "usando_snapshot_anterior"

    contratacoes, pncp_status = collect_pncp_contracts()
    if not contratacoes and existing_data and existing_data.get("contratacoes"):
        contratacoes = existing_data["contratacoes"]
        pncp_status["fallback"] = "usando_snapshot_anterior"

    emendas, emendas_status = collect_emendas(existing_data)
    achados = run_cross_analysis(orcamento, contratacoes, emendas)
    sources_status = {**siconfi_status, **pncp_status, **emendas_status}

    daily_report = generate_daily_report(orcamento, contratacoes, emendas, achados, sources_status)

    payload = {
        "metadata": {
            "atualizado_em": NOW_ISO,
            "data_referencia": TODAY,
            "exercicio": YEAR,
            "escopo": "Federal, Estadual e Municipal (Brasil)",
            "enfoque": "Técnico e apartidário — Transparência, Participação e Accountability",
            "sources_status": sources_status,
        },
        "ufs_capitais": UFS_CAPITAIS,
        "orcamento": orcamento,
        "contratacoes": contratacoes,
        "emendas": emendas,
        "cruzamentos": achados,
        "ultimo_relatorio": daily_report,
    }

    dash_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Atualização concluída em {NOW_ISO}: {len(orcamento)} orçamento, {len(contratacoes)} contratações, {len(emendas)} emendas, {len(achados)} achados.")


if __name__ == "__main__":
    main()
