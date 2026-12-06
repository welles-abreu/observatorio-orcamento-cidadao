#!/usr/bin/env python3
"""
Coletor Diário (Série 2020–2026), Classificador Temático, Motor de Análises Cruzadas
e Gerador de Relatório Executivo Estruturado (7 seções).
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

HEADERS = {
    "User-Agent": "Observatorio-Orcamento-Cidadao/2.0 (Transparencia Publica; +https://github.com)"
}

THEME_RULES: list[tuple[str, list[str]]] = [
    ("Indígena", ["indígena", "indigena", "funai", "sesai", "aldeia", "etnia", "povos originários"]),
    ("Mulher", ["mulher", "mulheres", "feminino", "maria da penha", "maternidade", "gênero", "genero"]),
    ("Meio Ambiente", ["meio ambiente", "ambiental", "floresta", "clima", "ibama", "icmbio", "desmatamento", "sustentável", "resíduos"]),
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


def safe_get_json(url: str, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None, timeout: int = 18) -> tuple[Any | None, str]:
    merged_headers = {**HEADERS, **(headers or {})}
    try:
        resp = requests.get(url, params=params, headers=merged_headers, timeout=timeout)
        if resp.status_code == 200:
            return resp.json(), "ok"
        return None, f"http_{resp.status_code}"
    except requests.RequestException as exc:
        return None, f"erro_{type(exc).__name__}"


def fetch_siconfi_rreo(
    id_ente: int,
    exercicio: int,
    periodo: int = 6,
    no_anexo: str = "RREO-Anexo 02",
) -> tuple[list[dict[str, Any]], int, str]:
    base_url = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/rreo"
    periodos = [periodo] if exercicio < YEAR else [6, 5, 4, 3, 2, 1]
    for per in periodos:
        params = {
            "an_exercicio": exercicio,
            "nr_periodo": per,
            "co_tipo_demonstrativo": "RREO",
            "no_anexo": no_anexo,
            "id_ente": id_ente,
        }
        data, status = safe_get_json(base_url, params=params, timeout=18)
        if status == "ok" and isinstance(data, dict) and data.get("items"):
            fonte_url = f"{base_url}?{urlencode(params)}"
            return data["items"], per, fonte_url
        time.sleep(0.15)
    return [], 0, ""


# 28 Funções Oficiais da Portaria MOG nº 42/1999 (evita dupla contagem entre Função, Subfunção e Totais no SICONFI)
MOG_FUNCTIONS: dict[str, tuple[str, str]] = {
    "legislativa": ("01", "Legislativa"),
    "judiciária": ("02", "Judiciária"),
    "essencial à justiça": ("03", "Essencial à Justiça"),
    "administração": ("04", "Administração"),
    "defesa nacional": ("05", "Defesa Nacional"),
    "segurança pública": ("06", "Segurança Pública"),
    "relações exteriores": ("07", "Relações Exteriores"),
    "assistência social": ("08", "Assistência Social"),
    "previdência social": ("09", "Previdência Social"),
    "saúde": ("10", "Saúde"),
    "trabalho": ("11", "Trabalho"),
    "educação": ("12", "Educação"),
    "cultura": ("13", "Cultura"),
    "direitos da cidadania": ("14", "Direitos da Cidadania"),
    "urbanismo": ("15", "Urbanismo"),
    "habitação": ("16", "Habitação"),
    "saneamento": ("17", "Saneamento"),
    "gestão ambiental": ("18", "Gestão Ambiental"),
    "ciência e tecnologia": ("19", "Ciência e Tecnologia"),
    "agricultura": ("20", "Agricultura"),
    "organização agrária": ("21", "Organização Agrária"),
    "indústria": ("22", "Indústria"),
    "comércio e serviços": ("23", "Comércio e Serviços"),
    "comunicações": ("24", "Comunicações"),
    "energia": ("25", "Energia"),
    "transporte": ("26", "Transporte"),
    "desporto e lazer": ("27", "Desporto e Lazer"),
    "encargos especiais": ("28", "Encargos Especiais"),
}


def split_code_desc(raw: str, default_code: str = "NA") -> tuple[str, str]:
    """Extrai código e descrição de strings no formato 'CODIGO - Descrição'."""
    txt = (raw or "").strip()
    if not txt:
        return default_code, "NA"
    if " - " in txt:
        code, desc = txt.split(" - ", 1)
        return (code.strip() or default_code), (desc.strip() or "NA")
    return default_code, txt


def parse_siconfi_anexo01(
    items: list[dict[str, Any]],
    ano: int,
    esfera: str,
    uf: str,
    municipio: str,
    orgao_padrao: str,
    cod_ente: str = "NA",
    fonte_url: str = "",
) -> dict[str, Any] | None:
    """Extrai totais financeiros do ente a partir do RREO Anexo 01 (Balanço Orçamentário)."""
    if not items:
        return None

    totals: dict[str, float] = {
        "receita_prevista_inicial": 0.0,
        "receita_prevista_atualizada": 0.0,
        "receita_realizada": 0.0,
        "despesa_dotacao_inicial": 0.0,
        "despesa_dotacao_atualizada": 0.0,
        "despesa_empenhada": 0.0,
        "despesa_liquidada": 0.0,
        "despesa_paga": 0.0,
        "restos_a_pagar": 0.0,
    }

    for row in items:
        cod_conta = (row.get("cod_conta") or "").strip()
        conta_low = (row.get("conta") or "").strip().lower()
        coluna = (row.get("coluna") or "").upper()
        valor = float(row.get("valor") or 0.0)

        is_receita = cod_conta == "ReceitasExcetoIntraOrcamentarias" or conta_low.startswith("receitas (exceto intra")
        is_despesa = cod_conta == "DespesasExcetoIntraOrcamentarias" or conta_low.startswith("despesas (exceto intra")

        if is_receita:
            if "PREVISÃO INICIAL" in coluna or "PREVISAO INICIAL" in coluna:
                totals["receita_prevista_inicial"] = valor
            elif "PREVISÃO ATUALIZADA" in coluna or "PREVISAO ATUALIZADA" in coluna:
                totals["receita_prevista_atualizada"] = valor
            elif ("ATÉ O BIMESTRE" in coluna or "ATE O BIMESTRE" in coluna) and "%" not in coluna:
                totals["receita_realizada"] = valor
        elif is_despesa:
            if "DOTAÇÃO INICIAL" in coluna or "DOTACAO INICIAL" in coluna:
                totals["despesa_dotacao_inicial"] = valor
            elif "DOTAÇÃO ATUALIZADA" in coluna or "DOTACAO ATUALIZADA" in coluna:
                totals["despesa_dotacao_atualizada"] = valor
            elif "DESPESAS EMPENHADAS" in coluna and ("ATÉ O BIMESTRE" in coluna or "ATE O BIMESTRE" in coluna):
                totals["despesa_empenhada"] = valor
            elif "DESPESAS LIQUIDADAS" in coluna and ("ATÉ O BIMESTRE" in coluna or "ATE O BIMESTRE" in coluna):
                totals["despesa_liquidada"] = valor
            elif "DESPESAS PAGAS" in coluna and ("ATÉ O BIMESTRE" in coluna or "ATE O BIMESTRE" in coluna):
                totals["despesa_paga"] = valor
            elif "INSCRITAS EM RESTOS A PAGAR" in coluna:
                totals["restos_a_pagar"] = valor

    if all(v == 0.0 for v in totals.values()):
        return None

    return {
        "ano": ano,
        "esfera": esfera,
        "uf": uf,
        "municipio": municipio,
        "codigo_orgao": str(cod_ente) if cod_ente else "NA",
        "descricao_orgao": orgao_padrao or "NA",
        "orgao": orgao_padrao,
        **{k: round(v, 2) for k, v in totals.items()},
        "fonte": "SICONFI / Tesouro Nacional (RREO Anexo 01)",
        "fonte_url": fonte_url,
    }


def _new_anexo02_bucket() -> dict[str, Any]:
    return {
        "dotacao_inicial": 0.0,
        "dotacao_atualizada": 0.0,
        "empenhado": 0.0,
        "saldo_empenhar": 0.0,
        "liquidado": 0.0,
        "saldo_liquidar": 0.0,
        "inscritas_rp": 0.0,
    }


def _accumulate_anexo02_col(bucket: dict[str, Any], coluna: str, valor: float) -> None:
    if "DOTAÇÃO INICIAL" in coluna or "DOTACAO INICIAL" in coluna:
        bucket["dotacao_inicial"] += valor
    elif "DOTAÇÃO ATUALIZADA" in coluna or "DOTACAO ATUALIZADA" in coluna:
        bucket["dotacao_atualizada"] += valor
    elif "DESPESAS EMPENHADAS" in coluna and ("ATÉ O BIMESTRE" in coluna or "ATE O BIMESTRE" in coluna):
        bucket["empenhado"] += valor
    elif "(A-B)" in coluna or "SALDO (C)" in coluna:
        bucket["saldo_empenhar"] += valor
    elif "DESPESAS LIQUIDADAS" in coluna and ("ATÉ O BIMESTRE" in coluna or "ATE O BIMESTRE" in coluna):
        bucket["liquidado"] += valor
    elif "(A-D)" in coluna or "SALDO (E)" in coluna:
        bucket["saldo_liquidar"] += valor
    elif "INSCRITAS EM RESTOS A PAGAR" in coluna:
        bucket["inscritas_rp"] += valor


def _build_anexo02_record(
    vals: dict[str, Any],
    ano: int,
    esfera: str,
    uf: str,
    municipio: str,
    orgao_padrao: str,
    cod_ente: str,
    cod_func: str,
    desc_func: str,
    cod_subfunc: str,
    desc_subfunc: str,
    fonte_url: str,
) -> dict[str, Any]:
    acao_label = (
        f"{cod_func} - {desc_func}"
        if desc_subfunc == "NA"
        else f"{cod_func} - {desc_func} / {desc_subfunc}"
    )
    return {
        "ano": ano,
        "esfera": esfera,
        "uf": uf,
        "municipio": municipio,
        "codigo_orgao": str(cod_ente) if cod_ente else "NA",
        "descricao_orgao": orgao_padrao or "NA",
        "codigo_uo": "NA",
        "descricao_uo": "NA",
        "codigo_acao": "NA",
        "descricao_acao": "NA",
        "codigo_funcao": cod_func or "NA",
        "descricao_funcao": desc_func or "NA",
        "codigo_subfuncao": cod_subfunc or "NA",
        "descricao_subfuncao": desc_subfunc or "NA",
        "codigo_rp": "NA",
        "descricao_rp": "NA",
        "codigo_gnd": "NA",
        "descricao_gnd": "NA",
        "orgao": orgao_padrao,
        "unidade_orcamentaria": "NA",
        "acao": acao_label,
        "tematica": classify_theme(desc_func, "" if desc_subfunc == "NA" else desc_subfunc, orgao_padrao),
        "dotacao_inicial": round(vals["dotacao_inicial"], 2),
        "dotacao_atualizada": round(vals["dotacao_atualizada"], 2),
        "empenhado": round(vals["empenhado"], 2),
        "saldo_empenhar": round(vals["saldo_empenhar"], 2),
        "liquidado": round(vals["liquidado"], 2),
        "saldo_liquidar": round(vals["saldo_liquidar"], 2),
        "inscritas_rp": round(vals["inscritas_rp"], 2),
        "pago": None,
        "fonte": "SICONFI / Tesouro Nacional (RREO Anexo 02)",
        "fonte_url": fonte_url,
    }


def parse_siconfi_anexo02(
    items: list[dict[str, Any]],
    ano: int,
    esfera: str,
    uf: str,
    municipio: str,
    orgao_padrao: str,
    cod_ente: str = "NA",
    fonte_url: str = "",
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], float]:
    """
    Extrai as 28 funções oficiais (Portaria MOG 42/1999) e suas subfunções filhas do RREO Anexo 02,
    estritamente da seção EXCETO INTRA-ORÇAMENTÁRIAS (parando antes de INTRA-ORÇAMENTÁRIAS).
    Retorna (funcoes, subfuncoes, total_exceto_intra_empenhado).
    """
    by_func: dict[str, dict[str, Any]] = {}
    by_subfunc: dict[tuple[str, str], dict[str, Any]] = {}
    control_total_emp = 0.0
    in_intra_by_col: dict[str, bool] = {}
    current_func_by_col: dict[str, tuple[str, str]] = {}

    for row in items:
        cod_conta = (row.get("cod_conta") or "").strip()
        conta = (row.get("conta") or "").strip()
        conta_low = conta.lower()
        coluna = (row.get("coluna") or "").upper()
        valor = float(row.get("valor") or 0.0)

        if cod_conta == "RREO2TotalDespesasIntra" or not conta:
            continue

        if ("intra-orçamentárias" in conta_low or "intra-orcamentarias" in conta_low) and "exceto" not in conta_low:
            in_intra_by_col[coluna] = True
            continue

        if in_intra_by_col.get(coluna):
            continue

        if conta_low.startswith("total") or "reserva de contingência" in conta_low or "reserva de contingencia" in conta_low:
            continue

        if "despesas (exceto intra-orçamentárias)" in conta_low or "despesas (exceto intra-orcamentarias)" in conta_low:
            if "DESPESAS EMPENHADAS" in coluna and ("ATÉ O BIMESTRE" in coluna or "ATE O BIMESTRE" in coluna):
                control_total_emp = valor
            continue

        if conta_low in MOG_FUNCTIONS:
            cod_func, desc_func = MOG_FUNCTIONS[conta_low]
            current_func_by_col[coluna] = (cod_func, desc_func)
            if cod_func not in by_func:
                by_func[cod_func] = {**_new_anexo02_bucket(), "cod_func": cod_func, "desc_func": desc_func}
            if valor > 0:
                _accumulate_anexo02_col(by_func[cod_func], coluna, valor)
            continue

        if coluna in current_func_by_col:
            cod_func, desc_func = current_func_by_col[coluna]
            cod_sub, desc_sub = split_code_desc(conta)
            sub_key = (cod_func, conta_low)
            if sub_key not in by_subfunc:
                by_subfunc[sub_key] = {
                    **_new_anexo02_bucket(),
                    "cod_func": cod_func,
                    "desc_func": desc_func,
                    "cod_sub": cod_sub,
                    "desc_sub": desc_sub,
                }
            if valor > 0:
                _accumulate_anexo02_col(by_subfunc[sub_key], coluna, valor)

    func_records: list[dict[str, Any]] = []
    for cod_func in sorted(by_func.keys()):
        vals = by_func[cod_func]
        if vals["dotacao_atualizada"] == 0 and vals["empenhado"] == 0:
            continue
        func_records.append(
            _build_anexo02_record(
                vals, ano, esfera, uf, municipio, orgao_padrao, cod_ente,
                vals["cod_func"], vals["desc_func"], "NA", "NA", fonte_url,
            )
        )

    subfunc_records: list[dict[str, Any]] = []
    for sub_key in sorted(by_subfunc.keys()):
        vals = by_subfunc[sub_key]
        if vals["dotacao_atualizada"] == 0 and vals["empenhado"] == 0:
            continue
        subfunc_records.append(
            _build_anexo02_record(
                vals, ano, esfera, uf, municipio, orgao_padrao, cod_ente,
                vals["cod_func"], vals["desc_func"], vals["cod_sub"], vals["desc_sub"], fonte_url,
            )
        )

    return func_records, subfunc_records, round(control_total_emp, 2)


def collect_siconfi_historical(
    existing_data: dict[str, Any] | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], dict[str, str], dict[str, float]]:
    """Coleta série histórica 2020–atual (Anexo 01 + Anexo 02 Funções e Subfunções) sem dupla contagem."""
    all_balancos: list[dict[str, Any]] = []
    all_func_records: list[dict[str, Any]] = []
    all_subfunc_records: list[dict[str, Any]] = []
    status_log: dict[str, str] = {}
    control_totals: dict[str, float] = {}

    def _collect_entity(id_ente: int, yr: int, esfera: str, uf: str, municipio: str, orgao: str) -> None:
        items_a1, _, url_a1 = fetch_siconfi_rreo(id_ente, yr, periodo=6, no_anexo="RREO-Anexo 01")
        if items_a1:
            bal = parse_siconfi_anexo01(items_a1, yr, esfera, uf, municipio, orgao, cod_ente=str(id_ente), fonte_url=url_a1)
            if bal:
                all_balancos.append(bal)

        items_a2, _, url_a2 = fetch_siconfi_rreo(id_ente, yr, periodo=6, no_anexo="RREO-Anexo 02")
        if items_a2:
            funcs, subfuncs, ctrl = parse_siconfi_anexo02(
                items_a2, yr, esfera, uf, municipio, orgao, cod_ente=str(id_ente), fonte_url=url_a2
            )
            all_func_records.extend(funcs)
            all_subfunc_records.extend(subfuncs)
            if ctrl > 0:
                control_totals[f"{esfera}_{uf}_{yr}"] = ctrl

    # União para todos os anos 2020..YEAR
    for yr in YEARS:
        _collect_entity(1, yr, "Federal", "BR", "Nacional", "União — Orçamento Geral")
    status_log["siconfi_federal_2020_atual"] = f"ok ({len(all_func_records)} funções, {len(all_subfunc_records)} subfunções)"

    # Estados e Capitais (anos recentes + série histórica para DF, SP, BA)
    for info in UFS_CAPITAIS[:6]:
        target_years = YEARS if info["uf"] in {"DF", "SP", "BA"} else [YEAR - 1, YEAR]
        for yr in target_years:
            _collect_entity(info["ibge_uf"], yr, "Estadual", info["uf"], info["capital"], f"Governo do Estado ({info['uf']})")
            if info["uf"] != "DF":
                _collect_entity(info["ibge_mun"], yr, "Municipal", info["uf"], info["capital"], f"Prefeitura de {info['capital']}")
        time.sleep(0.15)

    # Fallback apenas se a API SICONFI falhar completamente
    if not all_balancos and existing_data and existing_data.get("balanco_entes"):
        all_balancos = existing_data["balanco_entes"]
    if not all_func_records and existing_data and existing_data.get("orcamento"):
        all_func_records = existing_data["orcamento"]
        status_log["siconfi_fallback"] = "usando_snapshot_anterior"
    if not all_subfunc_records and existing_data and existing_data.get("subfuncoes"):
        all_subfunc_records = existing_data["subfuncoes"]

    status_log["siconfi_total"] = f"ok ({len(all_balancos)} balanços, {len(all_func_records)} funções, {len(all_subfunc_records)} subfunções)"
    return all_balancos, all_func_records, all_subfunc_records, status_log, control_totals


def collect_pncp_and_instruments(existing_data: dict[str, Any] | None) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Coleta contratações do PNCP e preserva histórico 2020–atual de contratos, convênios, diárias e consultorias."""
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
                ano_compra = int(item.get("anoCompra") or YEAR)
                seq_compra = item.get("sequencialCompra") or 1
                objeto = (item.get("objetoCompra") or "Objeto não especificado")[:220]
                modalidade = item.get("modalidadeNome") or mod_nome
                orgao_nome = orgao_ent.get("razaoSocial") or "Órgão Público"
                contracts.append({
                    "id_pncp": item.get("numeroControlePNCP") or f"{cnpj_orgao}-{ano_compra}-{seq_compra}",
                    "ano": ano_compra,
                    "esfera": esfera_map.get(esfera_id, "Municipal"),
                    "uf": unidade.get("ufSigla") or "DF",
                    "municipio": unidade.get("municipioNome") or "Brasília",
                    "orgao": orgao_nome,
                    "instrumento": classify_instrument(modalidade, objeto),
                    "modalidade": modalidade,
                    "tematica": classify_theme(objeto, orgao_nome),
                    "objeto": objeto,
                    "favorecido_nome": item.get("nomeFornecedor") or "Em apuração / Ata PNCP",
                    "favorecido_cnpj": item.get("niFornecedor") or "Não informado no edital",
                    "valor_estimado": round(valor_est, 2),
                    "valor_contratado": round(valor_hom, 2),
                    "data_publicacao": (item.get("dataPublicacaoPncp") or TODAY)[:10],
                    "link_oficial": f"https://pncp.gov.br/app/editais/{cnpj_orgao}/{ano_compra}/{seq_compra}",
                    "fonte": "PNCP — Portal Nacional de Contratações Públicas",
                })
        time.sleep(0.2)

    # Mescla com registros históricos (2020–atual), convênios, diárias e consultorias já catalogados
    if existing_data and existing_data.get("contratacoes"):
        seen_ids = {c["id_pncp"] for c in contracts}
        for old_c in existing_data["contratacoes"]:
            if old_c.get("id_pncp") not in seen_ids:
                contracts.append(old_c)

    return contracts, status_log


def collect_emendas(existing_data: dict[str, Any] | None) -> tuple[list[dict[str, Any]], dict[str, str]]:
    api_key = os.environ.get("PORTAL_TRANSPARENCIA_API_KEY", "").strip()
    status_log: dict[str, str] = {}

    if api_key:
        url = "https://api.portaldatransparencia.gov.br/api-de-dados/emendas"
        all_emendas = []
        for yr in YEARS:
            data, status = safe_get_json(
                url,
                params={"ano": yr, "pagina": 1},
                headers={"chave-api-dados": api_key},
                timeout=18,
            )
            if status == "ok" and isinstance(data, list):
                for row in data[:25]:
                    emp = float(str(row.get("valorEmpenhado") or "0").replace(".", "").replace(",", "."))
                    liq = float(str(row.get("valorLiquidado") or "0").replace(".", "").replace(",", "."))
                    pag = float(str(row.get("valorPago") or "0").replace(".", "").replace(",", "."))
                    func = row.get("funcao") or "Administração / Políticas Públicas"
                    subf = row.get("subfuncao") or "Geral"
                    all_emendas.append({
                        "ano": yr,
                        "codigo": row.get("codigoEmenda") or f"{yr}-S/N",
                        "tipo": row.get("tipoEmenda") or "Emenda Individual (RP6)",
                        "uf": (row.get("localidadeDoGasto") or "DF")[:2].upper(),
                        "municipio": row.get("localidadeDoGasto") or "Aplicação Nacional",
                        "funcao": func,
                        "subfuncao": subf,
                        "tematica": classify_theme(func, subf),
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
        return existing_data["emendas"], status_log
    return [], status_log


def run_cross_analysis(
    orcamento: list[dict[str, Any]],
    contratacoes: list[dict[str, Any]],
    emendas: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    achados: list[dict[str, Any]] = []

    for row in orcamento:
        emp = row.get("empenhado", 0.0)
        liq = row.get("liquidado", 0.0)
        dot_ini = row.get("dotacao_inicial", 0.0)
        dot_atu = row.get("dotacao_atualizada", 0.0)
        ano = row.get("ano", YEAR)
        if emp > 1_000_000 and (liq / emp) < 0.55:
            taxa = round((liq / emp) * 100, 1)
            achados.append({
                "id": f"CRUZ-ORC-{ano}-{row['esfera'][:3].upper()}-{row['uf']}-{len(achados)+1}",
                "ano": ano,
                "categoria": "Execução Orçamentária (SICONFI)",
                "tematica": row.get("tematica", "Administração & Gestão"),
                "severidade": "media",
                "esfera": row["esfera"],
                "uf": row["uf"],
                "municipio": row["municipio"],
                "titulo": f"[{ano}] Baixa liquidação ({taxa}%) em {row['acao']} ({row['orgao']})",
                "resumo_cidadao": (
                    f"Em {ano}, o órgão empenhou R$ {emp:,.2f}, mas liquidou apenas {taxa}% no período. "
                    f"Indica possível atraso de entrega física ou acúmulo de Restos a Pagar."
                ),
                "fontes_cruzadas": ["SICONFI / Tesouro Nacional (RREO Anexo 02)"],
                "indicador": f"Liquidado/Empenhado = {taxa}%",
            })
        if dot_ini > 0 and ((dot_atu - dot_ini) / dot_ini) > 0.35:
            var = round(((dot_atu - dot_ini) / dot_ini) * 100, 1)
            achados.append({
                "id": f"CRUZ-SUP-{ano}-{row['esfera'][:3].upper()}-{row['uf']}-{len(achados)+1}",
                "ano": ano,
                "categoria": "Alteração Orçamentária (LOA × Atualizada)",
                "tematica": row.get("tematica", "Administração & Gestão"),
                "severidade": "informativo",
                "esfera": row["esfera"],
                "uf": row["uf"],
                "municipio": row["municipio"],
                "titulo": f"[{ano}] Suplementação de +{var}% sobre a LOA inicial em {row['acao']}",
                "resumo_cidadao": (
                    f"A dotação cresceu {var}% frente à LOA inicial em {ano}, demandando acompanhamento da origem dos créditos."
                ),
                "fontes_cruzadas": ["SICONFI / Tesouro Nacional (RREO)"],
                "indicador": f"Variação LOA = +{var}%",
            })

    # Cruzamento por Instrumento (Contratos, Convênios, Diárias, Consultorias)
    inst_stats: dict[str, dict[str, float]] = defaultdict(lambda: {"val": 0.0, "qtd": 0})
    for c in contratacoes:
        inst = c.get("instrumento", "Contratos & Licitações")
        inst_stats[inst]["val"] += c.get("valor_contratado", 0.0)
        inst_stats[inst]["qtd"] += 1

    for inst in ["Consultorias", "Diárias", "Convênios"]:
        if inst_stats[inst]["qtd"] > 0:
            achados.append({
                "id": f"CRUZ-INST-{inst[:4].upper()}-{len(achados)+1}",
                "ano": YEAR,
                "categoria": f"Monitoramento de {inst}",
                "tematica": "Administração & Gestão",
                "severidade": "informativo" if inst != "Consultorias" else "media",
                "esfera": "Todas",
                "uf": "BR",
                "municipio": "Nacional",
                "titulo": f"{int(inst_stats[inst]['qtd'])} registros de {inst} somando R$ {inst_stats[inst]['val']:,.2f}",
                "resumo_cidadao": (
                    f"O painel monitora especificamente {inst} para garantir que gastos administrativos, "
                    f"terceirizações técnicas ou repasses voluntários tenham entregas verificáveis."
                ),
                "fontes_cruzadas": ["PNCP", "Portal da Transparência / Transferegov"],
                "indicador": f"{int(inst_stats[inst]['qtd'])} registros",
            })

    return achados[:30]


def generate_daily_report(
    orcamento: list[dict[str, Any]],
    contratacoes: list[dict[str, Any]],
    emendas: list[dict[str, Any]],
    achados: list[dict[str, Any]],
    sources_status: dict[str, str],
    balanco_entes: list[dict[str, Any]] | None = None,
    subfuncoes: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Gera o relatório executivo diário estruturado em 7 seções analíticas."""
    balanco_entes = balanco_entes or []
    subfuncoes = subfuncoes or []
    total_rec_real = sum(x.get("receita_realizada", 0.0) for x in balanco_entes)
    total_desp_paga = sum(x.get("despesa_paga", 0.0) for x in balanco_entes)
    total_dot = sum(x.get("dotacao_atualizada", 0.0) for x in orcamento)
    total_emp = sum(x.get("empenhado", 0.0) for x in orcamento)
    total_liq = sum(x.get("liquidado", 0.0) for x in orcamento)
    taxa_liq = round((total_liq / total_emp) * 100, 1) if total_emp else 0.0
    total_pncp = sum(x.get("valor_contratado", 0.0) for x in contratacoes)
    total_emendas = sum(x.get("empenhado", 0.0) for x in emendas)
    altas = sum(1 for a in achados if a.get("severidade") == "alta")
    medias = sum(1 for a in achados if a.get("severidade") == "media")
    temas_presentes = sorted({x.get("tematica", "Outros") for x in orcamento + contratacoes + emendas})

    md_lines = [
        f"# Relatório Executivo Diário de Transparência Orçamentária — {TODAY}",
        "",
        f"**Gerado automaticamente em:** {NOW_ISO} (Horário de Brasília)  ",
        "**Escopo:** Série Histórica 2020–2026 | Esferas Federal, Estadual e Municipal | Caráter Técnico e Apartidário",
        "",
        "## 1. Introdução",
        f"Este relatório executivo apresenta a síntese diária do **Observatório Orçamentário Cidadão** em {TODAY}. O documento consolida dados abertos da União, dos Estados/DF e dos Municípios desde **2020 até {YEAR}**, integrando execução orçamentária, contratações públicas, convênios, diárias, consultorias e emendas parlamentares, com foco estritamente técnico e voltado ao controle social.",
        "",
        "## 2. Contexto",
        "A fragmentação dos dados fiscais brasileiros entre diferentes portais (SICONFI, PNCP, Transferegov e dados parlamentares) dificulta a compreensão pela sociedade local de como o orçamento aprovado se transforma em entregas concretas. Ao cruzar séries históricas desde 2020 por território e por despesa temática (como Saúde, Educação, Meio Ambiente, Indígena, Mulher, Defesa, Transportes e Desenvolvimento Regional/Social), busca-se reduzir a assimetria de informação sem juízo político ou partidário.",
        "",
        "## 3. Dados (Série 2020–2026 e Recorte Atual)",
        f"- **Balanço Orçamentário dos Entes (SICONFI Anexo 01):** {len(balanco_entes)} balanços consolidados, com R$ {total_rec_real:,.2f} em receitas realizadas e R$ {total_desp_paga:,.2f} em despesas pagas.",
        f"- **Execução por Funções e Subfunções (SICONFI Anexo 02):** {len(orcamento)} registros de funções e {len(subfuncoes)} de subfunções; R$ {total_dot:,.2f} em dotação atualizada, R$ {total_emp:,.2f} empenhados e R$ {total_liq:,.2f} liquidados (taxa média de liquidação de **{taxa_liq}%**).",
        f"- **Contratações, Convênios, Diárias e Consultorias:** {len(contratacoes)} instrumentos monitorados, totalizando **R$ {total_pncp:,.2f}**.",
        f"- **Emendas Parlamentares:** {len(emendas)} registros monitorados na série 2020–{YEAR}, somando **R$ {total_emendas:,.2f}** empenhados.",
        f"- **Cobertura Temática:** {len(temas_presentes)} áreas temáticas classificadas ({', '.join(temas_presentes[:8])}...).",
        "",
        "## 4. Análise (Cruzamentos Multi-Fonte e Inconsistências)",
        f"Foram identificados **{len(achados)} apontamentos técnicos** ({altas} de prioridade alta e {medias} de atenção média):",
        "",
    ]

    for idx, ach in enumerate(achados[:6], start=1):
        md_lines.append(
            f"- **{idx}. [{ach['severidade'].upper()}] {ach['titulo']}** ({ach['esfera']} / {ach['uf']} — {ach['tematica']}): {ach['resumo_cidadao']} *Indicador:* `{ach['indicador']}`."
        )

    md_lines.extend([
        "",
        "## 5. Discussão",
        "Os cruzamentos evidenciam que o acompanhamento isolado da dotação orçamentária não é suficiente para avaliar a entrega de políticas públicas. Diferenças expressivas entre valores empenhados e liquidados sinalizam gargalos de execução ou acúmulo de Restos a Pagar, enquanto a concentração de contratações diretas ou consultorias em determinados órgãos exige verificação documental das justificativas técnicas no PNCP. A leitura temática (ex.: Saúde, Mulher, Indígena, Meio Ambiente) permite que conselhos locais e cidadãos acompanhem prioridades específicas ao longo do ciclo 2020–2026.",
        "",
        "## 6. Considerações Finais",
        "A transparência fiscal efetiva depende de continuidade temporal, padronização entre esferas e tradução acessível dos indicadores. Os dados aqui consolidados são indicativos técnicos automatizados e devem ser sempre confrontados com os processos administrativos originais nos portais oficiais.",
        "",
        "## 7. Proposições Práticas",
        "1. **Auditoria Cidadã de Restos a Pagar:** Priorizar o acompanhamento das ações com relação `Liquidado / Empenhado < 55%` junto aos conselhos municipais e estaduais.",
        "2. **Conferência de Instrumentos Específicos:** Consultar os links oficiais do PNCP e do Portal da Transparência para processos de dispensa, consultorias e convênios com baixa execução.",
        "3. **Monitoramento Temático Contínuo:** Utilizar os filtros de despesas temáticas e a série histórica 2020–2026 para comparar a evolução real dos recursos destinados a públicos e áreas estratégicas.",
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
        "title": f"Relatório Executivo Diário — {TODAY}",
        "highlights": {
            "total_orcamento_dotacao": round(total_dot, 2),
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


def audit_cross_sources(
    orcamento: list[dict[str, Any]],
    subfuncoes: list[dict[str, Any]],
    control_totals: dict[str, float],
) -> dict[str, Any]:
    """
    Auditoria cruzada automática:
    1) Consistência interna SICONFI (soma das 28 funções MOG vs. Total Exceto Intra-Orçamentárias).
    2) Consistência hierárquica SICONFI (soma das subfunções filhas vs. função pai).
    3) Comparação externa SICONFI × SIOP SPARQL (União) quando disponível.
    """
    internal_checks = []
    for key, ctrl_emp in sorted(control_totals.items()):
        esfera, uf, yr_str = key.split("_")
        yr = int(yr_str)
        soma_func = sum(
            r.get("empenhado", 0.0)
            for r in orcamento
            if r.get("esfera") == esfera and r.get("uf") == uf and r.get("ano") == yr
        )
        diff_pct = round(((soma_func - ctrl_emp) / ctrl_emp) * 100, 2) if ctrl_emp > 0 else 0.0
        internal_checks.append({
            "chave": key,
            "soma_funcoes_empenhado": round(soma_func, 2),
            "total_controle_siconfi": round(ctrl_emp, 2),
            "divergencia_pct": diff_pct,
            "status": "consistente" if abs(diff_pct) <= 1.0 else "atencao",
        })

    subfunc_sums: dict[tuple[str, str, int, str], float] = defaultdict(float)
    for sf in subfuncoes:
        k = (sf.get("esfera", ""), sf.get("uf", ""), int(sf.get("ano") or 0), sf.get("codigo_funcao", ""))
        subfunc_sums[k] += sf.get("empenhado", 0.0)

    subfunc_checks = []
    for func in orcamento:
        func_emp = func.get("empenhado", 0.0)
        if func_emp <= 0:
            continue
        k = (func.get("esfera", ""), func.get("uf", ""), int(func.get("ano") or 0), func.get("codigo_funcao", ""))
        if k not in subfunc_sums:
            continue
        soma_sub = subfunc_sums[k]
        diff_pct = round(((soma_sub - func_emp) / func_emp) * 100, 2)
        subfunc_checks.append({
            "chave": f"{k[0]}_{k[1]}_{k[2]}_F{k[3]}",
            "funcao": func.get("descricao_funcao", "NA"),
            "soma_subfuncoes_empenhado": round(soma_sub, 2),
            "funcao_empenhado": round(func_emp, 2),
            "divergencia_pct": diff_pct,
            "status": "consistente" if abs(diff_pct) <= 1.0 else "atencao",
        })
    subfunc_checks.sort(key=lambda x: abs(x["divergencia_pct"]), reverse=True)

    # Comparação externa com SIOP SPARQL (Orçamento Federal)
    siop_check: dict[str, Any] = {"fonte_externa": "SIOP SPARQL (Ministério do Planejamento e Orçamento)", "status": "indisponivel"}
    try:
        sparql_query = f"""
        PREFIX loa: <http://vocab.e.gov.br/2013/09/loa#>
        SELECT (SUM(?emp) AS ?totalEmp) (SUM(?liq) AS ?totalLiq)
        WHERE {{
          ?item a loa:ItemDespesa ;
                loa:temExercicio [ loa:identificador {YEAR - 1} ] ;
                loa:valorEmpenhado ?emp ;
                loa:valorLiquidado ?liq .
        }}
        """
        resp = requests.get(
            "https://www1.siop.planejamento.gov.br/sparql/",
            params={"query": sparql_query, "format": "application/sparql-results+json"},
            headers={"Accept": "application/sparql-results+json"},
            timeout=20,
        )
        if resp.status_code == 200:
            bindings = resp.json().get("results", {}).get("bindings", [])
            if bindings and bindings[0].get("totalEmp"):
                siop_emp = float(bindings[0]["totalEmp"]["value"])
                siconfi_emp = sum(
                    r.get("empenhado", 0.0)
                    for r in orcamento
                    if r.get("esfera") == "Federal" and r.get("ano") == YEAR - 1
                )
                diff = round(((siconfi_emp - siop_emp) / siop_emp) * 100, 2) if siop_emp > 0 else None
                siop_check = {
                    "fonte_externa": "SIOP SPARQL (MPO)",
                    "exercicio_comparado": YEAR - 1,
                    "siop_empenhado": round(siop_emp, 2),
                    "siconfi_empenhado": round(siconfi_emp, 2),
                    "diferenca_pct": diff,
                    "status": "ok",
                }
    except requests.RequestException:
        pass

    return {
        "auditado_em": NOW_ISO,
        "consistencia_interna_siconfi": internal_checks[:12],
        "consistencia_subfuncoes_siconfi": subfunc_checks[:24],
        "comparacao_externa_siop": siop_check,
    }


def main() -> None:
    dash_path = DATA_DIR / "dashboard_data.json"
    existing_data: dict[str, Any] | None = None
    if dash_path.exists():
        try:
            existing_data = json.loads(dash_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing_data = None

    balanco_entes, orcamento, subfuncoes, siconfi_status, control_totals = collect_siconfi_historical(existing_data)
    contratacoes, pncp_status = collect_pncp_and_instruments(existing_data)
    emendas, emendas_status = collect_emendas(existing_data)
    achados = run_cross_analysis(orcamento, contratacoes, emendas)
    auditoria = audit_cross_sources(orcamento, subfuncoes, control_totals)
    sources_status = {**siconfi_status, **pncp_status, **emendas_status}

    daily_report = generate_daily_report(
        orcamento, contratacoes, emendas, achados, sources_status,
        balanco_entes=balanco_entes, subfuncoes=subfuncoes,
    )

    payload = {
        "metadata": {
            "atualizado_em": NOW_ISO,
            "data_referencia": TODAY,
            "exercicio": YEAR,
            "serie_historica": "2020–" + str(YEAR),
            "escopo": "Federal, Estadual e Municipal (Brasil)",
            "enfoque": "Técnico e apartidário — Transparência, Participação e Accountability",
            "sources_status": sources_status,
            "auditoria_fontes": auditoria,
        },
        "ufs_capitais": UFS_CAPITAIS,
        "balanco_entes": balanco_entes,
        "orcamento": orcamento,
        "subfuncoes": subfuncoes,
        "contratacoes": contratacoes,
        "emendas": emendas,
        "cruzamentos": achados,
        "ultimo_relatorio": daily_report,
    }

    dash_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"Atualização 2020-{YEAR} concluída: {len(balanco_entes)} balanços, "
        f"{len(orcamento)} funções, {len(subfuncoes)} subfunções, "
        f"{len(contratacoes)} instrumentos, {len(emendas)} emendas, {len(achados)} achados."
    )


if __name__ == "__main__":
    main()
