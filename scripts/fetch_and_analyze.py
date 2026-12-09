#!/usr/bin/env python3
"""
Coletor Diário (Série 2020–Atual), Classificador Temático, Motor de Análises Cruzadas
e Gerador de Relatório Executivo Estruturado (7 seções).
Foco 100% no Orçamento Federal Brasileiro utilizando o endpoint SPARQL oficial do SIOP/MPO
como padrão primário, integrado ao PNCP (esfera Federal), Emendas Parlamentares e auditoria
externa cruzada com o SICONFI União (RREO Anexo 01).
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import os
import re
import time
from collections import defaultdict
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
REPORTS_DIR = ROOT_DIR / "reports"
DATA_DIR.mkdir(parents=True, exist_ok=True)
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

NOW_BRT = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3)))
TODAY = NOW_BRT.strftime("%Y-%m-%d")
NOW_ISO = NOW_BRT.isoformat(timespec="seconds")
YEAR = NOW_BRT.year
YEARS = list(range(2020, YEAR + 1))

SIOP_SPARQL_URL = "https://www1.siop.planejamento.gov.br/sparql/"
SIOP_FONTE = "SIOP / MPO (SPARQL Oficial)"

HEADERS = {
    "User-Agent": "Observatorio-Orcamento-Federal/3.0 (Transparencia Publica; +https://github.com)"
}

SIOP_RP_MAP: dict[str, str] = {
    "0": "Financeiro",
    "1": "Primário Obrigatório",
    "2": "Primário Discricionário",
    "3": "PAC / Discricionário",
    "6": "Emenda Individual",
    "7": "Emenda de Bancada",
    "8": "Emenda de Comissão",
    "9": "Emenda de Relator",
}

THEME_RULES: list[tuple[str, list[str]]] = [
    ("Indígena", ["indígena", "indigena", "funai", "sesai", "aldeia", "etnia", "povos originários"]),
    ("Mulher", ["mulher", "mulheres", "feminino", "maria da penha", "maternidade", "gênero", "genero"]),
    ("Meio Ambiente", ["meio ambiente", "ambiental", "floresta", "clima", "ibama", "icmbio", "desmatamento", "sustentável", "resíduos", "gestão ambiental"]),
    ("Desenvolvimento Regional", ["desenvolvimento regional", "midr", "semiárido", "semiarido", "irrigação", "irrigacao", "codevasf", "sudene", "sudeco", "carro-pipa"]),
    ("Desenvolvimento Social", ["assistência social", "assistencia social", "desenvolvimento social", "bolsa família", "cras", "creas", "fome", "vulnerabilidade"]),
    ("Saúde", ["saúde", "saude", "sus", "hospital", "medicamento", "atenção básica", "vacina", "enfermagem", "upa"]),
    ("Educação", ["educação", "educacao", "ensino", "escola", "creche", "universidade", "merenda", "fnde", "alfabetização"]),
    ("Defesa", ["defesa", "exército", "exercito", "marinha", "aeronáutica", "aeronautica", "forças armadas", "militar"]),
    ("Transportes", ["transporte", "rodovia", "ferrovia", "porto", "aeroporto", "mobilidade", "dnit", "pavimentação", "asfalto"]),
    ("Infraestrutura & Saneamento", ["urbanismo", "saneamento", "drenagem", "encosta", "água", "esgoto", "habitação", "habitacao"]),
    ("Segurança Pública", ["segurança pública", "seguranca publica", "polícia", "policia", "penitenciário", "defesa civil"]),
    ("Agricultura & Irrigação", ["agricultura", "agropecuária", "agropecuaria", "rural", "safra", "embrapa", "pesca"]),
]


def classify_theme(*texts: str) -> str:
    """Classifica automaticamente o registro em uma despesa temática."""
    joined = " ".join(t or "" for t in texts).lower()
    for theme, keywords in THEME_RULES:
        if any(kw in joined for kw in keywords):
            return theme
    return "Administração & Gestão"


def classify_instrument(modalidade: str, objeto: str) -> str:
    """Classifica o instrumento/natureza da contratação ou despesa."""
    joined = f"{modalidade} {objeto}".lower()
    if "convênio" in joined or "convenio" in joined or "termo de fomento" in joined or "repasse" in joined:
        return "Convênios"
    if "diária" in joined or "diarias" in joined or "passagem" in joined or "hospedagem" in joined:
        return "Diárias"
    if "consultoria" in joined or "assessoria técnica" in joined or "serviço técnico especializado" in joined:
        return "Consultorias"
    return "Contratos & Licitações"


def to_float(value: Any) -> float:
    """Converte com segurança valores numéricos vindos de CSV/JSON."""
    if value is None or value == "":
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return 0.0


def split_code_desc(raw: str, default_code: str = "NA") -> tuple[str, str]:
    """Extrai código e descrição de strings no formato 'CODIGO - Descrição'."""
    txt = (raw or "").strip()
    if not txt:
        return default_code, "NA"
    if " - " in txt:
        code, desc = txt.split(" - ", 1)
        return (code.strip() or default_code), (desc.strip() or "NA")
    return default_code, txt


def map_rp_description(rp_cod: str) -> str:
    """Mapeia o código de Resultado Primário (RP) para a descrição oficial do SIOP."""
    code = (rp_cod or "").strip()
    if not code or code == "NA":
        return "NA"
    return SIOP_RP_MAP.get(code, f"RP {code}")


def infer_rp_code_from_tipo(tipo_emenda: str) -> str:
    """Infere o código RP oficial do SIOP a partir do tipo de emenda parlamentar."""
    low = (tipo_emenda or "").lower()
    if "bancada" in low:
        return "7"
    if "comissão" in low or "comissao" in low:
        return "8"
    if "relator" in low:
        return "9"
    if "individual" in low:
        return "6"
    return "6"


def safe_get_json(
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 18,
) -> tuple[Any | None, str]:
    merged_headers = {**HEADERS, **(headers or {})}
    try:
        resp = requests.get(url, params=params, headers=merged_headers, timeout=timeout)
        if resp.status_code == 200:
            return resp.json(), "ok"
        return None, f"http_{resp.status_code}"
    except requests.RequestException as exc:
        return None, f"erro_{type(exc).__name__}"


def query_siop_sparql(sparql_query: str, timeout: int = 45) -> tuple[list[dict[str, str]], str]:
    """Executa consulta SPARQL via POST no endpoint oficial do SIOP com resposta CSV."""
    try:
        resp = requests.post(
            SIOP_SPARQL_URL,
            data={"query": sparql_query},
            headers={**HEADERS, "Accept": "text/csv"},
            timeout=timeout,
        )
        if resp.status_code == 200:
            reader = csv.DictReader(io.StringIO(resp.text))
            return list(reader), "ok"
        return [], f"http_{resp.status_code}"
    except requests.RequestException as exc:
        return [], f"erro_{type(exc).__name__}"


def _build_siop_resumo_query(ano: int) -> str:
    return f"""
PREFIX loa: <http://vocab.e.gov.br/2013/09/loa#>
SELECT
  (SUM(COALESCE(?ploaRaw, 0)) AS ?sPloa)
  (SUM(COALESCE(?autoRaw, 0)) AS ?sAuto)
  (SUM(COALESCE(?iniRaw, 0)) AS ?sIni)
  (SUM(COALESCE(?atuRaw, 0)) AS ?sAtu)
  (SUM(COALESCE(?empRaw, 0)) AS ?sEmp)
  (SUM(COALESCE(?liqRaw, 0)) AS ?sLiq)
  (SUM(COALESCE(?pagRaw, 0)) AS ?sPag)
WHERE {{
  GRAPH <http://orcamento.dados.gov.br/{ano}/> {{
    ?i a loa:ItemDespesa .
    OPTIONAL {{ ?i loa:valorProjetoLei ?ploaRaw . }}
    OPTIONAL {{ ?i loa:valorAutorizado ?autoRaw . }}
    OPTIONAL {{ ?i loa:valorDotacaoInicial ?iniRaw . }}
    OPTIONAL {{ ?i loa:valorLeiMaisCredito ?atuRaw . }}
    OPTIONAL {{ ?i loa:valorEmpenhado ?empRaw . }}
    OPTIONAL {{ ?i loa:valorLiquidado ?liqRaw . }}
    OPTIONAL {{ ?i loa:valorPago ?pagRaw . }}
  }}
}}
"""


def _build_siop_funcao_subfuncao_query(ano: int) -> str:
    return f"""
PREFIX loa: <http://vocab.e.gov.br/2013/09/loa#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?fnCod ?fnLabel ?sfCod ?sfLabel
  (SUM(COALESCE(?ploaRaw, 0)) AS ?sPloa)
  (SUM(COALESCE(?iniRaw, 0)) AS ?sIni)
  (SUM(COALESCE(?atuRaw, 0)) AS ?sAtu)
  (SUM(COALESCE(?empRaw, 0)) AS ?sEmp)
  (SUM(COALESCE(?liqRaw, 0)) AS ?sLiq)
  (SUM(COALESCE(?pagRaw, 0)) AS ?sPag)
WHERE {{
  GRAPH <http://orcamento.dados.gov.br/{ano}/> {{
    ?i a loa:ItemDespesa ;
       loa:temFuncao ?fn ;
       loa:temSubfuncao ?sf .
    ?fn loa:codigo ?fnCod ; rdfs:label ?fnLabel .
    ?sf loa:codigo ?sfCod ; rdfs:label ?sfLabel .
    OPTIONAL {{ ?i loa:valorProjetoLei ?ploaRaw . }}
    OPTIONAL {{ ?i loa:valorDotacaoInicial ?iniRaw . }}
    OPTIONAL {{ ?i loa:valorLeiMaisCredito ?atuRaw . }}
    OPTIONAL {{ ?i loa:valorEmpenhado ?empRaw . }}
    OPTIONAL {{ ?i loa:valorLiquidado ?liqRaw . }}
    OPTIONAL {{ ?i loa:valorPago ?pagRaw . }}
  }}
}}
GROUP BY ?fnCod ?fnLabel ?sfCod ?sfLabel
"""


def _build_siop_detalhamento_query(ano: int) -> str:
    return f"""
PREFIX loa: <http://vocab.e.gov.br/2013/09/loa#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?orgCod ?orgLabel ?uoCod ?uoLabel ?acCod ?acLabel
       ?fnCod ?fnLabel ?sfCod ?sfLabel ?rpCod ?gndCod ?gndLabel
  (SUM(COALESCE(?ploaRaw, 0)) AS ?sPloa)
  (SUM(COALESCE(?iniRaw, 0)) AS ?sIni)
  (SUM(COALESCE(?atuRaw, 0)) AS ?sAtu)
  (SUM(COALESCE(?empRaw, 0)) AS ?sEmp)
  (SUM(COALESCE(?liqRaw, 0)) AS ?sLiq)
  (SUM(COALESCE(?pagRaw, 0)) AS ?sPag)
WHERE {{
  GRAPH <http://orcamento.dados.gov.br/{ano}/> {{
    ?i a loa:ItemDespesa ;
       loa:temUnidadeOrcamentaria ?uo ;
       loa:temAcao ?ac ;
       loa:temFuncao ?fn ;
       loa:temSubfuncao ?sf .
    ?uo loa:codigo ?uoCod ; rdfs:label ?uoLabel .
    OPTIONAL {{ ?uo loa:temOrgao ?org . ?org loa:codigo ?orgCod ; rdfs:label ?orgLabel . }}
    ?ac loa:codigo ?acCod ; rdfs:label ?acLabel .
    ?fn loa:codigo ?fnCod ; rdfs:label ?fnLabel .
    ?sf loa:codigo ?sfCod ; rdfs:label ?sfLabel .
    OPTIONAL {{ ?i loa:temResultadoPrimario ?rp . ?rp loa:codigo ?rpCod . }}
    OPTIONAL {{ ?i loa:temGrupoNaturezaDespesa ?gnd . ?gnd loa:codigo ?gndCod ; rdfs:label ?gndLabel . }}
    OPTIONAL {{ ?i loa:valorProjetoLei ?ploaRaw . }}
    OPTIONAL {{ ?i loa:valorDotacaoInicial ?iniRaw . }}
    OPTIONAL {{ ?i loa:valorLeiMaisCredito ?atuRaw . }}
    OPTIONAL {{ ?i loa:valorEmpenhado ?empRaw . }}
    OPTIONAL {{ ?i loa:valorLiquidado ?liqRaw . }}
    OPTIONAL {{ ?i loa:valorPago ?pagRaw . }}
  }}
}}
GROUP BY ?orgCod ?orgLabel ?uoCod ?uoLabel ?acCod ?acLabel ?fnCod ?fnLabel ?sfCod ?sfLabel ?rpCod ?gndCod ?gndLabel
ORDER BY DESC(?sAtu)
LIMIT 100
"""


def collect_siop_federal(
    existing_data: dict[str, Any] | None,
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    dict[str, str],
]:
    """
    Coleta a série histórica 2020–atual do Orçamento Federal Brasileiro via SIOP SPARQL:
    1) resumo_anual
    2) funcoes e subfuncoes (a partir de funcao_subfuncao, sem dupla contagem)
    3) orcamento (detalhamento_siop top 100 por dotação atualizada por ano)
    """
    resumo_anual: list[dict[str, Any]] = []
    funcoes: list[dict[str, Any]] = []
    subfuncoes: list[dict[str, Any]] = []
    detalhamento: list[dict[str, Any]] = []
    status_log: dict[str, str] = {}

    for ano in YEARS:
        # Query 1: resumo_anual
        rows_res, st_res = query_siop_sparql(_build_siop_resumo_query(ano))
        status_log[f"siop_resumo_{ano}"] = st_res
        if st_res == "ok" and rows_res:
            row = rows_res[0]
            s_ploa = to_float(row.get("sPloa"))
            s_auto = to_float(row.get("sAuto"))
            s_ini = to_float(row.get("sIni"))
            s_atu = to_float(row.get("sAtu"))
            s_emp = to_float(row.get("sEmp"))
            s_liq = to_float(row.get("sLiq"))
            s_pag = to_float(row.get("sPag"))
            if any(v > 0 for v in (s_ploa, s_auto, s_ini, s_atu, s_emp, s_liq, s_pag)):
                resumo_anual.append({
                    "ano": ano,
                    "esfera": "Federal",
                    "ploa": round(s_ploa, 2),
                    "autorizado": round(s_auto, 2),
                    "dotacao_inicial": round(s_ini, 2),
                    "dotacao_atualizada": round(s_atu, 2),
                    "empenhado": round(s_emp, 2),
                    "liquidado": round(s_liq, 2),
                    "pago": round(s_pag, 2),
                    "fonte": SIOP_FONTE,
                    "fonte_url": SIOP_SPARQL_URL,
                })

        # Query 2: funcao_subfuncao -> funcoes (agregado sem dupla contagem) + subfuncoes
        rows_fs, st_fs = query_siop_sparql(_build_siop_funcao_subfuncao_query(ano))
        status_log[f"siop_funcao_subfuncao_{ano}"] = st_fs
        if st_fs == "ok" and rows_fs:
            func_agg: dict[tuple[str, str], dict[str, float]] = defaultdict(
                lambda: {"ploa": 0.0, "ini": 0.0, "atu": 0.0, "emp": 0.0, "liq": 0.0, "pag": 0.0}
            )
            for row in rows_fs:
                fn_cod = (row.get("fnCod") or "NA").strip()
                fn_label = (row.get("fnLabel") or "NA").strip()
                sf_cod = (row.get("sfCod") or "NA").strip()
                sf_label = (row.get("sfLabel") or "NA").strip()
                ploa = to_float(row.get("sPloa"))
                ini = to_float(row.get("sIni"))
                atu = to_float(row.get("sAtu"))
                emp = to_float(row.get("sEmp"))
                liq = to_float(row.get("sLiq"))
                pag = to_float(row.get("sPag"))

                if atu == 0 and emp == 0 and ini == 0:
                    continue

                subfuncoes.append({
                    "ano": ano,
                    "esfera": "Federal",
                    "codigo_funcao": fn_cod,
                    "descricao_funcao": fn_label,
                    "codigo_subfuncao": sf_cod,
                    "descricao_subfuncao": sf_label,
                    "tematica": classify_theme(fn_label, sf_label),
                    "ploa": round(ploa, 2),
                    "dotacao_inicial": round(ini, 2),
                    "dotacao_atualizada": round(atu, 2),
                    "empenhado": round(emp, 2),
                    "liquidado": round(liq, 2),
                    "pago": round(pag, 2),
                    "fonte": SIOP_FONTE,
                    "fonte_url": SIOP_SPARQL_URL,
                })

                bucket = func_agg[(fn_cod, fn_label)]
                bucket["ploa"] += ploa
                bucket["ini"] += ini
                bucket["atu"] += atu
                bucket["emp"] += emp
                bucket["liq"] += liq
                bucket["pag"] += pag

            for (fn_cod, fn_label), vals in sorted(func_agg.items(), key=lambda x: x[0][0]):
                funcoes.append({
                    "ano": ano,
                    "esfera": "Federal",
                    "codigo_funcao": fn_cod,
                    "descricao_funcao": fn_label,
                    "tematica": classify_theme(fn_label),
                    "ploa": round(vals["ploa"], 2),
                    "dotacao_inicial": round(vals["ini"], 2),
                    "dotacao_atualizada": round(vals["atu"], 2),
                    "empenhado": round(vals["emp"], 2),
                    "liquidado": round(vals["liq"], 2),
                    "pago": round(vals["pag"], 2),
                    "fonte": SIOP_FONTE,
                    "fonte_url": SIOP_SPARQL_URL,
                })

        # Query 3: detalhamento_siop
        rows_det, st_det = query_siop_sparql(_build_siop_detalhamento_query(ano))
        status_log[f"siop_detalhamento_{ano}"] = st_det
        if st_det == "ok" and rows_det:
            for row in rows_det:
                org_cod = (row.get("orgCod") or "NA").strip()
                org_label = (row.get("orgLabel") or "União — Órgão Federal").strip()
                uo_cod = (row.get("uoCod") or "NA").strip()
                uo_label = (row.get("uoLabel") or "NA").strip()
                ac_cod = (row.get("acCod") or "NA").strip()
                ac_label = (row.get("acLabel") or "NA").strip()
                fn_cod = (row.get("fnCod") or "NA").strip()
                fn_label = (row.get("fnLabel") or "NA").strip()
                sf_cod = (row.get("sfCod") or "NA").strip()
                sf_label = (row.get("sfLabel") or "NA").strip()
                rp_cod = (row.get("rpCod") or "NA").strip()
                gnd_cod = (row.get("gndCod") or "NA").strip()
                gnd_label = (row.get("gndLabel") or "NA").strip()

                ploa = to_float(row.get("sPloa"))
                ini = to_float(row.get("sIni"))
                atu = to_float(row.get("sAtu"))
                emp = to_float(row.get("sEmp"))
                liq = to_float(row.get("sLiq"))
                pag = to_float(row.get("sPag"))

                detalhamento.append({
                    "ano": ano,
                    "esfera": "Federal",
                    "codigo_orgao": org_cod,
                    "descricao_orgao": org_label,
                    "codigo_uo": uo_cod,
                    "descricao_uo": uo_label,
                    "codigo_acao": ac_cod,
                    "descricao_acao": ac_label,
                    "codigo_funcao": fn_cod,
                    "descricao_funcao": fn_label,
                    "codigo_subfuncao": sf_cod,
                    "descricao_subfuncao": sf_label,
                    "codigo_rp": rp_cod,
                    "descricao_rp": map_rp_description(rp_cod),
                    "codigo_gnd": gnd_cod,
                    "descricao_gnd": gnd_label,
                    "orgao": f"{org_cod} - {org_label}" if org_cod != "NA" else org_label,
                    "unidade_orcamentaria": f"{uo_cod} - {uo_label}" if uo_cod != "NA" else uo_label,
                    "acao": f"{ac_cod} - {ac_label}" if ac_cod != "NA" else ac_label,
                    "tematica": classify_theme(fn_label, sf_label, ac_label, org_label),
                    "ploa": round(ploa, 2),
                    "dotacao_inicial": round(ini, 2),
                    "dotacao_atualizada": round(atu, 2),
                    "empenhado": round(emp, 2),
                    "liquidado": round(liq, 2),
                    "pago": round(pag, 2),
                    "fonte": SIOP_FONTE,
                    "fonte_url": SIOP_SPARQL_URL,
                })

        time.sleep(0.2)

    # Fallback se o endpoint SIOP falhar completamente
    if not resumo_anual and existing_data and existing_data.get("resumo_anual"):
        resumo_anual = existing_data["resumo_anual"]
        status_log["siop_resumo_fallback"] = "usando_snapshot_anterior"
    if not funcoes and existing_data and existing_data.get("funcoes"):
        funcoes = existing_data["funcoes"]
        status_log["siop_funcoes_fallback"] = "usando_snapshot_anterior"
    if not subfuncoes and existing_data and existing_data.get("subfuncoes"):
        subfuncoes = existing_data["subfuncoes"]
        status_log["siop_subfuncoes_fallback"] = "usando_snapshot_anterior"
    if not detalhamento and existing_data and existing_data.get("orcamento"):
        detalhamento = [r for r in existing_data["orcamento"] if r.get("esfera") == "Federal"]
        status_log["siop_detalhamento_fallback"] = "usando_snapshot_anterior"

    status_log["siop_total"] = (
        f"ok ({len(resumo_anual)} anos, {len(funcoes)} funções, "
        f"{len(subfuncoes)} subfunções, {len(detalhamento)} detalhamentos)"
    )
    return resumo_anual, funcoes, subfuncoes, detalhamento, status_log


def mask_cpf_lgpd(ni: Any) -> str:
    """Mascara CPFs de 11 dígitos em niFornecedor para conformidade com a LGPD."""
    if not ni:
        return "Não informado no edital"
    raw = str(ni).strip()
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 11:
        return f"***.{digits[3:6]}.{digits[6:9]}-**"
    return raw


def collect_pncp_federal(existing_data: dict[str, Any] | None) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Coleta contratações federais (esferaId == 'F') no PNCP alinhadas aos parâmetros do SIOP."""
    url = "https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao"
    end_date = NOW_BRT
    start_date = end_date - dt.timedelta(days=5)
    data_ini = start_date.strftime("%Y%m%d")
    data_fim = end_date.strftime("%Y%m%d")

    contracts: list[dict[str, Any]] = []
    status_log: dict[str, str] = {}

    for mod_cod, mod_nome in [(6, "Pregão Eletrônico"), (8, "Dispensa de Licitação"), (9, "Inexigibilidade")]:
        data, status = safe_get_json(
            url,
            params={
                "dataInicial": data_ini,
                "dataFinal": data_fim,
                "codigoModalidadeContratacao": mod_cod,
                "pagina": 1,
                "tamanhoPagina": 15,
            },
            timeout=35,
        )
        status_log[f"pncp_federal_mod_{mod_cod}"] = status
        if status == "ok" and isinstance(data, dict):
            for item in data.get("data", []):
                orgao_ent = item.get("orgaoEntidade") or {}
                esfera_id = (orgao_ent.get("esferaId") or "").upper()
                if esfera_id != "F":
                    continue

                unidade = item.get("unidadeOrgao") or {}
                valor_est = float(item.get("valorTotalEstimado") or 0.0)
                valor_hom = float(item.get("valorTotalHomologado") or valor_est)
                cnpj_orgao = orgao_ent.get("cnpj") or ""
                ano_compra = int(item.get("anoCompra") or YEAR)
                seq_compra = item.get("sequencialCompra") or 1
                objeto = (item.get("objetoCompra") or "Objeto não especificado")[:220]
                modalidade = item.get("modalidadeNome") or mod_nome
                orgao_nome = orgao_ent.get("razaoSocial") or "Órgão Federal"
                cod_orgao = str(orgao_ent.get("codigoOrgao") or cnpj_orgao or "NA")

                contracts.append({
                    "id_pncp": item.get("numeroControlePNCP") or f"{cnpj_orgao}-{ano_compra}-{seq_compra}",
                    "ano": ano_compra,
                    "esfera": "Federal",
                    "codigo_orgao": cod_orgao,
                    "descricao_orgao": orgao_nome,
                    "codigo_uo": "NA",
                    "codigo_acao": "NA",
                    "codigo_funcao": "NA",
                    "codigo_subfuncao": "NA",
                    "codigo_rp": "NA",
                    "codigo_gnd": "NA",
                    "uf": unidade.get("ufSigla") or "DF",
                    "municipio": unidade.get("municipioNome") or "Brasília",
                    "orgao": orgao_nome,
                    "instrumento": classify_instrument(modalidade, objeto),
                    "modalidade": modalidade,
                    "tematica": classify_theme(objeto, orgao_nome),
                    "objeto": objeto,
                    "favorecido_nome": item.get("nomeFornecedor") or "Em apuração / Ata PNCP",
                    "favorecido_cnpj": mask_cpf_lgpd(item.get("niFornecedor")),
                    "valor_estimado": round(valor_est, 2),
                    "valor_contratado": round(valor_hom, 2),
                    "data_publicacao": (item.get("dataPublicacaoPncp") or TODAY)[:10],
                    "link_oficial": f"https://pncp.gov.br/app/editais/{cnpj_orgao}/{ano_compra}/{seq_compra}",
                    "fonte": "PNCP — Portal Nacional de Contratações Públicas (Esfera Federal)",
                })
        time.sleep(0.2)

    # Mescla com registros federais históricos já catalogados
    if existing_data and existing_data.get("contratacoes"):
        seen_ids = {c["id_pncp"] for c in contracts}
        for old_c in existing_data["contratacoes"]:
            if old_c.get("esfera") != "Federal":
                continue
            if old_c.get("id_pncp") not in seen_ids:
                contracts.append({
                    **old_c,
                    "codigo_orgao": old_c.get("codigo_orgao", "NA"),
                    "descricao_orgao": old_c.get("descricao_orgao", old_c.get("orgao", "Órgão Federal")),
                    "codigo_uo": old_c.get("codigo_uo", "NA"),
                    "codigo_acao": old_c.get("codigo_acao", "NA"),
                    "codigo_funcao": old_c.get("codigo_funcao", "NA"),
                    "codigo_subfuncao": old_c.get("codigo_subfuncao", "NA"),
                    "codigo_rp": old_c.get("codigo_rp", "NA"),
                    "codigo_gnd": old_c.get("codigo_gnd", "NA"),
                })

    return contracts, status_log


def collect_emendas(existing_data: dict[str, Any] | None) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Coleta emendas parlamentares federais alinhadas aos parâmetros do SIOP (RP6–RP9, Função, Subfunção)."""
    api_key = os.environ.get("PORTAL_TRANSPARENCIA_API_KEY", "").strip()
    status_log: dict[str, str] = {}

    if api_key:
        url = "https://api.portaldatransparencia.gov.br/api-de-dados/emendas"
        all_emendas: list[dict[str, Any]] = []
        for yr in YEARS:
            data, status = safe_get_json(
                url,
                params={"ano": yr, "pagina": 1},
                headers={"chave-api-dados": api_key},
                timeout=18,
            )
            if status == "ok" and isinstance(data, list):
                for row in data[:25]:
                    emp = to_float(row.get("valorEmpenhado"))
                    liq = to_float(row.get("valorLiquidado"))
                    pag = to_float(row.get("valorPago"))
                    raw_func = row.get("funcao") or "Administração"
                    raw_subf = row.get("subfuncao") or "Geral"
                    cod_func, desc_func = split_code_desc(raw_func)
                    cod_subf, desc_subf = split_code_desc(raw_subf)
                    tipo_emenda = row.get("tipoEmenda") or "Emenda Individual"
                    cod_rp = infer_rp_code_from_tipo(tipo_emenda)

                    all_emendas.append({
                        "ano": yr,
                        "esfera": "Federal",
                        "codigo": row.get("codigoEmenda") or f"{yr}-S/N",
                        "codigo_rp": cod_rp,
                        "descricao_rp": map_rp_description(cod_rp),
                        "codigo_funcao": cod_func,
                        "descricao_funcao": desc_func,
                        "codigo_subfuncao": cod_subf,
                        "descricao_subfuncao": desc_subf,
                        "localidade": row.get("localidadeDoGasto") or "Aplicação Nacional",
                        "tematica": classify_theme(desc_func, desc_subf),
                        "empenhado": round(emp, 2),
                        "liquidado": round(liq, 2),
                        "pago": round(pag, 2),
                        "fonte": "Portal da Transparência (CGU)",
                    })
        if all_emendas:
            status_log["portal_transparencia_emendas"] = f"ok ({len(all_emendas)} registros)"
            return all_emendas, status_log

    status_log["portal_transparencia_emendas"] = "sem_chave_usando_snapshot_2020_atual"
    if existing_data and existing_data.get("emendas"):
        normalized: list[dict[str, Any]] = []
        for row in existing_data["emendas"]:
            cod_rp = row.get("codigo_rp") or infer_rp_code_from_tipo(row.get("tipo", ""))
            cod_func, desc_func = split_code_desc(row.get("descricao_funcao") or row.get("funcao") or "")
            cod_subf, desc_subf = split_code_desc(row.get("descricao_subfuncao") or row.get("subfuncao") or "")
            normalized.append({
                "ano": int(row.get("ano") or YEAR),
                "esfera": "Federal",
                "codigo": row.get("codigo") or "S/N",
                "codigo_rp": cod_rp,
                "descricao_rp": row.get("descricao_rp") or map_rp_description(cod_rp),
                "codigo_funcao": row.get("codigo_funcao") or cod_func,
                "descricao_funcao": desc_func,
                "codigo_subfuncao": row.get("codigo_subfuncao") or cod_subf,
                "descricao_subfuncao": desc_subf,
                "localidade": row.get("localidade") or row.get("municipio") or "Aplicação Nacional",
                "tematica": row.get("tematica") or classify_theme(desc_func, desc_subf),
                "empenhado": round(to_float(row.get("empenhado")), 2),
                "liquidado": round(to_float(row.get("liquidado")), 2),
                "pago": round(to_float(row.get("pago")), 2),
                "fonte": row.get("fonte") or "Portal da Transparência (CGU)",
            })
        return normalized, status_log
    return [], status_log


def fetch_siconfi_rreo_uniao(exercicio: int) -> tuple[list[dict[str, Any]], str]:
    """Consulta o RREO Anexo 01 da União (id_ente=1) no SICONFI apenas para auditoria externa."""
    base_url = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/rreo"
    periodos = [6] if exercicio < YEAR else [6, 5, 4, 3, 2, 1]
    for per in periodos:
        params = {
            "an_exercicio": exercicio,
            "nr_periodo": per,
            "co_tipo_demonstrativo": "RREO",
            "no_anexo": "RREO-Anexo 01",
            "id_ente": 1,
        }
        data, status = safe_get_json(base_url, params=params, timeout=18)
        if status == "ok" and isinstance(data, dict) and data.get("items"):
            return data["items"], f"{base_url}?{urlencode(params)}"
        time.sleep(0.15)
    return [], ""


def parse_siconfi_uniao_anexo01(items: list[dict[str, Any]]) -> dict[str, float] | None:
    """Extrai os totais de despesa (Exceto Intra e Refinanciamento) da União no RREO Anexo 01 do SICONFI."""
    if not items:
        return None
    totals = {
        "dotacao_inicial": 0.0,
        "dotacao_atualizada": 0.0,
        "empenhado": 0.0,
        "liquidado": 0.0,
        "pago": 0.0,
        "refinanciamento_empenhado": 0.0,
    }
    for row in items:
        cod_conta = (row.get("cod_conta") or "").strip()
        conta_low = (row.get("conta") or "").strip().lower()
        coluna = (row.get("coluna") or "").upper()
        valor = to_float(row.get("valor"))
        if cod_conta == "DespesasExcetoIntraOrcamentarias" or conta_low.startswith("despesas (exceto intra"):
            if "DOTAÇÃO INICIAL" in coluna or "DOTACAO INICIAL" in coluna:
                totals["dotacao_inicial"] = valor
            elif "DOTAÇÃO ATUALIZADA" in coluna or "DOTACAO ATUALIZADA" in coluna:
                totals["dotacao_atualizada"] = valor
            elif "DESPESAS EMPENHADAS" in coluna and ("ATÉ O BIMESTRE" in coluna or "ATE O BIMESTRE" in coluna):
                totals["empenhado"] = valor
            elif "DESPESAS LIQUIDADAS" in coluna and ("ATÉ O BIMESTRE" in coluna or "ATE O BIMESTRE" in coluna):
                totals["liquidado"] = valor
            elif "DESPESAS PAGAS" in coluna and ("ATÉ O BIMESTRE" in coluna or "ATE O BIMESTRE" in coluna):
                totals["pago"] = valor
        elif "refinanciamento" in conta_low and "DESPESAS EMPENHADAS" in coluna and ("ATÉ O BIMESTRE" in coluna or "ATE O BIMESTRE" in coluna):
            totals["refinanciamento_empenhado"] = valor
    if all(v == 0.0 for v in totals.values()):
        return None
    return {k: round(v, 2) for k, v in totals.items()}


def audit_cross_sources(
    resumo_anual: list[dict[str, Any]],
    funcoes: list[dict[str, Any]],
    subfuncoes: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Auditoria cruzada automática (100% Federal):
    1) Consistência interna SIOP (resumo_anual vs. soma das funções vs. soma das subfunções).
    2) Comparação externa SIOP × SICONFI União (id_ente=1, RREO Anexo 01).
    """
    internal_siop_checks: list[dict[str, Any]] = []
    for res in resumo_anual:
        yr = int(res.get("ano") or 0)
        res_emp = to_float(res.get("empenhado"))
        soma_func = sum(to_float(f.get("empenhado")) for f in funcoes if int(f.get("ano") or 0) == yr)
        soma_subf = sum(to_float(s.get("empenhado")) for s in subfuncoes if int(s.get("ano") or 0) == yr)
        diff_func_pct = round(((soma_func - res_emp) / res_emp) * 100, 2) if res_emp > 0 else 0.0
        diff_subf_pct = round(((soma_subf - soma_func) / soma_func) * 100, 2) if soma_func > 0 else 0.0
        internal_siop_checks.append({
            "ano": yr,
            "resumo_empenhado": round(res_emp, 2),
            "soma_funcoes_empenhado": round(soma_func, 2),
            "soma_subfuncoes_empenhado": round(soma_subf, 2),
            "divergencia_funcao_pct": diff_func_pct,
            "divergencia_subfuncao_pct": diff_subf_pct,
            "status": "consistente" if abs(diff_func_pct) <= 1.0 and abs(diff_subf_pct) <= 0.5 else "atencao",
        })

    # Comparação externa SIOP × SICONFI União (RREO Anexo 01)
    target_year = YEAR - 1
    siop_ref = next((r for r in resumo_anual if int(r.get("ano") or 0) == target_year), None)
    if not siop_ref and resumo_anual:
        siop_ref = resumo_anual[-1]
        target_year = int(siop_ref.get("ano") or YEAR - 1)

    comparacao_siop_siconfi: dict[str, Any] = {
        "fonte_primaria": SIOP_FONTE,
        "fonte_auditoria_externa": "SICONFI / Tesouro Nacional (União id_ente=1, RREO Anexo 01)",
        "exercicio_comparado": target_year,
        "status": "indisponivel",
    }

    items_a1, url_a1 = fetch_siconfi_rreo_uniao(target_year)
    siconfi_totals = parse_siconfi_uniao_anexo01(items_a1)
    if siconfi_totals and siop_ref:
        siop_emp = to_float(siop_ref.get("empenhado"))
        siconfi_emp = siconfi_totals["empenhado"]
        siconfi_refin = siconfi_totals.get("refinanciamento_empenhado", 0.0)
        siconfi_com_refin = round(siconfi_emp + siconfi_refin, 2)

        # Consulta SIOP Intra-Orçamentárias (Modalidade 91) para conciliação contábil exata
        siop_intra = 0.0
        q_intra = f"""
        PREFIX loa: <http://vocab.e.gov.br/2013/09/loa#>
        PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
        SELECT (SUM(xsd:decimal(?emp)) AS ?empIntra)
        WHERE {{
          GRAPH <http://orcamento.dados.gov.br/{target_year}/> {{
            ?i a loa:ItemDespesa ;
               loa:temModalidadeAplicacao [ loa:codigo "91" ] ;
               loa:valorEmpenhado ?emp .
          }}
        }}
        """
        intra_rows, _ = query_siop_sparql(q_intra)
        if intra_rows:
            siop_intra = to_float(intra_rows[0].get("empIntra"))

        siop_exceto_intra = round(siop_emp - siop_intra, 2)
        diff_emp = round(((siconfi_emp - siop_emp) / siop_emp) * 100, 2) if siop_emp > 0 else None
        diff_conciliada = round(((siconfi_com_refin - siop_exceto_intra) / siop_exceto_intra) * 100, 4) if siop_exceto_intra > 0 else None

        comparacao_siop_siconfi = {
            "fonte_primaria": SIOP_FONTE,
            "fonte_auditoria_externa": "SICONFI / Tesouro Nacional (União id_ente=1, RREO Anexo 01)",
            "fonte_auditoria_url": url_a1,
            "exercicio_comparado": target_year,
            "siop_dotacao_atualizada": to_float(siop_ref.get("dotacao_atualizada")),
            "siconfi_dotacao_atualizada": siconfi_totals["dotacao_atualizada"],
            "siop_empenhado": round(siop_emp, 2),
            "siop_intra_mod91": round(siop_intra, 2),
            "siop_exceto_intra": siop_exceto_intra,
            "siconfi_empenhado": round(siconfi_emp, 2),
            "siconfi_refinanciamento": round(siconfi_refin, 2),
            "siconfi_com_refinanciamento": siconfi_com_refin,
            "siop_liquidado": to_float(siop_ref.get("liquidado")),
            "siconfi_liquidado": siconfi_totals["liquidado"],
            "siop_pago": to_float(siop_ref.get("pago")),
            "siconfi_pago": siconfi_totals["pago"],
            "diferenca_empenhado_pct": diff_emp,
            "diferenca_conciliada_pct": diff_conciliada,
            "status": "ok",
        }

    return {
        "auditado_em": NOW_ISO,
        "consistencia_interna_siop": internal_siop_checks,
        "comparacao_siop_siconfi": comparacao_siop_siconfi,
    }


def run_cross_analysis(
    orcamento: list[dict[str, Any]],
    contratacoes: list[dict[str, Any]],
    emendas: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Motor de análises cruzadas 100% Federal e alinhado ao padrão SIOP."""
    achados: list[dict[str, Any]] = []

    for row in orcamento:
        emp = to_float(row.get("empenhado"))
        liq = to_float(row.get("liquidado"))
        dot_ini = to_float(row.get("dotacao_inicial"))
        dot_atu = to_float(row.get("dotacao_atualizada"))
        ano = int(row.get("ano") or YEAR)
        acao_lbl = row.get("acao") or f"{row.get('codigo_acao', 'NA')} - {row.get('descricao_acao', 'NA')}"
        orgao_lbl = row.get("orgao") or row.get("descricao_orgao") or "Órgão Federal"
        rp_cod = row.get("codigo_rp", "NA")
        rp_desc = row.get("descricao_rp", "NA")

        if emp > 1_000_000 and (liq / emp) < 0.55:
            taxa = round((liq / emp) * 100, 1)
            achados.append({
                "id": f"CRUZ-SIOP-LIQ-{ano}-{row.get('codigo_acao', 'NA')}-{len(achados)+1}",
                "ano": ano,
                "categoria": "Execução Orçamentária Federal (SIOP)",
                "tematica": row.get("tematica", "Administração & Gestão"),
                "severidade": "media",
                "esfera": "Federal",
                "codigo_orgao": row.get("codigo_orgao", "NA"),
                "codigo_acao": row.get("codigo_acao", "NA"),
                "codigo_rp": rp_cod,
                "descricao_rp": rp_desc,
                "titulo": f"[{ano}] Baixa liquidação ({taxa}%) na ação {acao_lbl} ({orgao_lbl})",
                "resumo_cidadao": (
                    f"Em {ano}, a unidade orçamentária empenhou R$ {emp:,.2f} (RP {rp_cod} — {rp_desc}), "
                    f"mas liquidou apenas {taxa}% no exercício. Indica possível atraso na entrega física ou acúmulo de Restos a Pagar."
                ),
                "fontes_cruzadas": [SIOP_FONTE],
                "indicador": f"Liquidado/Empenhado = {taxa}%",
            })

        if dot_ini > 0 and ((dot_atu - dot_ini) / dot_ini) > 0.35:
            var = round(((dot_atu - dot_ini) / dot_ini) * 100, 1)
            achados.append({
                "id": f"CRUZ-SIOP-SUP-{ano}-{row.get('codigo_acao', 'NA')}-{len(achados)+1}",
                "ano": ano,
                "categoria": "Alteração Orçamentária Federal (LOA × Atualizada)",
                "tematica": row.get("tematica", "Administração & Gestão"),
                "severidade": "informativo",
                "esfera": "Federal",
                "codigo_orgao": row.get("codigo_orgao", "NA"),
                "codigo_acao": row.get("codigo_acao", "NA"),
                "codigo_rp": rp_cod,
                "descricao_rp": rp_desc,
                "titulo": f"[{ano}] Suplementação de +{var}% sobre a LOA inicial em {acao_lbl}",
                "resumo_cidadao": (
                    f"A dotação atualizada cresceu {var}% frente à LOA inicial em {ano} ({orgao_lbl}), "
                    f"demandando acompanhamento dos créditos adicionais."
                ),
                "fontes_cruzadas": [SIOP_FONTE],
                "indicador": f"Variação LOA = +{var}%",
            })

    # Cruzamento de Emendas Parlamentares Federais (RP6–RP9)
    emendas_por_rp: dict[str, dict[str, float]] = defaultdict(lambda: {"emp": 0.0, "pag": 0.0, "qtd": 0})
    for em in emendas:
        rp_key = str(em.get("codigo_rp") or "6")
        emendas_por_rp[rp_key]["emp"] += to_float(em.get("empenhado"))
        emendas_por_rp[rp_key]["pag"] += to_float(em.get("pago"))
        emendas_por_rp[rp_key]["qtd"] += 1

    for rp_key, stats in sorted(emendas_por_rp.items()):
        if stats["emp"] > 0:
            taxa_pag = round((stats["pag"] / stats["emp"]) * 100, 1)
            rp_desc = map_rp_description(rp_key)
            achados.append({
                "id": f"CRUZ-EMENDA-RP{rp_key}-{len(achados)+1}",
                "ano": YEAR,
                "categoria": "Execução de Emendas Federais (RP6–RP9)",
                "tematica": "Administração & Gestão",
                "severidade": "media" if taxa_pag < 50.0 else "informativo",
                "esfera": "Federal",
                "codigo_orgao": "NA",
                "codigo_acao": "NA",
                "codigo_rp": rp_key,
                "descricao_rp": rp_desc,
                "titulo": f"RP {rp_key} ({rp_desc}): {int(stats['qtd'])} emendas com pagamento de {taxa_pag}%",
                "resumo_cidadao": (
                    f"As emendas classificadas como RP {rp_key} ({rp_desc}) somam R$ {stats['emp']:,.2f} empenhados "
                    f"e R$ {stats['pag']:,.2f} pagos ({taxa_pag}%)."
                ),
                "fontes_cruzadas": ["Portal da Transparência (CGU)", SIOP_FONTE],
                "indicador": f"Pago/Empenhado = {taxa_pag}%",
            })

    # Cruzamento por Instrumento (PNCP Esfera Federal)
    inst_stats: dict[str, dict[str, float]] = defaultdict(lambda: {"val": 0.0, "qtd": 0})
    for c in contratacoes:
        inst = c.get("instrumento", "Contratos & Licitações")
        inst_stats[inst]["val"] += to_float(c.get("valor_contratado"))
        inst_stats[inst]["qtd"] += 1

    for inst in ["Consultorias", "Diárias", "Convênios"]:
        if inst_stats[inst]["qtd"] > 0:
            achados.append({
                "id": f"CRUZ-PNCP-FED-{inst[:4].upper()}-{len(achados)+1}",
                "ano": YEAR,
                "categoria": f"Monitoramento Federal de {inst}",
                "tematica": "Administração & Gestão",
                "severidade": "informativo" if inst != "Consultorias" else "media",
                "esfera": "Federal",
                "codigo_orgao": "NA",
                "codigo_acao": "NA",
                "codigo_rp": "NA",
                "descricao_rp": "NA",
                "titulo": f"{int(inst_stats[inst]['qtd'])} registros federais de {inst} somando R$ {inst_stats[inst]['val']:,.2f}",
                "resumo_cidadao": (
                    f"O painel monitora especificamente {inst} na esfera federal para garantir que gastos administrativos, "
                    f"terceirizações técnicas ou repasses voluntários tenham entregas verificáveis."
                ),
                "fontes_cruzadas": ["PNCP (Esfera Federal)", SIOP_FONTE],
                "indicador": f"{int(inst_stats[inst]['qtd'])} registros",
            })

    return achados[:30]


def generate_daily_report(
    resumo_anual: list[dict[str, Any]],
    funcoes: list[dict[str, Any]],
    subfuncoes: list[dict[str, Any]],
    orcamento: list[dict[str, Any]],
    contratacoes: list[dict[str, Any]],
    emendas: list[dict[str, Any]],
    achados: list[dict[str, Any]],
    sources_status: dict[str, str],
    auditoria: dict[str, Any],
) -> dict[str, Any]:
    """Gera o relatório executivo diário (100% Federal e padrão SIOP) em 7 seções analíticas."""
    total_ploa = sum(to_float(x.get("ploa")) for x in resumo_anual)
    total_dot_atu = sum(to_float(x.get("dotacao_atualizada")) for x in resumo_anual)
    total_emp = sum(to_float(x.get("empenhado")) for x in resumo_anual)
    total_liq = sum(to_float(x.get("liquidado")) for x in resumo_anual)
    total_pag = sum(to_float(x.get("pago")) for x in resumo_anual)
    taxa_liq = round((total_liq / total_emp) * 100, 1) if total_emp else 0.0
    taxa_pag = round((total_pag / total_emp) * 100, 1) if total_emp else 0.0

    total_pncp = sum(to_float(x.get("valor_contratado")) for x in contratacoes)
    total_emendas = sum(to_float(x.get("empenhado")) for x in emendas)
    altas = sum(1 for a in achados if a.get("severidade") == "alta")
    medias = sum(1 for a in achados if a.get("severidade") == "media")
    temas_presentes = sorted({x.get("tematica", "Outros") for x in funcoes + orcamento + contratacoes + emendas})

    comp_ext = auditoria.get("comparacao_siop_siconfi") or {}
    comp_txt = (
        f"Exercício {comp_ext.get('exercicio_comparado', YEAR - 1)}: "
        f"SIOP empenhado R$ {to_float(comp_ext.get('siop_empenhado')):,.2f} vs. "
        f"SICONFI União R$ {to_float(comp_ext.get('siconfi_empenhado')):,.2f} "
        f"(diferença de {comp_ext.get('diferenca_empenhado_pct', 'N/D')}%)."
        if comp_ext.get("status") == "ok"
        else "Auditoria externa SICONFI União indisponível nesta execução."
    )

    md_lines = [
        f"# Relatório Executivo Diário — Orçamento Federal Brasileiro — {TODAY}",
        "",
        f"**Gerado automaticamente em:** {NOW_ISO} (Horário de Brasília)  ",
        f"**Escopo:** Série Histórica 2020–{YEAR} | Esfera Federal (União — Padrão SIOP/MPO) | Caráter Técnico e Apartidário",
        "",
        "## 1. Introdução",
        (
            f"Este relatório executivo apresenta a síntese diária do **Observatório Orçamentário Federal** em {TODAY}. "
            f"O documento consolida os dados abertos oficiais do Sistema Integrado de Planejamento e Orçamento (**SIOP / MPO** via endpoint SPARQL) "
            f"desde **2020 até {YEAR}**, integrando a execução federal por Função, Subfunção, Órgão, Unidade Orçamentária, Ação, "
            f"Resultado Primário (RP) e Grupo de Natureza de Despesa (GND), além de contratações federais do PNCP e emendas parlamentares."
        ),
        "",
        "## 2. Contexto",
        (
            "A compreensão do Orçamento Geral da União exige a padronização das classificações programáticas e institucionais do SIOP "
            "(PLOA, Dotação Inicial, Dotação Atualizada, Empenhado, Liquidado e Pago) com os registros de execução direta no PNCP e nas emendas parlamentares (RP6 a RP9). "
            "Ao adotar o grafo oficial do SIOP como referência única e auditar os totais frente ao RREO Anexo 01 da União no SICONFI, elimina-se dupla contagem "
            "e reduz-se a assimetria de informação para o controle social técnico e apartidário."
        ),
        "",
        f"## 3. Dados (Série 2020–{YEAR} e Recorte Federal Atual)",
        (
            f"- **Resumo Anual da União (SIOP SPARQL):** {len(resumo_anual)} exercícios consolidados; "
            f"PLOA acumulado de R$ {total_ploa:,.2f}, Dotação Atualizada de R$ {total_dot_atu:,.2f}, "
            f"Empenhado de R$ {total_emp:,.2f}, Liquidado de R$ {total_liq:,.2f} (**{taxa_liq}%**) e Pago de R$ {total_pag:,.2f} (**{taxa_pag}%**)."
        ),
        (
            f"- **Classificação Funcional-Programática (SIOP):** {len(funcoes)} registros de Funções, "
            f"{len(subfuncoes)} de Subfunções e {len(orcamento)} detalhamentos por Órgão, UO, Ação, RP e GND."
        ),
        f"- **Contratações Federais (PNCP — esferaId = F):** {len(contratacoes)} instrumentos monitorados, totalizando **R$ {total_pncp:,.2f}**.",
        f"- **Emendas Parlamentares Federais (RP6–RP9):** {len(emendas)} registros monitorados na série 2020–{YEAR}, somando **R$ {total_emendas:,.2f}** empenhados.",
        f"- **Auditoria Externa Cruzada (SIOP × SICONFI União):** {comp_txt}",
        f"- **Cobertura Temática:** {len(temas_presentes)} áreas temáticas classificadas ({', '.join(temas_presentes[:8])}...).",
        "",
        "## 4. Análise (Cruzamentos Multi-Fonte e Inconsistências)",
        f"Foram identificados **{len(achados)} apontamentos técnicos** na esfera federal ({altas} de prioridade alta e {medias} de atenção média):",
        "",
    ]

    for idx, ach in enumerate(achados[:6], start=1):
        md_lines.append(
            f"- **{idx}. [{ach['severidade'].upper()}] {ach['titulo']}** (RP {ach.get('codigo_rp', 'NA')} — {ach['tematica']}): "
            f"{ach['resumo_cidadao']} *Indicador:* `{ach['indicador']}`."
        )

    md_lines.extend([
        "",
        "## 5. Discussão",
        (
            "Os cruzamentos no padrão SIOP demonstram que o acompanhamento isolado da dotação autorizada ou atualizada não basta para aferir a entrega efetiva das políticas públicas federais. "
            "Diferenças expressivas entre valores empenhados, liquidados e pagos sinalizam gargalos de execução física ou acúmulo de Restos a Pagar, "
            "enquanto a desagregação por Resultado Primário (RP 0 a RP 9) e GND permite distinguir despesas obrigatórias, discricionárias e emendas parlamentares. "
            "A integração com as contratações federais do PNCP amplia a rastreabilidade até o instrumento contratual."
        ),
        "",
        "## 6. Considerações Finais",
        (
            "A transparência fiscal da União depende de série histórica contínua, aderência estrita à ontologia orçamentária oficial do SIOP e confrontação periódica com os demonstrativos contábeis do Tesouro Nacional (SICONFI). "
            "Os indicadores aqui apresentados são automatizados e devem ser sempre verificados nos processos administrativos originais e nos portais oficiais."
        ),
        "",
        "## 7. Proposições Práticas",
        "1. **Monitoramento de Restos a Pagar Federais:** Priorizar a fiscalização de ações do SIOP com razão `Liquidado / Empenhado < 55%` por Órgão e Unidade Orçamentária.",
        "2. **Rastreio por Resultado Primário (RP6–RP9):** Acompanhar a taxa de pagamento das emendas individuais, de bancada e de comissão por Função e Subfunção.",
        "3. **Conferência de Contratações Federais no PNCP:** Auditar editais federais (`esferaId=F`) de dispensa, inexigibilidade e consultorias com maior materialidade financeira.",
        "",
        "---",
        "### Status Técnico das Fontes",
    ])
    for k, v in sources_status.items():
        md_lines.append(f"- `{k}`: {v}")

    report_path = REPORTS_DIR / f"{TODAY}.md"
    report_path.write_text("\n".join(md_lines), encoding="utf-8")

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
        "title": f"Relatório Executivo Federal (SIOP) — {TODAY}",
        "highlights": {
            "total_orcamento_dotacao": round(total_dot_atu, 2),
            "total_orcamento_empenhado": round(total_emp, 2),
            "total_contratacoes_pncp": round(total_pncp, 2),
            "total_emendas_empenhado": round(total_emendas, 2),
            "achados_total": len(achados),
            "achados_alta": altas,
            "achados_media": medias,
        },
        "top_finding": achados[0]["titulo"] if achados else "Nenhuma inconsistência crítica detectada.",
        "markdown": "\n".join(md_lines),
    }

    filtered = [r for r in existing_index if r.get("date") != TODAY]
    filtered.insert(0, summary_entry)
    index_path.write_text(json.dumps(filtered[:90], ensure_ascii=False, indent=2), encoding="utf-8")
    return summary_entry


def main() -> None:
    dash_path = DATA_DIR / "dashboard_data.json"
    existing_data: dict[str, Any] | None = None
    if dash_path.exists():
        try:
            existing_data = json.loads(dash_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing_data = None

    resumo_anual, funcoes, subfuncoes, orcamento, siop_status = collect_siop_federal(existing_data)
    contratacoes, pncp_status = collect_pncp_federal(existing_data)
    emendas, emendas_status = collect_emendas(existing_data)
    achados = run_cross_analysis(orcamento, contratacoes, emendas)
    auditoria = audit_cross_sources(resumo_anual, funcoes, subfuncoes)
    sources_status = {**siop_status, **pncp_status, **emendas_status}

    daily_report = generate_daily_report(
        resumo_anual=resumo_anual,
        funcoes=funcoes,
        subfuncoes=subfuncoes,
        orcamento=orcamento,
        contratacoes=contratacoes,
        emendas=emendas,
        achados=achados,
        sources_status=sources_status,
        auditoria=auditoria,
    )

    payload = {
        "metadata": {
            "atualizado_em": NOW_ISO,
            "data_referencia": TODAY,
            "exercicio": YEAR,
            "serie_historica": f"2020–{YEAR}",
            "escopo": "Orçamento Federal Brasileiro (União — SIOP SPARQL)",
            "enfoque": "Técnico e apartidário — Transparência, Participação e Accountability",
            "sources_status": sources_status,
            "auditoria_fontes": auditoria,
        },
        "resumo_anual": resumo_anual,
        "orcamento": orcamento,
        "funcoes": funcoes,
        "subfuncoes": subfuncoes,
        "contratacoes": contratacoes,
        "emendas": emendas,
        "cruzamentos": achados,
        "ultimo_relatorio": daily_report,
    }

    dash_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"Atualização Federal SIOP 2020-{YEAR} concluída: "
        f"{len(resumo_anual)} anos, {len(funcoes)} funções, {len(subfuncoes)} subfunções, "
        f"{len(orcamento)} detalhamentos, {len(contratacoes)} contratações federais, "
        f"{len(emendas)} emendas, {len(achados)} achados."
    )


if __name__ == "__main__":
    main()
