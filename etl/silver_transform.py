"""Transformação Silver (Camada Bronze -> Silver Parquets) com DuckDB e Python.

Responsabilidades:
- Leitura segura de todos os CSVs do `dados.ufrn.br` (`;`, UTF-8, `multi_line=true` para ementas)
- Saneamento das anomalias reais (TRIM, aspas triplas, vírgula decimal, deduplicação,
  datas/anos corrompidos, filtros de situação em turmas e extensão, rateio em codocência)
- Construção de `dim_unidade` (árvore hierárquica Departamento -> Centro + flag `is_eaj`)
- Resolução auditável de entidades (`docente_id_bridge`, chave canônica `siape`)
- Integração dos caches Bronze de enriquecimento (SIGAA Público + Novo Lattes + OpenAlex + ORCID)
- Geração de `data/silver/*.parquet` para consumo pelo motor Gold (`etl/gold_scoring.py`)
"""

from __future__ import annotations

import csv
import json
import logging
import re
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd

from etl.config import (
    BRONZE_CACHE_DIR,
    BRONZE_UFRN_DIR,
    EAJ_SIAPES_PATH,
    JANELA_FIM,
    JANELA_INICIO,
    LATTES_PUBLIC_URL,
    MANIFEST_ENRICHMENT_PATH,
    SIGAA_DOCENTE_URL,
    SILVER_DIR,
)
from etl.utils import (
    clean_social_url,
    clean_str,
    extract_orcid,
    norm_name,
    parse_br_float,
    parse_int,
    read_json_cache,
)

logger = logging.getLogger(__name__)

_ISO_DATE_RE = re.compile(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})")
_BR_DATE_RE = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})")


def _parse_iso_date(raw: Any, min_year: int = 1950, max_year: int = 2030) -> date | None:
    """Converte datas UFRN ('2022/03/01 00:00:00', '2022-03-01', '01/03/2022') em date válido."""
    if raw is None or (isinstance(raw, float) and np.isnan(raw)):
        return None
    s = clean_str(str(raw))
    if not s:
        return None
    m = _ISO_DATE_RE.search(s)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if min_year <= y <= max_year:
            try:
                return date(y, mo, d)
            except ValueError:
                return None
    m_br = _BR_DATE_RE.search(s)
    if m_br:
        d, mo, y = int(m_br.group(1)), int(m_br.group(2)), int(m_br.group(3))
        if min_year <= y <= max_year:
            try:
                return date(y, mo, d)
            except ValueError:
                return None
    return None


def _merge_interval_days(intervals: list[tuple[date, date]]) -> float:
    """Soma dias únicos de intervalos fechados [inicio, fim] possivelmente sobrepostos."""
    if not intervals:
        return 0.0
    sorted_iv = sorted(intervals, key=lambda x: (x[0], x[1]))
    merged: list[tuple[date, date]] = [sorted_iv[0]]
    for start, end in sorted_iv[1:]:
        prev_s, prev_e = merged[-1]
        if start <= prev_e:
            merged[-1] = (prev_s, max(prev_e, end))
        else:
            merged.append((start, end))
    return float(sum((e - s).days + 1 for s, e in merged))


def _duck_read_csv(con: duckdb.DuckDBPyConnection, path_glob: str, multi_line: bool = False) -> pd.DataFrame:
    """Lê CSV(s) UFRN via DuckDB como VARCHAR, com fallback RFC-4180 em Python se o sniffer falhar."""
    extra = ", parallel=false" if multi_line else ""
    sql = f"""
        SELECT * FROM read_csv(
            '{path_glob}',
            delim=';',
            quote='"',
            header=true,
            all_varchar=true,
            strict_mode=false,
            ignore_errors=true{extra}
        )
    """
    df = con.execute(sql).df()
    if len(df.columns) > 0 and str(df.columns[0]).startswith("column0"):
        # Fallback RFC-4180 seguro para CSVs com quebras/aspas irregulares (ex.: atividades-de-extensao)
        csv.field_size_limit(min(sys.maxsize, 10**7))
        rows: list[dict[str, Any]] = []
        for p in sorted(Path().glob(path_glob)) if "*" in path_glob else [Path(path_glob)]:
            with p.open("r", encoding="utf-8-sig", errors="replace", newline="") as fh:
                reader = csv.DictReader(fh, delimiter=";")
                for row in reader:
                    row.pop(None, None)
                    rows.append(row)
        return pd.DataFrame(rows)
    return df


def _is_eaj_text(text: str | None) -> bool:
    nt = norm_name(text)
    if not nt:
        return False
    if "ESCOLA AGRICOLA DE JUNDIAI" in nt:
        return True
    tokens = re.split(r"[^A-Z0-9]+", nt)
    return "EAJ" in tokens


def _build_dim_unidade(
    con: duckdb.DuckDBPyConnection,
    bronze_ufrn_dir: Path,
    eaj_payload: dict[str, Any],
) -> tuple[pd.DataFrame, dict[int, int | None], set[int]]:
    """Constrói dim_unidade resolvendo árvore hierárquica -> id_centro e is_eaj."""
    df_u = _duck_read_csv(con, str(bronze_ufrn_dir / "unidades" / "unidades.csv"))
    df_ua = _duck_read_csv(con, str(bronze_ufrn_dir / "unidades-academicas" / "unidades-academicas.csv"))

    eaj_unit_ids = {int(x) for x in eaj_payload.get("eaj_unit_ids", []) if str(x).isdigit()}
    eaj_root_ids = {int(x) for x in eaj_payload.get("eaj_root_unit_ids", []) if str(x).isdigit()}

    # Mapeia unidades acadêmicas (Centros e Unidades Especializadas)
    acad_types: dict[int, str] = {}
    acad_siglas: dict[int, str] = {}
    for _, row in df_ua.iterrows():
        uid = parse_int(row.get("id_unidade"))
        if uid is None:
            continue
        t_raw = norm_name(row.get("tipo_academica"))
        if "ESPECIALIZADA" in t_raw:
            acad_types[uid] = "UNIDADE_ESPECIALIZADA"
        elif "CENTRO" in t_raw:
            acad_types[uid] = "CENTRO"
        else:
            acad_types[uid] = "CENTRO"
        sig = clean_str(row.get("sigla")) or clean_str(row.get("sigla_academica"))
        if sig:
            acad_siglas[uid] = sig

    # Identifica a unidade EAJ raiz principal (para centro EAJ canônico)
    eaj_main_centro: int | None = None
    for uid in acad_types:
        if uid in eaj_unit_ids or uid in eaj_root_ids:
            eaj_main_centro = uid
            break

    # Primeiro passo: dicionário de pais e hierarquias
    unit_rows: dict[int, dict[str, Any]] = {}
    for _, row in df_u.iterrows():
        uid = parse_int(row.get("id_unidade"))
        if uid is None:
            continue
        nome = clean_str(row.get("nome_unidade"))
        sigla = acad_siglas.get(uid) or clean_str(row.get("sigla")) or None
        pai = parse_int(row.get("id_unidade_responsavel"))
        gestora = parse_int(row.get("id_unidade_gestora"))
        hier = clean_str(row.get("hierarquia"))
        data_ext = clean_str(row.get("data_extincao"))
        tipo_org = norm_name(row.get("tipo_unidade_organizacional"))
        classif = clean_str(row.get("classificacao_unidade")) or None

        is_centro = 1 if uid in acad_types else 0
        if uid in acad_types:
            tipo_acad = acad_types[uid]
        elif "DEPARTAMENTO" in norm_name(nome) or "DEPARTAMENTO" in tipo_org:
            tipo_acad = "DEPARTAMENTO"
        else:
            tipo_acad = "OUTRO"

        unit_rows[uid] = {
            "id_unidade": uid,
            "codigo": clean_str(row.get("codigo")) or None,
            "nome_unidade": nome or f"Unidade {uid}",
            "sigla": sigla,
            "municipio": clean_str(row.get("municipio")) or None,
            "id_unidade_pai": pai if pai != uid else None,
            "_gestora": gestora,
            "tipo_academica": tipo_acad,
            "classificacao_unidade": classif,
            "area_atuacao": clean_str(row.get("area_atuacao_unidade")) or None,
            "hierarquia_path": hier or None,
            "is_centro": is_centro,
            "is_eaj": 1 if (uid in eaj_unit_ids or _is_eaj_text(nome) or _is_eaj_text(sigla)) else 0,
            "ativa": 0 if data_ext else 1,
        }

    # Garante presença de todas as unidades-academicas mesmo se ausentes em unidades.csv
    for _, row in df_ua.iterrows():
        uid = parse_int(row.get("id_unidade"))
        if uid is None or uid in unit_rows:
            continue
        nome = clean_str(row.get("nome"))
        sigla = clean_str(row.get("sigla")) or clean_str(row.get("sigla_academica")) or None
        unit_rows[uid] = {
            "id_unidade": uid,
            "codigo": None,
            "nome_unidade": nome or f"Unidade {uid}",
            "sigla": sigla,
            "municipio": None,
            "id_unidade_pai": parse_int(row.get("id_unidade_responsavel")),
            "_gestora": parse_int(row.get("id_unidade_gestora")),
            "tipo_academica": acad_types.get(uid, "CENTRO"),
            "classificacao_unidade": None,
            "area_atuacao": None,
            "hierarquia_path": None,
            "is_centro": 1,
            "is_eaj": 1 if (uid in eaj_unit_ids or _is_eaj_text(nome) or _is_eaj_text(sigla)) else 0,
            "ativa": 1,
        }

    # Recupera departamentos ausentes em unidades.csv usando docentes.csv + pesquisadores.csv + hierarquia de filhas
    center_ids_pre = {uid for uid, r in unit_rows.items() if r["is_centro"] == 1}
    child_inferred_centro: dict[int, int] = {}
    for _, row in df_u.iterrows():
        hier = clean_str(row.get("hierarquia"))
        parts = [int(p) for p in hier.split(".") if p.isdigit()]
        # Se um nó tem ancestral centro na hierarquia, todos os nós após esse centro pertencem a ele
        found_c: int | None = None
        for p in parts:
            if p in center_ids_pre:
                found_c = p
            elif found_c is not None and p not in child_inferred_centro:
                child_inferred_centro[p] = found_c

    pesq_unit_centro: dict[int, int] = {}
    df_pesq_pre = _duck_read_csv(con, str(bronze_ufrn_dir / "pesquisadores" / "pesquisadores.csv"))
    for _, row in df_pesq_pre.iterrows():
        u_p = parse_int(row.get("id_unidade"))
        c_p = parse_int(row.get("id_centro"))
        if u_p is not None and c_p is not None and c_p in center_ids_pre:
            pesq_unit_centro[u_p] = c_p

    df_doc_pre = _duck_read_csv(con, str(bronze_ufrn_dir / "docentes" / "docentes.csv"))
    for _, row in df_doc_pre.iterrows():
        uid = parse_int(row.get("id_unidade_lotacao"))
        if uid is None or uid in unit_rows:
            continue
        lot_nome = clean_str(row.get("lotacao")) or f"Unidade {uid}"
        inferred_c = pesq_unit_centro.get(uid) or child_inferred_centro.get(uid)
        is_eaj_u = 1 if (uid in eaj_unit_ids or _is_eaj_text(lot_nome) or (inferred_c == eaj_main_centro and eaj_main_centro is not None)) else 0
        unit_rows[uid] = {
            "id_unidade": uid,
            "codigo": None,
            "nome_unidade": lot_nome,
            "sigla": None,
            "municipio": None,
            "id_unidade_pai": inferred_c,
            "_gestora": inferred_c,
            "tipo_academica": "DEPARTAMENTO" if "DEPARTAMENTO" in norm_name(lot_nome) else "OUTRO",
            "classificacao_unidade": None,
            "area_atuacao": None,
            "hierarquia_path": None,
            "is_centro": 0,
            "is_eaj": is_eaj_u,
            "ativa": 1,
        }

    valid_ids = set(unit_rows.keys())
    center_ids = {uid for uid, r in unit_rows.items() if r["is_centro"] == 1}

    # Resolve id_centro percorrendo hierarquia (da folha para a raiz) e cadeia de pais
    unit_to_centro: dict[int, int | None] = {}
    for uid, r in unit_rows.items():
        if r["id_unidade_pai"] not in valid_ids:
            r["id_unidade_pai"] = None

        centro_found: int | None = None
        if uid in center_ids:
            centro_found = uid
        else:
            # 1. Tenta via path hierarquia (do mais específico para o mais geral)
            hier = r.get("hierarquia_path") or ""
            parts = [int(p) for p in hier.split(".") if p.isdigit()]
            for anc in reversed(parts):
                if anc in center_ids:
                    centro_found = anc
                    break
            # 2. Tenta subir por id_unidade_pai / _gestora
            if centro_found is None:
                curr = r["id_unidade_pai"]
                visited = {uid}
                while curr is not None and curr not in visited:
                    if curr in center_ids:
                        centro_found = curr
                        break
                    visited.add(curr)
                    curr = unit_rows[curr]["id_unidade_pai"] if curr in unit_rows else None
            if centro_found is None and r.get("_gestora") in center_ids:
                centro_found = r["_gestora"]
            if centro_found is None and r["is_eaj"] == 1 and eaj_main_centro is not None:
                centro_found = eaj_main_centro

        r["id_centro"] = centro_found
        if centro_found is not None and unit_rows.get(centro_found, {}).get("is_eaj") == 1:
            r["is_eaj"] = 1
        unit_to_centro[uid] = centro_found

    df_dim_uni = pd.DataFrame(
        [
            {k: v for k, v in r.items() if not k.startswith("_")}
            for r in unit_rows.values()
        ]
    ).sort_values("id_unidade").reset_index(drop=True)

    eaj_all_unit_ids = set(df_dim_uni.loc[df_dim_uni["is_eaj"] == 1, "id_unidade"].astype(int).tolist())
    logger.info(
        "dim_unidade construída: %d unidades (%d centros/unidades acadêmicas, %d unidades EAJ)",
        len(df_dim_uni),
        int(df_dim_uni["is_centro"].sum()),
        len(eaj_all_unit_ids),
    )
    return df_dim_uni, unit_to_centro, eaj_all_unit_ids


def _parse_lattes_painel(painel: dict[str, Any] | None) -> dict[str, Any]:
    """Extrai métricas estruturadas e séries anuais do `/indicadores/painel` (2022–2025)."""
    res: dict[str, Any] = {
        "artigos_periodicos": 0,
        "artigos_jcr": 0,
        "livros": 0,
        "capitulos": 0,
        "anais_completos": 0,
        "prod_tecnica": 0,
        "patentes": 0,
        "prod_cultural": 0,
        "orient_mest": 0,
        "orient_dout": 0,
        "orient_posdoc": 0,
        "h_scopus": 0,
        "h_wos": 0,
        "by_year": {
            y: {"biblio": 0, "tecnica": 0, "cultural": 0, "patentes": 0, "orientacoes": 0}
            for y in range(JANELA_INICIO, JANELA_FIM + 1)
        },
        "top_jcr_journals": [],
    }
    if not isinstance(painel, dict):
        return res

    cit = painel.get("citacoes") or {}
    if isinstance(cit, dict):
        wos = cit.get("webOfScience") or {}
        sco = cit.get("scopus") or {}
        res["h_wos"] = int(wos.get("indiceH") or 0) if isinstance(wos, dict) else 0
        res["h_scopus"] = int(sco.get("indiceH") or 0) if isinstance(sco, dict) else 0

    prod = painel.get("producao") or {}
    if not isinstance(prod, dict):
        return res

    def _sum_janela(valores: dict[str, Any] | None) -> tuple[int, dict[int, int]]:
        total = 0
        per_y: dict[int, int] = {}
        if not isinstance(valores, dict):
            return 0, per_y
        for yr_str, cnt in valores.items():
            yr = parse_int(yr_str)
            c = parse_int(cnt) or 0
            if yr is not None and JANELA_INICIO <= yr <= JANELA_FIM and c > 0:
                total += c
                per_y[yr] = per_y.get(yr, 0) + c
        return total, per_y

    # Bibliográfica
    for item in prod.get("bibliografica") or []:
        if not isinstance(item, dict):
            continue
        name_n = norm_name(item.get("name"))
        tot, py = _sum_janela(item.get("valores"))
        for y, c in py.items():
            res["by_year"][y]["biblio"] += c
        if "ARTIGOS COMPLETOS" in name_n:
            res["artigos_periodicos"] += tot
        elif name_n == "LIVROS":
            res["livros"] += tot
        elif "CAPITULO" in name_n:
            res["capitulos"] += tot
        elif "TRABALHOS PUBLICADOS EM ANAIS" in name_n:
            res["anais_completos"] += tot

    # Técnica
    for item in prod.get("tecnica") or []:
        if not isinstance(item, dict):
            continue
        tot, py = _sum_janela(item.get("valores"))
        res["prod_tecnica"] += tot
        for y, c in py.items():
            res["by_year"][y]["tecnica"] += c

    # Patentes / Cultivares
    for item in prod.get("patentes") or []:
        if not isinstance(item, dict):
            continue
        tot, py = _sum_janela(item.get("valores"))
        res["patentes"] += tot
        for y, c in py.items():
            res["by_year"][y]["patentes"] += c

    # Cultural / Artística
    for item in prod.get("cultural") or []:
        if not isinstance(item, dict):
            continue
        tot, py = _sum_janela(item.get("valores"))
        res["prod_cultural"] += tot
        for y, c in py.items():
            res["by_year"][y]["cultural"] += c

    # Orientações
    for item in prod.get("orientacoes") or []:
        if not isinstance(item, dict):
            continue
        name_n = norm_name(item.get("name"))
        tot, py = _sum_janela(item.get("valores"))
        for y, c in py.items():
            res["by_year"][y]["orientacoes"] += c
        if "MESTRADO" in name_n:
            res["orient_mest"] += tot
        elif "POS-DOUTORADO" in name_n or "POS DOUTORADO" in name_n:
            res["orient_posdoc"] += tot
        elif "DOUTORADO" in name_n:
            res["orient_dout"] += tot

    # Artigos por periódico com JCR
    jcr_list = []
    for art in prod.get("artigosPorPeriodico") or []:
        if not isinstance(art, dict):
            continue
        jcr = parse_br_float(art.get("jcr"))
        tot = parse_int(art.get("total")) or 0
        if jcr is not None and jcr > 0 and tot > 0:
            res["artigos_jcr"] += tot
            jcr_list.append(
                {
                    "titulo": clean_str(art.get("titulo")),
                    "issn": clean_str(art.get("issn")),
                    "jcr": jcr,
                    "ano_jcr": parse_int(art.get("anoJcr")),
                    "total": tot,
                }
            )
    jcr_list.sort(key=lambda x: (x["jcr"], x["total"]), reverse=True)
    res["top_jcr_journals"] = jcr_list[:6]
    return res


def run_silver_transform(
    bronze_ufrn_dir: Path = BRONZE_UFRN_DIR,
    bronze_cache_dir: Path = BRONZE_CACHE_DIR,
    silver_dir: Path = SILVER_DIR,
) -> dict[str, int]:
    """Executa todas as transformações Bronze -> Silver e grava Parquets em `data/silver/`."""
    silver_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(":memory:")

    eaj_payload = read_json_cache(EAJ_SIAPES_PATH) or {}
    eaj_siapes_set = {str(s).strip() for s in eaj_payload.get("siapes", [])}
    enrichment_manifest = read_json_cache(MANIFEST_ENRICHMENT_PATH) or {}
    enrich_scope_global = str(enrichment_manifest.get("enrich_scope") or "none")
    enrichment_index = read_json_cache(bronze_cache_dir / "enrichment_index.json") or {}

    # ------------------------------------------------------------------
    # 1. dim_unidade
    # ------------------------------------------------------------------
    df_uni, unit_to_centro, eaj_unit_ids = _build_dim_unidade(con, bronze_ufrn_dir, eaj_payload)
    valid_unit_ids = set(df_uni["id_unidade"].astype(int).tolist())
    unit_name_to_id = {
        norm_name(r["nome_unidade"]): int(r["id_unidade"])
        for _, r in df_uni.iterrows()
        if norm_name(r["nome_unidade"])
    }

    # ------------------------------------------------------------------
    # 2. dim_docente_base + enriquecimento Bronze (SIGAA/Lattes/OpenAlex/ORCID)
    # ------------------------------------------------------------------
    df_doc_raw = _duck_read_csv(con, str(bronze_ufrn_dir / "docentes" / "docentes.csv"))
    bridge_records: dict[tuple[str, str], tuple[str, str, float]] = {}

    def _add_bridge(source_system: str, external_id: str | None, siape: str, method: str, conf: float) -> None:
        if not external_id or not siape:
            return
        key = (source_system, str(external_id).strip())
        prev = bridge_records.get(key)
        if prev is None or conf > prev[2]:
            bridge_records[key] = (siape, method, conf)

    doc_rows: list[dict[str, Any]] = []
    # Estruturas auxiliares para enriquecimento (Lattes / OpenAlex)
    doc_enrich_metrics: dict[str, dict[str, Any]] = {}
    prod_anual_acc: dict[tuple[str, int], dict[str, float]] = defaultdict(
        lambda: {
            "ch_ensino": 0.0,
            "orientacoes_grad": 0,
            "orientacoes_pos": 0,
            "projetos_ensino": 0,
            "bolsistas_ic": 0,
            "obras_openalex": 0,
            "citacoes_openalex": 0,
            "lattes_biblio": 0,
            "lattes_tecnica": 0,
            "lattes_cultural": 0,
            "lattes_patentes": 0,
            "lattes_orientacoes": 0,
            "acoes_extensao": 0,
            "publico_externo_extensao": 0,
            "meses_funcao_gestao": 0.0,
        }
    )
    evidencias: list[dict[str, Any]] = []

    seen_lattes_ids: set[str] = set()
    for _, row in df_doc_raw.iterrows():
        siape = clean_str(row.get("siape"))
        if not siape:
            continue
        nome = clean_str(row.get("nome"))
        nn = norm_name(nome)
        uid_lot = parse_int(row.get("id_unidade_lotacao"))
        if uid_lot is not None and uid_lot not in valid_unit_ids:
            uid_lot = None
        lotacao = clean_str(row.get("lotacao")) or None
        id_centro = unit_to_centro.get(uid_lot) if uid_lot is not None else None
        is_eaj = 1 if (siape in eaj_siapes_set or (uid_lot in eaj_unit_ids if uid_lot else False) or _is_eaj_text(lotacao)) else 0
        adm_dt = _parse_iso_date(row.get("admissao"))

        # Integra cache de enriquecimento se existir para este SIAPE
        e_idx = enrichment_index.get(siape)
        doc_scope = enrich_scope_global if e_idx is not None else "none"

        id_lattes: str | None = None
        lattes_dt: str | None = None
        in_dgp = 0
        resumo_cv: str | None = None
        orcid: str | None = None
        oa_author_id: str | None = None
        lattes_url: str | None = None
        portal_sigaa_url = f"{SIGAA_DOCENTE_URL}?siape={siape}"
        scholar_url: str | None = None
        wos_id: str | None = None
        github_url: str | None = None
        redes_list: list[dict[str, str]] = []
        ext_conf: float | None = None
        has_lattes = 0
        has_openalex = 0

        em: dict[str, Any] = {
            "pesq_obras_openalex": 0,
            "pesq_citacoes_openalex": 0,
            "pesq_pct_open_access": 0.0,
            "lattes_artigos_periodicos": 0,
            "lattes_artigos_jcr": 0,
            "lattes_livros": 0,
            "lattes_capitulos": 0,
            "lattes_anais_completos": 0,
            "lattes_prod_tecnica": 0,
            "lattes_patentes": 0,
            "lattes_prod_cultural": 0,
            "lattes_orient_mest": 0,
            "lattes_orient_dout": 0,
            "lattes_orient_posdoc": 0,
            "lattes_h_scopus": 0,
            "lattes_h_wos": 0,
            "lattes_citacoes_scholar": 0,
            "lattes_has_public_links": 0,
        }

        if isinstance(e_idx, dict):
            raw_lid = e_idx.get("id_lattes")
            if raw_lid and str(raw_lid) not in seen_lattes_ids:
                cand_lid = str(raw_lid)
                lat_pre = read_json_cache(bronze_cache_dir / "lattes" / f"{cand_lid}.json")
                # Valida compatibilidade de nome caso algum docente tenha colado link Lattes de colega no SIGAA
                name_ok = True
                if isinstance(lat_pre, dict) and lat_pre.get("nome_completo"):
                    doc_tokens = set(nn.split())
                    lat_tokens = set(norm_name(lat_pre.get("nome_completo")).split())
                    if doc_tokens and lat_tokens and len(doc_tokens & lat_tokens) == 0:
                        name_ok = False
                if name_ok:
                    id_lattes = cand_lid
                    seen_lattes_ids.add(id_lattes)
                    lattes_url = f"{LATTES_PUBLIC_URL}/{id_lattes}"
                    _add_bridge("lattes", id_lattes, siape, str(e_idx.get("lattes_match_method") or "sigaa_portal"), 1.0)

            orcid = extract_orcid(e_idx.get("orcid"))
            if orcid:
                _add_bridge("orcid", orcid, siape, "lattes_ou_openalex", 1.0)

            # Lê cache Lattes completo
            if id_lattes:
                lat_cache = read_json_cache(bronze_cache_dir / "lattes" / f"{id_lattes}.json")
                if isinstance(lat_cache, dict) and lat_cache.get("http_status") == 200:
                    has_lattes = 1
                    lattes_dt = lat_cache.get("data_atualizacao")
                    in_dgp = 1 if lat_cache.get("in_dgp") else 0
                    resumo_cv = clean_str(lat_cache.get("resumo_cv")) or None
                    scholar_url = lat_cache.get("google_scholar_url")
                    wos_id = lat_cache.get("wos_researcher_id")
                    if isinstance(lat_cache.get("google_scholar_citacoes"), int):
                        em["lattes_citacoes_scholar"] = int(lat_cache["google_scholar_citacoes"])
                    for rs in lat_cache.get("redes_sociais") or []:
                        if isinstance(rs, dict) and rs.get("url"):
                            redes_list.append({"nome": rs.get("nome") or "Link", "url": rs["url"]})
                            if "github.com" in rs["url"].lower() and not github_url:
                                github_url = rs["url"]

                    p_parsed = _parse_lattes_painel(lat_cache.get("painel"))
                    em["lattes_artigos_periodicos"] = p_parsed["artigos_periodicos"]
                    em["lattes_artigos_jcr"] = p_parsed["artigos_jcr"]
                    em["lattes_livros"] = p_parsed["livros"]
                    em["lattes_capitulos"] = p_parsed["capitulos"]
                    em["lattes_anais_completos"] = p_parsed["anais_completos"]
                    em["lattes_prod_tecnica"] = p_parsed["prod_tecnica"]
                    em["lattes_patentes"] = p_parsed["patentes"]
                    em["lattes_prod_cultural"] = p_parsed["prod_cultural"]
                    em["lattes_orient_mest"] = p_parsed["orient_mest"]
                    em["lattes_orient_dout"] = p_parsed["orient_dout"]
                    em["lattes_orient_posdoc"] = p_parsed["orient_posdoc"]
                    em["lattes_h_scopus"] = p_parsed["h_scopus"]
                    em["lattes_h_wos"] = p_parsed["h_wos"]

                    for yr, vals in p_parsed["by_year"].items():
                        pa = prod_anual_acc[(siape, yr)]
                        pa["lattes_biblio"] += vals["biblio"]
                        pa["lattes_tecnica"] += vals["tecnica"]
                        pa["lattes_cultural"] += vals["cultural"]
                        pa["lattes_patentes"] += vals["patentes"]
                        pa["lattes_orientacoes"] += vals["orientacoes"]

                    for jitem in p_parsed["top_jcr_journals"]:
                        evidencias.append(
                            {
                                "siape": siape,
                                "pilar": "PESQUISA",
                                "subtipo": "ARTIGO_JCR",
                                "titulo": f"{jitem['titulo']} (ISSN {jitem['issn']})" if jitem["issn"] else jitem["titulo"],
                                "ano_inicio": jitem.get("ano_jcr") or JANELA_FIM,
                                "ano_fim": JANELA_FIM,
                                "situacao": "JCR",
                                "metrica_chave": f"JCR {jitem['jcr']:.2f} · {jitem['total']} artigo(s) em 2022–2025",
                                "url_externa": lattes_url,
                            }
                        )

            # Lê cache OpenAlex
            oa_cache = read_json_cache(bronze_cache_dir / "openalex" / f"{siape}.json")
            if isinstance(oa_cache, dict) and oa_cache.get("matched") and float(oa_cache.get("match_confidence") or 0.0) >= 0.90:
                has_openalex = 1
                oa_author_id = oa_cache.get("openalex_author_id")
                ext_conf = float(oa_cache.get("match_confidence") or 0.90)
                if not orcid:
                    orcid = extract_orcid(oa_cache.get("orcid"))
                _add_bridge(
                    "openalex",
                    oa_author_id,
                    siape,
                    str(oa_cache.get("match_method") or "openalex_ror"),
                    ext_conf,
                )
                jan = oa_cache.get("janela") or {}
                em["pesq_obras_openalex"] = int(jan.get("obras_janela") or 0)
                em["pesq_citacoes_openalex"] = int(jan.get("citacoes_janela") or 0)
                em["pesq_pct_open_access"] = float(jan.get("taxa_oa_janela") or 0.0)
                for yr_str, yv in (jan.get("por_ano") or {}).items():
                    yr_i = parse_int(yr_str)
                    if yr_i is not None and JANELA_INICIO <= yr_i <= JANELA_FIM:
                        pa = prod_anual_acc[(siape, yr_i)]
                        pa["obras_openalex"] += int(yv.get("obras") or 0)
                        pa["citacoes_openalex"] += int(yv.get("citacoes") or 0)
                for witem in (jan.get("top_works") or [])[:6]:
                    title = clean_str(witem.get("title"))
                    if not title:
                        continue
                    cits = int(witem.get("cited_by_count") or 0)
                    oa_flag = "Acesso Aberto" if witem.get("is_oa") else "Acesso Restrito"
                    evidencias.append(
                        {
                            "siape": siape,
                            "pilar": "PESQUISA",
                            "subtipo": "OBRA_OPENALEX",
                            "titulo": title[:300],
                            "ano_inicio": parse_int(witem.get("publication_year")),
                            "ano_fim": parse_int(witem.get("publication_year")),
                            "situacao": oa_flag,
                            "metrica_chave": f"{cits} citações · {oa_flag}",
                            "url_externa": witem.get("doi") or witem.get("id"),
                        }
                    )

            # Lê cache ORCID researcher-urls
            orc_cache = read_json_cache(bronze_cache_dir / "orcid" / f"{siape}.json")
            if isinstance(orc_cache, dict):
                r_urls = orc_cache.get("researcher_urls") or []
                if r_urls:
                    em["lattes_has_public_links"] = 1
                seen_u = {x["url"] for x in redes_list}
                for ru in r_urls:
                    u_clean = clean_social_url(ru.get("url"))
                    if not u_clean or u_clean in seen_u:
                        continue
                    if "github.com" in u_clean.lower() and not github_url:
                        github_url = u_clean
                    redes_list.append({"nome": ru.get("name") or "ORCID Link", "url": u_clean})
                    seen_u.add(u_clean)

        if has_lattes and has_openalex:
            fonte_prod = "LATTES_E_OPENALEX"
        elif has_lattes:
            fonte_prod = "LATTES_ONLY"
        elif has_openalex:
            fonte_prod = "OPENALEX_ONLY"
        else:
            fonte_prod = "SIGAA_ONLY"

        if ext_conf is None and has_lattes:
            ext_conf = 1.0

        doc_enrich_metrics[siape] = em
        doc_rows.append(
            {
                "siape": siape,
                "nome": nome,
                "nome_normalizado": nn,
                "sexo": clean_str(row.get("sexo")) or None,
                "formacao": clean_str(row.get("formacao")) or None,
                "tipo_jornada_trabalho": clean_str(row.get("tipo_jornada_trabalho")) or None,
                "vinculo": clean_str(row.get("vinculo")) or None,
                "categoria": clean_str(row.get("categoria")) or None,
                "classe_funcional": clean_str(row.get("classe_funcional")) or None,
                "id_unidade_lotacao": uid_lot,
                "lotacao": lotacao,
                "id_centro": id_centro,
                "is_eaj": is_eaj,
                "admissao": adm_dt.isoformat() if adm_dt else None,
                "enrichment_scope": doc_scope,
                "id_lattes": id_lattes,
                "lattes_data_atualizacao": lattes_dt,
                "in_dgp": in_dgp,
                "resumo_cv": resumo_cv,
                "openalex_author_id": oa_author_id,
                "orcid": orcid,
                "lattes_url": lattes_url,
                "portal_sigaa_url": portal_sigaa_url,
                "google_scholar_url": scholar_url,
                "wos_researcher_id": wos_id,
                "github_url": github_url,
                "redes_sociais_json": json.dumps(redes_list, ensure_ascii=False) if redes_list else None,
                "external_match_confidence": ext_conf,
                "has_lattes": has_lattes,
                "has_openalex": has_openalex,
                "fonte_producao": fonte_prod,
            }
        )

    df_doc_base = pd.DataFrame(doc_rows).drop_duplicates(subset=["siape"]).reset_index(drop=True)
    valid_siapes = set(df_doc_base["siape"].tolist())

    # Mapas de resolução de nomes (tratamento explícito dos 5 homônimos em docentes)
    name_to_docs: dict[str, list[tuple[str, int | None, int | None]]] = defaultdict(list)
    siape_to_norm_name: dict[str, str] = {}
    for row in df_doc_base.itertuples(index=False):
        name_to_docs[row.nome_normalizado].append((row.siape, row.id_unidade_lotacao, row.id_centro))
        siape_to_norm_name[row.siape] = row.nome_normalizado

    def resolve_by_name(
        name_raw: Any, unit_id: int | None = None, centro_id: int | None = None
    ) -> tuple[str | None, str | None, float]:
        nn = norm_name(str(name_raw) if name_raw is not None else "")
        if not nn or nn not in name_to_docs:
            return None, None, 0.0
        cands = name_to_docs[nn]
        if len(cands) == 1:
            return cands[0][0], "nome_unico", 0.90
        if unit_id is not None:
            by_u = [c for c in cands if c[1] == unit_id]
            if len(by_u) == 1:
                return by_u[0][0], "nome_unidade", 0.95
        if centro_id is not None:
            by_c = [c for c in cands if c[2] == centro_id]
            if len(by_c) == 1:
                return by_c[0][0], "nome_unidade", 0.90
        return None, None, 0.0

    # ------------------------------------------------------------------
    # 3. dim_componente (3 CSVs com multi_line=true para ementas)
    # ------------------------------------------------------------------
    df_comp_raw = _duck_read_csv(
        con,
        str(bronze_ufrn_dir / "componentes-curriculares" / "*.csv"),
        multi_line=True,
    )
    comp_rows: dict[int, dict[str, Any]] = {}
    for _, row in df_comp_raw.iterrows():
        cid = parse_int(row.get("id_componente"))
        if cid is None:
            continue
        codigo = clean_str(row.get("codigo"))
        nome = clean_str(row.get("nome"))
        if not codigo and not nome:
            continue
        u_resp_nome = clean_str(row.get("unidade_responsavel")) or None
        u_resp_id = unit_name_to_id.get(norm_name(u_resp_nome)) if u_resp_nome else None
        comp_rows[cid] = {
            "id_componente": cid,
            "codigo": codigo or f"COMP{cid}",
            "nome": nome or codigo,
            "tipo_componente": clean_str(row.get("tipo_componente")) or None,
            "nivel": clean_str(row.get("nivel")) or None,
            "modalidade": clean_str(row.get("modalidade")) or None,
            "ch_total": parse_br_float(row.get("ch_total")),
            "ch_dedicada_docente": parse_br_float(row.get("ch_dedicada_docente")),
            "id_unidade_responsavel": u_resp_id if u_resp_id in valid_unit_ids else None,
            "unidade_responsavel_nome": u_resp_nome,
        }
    df_dim_comp = pd.DataFrame(comp_rows.values()).sort_values("id_componente").reset_index(drop=True)
    valid_comp_ids = set(df_dim_comp["id_componente"].astype(int).tolist())
    logger.info("dim_componente construída: %d componentes", len(df_dim_comp))

    # ------------------------------------------------------------------
    # 4. matriculas-componentes (agregação direta em DuckDB por id_turma)
    # ------------------------------------------------------------------
    mat_glob = str(bronze_ufrn_dir / "matriculas-componentes" / "*.csv")
    df_mat_agg = con.execute(
        f"""
        SELECT
            TRY_CAST(TRIM(REPLACE(id_turma, '"', '')) AS BIGINT) AS id_turma,
            COUNT(DISTINCT TRIM(REPLACE(discente, '"', ''))) AS qtd_matriculados
        FROM read_csv('{mat_glob}', delim=';', header=true, all_varchar=true, strict_mode=false, ignore_errors=true)
        WHERE id_turma IS NOT NULL AND discente IS NOT NULL
        GROUP BY 1
        """
    ).df()
    mat_by_turma: dict[int, int] = {
        int(r.id_turma): int(r.qtd_matriculados)
        for r in df_mat_agg.dropna(subset=["id_turma"]).itertuples(index=False)
    }
    logger.info("matriculas-componentes agregado via DuckDB: %d turmas distintas", len(mat_by_turma))

    # ------------------------------------------------------------------
    # 5. turmas (2022.1–2025.2, CONSOLIDADA, tratamento de codocência)
    # ------------------------------------------------------------------
    turmas_glob = str(bronze_ufrn_dir / "turmas" / "*.csv")
    df_turmas_raw = con.execute(
        f"""
        SELECT
            TRIM(REPLACE(id_turma, '"', '')) AS id_turma,
            TRIM(REPLACE(codigo_turma, '"', '')) AS codigo_turma,
            TRIM(REPLACE(siape, '"', '')) AS siape,
            TRIM(REPLACE(id_componente_curricular, '"', '')) AS id_componente_curricular,
            TRIM(REPLACE(ch_dedicada_periodo, '"', '')) AS ch_dedicada_periodo,
            TRIM(REPLACE(nivel_ensino, '"', '')) AS nivel_ensino,
            TRIM(REPLACE(ano, '"', '')) AS ano,
            TRIM(REPLACE(periodo, '"', '')) AS periodo,
            TRIM(REPLACE(situacao_turma, '"', '')) AS situacao_turma
        FROM read_csv('{turmas_glob}', delim=';', header=true, all_varchar=true, strict_mode=false, ignore_errors=true)
        """
    ).df()

    # Mapeamento (id_turma, norm_name) -> siape para resolução exata em avaliacoes-de-docencia
    turma_name_to_siape: dict[tuple[int, str], str] = {}
    turma_ch_totals: dict[int, float] = defaultdict(float)
    turma_doc_counts: dict[int, int] = defaultdict(int)
    turma_records_temp: list[dict[str, Any]] = []

    seen_turma_siape: set[tuple[int, str]] = set()
    for r in df_turmas_raw.itertuples(index=False):
        tid = parse_int(r.id_turma)
        siape = clean_str(r.siape)
        ano = parse_int(r.ano)
        per = parse_int(r.periodo)
        sit = norm_name(r.situacao_turma)
        if tid is None or not siape or siape not in valid_siapes:
            continue
        # Guarda ponte (id_turma, nome_normalizado) para TODAS as turmas (mesmo não consolidadas)
        nn = siape_to_norm_name.get(siape, "")
        if nn:
            turma_name_to_siape[(tid, nn)] = siape
        if ano is None or not (JANELA_INICIO <= ano <= JANELA_FIM):
            continue
        if sit != "CONSOLIDADA":
            continue
        key = (tid, siape)
        if key in seen_turma_siape:
            continue
        seen_turma_siape.add(key)

        ch = parse_br_float(r.ch_dedicada_periodo) or 0.0
        cid = parse_int(r.id_componente_curricular)
        if cid is not None and cid not in valid_comp_ids:
            cid = None
        turma_ch_totals[tid] += max(0.0, ch)
        turma_doc_counts[tid] += 1
        turma_records_temp.append(
            {
                "id_turma": tid,
                "siape": siape,
                "id_componente": cid,
                "ano": ano,
                "periodo": per or 1,
                "codigo_turma": clean_str(r.codigo_turma) or None,
                "nivel_ensino": clean_str(r.nivel_ensino) or None,
                "ch_dedicada_periodo": max(0.0, ch),
            }
        )

    # ------------------------------------------------------------------
    # 6. avaliacoes-de-docencia (resolução em cascata + série histórica 2013–2026.1)
    # ------------------------------------------------------------------
    df_aval_raw = _duck_read_csv(con, str(bronze_ufrn_dir / "avaliacoes-de-docencia" / "avaliacoes-de-docencia.csv"))

    # Passo 6a: identifica mapa 1:1 validado id_docente -> siape via (id_turma, nome_normalizado)
    id_doc_to_siapes: dict[str, set[str]] = defaultdict(set)
    for r in df_aval_raw.itertuples(index=False):
        tid = parse_int(r.id_turma)
        id_doc = clean_str(r.id_docente)
        nn = norm_name(r.nome_docente)
        if tid is not None and id_doc and (tid, nn) in turma_name_to_siape:
            id_doc_to_siapes[id_doc].add(turma_name_to_siape[(tid, nn)])

    validated_id_doc_map: dict[str, str] = {
        k: next(iter(v)) for k, v in id_doc_to_siapes.items() if len(v) == 1
    }
    for ext_id, siape in validated_id_doc_map.items():
        _add_bridge("sigaa_id_docente", ext_id, siape, "turma_nome", 1.0)

    # Passo 6b: resolve cada avaliação e agrega por (id_turma, siape), semestral e janela 2022–2025
    aval_by_turma_siape: dict[tuple[int, str], dict[str, Any]] = {}
    aval_sem_acc: dict[tuple[str, int, int], dict[str, float]] = defaultdict(
        lambda: {
            "qtd_turmas": 0,
            "qtd_discentes": 0,
            "sum_post": 0.0,
            "w_post": 0.0,
            "sum_post_dp": 0.0,
            "w_post_dp": 0.0,
            "sum_atu": 0.0,
            "w_atu": 0.0,
            "sum_atu_dp": 0.0,
            "w_atu_dp": 0.0,
            "sum_auto": 0.0,
            "w_auto": 0.0,
            "sum_comp": 0.0,
            "w_comp": 0.0,
        }
    )
    aval_win_acc: dict[str, dict[str, float]] = defaultdict(
        lambda: {
            "qtd_turmas": 0,
            "qtd_discentes": 0,
            "sum_post": 0.0,
            "w_post": 0.0,
            "sum_atu": 0.0,
            "w_atu": 0.0,
            "sum_comp": 0.0,
            "w_comp": 0.0,
            "sum_dp": 0.0,
            "w_dp": 0.0,
        }
    )

    for r in df_aval_raw.itertuples(index=False):
        tid = parse_int(r.id_turma)
        id_doc = clean_str(r.id_docente)
        nn = norm_name(r.nome_docente)
        siape: str | None = None
        if tid is not None and (tid, nn) in turma_name_to_siape:
            siape = turma_name_to_siape[(tid, nn)]
        elif id_doc in validated_id_doc_map:
            siape = validated_id_doc_map[id_doc]
        else:
            s_cand, method, conf = resolve_by_name(r.nome_docente)
            if s_cand is not None:
                siape = s_cand
                if id_doc:
                    _add_bridge("sigaa_id_docente", id_doc, siape, method or "nome_unico", conf)
        if siape is None:
            continue

        ano = parse_int(r.ano)
        per = parse_int(r.periodo) or 1
        n_disp = parse_int(r.qtd_discentes) or 0
        if ano is None or n_disp <= 0:
            continue

        post_m = parse_br_float(r.postura_profissional_media)
        post_dp = parse_br_float(r.postura_profissional_DP)
        atu_m = parse_br_float(r.atuacao_profissional_media)
        atu_dp = parse_br_float(r.atuacao_profissional_DP)
        auto_m = parse_br_float(r.autoavaliacao_aluno_media)

        if post_m is not None and atu_m is not None:
            comp_r = 0.45 * post_m + 0.55 * atu_m
        elif atu_m is not None:
            comp_r = atu_m
        elif post_m is not None:
            comp_r = post_m
        else:
            continue

        if tid is not None:
            aval_by_turma_siape[(tid, siape)] = {
                "aval_qtd_discentes": n_disp,
                "aval_postura_media": round(post_m, 2) if post_m is not None else None,
                "aval_atuacao_media": round(atu_m, 2) if atu_m is not None else None,
                "aval_atuacao_dp": round(atu_dp, 2) if atu_dp is not None else None,
            }

        # Série semestral histórica (inclui 2026.1 para visualização no perfil!)
        sacc = aval_sem_acc[(siape, ano, per)]
        sacc["qtd_turmas"] += 1
        sacc["qtd_discentes"] += n_disp
        sacc["sum_comp"] += comp_r * n_disp
        sacc["w_comp"] += n_disp
        if post_m is not None:
            sacc["sum_post"] += post_m * n_disp
            sacc["w_post"] += n_disp
        if post_dp is not None:
            sacc["sum_post_dp"] += post_dp * n_disp
            sacc["w_post_dp"] += n_disp
        if atu_m is not None:
            sacc["sum_atu"] += atu_m * n_disp
            sacc["w_atu"] += n_disp
        if atu_dp is not None:
            sacc["sum_atu_dp"] += atu_dp * n_disp
            sacc["w_atu_dp"] += n_disp
        if auto_m is not None:
            sacc["sum_auto"] += auto_m * n_disp
            sacc["w_auto"] += n_disp

        # Janela oficial do score (2022–2025)
        if JANELA_INICIO <= ano <= JANELA_FIM:
            wacc = aval_win_acc[siape]
            wacc["qtd_turmas"] += 1
            wacc["qtd_discentes"] += n_disp
            wacc["sum_comp"] += comp_r * n_disp
            wacc["w_comp"] += n_disp
            if post_m is not None:
                wacc["sum_post"] += post_m * n_disp
                wacc["w_post"] += n_disp
            if atu_m is not None:
                wacc["sum_atu"] += atu_m * n_disp
                wacc["w_atu"] += n_disp
            if atu_dp is not None:
                wacc["sum_dp"] += atu_dp * n_disp
                wacc["w_dp"] += n_disp

    # Finaliza fato_turma_docente com rateio de discentes e notas da turma
    turma_final_rows: list[dict[str, Any]] = []
    ens_win_acc: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"ch": 0.0, "turmas": 0, "discentes_rat": 0.0, "niveis": set()}
    )
    for t in turma_records_temp:
        tid = t["id_turma"]
        siape = t["siape"]
        ch = t["ch_dedicada_periodo"]
        n_docs = turma_doc_counts[tid]
        is_codoc = 1 if n_docs > 1 else 0
        mat_tot = mat_by_turma.get(tid, 0)
        tot_ch = turma_ch_totals[tid]
        frac = (ch / tot_ch) if tot_ch > 0 else (1.0 / max(1, n_docs))
        disc_rat = round(mat_tot * frac, 2)

        av_t = aval_by_turma_siape.get((tid, siape), {})
        turma_final_rows.append(
            {
                **t,
                "is_codocencia": is_codoc,
                "qtd_matriculados_turma": mat_tot,
                "qtd_discentes_rateado": disc_rat,
                "aval_qtd_discentes": av_t.get("aval_qtd_discentes"),
                "aval_postura_media": av_t.get("aval_postura_media"),
                "aval_atuacao_media": av_t.get("aval_atuacao_media"),
                "aval_atuacao_dp": av_t.get("aval_atuacao_dp"),
            }
        )

        ea = ens_win_acc[siape]
        ea["ch"] += ch
        ea["turmas"] += 1
        ea["discentes_rat"] += disc_rat
        nv = norm_name(t["nivel_ensino"])
        if "GRADUA" in nv:
            ea["niveis"].add("GRAD")
        elif "STRICTO" in nv or "LATO" in nv or "RESID" in nv or "POS" in nv:
            ea["niveis"].add("POS")
        prod_anual_acc[(siape, t["ano"])]["ch_ensino"] += ch

    df_fato_turma = pd.DataFrame(turma_final_rows)
    logger.info("fato_turma_docente construída: %d linhas consolidadas (2022–2025)", len(df_fato_turma))

    # Monta fato_avaliacao_semestral
    aval_sem_rows = []
    for (siape, ano, per), s in aval_sem_acc.items():
        aval_sem_rows.append(
            {
                "siape": siape,
                "ano": ano,
                "periodo": per,
                "qtd_turmas": int(s["qtd_turmas"]),
                "qtd_discentes": int(s["qtd_discentes"]),
                "postura_media_pond": round(s["sum_post"] / s["w_post"], 3) if s["w_post"] > 0 else None,
                "postura_dp_pond": round(s["sum_post_dp"] / s["w_post_dp"], 3) if s["w_post_dp"] > 0 else None,
                "atuacao_media_pond": round(s["sum_atu"] / s["w_atu"], 3) if s["w_atu"] > 0 else None,
                "atuacao_dp_pond": round(s["sum_atu_dp"] / s["w_atu_dp"], 3) if s["w_atu_dp"] > 0 else None,
                "autoavaliacao_media_pond": round(s["sum_auto"] / s["w_auto"], 3) if s["w_auto"] > 0 else None,
                "nota_composta_bruta": round(s["sum_comp"] / s["w_comp"], 3) if s["w_comp"] > 0 else None,
                "nota_composta_bayesiana": None,  # Preenchida no Gold com prior do Centro
            }
        )
    df_aval_sem = pd.DataFrame(aval_sem_rows).sort_values(["siape", "ano", "periodo"]).reset_index(drop=True)

    # ------------------------------------------------------------------
    # 7. projetos-de-ensino (Pilar Ensino + Ponte determinística siape <-> id_servidor)
    # ------------------------------------------------------------------
    df_pe_raw = _duck_read_csv(con, str(bronze_ufrn_dir / "projetos-de-ensino" / "projetos-de-ensino.csv"))
    id_servidor_to_siape: dict[str, str] = {}
    proj_ens_count: dict[str, int] = defaultdict(int)
    pe_evid_cnt: dict[str, int] = defaultdict(int)

    for r in df_pe_raw.itertuples(index=False):
        siape = clean_str(r.siape)
        id_coord = clean_str(r.id_coordenador)
        if siape in valid_siapes and id_coord:
            id_servidor_to_siape[id_coord] = siape
            _add_bridge("sigaa_id_servidor", id_coord, siape, "projetos_ensino", 1.0)
        if siape not in valid_siapes:
            continue
        dt_i = _parse_iso_date(r.data_inicio)
        dt_f = _parse_iso_date(r.data_fim)
        yr_i = dt_i.year if dt_i else None
        yr_f = dt_f.year if dt_f else yr_i
        if yr_i is not None and yr_f is not None and yr_f >= JANELA_INICIO and yr_i <= JANELA_FIM:
            proj_ens_count[siape] += 1
            yr_ref = max(JANELA_INICIO, min(JANELA_FIM, yr_i))
            prod_anual_acc[(siape, yr_ref)]["projetos_ensino"] += 1
            if pe_evid_cnt[siape] < 6:
                pe_evid_cnt[siape] += 1
                evidencias.append(
                    {
                        "siape": siape,
                        "pilar": "ENSINO",
                        "subtipo": "PROJETO_ENSINO",
                        "titulo": clean_str(r.titulo)[:300] or "Projeto de Ensino",
                        "ano_inicio": yr_i,
                        "ano_fim": yr_f,
                        "situacao": clean_str(r.tipo_projeto) or "MONITORIA",
                        "metrica_chave": clean_str(r.tipo_projeto) or "Projeto de Ensino",
                        "url_externa": None,
                    }
                )

    # ------------------------------------------------------------------
    # 8. trabalhos-de-conclusao-de-curso (Orientações 2022–2025, anos corrompidos filtrados)
    # ------------------------------------------------------------------
    df_tcc_raw = _duck_read_csv(
        con, str(bronze_ufrn_dir / "trabalhos-de-conclusao-de-curso" / "trabalhos-de-conclusao-de-curso.csv")
    )
    tcc_acc: dict[str, dict[str, int]] = defaultdict(
        lambda: {"grad": 0, "esp": 0, "mest": 0, "dout": 0, "posdoc": 0}
    )
    for r in df_tcc_raw.itertuples(index=False):
        ano = parse_int(r.ano)
        if ano is None or not (1990 <= ano <= 2026):
            dt_def = _parse_iso_date(r.data_defesa, min_year=1990, max_year=2026)
            ano = dt_def.year if dt_def else None
        if ano is None or not (JANELA_INICIO <= ano <= JANELA_FIM):
            continue
        siape, _, _ = resolve_by_name(r.nome_orientador)
        if siape is None:
            continue
        nv = norm_name(r.nivel)
        tp = norm_name(r.tipo_trabalho)
        if "DOUTOR" in nv or "TESE" in tp:
            tcc_acc[siape]["dout"] += 1
            prod_anual_acc[(siape, ano)]["orientacoes_pos"] += 1
        elif "MESTR" in nv or "DISSERTA" in tp:
            tcc_acc[siape]["mest"] += 1
            prod_anual_acc[(siape, ano)]["orientacoes_pos"] += 1
        elif "ESPEC" in nv or "LATO" in nv or "RESID" in nv:
            tcc_acc[siape]["esp"] += 1
            prod_anual_acc[(siape, ano)]["orientacoes_pos"] += 1
        else:
            tcc_acc[siape]["grad"] += 1
            prod_anual_acc[(siape, ano)]["orientacoes_grad"] += 1

    # ------------------------------------------------------------------
    # 9. Pesquisa SIGAA: pesquisadores + bolsistas-ic + grupos-de-pesquisa
    # ------------------------------------------------------------------
    df_pesq_raw = _duck_read_csv(con, str(bronze_ufrn_dir / "pesquisadores" / "pesquisadores.csv"))
    pesq_sigaa_acc: dict[str, dict[str, int]] = defaultdict(
        lambda: {"coord": 0, "part": 0, "ic": 0, "grupos": 0, "grupos_cons": 0}
    )
    for r in df_pesq_raw.itertuples(index=False):
        id_serv = clean_str(r.id_servidor)
        uid = parse_int(r.id_unidade)
        cid = parse_int(r.id_centro)
        siape = id_servidor_to_siape.get(id_serv)
        if siape is None:
            s_cand, method, conf = resolve_by_name(r.nome, uid, cid)
            if s_cand is not None:
                siape = s_cand
                if id_serv:
                    id_servidor_to_siape[id_serv] = siape
                    _add_bridge("sigaa_id_servidor", id_serv, siape, method or "nome_unidade", conf)
        if siape is None:
            continue
        p = pesq_sigaa_acc[siape]
        p["coord"] += max(0, parse_int(r.coordenador) or 0)
        p["part"] += max(0, (parse_int(r.internos) or 0) + (parse_int(r.externos) or 0))

    # bolsistas-de-iniciacao-cientifica (2022–2025)
    df_ic_raw = _duck_read_csv(
        con, str(bronze_ufrn_dir / "bolsistas-de-iniciacao-cientifica" / "bolsistas-de-iniciacao-cientifica.csv")
    )
    for r in df_ic_raw.itertuples(index=False):
        ano = parse_int(r.ano)
        if ano is None or not (JANELA_INICIO <= ano <= JANELA_FIM):
            continue
        id_ori = clean_str(r.id_orientador)
        siape = id_servidor_to_siape.get(id_ori)
        if siape is None:
            uid = parse_int(r.id_unidade)
            siape, method, conf = resolve_by_name(r.orientador, uid, unit_to_centro.get(uid) if uid else None)
            if siape and id_ori:
                id_servidor_to_siape[id_ori] = siape
                _add_bridge("sigaa_id_servidor", id_ori, siape, method or "nome_unidade", conf)
        if siape is None:
            continue
        pesq_sigaa_acc[siape]["ic"] += 1
        prod_anual_acc[(siape, ano)]["bolsistas_ic"] += 1

    # grupos-de-pesquisa
    df_gp_raw = _duck_read_csv(con, str(bronze_ufrn_dir / "grupos-de-pesquisa" / "grupos-de-pesquisa.csv"))
    for r in df_gp_raw.itertuples(index=False):
        id_coord = clean_str(r.id_coordenador)
        siape = id_servidor_to_siape.get(id_coord)
        if siape is None:
            siape, method, conf = resolve_by_name(r.coordenador)
            if siape and id_coord:
                id_servidor_to_siape[id_coord] = siape
                _add_bridge("sigaa_id_servidor", id_coord, siape, method or "nome_unico", conf)
        if siape is None:
            continue
        sit = norm_name(r.situacao)
        if "EXTINT" in sit or "EXCLU" in sit:
            continue
        pesq_sigaa_acc[siape]["grupos"] += 1
        if "CONSOLIDADO" in sit:
            pesq_sigaa_acc[siape]["grupos_cons"] += 1
        evidencias.append(
            {
                "siape": siape,
                "pilar": "PESQUISA",
                "subtipo": "GRUPO_PESQUISA",
                "titulo": clean_str(r.base_pesquisa)[:300] or "Grupo de Pesquisa",
                "ano_inicio": None,
                "ano_fim": None,
                "situacao": clean_str(r.situacao) or "ATIVO",
                "metrica_chave": clean_str(r.area_conhecimento_cnpq) or "Grupo de Pesquisa UFRN",
                "url_externa": clean_social_url(r.home_page),
            }
        )

    # ------------------------------------------------------------------
    # 10. Extensão: atividades-de-extensao + produtos-de-extensao
    # ------------------------------------------------------------------
    df_prod_ext = _duck_read_csv(con, str(bronze_ufrn_dir / "produtos-de-extensao" / "produtos-de-extensao.csv"))
    prod_by_ativ: dict[str, int] = defaultdict(int)
    for r in df_prod_ext.itertuples(index=False):
        aid = clean_str(r.id_atividade)
        if aid:
            prod_by_ativ[aid] += 1

    df_ext_raw = _duck_read_csv(con, str(bronze_ufrn_dir / "atividades-de-extensao" / "atividades-de-extensao.csv"))
    ext_valid_rows: list[dict[str, Any]] = []
    valid_ext_sits = {"CONCLUIDA", "EM EXECUCAO"}
    ext_type_weights = {
        "PROGRAMA": 2.0,
        "PROJETO": 1.5,
        "PRESTACAO DE SERVICO": 1.2,
        "CURSO": 1.0,
        "EVENTO": 0.8,
    }
    for r in df_ext_raw.itertuples(index=False):
        sit_n = norm_name(r.situacao)
        if sit_n not in valid_ext_sits:
            continue
        ano = parse_int(r.ano_projeto)
        if ano is None:
            dt_i = _parse_iso_date(r.data_inicio)
            ano = dt_i.year if dt_i else None
        if ano is None or not (JANELA_INICIO <= ano <= JANELA_FIM):
            continue
        uid = parse_int(r.id_unidade)
        siape, _, _ = resolve_by_name(r.coordenador, uid, unit_to_centro.get(uid) if uid else None)
        if siape is None:
            continue
        aid = clean_str(r.id_atividade)
        tp_n = norm_name(r.tipo_atividade)
        w_tp = ext_type_weights.get(tp_n, 1.0)
        pub_ext = max(0, parse_int(r.publico_externo) or 0)
        qtd_disc = max(0, parse_int(r.quantidade_discentes) or 0)
        bolsas = max(0, parse_int(r.bolsas_concedidas) or 0)
        ext_valid_rows.append(
            {
                "siape": siape,
                "id_atividade": aid,
                "ano": ano,
                "titulo": clean_str(r.titulo)[:300] or "Ação de Extensão",
                "tipo": clean_str(r.tipo_atividade) or "PROJETO",
                "situacao": clean_str(r.situacao),
                "w_tp": w_tp,
                "pub_ext": pub_ext,
                "disc_bolsas": qtd_disc + 2 * bolsas,
                "produtos": prod_by_ativ.get(aid, 0),
            }
        )

    # Winsoriza publico_externo por ação em P99 antes de somar por coordenador
    pub_vals = [x["pub_ext"] for x in ext_valid_rows if x["pub_ext"] > 0]
    pub_cap = int(np.percentile(pub_vals, 99)) if len(pub_vals) >= 20 else 50000

    ext_acc: dict[str, dict[str, float]] = defaultdict(
        lambda: {"total": 0, "pond": 0.0, "pub_ext": 0, "disc_bolsas": 0, "produtos": 0}
    )
    ext_evid_by_siape: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for x in ext_valid_rows:
        siape = x["siape"]
        pub_w = min(x["pub_ext"], pub_cap)
        ea = ext_acc[siape]
        ea["total"] += 1
        ea["pond"] += x["w_tp"]
        ea["pub_ext"] += pub_w
        ea["disc_bolsas"] += x["disc_bolsas"]
        ea["produtos"] += x["produtos"]
        prod_anual_acc[(siape, x["ano"])]["acoes_extensao"] += 1
        prod_anual_acc[(siape, x["ano"])]["publico_externo_extensao"] += pub_w
        ext_evid_by_siape[siape].append(x)

    for siape, items in ext_evid_by_siape.items():
        items.sort(key=lambda z: (z["ano"], z["pub_ext"]), reverse=True)
        for z in items[:6]:
            evidencias.append(
                {
                    "siape": siape,
                    "pilar": "EXTENSAO",
                    "subtipo": "ACAO_EXTENSAO",
                    "titulo": z["titulo"],
                    "ano_inicio": z["ano"],
                    "ano_fim": z["ano"],
                    "situacao": z["situacao"],
                    "metrica_chave": f"{z['tipo']} · Público externo: {z['pub_ext']:,}".replace(",", "."),
                    "url_externa": None,
                }
            )

    # ------------------------------------------------------------------
    # 11. funcoes (Gestão CD/FG/FCC na janela 2022–2025) & afastamentos
    # ------------------------------------------------------------------
    win_start = date(JANELA_INICIO, 1, 1)
    win_end = date(JANELA_FIM, 12, 31)

    df_func_raw = _duck_read_csv(con, str(bronze_ufrn_dir / "funcoes" / "funcoes.csv"))
    func_intervals: dict[str, list[tuple[date, date]]] = defaultdict(list)
    func_qtd: dict[str, int] = defaultdict(int)
    func_evid_cnt: dict[str, int] = defaultdict(int)

    for r in df_func_raw.itertuples(index=False):
        siape = clean_str(r.siape)
        if siape not in valid_siapes:
            continue
        dt_i = _parse_iso_date(r.inicio)
        dt_f = _parse_iso_date(r.fim) or win_end
        if dt_i is None:
            continue
        ov_s = max(dt_i, win_start)
        ov_e = min(dt_f, win_end)
        if ov_s <= ov_e:
            func_intervals[siape].append((ov_s, ov_e))
            func_qtd[siape] += 1
            # Distribui meses aproximados por ano em fato_producao_anual
            for yr in range(ov_s.year, ov_e.year + 1):
                ys = max(ov_s, date(yr, 1, 1))
                ye = min(ov_e, date(yr, 12, 31))
                if ys <= ye:
                    prod_anual_acc[(siape, yr)]["meses_funcao_gestao"] = min(
                        12.0,
                        prod_anual_acc[(siape, yr)]["meses_funcao_gestao"] + ((ye - ys).days + 1) / 30.4375,
                    )
            if func_evid_cnt[siape] < 4:
                func_evid_cnt[siape] += 1
                sig = clean_str(r.sigla)
                ativ = clean_str(r.atividade) or "Função de Gestão"
                unid = clean_str(r.unidade_designacao)
                evidencias.append(
                    {
                        "siape": siape,
                        "pilar": "GESTAO",
                        "subtipo": "FUNCAO",
                        "titulo": f"{ativ} — {unid}"[:300] if unid else ativ[:300],
                        "ano_inicio": ov_s.year,
                        "ano_fim": ov_e.year,
                        "situacao": sig or "GESTAO",
                        "metrica_chave": f"{sig} ({ov_s.isoformat()} a {ov_e.isoformat()})" if sig else f"{ov_s.isoformat()} a {ov_e.isoformat()}",
                        "url_externa": None,
                    }
                )

    gestao_meses: dict[str, float] = {
        s: round(_merge_interval_days(ivs) / 30.4375, 2) for s, ivs in func_intervals.items()
    }

    # Afastamentos longos (>= 30 dias na janela, excluindo viagens curtas para congresso)
    df_afast_raw = _duck_read_csv(
        con, str(bronze_ufrn_dir / "solicitacoes-de-afastamentos" / "solicitacoes-de-afastamentos.csv")
    )
    afast_intervals: dict[str, list[tuple[date, date]]] = defaultdict(list)
    for r in df_afast_raw.itertuples(index=False):
        siape = clean_str(r.siape)
        if siape not in valid_siapes:
            continue
        dt_i = _parse_iso_date(r.inicio)
        dt_f = _parse_iso_date(r.fim)
        if dt_i is None or dt_f is None or dt_f < dt_i:
            continue
        if (dt_f - dt_i).days + 1 < 30:
            continue
        ov_s = max(dt_i, win_start)
        ov_e = min(dt_f, win_end)
        if ov_s <= ov_e:
            afast_intervals[siape].append((ov_s, ov_e))

    afast_days: dict[str, float] = {s: _merge_interval_days(ivs) for s, ivs in afast_intervals.items()}
    df_doc_base["dias_afastamento_janela"] = df_doc_base["siape"].map(afast_days).fillna(0.0)

    # ------------------------------------------------------------------
    # 12. avaliacoes-de-desempenho-de-docentes (somente para validação externa)
    # ------------------------------------------------------------------
    df_desemp_raw = _duck_read_csv(
        con, str(bronze_ufrn_dir / "avaliacoes-de-desempenho-de-docentes" / "avaliacoes-de-desempenho-de-docentes.csv")
    )
    desemp_rows: list[dict[str, Any]] = []
    for r in df_desemp_raw.itertuples(index=False):
        siape = clean_str(r.siape)
        if siape not in valid_siapes:
            continue
        pts = parse_br_float(r.pontuacao_total)
        if pts is None or pts <= 0:
            continue
        ini = clean_str(r.inicio_intersticio)
        fim = clean_str(r.fim_intersticio)
        desemp_rows.append(
            {
                "siape": siape,
                "inicio_intersticio": ini,
                "fim_intersticio": fim,
                "pontuacao_total": pts,
                "docente_assiduo": clean_str(r.docente_assiduo),
            }
        )
    df_desemp = (
        pd.DataFrame(desemp_rows)
        .drop_duplicates(subset=["siape", "inicio_intersticio", "fim_intersticio"])
        .sort_values(["siape", "fim_intersticio"], ascending=[True, False])
        .drop_duplicates(subset=["siape"], keep="first")
        .reset_index(drop=True)
    )

    # ------------------------------------------------------------------
    # 13. Consolida docente_metricas_janela + grava todos os Parquets Silver
    # ------------------------------------------------------------------
    met_rows: list[dict[str, Any]] = []
    for siape in df_doc_base["siape"].tolist():
        aw = aval_win_acc.get(siape)
        ew = ens_win_acc.get(siape)
        tw = tcc_acc.get(siape)
        pw = pesq_sigaa_acc.get(siape)
        xw = ext_acc.get(siape)
        em = doc_enrich_metrics.get(siape, {})

        met_rows.append(
            {
                "siape": siape,
                "aval_qtd_turmas": int(aw["qtd_turmas"]) if aw else 0,
                "aval_qtd_discentes": int(aw["qtd_discentes"]) if aw else 0,
                "aval_postura_media": round(aw["sum_post"] / aw["w_post"], 3) if aw and aw["w_post"] > 0 else np.nan,
                "aval_atuacao_media": round(aw["sum_atu"] / aw["w_atu"], 3) if aw and aw["w_atu"] > 0 else np.nan,
                "aval_media_bruta": round(aw["sum_comp"] / aw["w_comp"], 3) if aw and aw["w_comp"] > 0 else np.nan,
                "aval_dp_medio": round(aw["sum_dp"] / aw["w_dp"], 3) if aw and aw["w_dp"] > 0 else np.nan,
                "ens_ch_total": round(float(ew["ch"]), 2) if ew else 0.0,
                "ens_qtd_turmas": int(ew["turmas"]) if ew else 0,
                "ens_discentes_rateados": round(float(ew["discentes_rat"]), 2) if ew else 0.0,
                "ens_orientacoes_grad": int(tw["grad"]) if tw else 0,
                "ens_orientacoes_esp": int(tw["esp"]) if tw else 0,
                "ens_orientacoes_mest": int(tw["mest"]) if tw else 0,
                "ens_orientacoes_dout": int(tw["dout"]) if tw else 0,
                "ens_orientacoes_posdoc": int(tw["posdoc"]) if tw else 0,
                "ens_projetos_ensino": int(proj_ens_count.get(siape, 0)),
                "ens_multinivel": 1 if (ew and {"GRAD", "POS"}.issubset(ew["niveis"])) else 0,
                "pesq_projetos_coord": int(pw["coord"]) if pw else 0,
                "pesq_projetos_part": int(pw["part"]) if pw else 0,
                "pesq_bolsistas_ic": int(pw["ic"]) if pw else 0,
                "pesq_grupos_liderados": int(pw["grupos"]) if pw else 0,
                "pesq_grupos_consolidados": int(pw["grupos_cons"]) if pw else 0,
                "pesq_obras_openalex": int(em.get("pesq_obras_openalex", 0)),
                "pesq_citacoes_openalex": int(em.get("pesq_citacoes_openalex", 0)),
                "pesq_pct_open_access": float(em.get("pesq_pct_open_access", 0.0)),
                "lattes_artigos_periodicos": int(em.get("lattes_artigos_periodicos", 0)),
                "lattes_artigos_jcr": int(em.get("lattes_artigos_jcr", 0)),
                "lattes_livros": int(em.get("lattes_livros", 0)),
                "lattes_capitulos": int(em.get("lattes_capitulos", 0)),
                "lattes_anais_completos": int(em.get("lattes_anais_completos", 0)),
                "lattes_prod_tecnica": int(em.get("lattes_prod_tecnica", 0)),
                "lattes_patentes": int(em.get("lattes_patentes", 0)),
                "lattes_prod_cultural": int(em.get("lattes_prod_cultural", 0)),
                "lattes_orient_mest": int(em.get("lattes_orient_mest", 0)),
                "lattes_orient_dout": int(em.get("lattes_orient_dout", 0)),
                "lattes_orient_posdoc": int(em.get("lattes_orient_posdoc", 0)),
                "lattes_h_scopus": int(em.get("lattes_h_scopus", 0)),
                "lattes_h_wos": int(em.get("lattes_h_wos", 0)),
                "lattes_citacoes_scholar": int(em.get("lattes_citacoes_scholar", 0)),
                "lattes_has_public_links": int(em.get("lattes_has_public_links", 0)),
                "ext_acoes_total": int(xw["total"]) if xw else 0,
                "ext_acoes_ponderadas": round(float(xw["pond"]), 2) if xw else 0.0,
                "ext_publico_externo": int(xw["pub_ext"]) if xw else 0,
                "ext_discentes_bolsas": int(xw["disc_bolsas"]) if xw else 0,
                "ext_produtos_total": int(xw["produtos"]) if xw else 0,
                "gestao_meses_funcao": float(gestao_meses.get(siape, 0.0)),
                "gestao_qtd_funcoes": int(func_qtd.get(siape, 0)),
            }
        )

    df_met = pd.DataFrame(met_rows)

    df_bridge = pd.DataFrame(
        [
            {
                "source_system": ss,
                "external_id": eid,
                "siape": siape,
                "match_method": method,
                "match_confidence": round(conf, 2),
            }
            for (ss, eid), (siape, method, conf) in bridge_records.items()
        ],
        columns=["source_system", "external_id", "siape", "match_method", "match_confidence"],
    )

    prod_anual_rows = []
    for (siape, ano), vals in prod_anual_acc.items():
        if JANELA_INICIO <= ano <= JANELA_FIM:
            prod_anual_rows.append(
                {
                    "siape": siape,
                    "ano": ano,
                    "ch_ensino": round(float(vals["ch_ensino"]), 2),
                    "orientacoes_grad": int(vals["orientacoes_grad"]),
                    "orientacoes_pos": int(vals["orientacoes_pos"]),
                    "projetos_ensino": int(vals["projetos_ensino"]),
                    "bolsistas_ic": int(vals["bolsistas_ic"]),
                    "obras_openalex": int(vals["obras_openalex"]),
                    "citacoes_openalex": int(vals["citacoes_openalex"]),
                    "lattes_biblio": int(vals["lattes_biblio"]),
                    "lattes_tecnica": int(vals["lattes_tecnica"]),
                    "lattes_cultural": int(vals["lattes_cultural"]),
                    "lattes_patentes": int(vals["lattes_patentes"]),
                    "lattes_orientacoes": int(vals["lattes_orientacoes"]),
                    "acoes_extensao": int(vals["acoes_extensao"]),
                    "publico_externo_extensao": int(vals["publico_externo_extensao"]),
                    "meses_funcao_gestao": round(float(vals["meses_funcao_gestao"]), 2),
                }
            )
    df_prod_anual = (
        pd.DataFrame(prod_anual_rows)
        .sort_values(["siape", "ano"])
        .reset_index(drop=True)
        if prod_anual_rows
        else pd.DataFrame(
            columns=[
                "siape", "ano", "ch_ensino", "orientacoes_grad", "orientacoes_pos",
                "projetos_ensino", "bolsistas_ic", "obras_openalex", "citacoes_openalex",
                "lattes_biblio", "lattes_tecnica", "lattes_cultural", "lattes_patentes",
                "lattes_orientacoes", "acoes_extensao", "publico_externo_extensao", "meses_funcao_gestao",
            ]
        )
    )

    df_evid = pd.DataFrame(
        evidencias,
        columns=["siape", "pilar", "subtipo", "titulo", "ano_inicio", "ano_fim", "situacao", "metrica_chave", "url_externa"],
    )

    outputs: dict[str, pd.DataFrame] = {
        "dim_unidade": df_uni,
        "dim_docente_base": df_doc_base,
        "docente_id_bridge": df_bridge,
        "dim_componente": df_dim_comp,
        "fato_avaliacao_semestral": df_aval_sem,
        "fato_turma_docente": df_fato_turma,
        "fato_producao_anual": df_prod_anual,
        "fato_atividade_destaque": df_evid,
        "docente_metricas_janela": df_met,
        "desempenho_validacao": df_desemp,
    }
    counts: dict[str, int] = {}
    for name, out_df in outputs.items():
        out_df.to_parquet(silver_dir / f"{name}.parquet", index=False)
        counts[name] = len(out_df)

    con.close()
    logger.info(
        "Silver concluído: %d docentes (%d EAJ, %d Lattes, %d OpenAlex) | %d pontes ID | %d turmas | %d evidências",
        len(df_doc_base),
        int(df_doc_base["is_eaj"].sum()),
        int(df_doc_base["has_lattes"].sum()),
        int(df_doc_base["has_openalex"].sum()),
        len(df_bridge),
        len(df_fato_turma),
        len(df_evid),
    )
    return counts


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    run_silver_transform()
