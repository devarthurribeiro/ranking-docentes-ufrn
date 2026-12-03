"""Endpoints de consulta do ranking, perfil individual e comparador de docentes."""

from __future__ import annotations

import json
import os
import ssl
import statistics
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

import httpx
import truststore
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from backend.db import PROJECT_ROOT, get_db, sanitize_fts_query
from etl.utils import extract_lattes_kcode, extract_sigaa_photo_url, read_json_cache, write_json_cache
from backend.schemas import (
    AtividadeDestaqueItem,
    AvaliacaoSemestralItem,
    CompararResponse,
    DocenteCabecalho,
    DocenteComparacaoItem,
    DocenteListItem,
    DocenteProfileResponse,
    DocenteScoreDetalhe,
    DocentesKPIs,
    DocentesListResponse,
    LinkPublico,
    PesosConfig,
    PilarNotas,
    ProducaoAnualItem,
    RadarComparativo,
    SeloInfo,
    TurmaDocenteItem,
)

router = APIRouter(tags=["docentes"])

_JORNADA_ALIASES: dict[str, str] = {
    "DE": "DEDICAÇÃO EXCLUSIVA",
    "DEDICACAO EXCLUSIVA": "DEDICAÇÃO EXCLUSIVA",
    "40H": "40 HORAS SEMANAIS",
    "40 HORAS": "40 HORAS SEMANAIS",
    "20H": "20 HORAS SEMANAIS",
    "20 HORAS": "20 HORAS SEMANAIS",
}

_SORT_FIELDS = {
    "score_final",
    "score_custom",
    "score_oficial",
    "score_avaliacao",
    "score_ensino",
    "score_pesquisa",
    "score_extensao",
    "score_aberto",
    "nome",
    "rank_geral",
    "rank_custom",
    "delta_rank",
    "estrelas",
    "aval_media_bayesiana",
    "pesq_obras_openalex",
    "lattes_artigos_periodicos",
    "ext_acoes_total",
}


def get_active_versao(conn: sqlite3.Connection) -> sqlite3.Row:
    """Retorna a linha ativa de `metodologia_versao`."""
    row = conn.execute(
        "SELECT * FROM metodologia_versao WHERE ativa = 1 ORDER BY data_execucao_etl DESC LIMIT 1"
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=503, detail="Nenhuma versão ativa encontrada em metodologia_versao.")
    return row


def get_ufrn_reference(conn: sqlite3.Connection, versao_id: str) -> PilarNotas:
    """Calcula as médias institucionais da UFRN entre docentes elegíveis."""
    row = conn.execute(
        """
        SELECT
            AVG(f.score_avaliacao) AS avaliacao,
            AVG(f.score_ensino) AS ensino,
            AVG(f.score_pesquisa) AS pesquisa,
            AVG(f.score_extensao) AS extensao,
            AVG(f.score_aberto) AS aberto,
            AVG(f.score_final) AS score_final
        FROM fato_score_docente f
        JOIN dim_docente d ON d.siape = f.siape
        WHERE f.versao_id = ? AND d.is_elegivel_ranking = 1
        """,
        (versao_id,),
    ).fetchone()
    if row is None or row["score_final"] is None:
        return PilarNotas()
    return PilarNotas(
        avaliacao=round(row["avaliacao"], 2) if row["avaliacao"] is not None else None,
        ensino=round(row["ensino"] or 0.0, 2),
        pesquisa=round(row["pesquisa"] or 0.0, 2),
        extensao=round(row["extensao"] or 0.0, 2),
        aberto=round(row["aberto"] or 0.0, 2),
        score_final=round(row["score_final"] or 0.0, 2),
    )


def _resolve_custom_weights(
    versao: sqlite3.Row,
    w_aval: float | None,
    w_ens: float | None,
    w_pesq: float | None,
    w_ext: float | None,
    w_aberto: float | None,
) -> PesosConfig:
    """Normaliza pesos opcionais do simulador e detecta divergência do oficial."""
    off = (
        float(versao["peso_avaliacao"]),
        float(versao["peso_ensino"]),
        float(versao["peso_pesquisa"]),
        float(versao["peso_extensao"]),
        float(versao["peso_aberto"]),
    )
    provided = [w_aval, w_ens, w_pesq, w_ext, w_aberto]
    if all(v is None for v in provided):
        return PesosConfig(
            avaliacao=off[0],
            ensino=off[1],
            pesquisa=off[2],
            extensao=off[3],
            aberto=off[4],
            is_custom=False,
        )

    raw = [float(v) if v is not None else 0.0 for v in provided]
    total = sum(raw)
    if total <= 0.0:
        raise HTTPException(status_code=422, detail="A soma dos pesos informados deve ser maior que zero.")

    norm = tuple(v / total for v in raw)
    is_custom = any(abs(a - b) > 1e-4 for a, b in zip(norm, off))
    return PesosConfig(
        avaliacao=round(norm[0], 6),
        ensino=round(norm[1], 6),
        pesquisa=round(norm[2], 6),
        extensao=round(norm[3], 6),
        aberto=round(norm[4], 6),
        is_custom=is_custom,
    )


def _compute_custom_score(row: sqlite3.Row, pesos: PesosConfig) -> float:
    """Recalcula o score com renormalização dinâmica se `score_avaliacao` for nulo."""
    s_aval = row["score_avaliacao"]
    s_ens = float(row["score_ensino"])
    s_pesq = float(row["score_pesquisa"])
    s_ext = float(row["score_extensao"])
    s_ab = float(row["score_aberto"])

    if s_aval is None:
        denom = pesos.ensino + pesos.pesquisa + pesos.extensao + pesos.aberto
        if denom <= 1e-9:
            return 0.0
        val = (
            pesos.ensino * s_ens
            + pesos.pesquisa * s_pesq
            + pesos.extensao * s_ext
            + pesos.aberto * s_ab
        ) / denom
        return round(val, 2)

    val = (
        pesos.avaliacao * float(s_aval)
        + pesos.ensino * s_ens
        + pesos.pesquisa * s_pesq
        + pesos.extensao * s_ext
        + pesos.aberto * s_ab
    )
    return round(val, 2)


def _compute_custom_ranks(
    conn: sqlite3.Connection,
    versao_id: str,
    pesos: PesosConfig,
) -> dict[str, tuple[float, int]]:
    """Calcula `score_custom` e `rank_custom` global entre todos os docentes elegíveis."""
    rows = conn.execute(
        """
        SELECT
            siape, nome_normalizado, admissao, pilares_acima_60,
            score_avaliacao, score_ensino, score_pesquisa, score_extensao, score_aberto,
            aval_qtd_discentes
        FROM vw_ranking_atual
        WHERE versao_id = ? AND is_elegivel_ranking = 1
        """,
        (versao_id,),
    ).fetchall()

    scored: list[tuple[tuple[Any, ...], str, float]] = []
    for r in rows:
        sc = _compute_custom_score(r, pesos)
        tie_key = (
            -sc,
            -int(r["pilares_acima_60"] or 0),
            -(float(r["score_avaliacao"]) if r["score_avaliacao"] is not None else -1.0),
            -int(r["aval_qtd_discentes"] or 0),
            r["admissao"] or "9999-12-31",
            r["nome_normalizado"] or "",
        )
        scored.append((tie_key, r["siape"], sc))

    scored.sort(key=lambda x: x[0])
    return {siape: (sc, idx + 1) for idx, (_, siape, sc) in enumerate(scored)}


def fetch_selos_by_siape(
    conn: sqlite3.Connection,
    versao_id: str,
    siapes: list[str],
) -> dict[str, list[str]]:
    """Carrega códigos de selos em lote para uma lista de SIAPEs."""
    if not siapes:
        return {}
    placeholders = ",".join("?" for _ in siapes)
    rows = conn.execute(
        f"""
        SELECT ds.siape, ds.selo_codigo
        FROM docente_selo ds
        WHERE ds.versao_id = ? AND ds.siape IN ({placeholders})
        ORDER BY ds.selo_codigo
        """,
        [versao_id, *siapes],
    ).fetchall()
    result: dict[str, list[str]] = {s: [] for s in siapes}
    for r in rows:
        result.setdefault(r["siape"], []).append(r["selo_codigo"])
    return result


def row_to_docente_list_item(
    r: sqlite3.Row,
    selos: list[str],
    score_custom: float | None = None,
    rank_custom: int | None = None,
) -> DocenteListItem:
    """Converte uma linha de `vw_ranking_atual` para `DocenteListItem`."""
    rank_geral = r["rank_geral"]
    delta_rank = (
        int(rank_geral) - int(rank_custom)
        if rank_geral is not None and rank_custom is not None
        else None
    )
    return DocenteListItem(
        siape=r["siape"],
        nome=r["nome"],
        formacao=r["formacao"],
        tipo_jornada_trabalho=r["tipo_jornada_trabalho"],
        vinculo=r["vinculo"],
        classe_funcional=r["classe_funcional"],
        admissao=r["admissao"],
        id_unidade_lotacao=r["id_unidade_lotacao"],
        lotacao_nome=r["lotacao_nome"],
        lotacao_sigla=r["lotacao_sigla"],
        id_centro=r["id_centro"],
        centro_nome=r["centro_nome"],
        centro_sigla=r["centro_sigla"],
        is_eaj=bool(r["is_eaj"]),
        has_lattes=bool(r["has_lattes"]),
        has_openalex=bool(r["has_openalex"]),
        id_lattes=r["id_lattes"],
        orcid=r["orcid"],
        fonte_producao=r["fonte_producao"],
        is_elegivel_ranking=bool(r["is_elegivel_ranking"]),
        elegibilidade_motivo=r["elegibilidade_motivo"],
        score_final=round(float(r["score_final"]), 2),
        score_custom=score_custom,
        estrelas=int(r["estrelas"]),
        rank_geral=rank_geral,
        rank_centro=r["rank_centro"],
        rank_departamento=r["rank_departamento"],
        rank_custom=rank_custom,
        delta_rank=delta_rank,
        percentil_geral=round(float(r["percentil_geral"]), 2) if r["percentil_geral"] is not None else None,
        cobertura_dados_pct=round(float(r["cobertura_dados_pct"]), 1),
        pilares_acima_60=int(r["pilares_acima_60"] or 0),
        score_avaliacao=round(float(r["score_avaliacao"]), 2) if r["score_avaliacao"] is not None else None,
        score_ensino=round(float(r["score_ensino"]), 2),
        score_pesquisa=round(float(r["score_pesquisa"]), 2),
        score_extensao=round(float(r["score_extensao"]), 2),
        score_aberto=round(float(r["score_aberto"]), 2),
        contrib_avaliacao=round(float(r["contrib_avaliacao"]), 2),
        contrib_ensino=round(float(r["contrib_ensino"]), 2),
        contrib_pesquisa=round(float(r["contrib_pesquisa"]), 2),
        contrib_extensao=round(float(r["contrib_extensao"]), 2),
        contrib_aberto=round(float(r["contrib_aberto"]), 2),
        aval_media_bayesiana=round(float(r["aval_media_bayesiana"]), 2) if r["aval_media_bayesiana"] is not None else None,
        aval_qtd_discentes=int(r["aval_qtd_discentes"] or 0),
        ens_qtd_turmas=int(r["ens_qtd_turmas"] or 0),
        ens_orientacoes_total=int(r["ens_orientacoes_total"] or 0),
        pesq_obras_openalex=int(r["pesq_obras_openalex"] or 0),
        lattes_artigos_periodicos=int(r["lattes_artigos_periodicos"] or 0),
        ext_acoes_total=int(r["ext_acoes_total"] or 0),
        selos=selos,
    )


@router.get("/docentes", response_model=DocentesListResponse)
def list_docentes(
    q: str | None = Query(None, description="Busca FTS5 por nome, unidade, SIAPE ou código/nome de disciplina"),
    id_centro: int | None = Query(None),
    id_unidade: int | None = Query(None),
    apenas_eaj: bool = Query(False),
    apenas_enriquecidos: bool = Query(False),
    formacao: str | None = Query(None),
    jornada: str | None = Query(None),
    estrelas: int | None = Query(None, ge=1, le=5),
    selo: str | None = Query(None),
    elegivel: bool = Query(True, description="True filtra apenas elegíveis ao ranking principal; False inclui todos"),
    apenas_inelegiveis: bool = Query(False),
    sort_by: str = Query("score_final"),
    order: Literal["asc", "desc"] = Query("desc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    w_aval: float | None = Query(None, ge=0.0, le=100.0),
    w_ens: float | None = Query(None, ge=0.0, le=100.0),
    w_pesq: float | None = Query(None, ge=0.0, le=100.0),
    w_ext: float | None = Query(None, ge=0.0, le=100.0),
    w_aberto: float | None = Query(None, ge=0.0, le=100.0),
    conn: sqlite3.Connection = Depends(get_db),
) -> DocentesListResponse:
    """Lista docentes com filtros combináveis, busca FTS5, KPIs e simulador de pesos."""
    if sort_by not in _SORT_FIELDS:
        raise HTTPException(status_code=422, detail=f"Campo de ordenação inválido: {sort_by}")

    versao = get_active_versao(conn)
    versao_id = str(versao["versao_id"])
    pesos = _resolve_custom_weights(versao, w_aval, w_ens, w_pesq, w_ext, w_aberto)

    clauses = ["r.versao_id = ?"]
    params: list[Any] = [versao_id]

    if apenas_inelegiveis:
        clauses.append("r.is_elegivel_ranking = 0")
    elif elegivel:
        clauses.append("r.is_elegivel_ranking = 1")

    if id_centro is not None:
        clauses.append("r.id_centro = ?")
        params.append(id_centro)

    if id_unidade is not None:
        clauses.append("(r.id_unidade_lotacao = ? OR r.id_centro = ?)")
        params.extend([id_unidade, id_unidade])

    if apenas_eaj:
        clauses.append("r.is_eaj = 1")

    if apenas_enriquecidos:
        clauses.append("(r.has_lattes = 1 OR r.has_openalex = 1)")

    if formacao:
        clauses.append("UPPER(TRIM(r.formacao)) = UPPER(TRIM(?))")
        params.append(formacao)

    if jornada:
        j_norm = _JORNADA_ALIASES.get(jornada.strip().upper(), jornada.strip().upper())
        clauses.append("UPPER(TRIM(r.tipo_jornada_trabalho)) = ?")
        params.append(j_norm)

    if estrelas is not None:
        clauses.append("r.estrelas = ?")
        params.append(estrelas)

    if selo:
        clauses.append(
            "EXISTS (SELECT 1 FROM docente_selo ds WHERE ds.siape = r.siape AND ds.versao_id = r.versao_id AND UPPER(ds.selo_codigo) = UPPER(?))"
        )
        params.append(selo.strip())

    if q and q.strip():
        q_clean = q.strip()
        fts_q = sanitize_fts_query(q_clean)
        if fts_q:
            clauses.append(
                """
                (
                    r.siape IN (SELECT siape FROM fts_docente WHERE fts_docente MATCH ?)
                    OR r.siape = ?
                    OR r.siape IN (
                        SELECT DISTINCT t.siape
                        FROM fato_turma_docente t
                        JOIN fts_componente fc ON fc.id_componente = t.id_componente
                        WHERE fts_componente MATCH ?
                    )
                )
                """
            )
            params.extend([fts_q, q_clean, fts_q])
        else:
            clauses.append("r.siape = ?")
            params.append(q_clean)

    where_sql = " AND ".join(clauses)
    rows = conn.execute(f"SELECT r.* FROM vw_ranking_atual r WHERE {where_sql}", params).fetchall()

    custom_ranks = _compute_custom_ranks(conn, versao_id, pesos) if pesos.is_custom else {}

    enriched: list[tuple[sqlite3.Row, float | None, int | None]] = []
    scores_for_kpi: list[float] = []
    avals_for_kpi: list[float] = []
    total_elegiveis = 0
    total_eaj = 0
    total_lattes = 0
    total_openalex = 0
    total_5_estrelas = 0

    for r in rows:
        siape = r["siape"]
        if pesos.is_custom:
            if siape in custom_ranks:
                sc_custom, rk_custom = custom_ranks[siape]
            else:
                sc_custom = _compute_custom_score(r, pesos)
                rk_custom = None
            scores_for_kpi.append(sc_custom)
        else:
            sc_custom = None
            rk_custom = None
            scores_for_kpi.append(float(r["score_final"]))

        if r["is_elegivel_ranking"]:
            total_elegiveis += 1
        if r["is_eaj"]:
            total_eaj += 1
        if r["has_lattes"]:
            total_lattes += 1
        if r["has_openalex"]:
            total_openalex += 1
        if int(r["estrelas"]) == 5:
            total_5_estrelas += 1
        if r["aval_media_bayesiana"] is not None:
            avals_for_kpi.append(float(r["aval_media_bayesiana"]))

        enriched.append((r, sc_custom, rk_custom))

    effective_sort = sort_by
    if pesos.is_custom and sort_by in ("score_final", "score_custom"):
        effective_sort = "score_custom"
    elif not pesos.is_custom and sort_by in ("score_custom", "score_oficial"):
        effective_sort = "score_final"
    elif sort_by == "score_oficial":
        effective_sort = "score_final"

    reverse = order == "desc"

    def _sort_key(entry: tuple[sqlite3.Row, float | None, int | None]) -> tuple[int, Any, str]:
        row, sc_custom, rk_custom = entry
        if effective_sort == "score_custom":
            val: Any = sc_custom
        elif effective_sort == "rank_custom":
            val = rk_custom
        elif effective_sort == "delta_rank":
            val = (
                int(row["rank_geral"]) - int(rk_custom)
                if row["rank_geral"] is not None and rk_custom is not None
                else None
            )
        elif effective_sort == "nome":
            val = row["nome_normalizado"] or row["nome"]
        else:
            val = row[effective_sort]

        is_null = 1 if val is None else 0
        if isinstance(val, str):
            norm_val: Any = val
        elif val is None:
            norm_val = 0.0
        else:
            norm_val = float(val)
        return (is_null, norm_val if not reverse else -norm_val if not isinstance(norm_val, str) else norm_val, row["nome_normalizado"] or "")

    if effective_sort == "nome":
        enriched.sort(key=lambda e: (e[0]["nome_normalizado"] or e[0]["nome"]), reverse=reverse)
    else:
        enriched.sort(key=lambda e: (1 if _extract_num(e, effective_sort) is None else 0))
        # Separa não-nulos e nulos para manter NULLs sempre ao final independente de ASC/DESC
        non_null = [e for e in enriched if _extract_num(e, effective_sort) is not None]
        nulls = [e for e in enriched if _extract_num(e, effective_sort) is None]
        non_null.sort(
            key=lambda e: (
                float(_extract_num(e, effective_sort)),
                -int(e[0]["aval_qtd_discentes"] or 0) if reverse else int(e[0]["aval_qtd_discentes"] or 0),
                e[0]["nome_normalizado"] or "",
            ),
            reverse=reverse,
        )
        enriched = non_null + nulls

    total = len(enriched)
    total_pages = max(1, (total + page_size - 1) // page_size)
    start = (page - 1) * page_size
    page_slice = enriched[start : start + page_size]

    selos_map = fetch_selos_by_siape(conn, versao_id, [e[0]["siape"] for e in page_slice])
    items = [
        row_to_docente_list_item(r, selos_map.get(r["siape"], []), sc_custom, rk_custom)
        for r, sc_custom, rk_custom in page_slice
    ]

    kpis = DocentesKPIs(
        total_filtrado=total,
        total_elegiveis=total_elegiveis,
        total_eaj=total_eaj,
        total_enriquecidos_lattes=total_lattes,
        total_enriquecidos_openalex=total_openalex,
        score_medio=round(statistics.fmean(scores_for_kpi), 2) if scores_for_kpi else None,
        score_mediano=round(statistics.median(scores_for_kpi), 2) if scores_for_kpi else None,
        aval_media=round(statistics.fmean(avals_for_kpi), 2) if avals_for_kpi else None,
        total_5_estrelas=total_5_estrelas,
    )

    return DocentesListResponse(
        versao_id=versao_id,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        pesos_aplicados=pesos,
        kpis=kpis,
        items=items,
    )


def _extract_num(entry: tuple[sqlite3.Row, float | None, int | None], field: str) -> float | None:
    row, sc_custom, rk_custom = entry
    if field == "score_custom":
        return sc_custom
    if field == "rank_custom":
        return float(rk_custom) if rk_custom is not None else None
    if field == "delta_rank":
        if row["rank_geral"] is not None and rk_custom is not None:
            return float(int(row["rank_geral"]) - int(rk_custom))
        return None
    val = row[field]
    return float(val) if val is not None else None


def _parse_redes_sociais(raw: str | None) -> list[dict[str, Any]]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, list) else []
    except json.JSONDecodeError:
        return []


def _build_links_publicos(d: sqlite3.Row, redes: list[dict[str, Any]]) -> list[LinkPublico]:
    links: list[LinkPublico] = []
    seen_urls: set[str] = set()

    def _add(tipo: str, label: str, url: str | None) -> None:
        if not url:
            return
        clean = url.strip()
        if not clean or clean in seen_urls:
            return
        seen_urls.add(clean)
        links.append(LinkPublico(tipo=tipo, label=label, url=clean))

    _add("sigaa", "Portal Público SIGAA", d["portal_sigaa_url"])

    lattes_url = d["lattes_url"]
    if not lattes_url and d["id_lattes"]:
        lattes_url = f"https://busca-cv-lattes.cnpq.br/curriculo/{d['id_lattes']}"
    _add("lattes", "Currículo Novo Lattes", lattes_url)

    orcid = d["orcid"]
    if orcid:
        orcid_url = orcid if orcid.startswith("http") else f"https://orcid.org/{orcid}"
        _add("orcid", "ORCID", orcid_url)

    oa = d["openalex_author_id"]
    if oa:
        oa_url = oa if oa.startswith("http") else f"https://openalex.org/{oa}"
        _add("openalex", "OpenAlex", oa_url)

    _add("scholar", "Google Scholar", d["google_scholar_url"])

    wos = d["wos_researcher_id"]
    if wos:
        wos_url = wos if wos.startswith("http") else f"https://www.webofscience.com/wos/author/record/{wos}"
        _add("wos", "Web of Science", wos_url)

    _add("github", "GitHub", d["github_url"])

    for item in redes:
        if isinstance(item, dict):
            url = item.get("endereco") or item.get("url")
            nome = item.get("nome") or "Rede Social"
            _add("rede_social", str(nome), str(url) if url else None)

    return links


def _build_docente_bundle(
    conn: sqlite3.Connection,
    siape: str,
    versao_id: str,
) -> tuple[DocenteCabecalho, DocenteScoreDetalhe, list[SeloInfo], list[LinkPublico], sqlite3.Row]:
    row = conn.execute(
        """
        SELECT
            d.*,
            COALESCE(u_lot.nome_unidade, d.lotacao) AS lotacao_nome,
            u_lot.sigla AS lotacao_sigla,
            u_cen.nome_unidade AS centro_nome,
            u_cen.sigla AS centro_sigla,
            f.versao_id, f.score_final, f.estrelas, f.rank_geral, f.rank_centro, f.rank_departamento,
            f.percentil_geral, f.cobertura_dados_pct, f.anos_ativos_janela, f.pilares_acima_60,
            f.score_avaliacao, f.score_ensino, f.score_pesquisa, f.score_extensao, f.score_aberto,
            f.contrib_avaliacao, f.contrib_ensino, f.contrib_pesquisa, f.contrib_extensao, f.contrib_aberto,
            f.aval_media_bruta, f.aval_media_bayesiana, f.aval_postura_media, f.aval_atuacao_media,
            f.aval_dp_medio, f.aval_qtd_discentes, f.aval_qtd_turmas,
            f.ens_ch_total, f.ens_ch_anual_ajustada, f.ens_qtd_turmas, f.ens_discentes_rateados,
            f.ens_orientacoes_total, f.ens_orientacoes_grad, f.ens_orientacoes_pos, f.ens_projetos_ensino, f.ens_multinivel,
            f.pesq_projetos_coord, f.pesq_projetos_part, f.pesq_bolsistas_ic, f.pesq_grupos_liderados,
            f.pesq_grupos_consolidados, f.pesq_obras_openalex, f.pesq_citacoes_openalex, f.pesq_pct_open_access,
            f.lattes_artigos_periodicos, f.lattes_artigos_jcr, f.lattes_livros_capitulos,
            f.lattes_prod_tecnica, f.lattes_patentes, f.lattes_prod_cultural,
            f.lattes_orientacoes_pos, f.lattes_h_scopus, f.lattes_h_wos, f.lattes_citacoes_scholar,
            f.ext_acoes_total, f.ext_acoes_ponderadas, f.ext_publico_externo, f.ext_discentes_bolsas, f.ext_produtos_total,
            f.gestao_meses_funcao, f.gestao_qtd_funcoes
        FROM dim_docente d
        JOIN fato_score_docente f ON f.siape = d.siape AND f.versao_id = ?
        LEFT JOIN dim_unidade u_lot ON u_lot.id_unidade = d.id_unidade_lotacao
        LEFT JOIN dim_unidade u_cen ON u_cen.id_unidade = d.id_centro
        WHERE d.siape = ?
        """,
        (versao_id, siape),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Docente com SIAPE {siape} não encontrado.")

    redes = _parse_redes_sociais(row["redes_sociais_json"])
    links = _build_links_publicos(row, redes)

    cabecalho = DocenteCabecalho(
        siape=row["siape"],
        nome=row["nome"],
        nome_normalizado=row["nome_normalizado"],
        sexo=row["sexo"],
        formacao=row["formacao"],
        tipo_jornada_trabalho=row["tipo_jornada_trabalho"],
        vinculo=row["vinculo"],
        categoria=row["categoria"],
        classe_funcional=row["classe_funcional"],
        admissao=row["admissao"],
        id_unidade_lotacao=row["id_unidade_lotacao"],
        lotacao_nome=row["lotacao_nome"],
        lotacao_sigla=row["lotacao_sigla"],
        id_centro=row["id_centro"],
        centro_nome=row["centro_nome"],
        centro_sigla=row["centro_sigla"],
        is_eaj=bool(row["is_eaj"]),
        enrichment_scope=row["enrichment_scope"],
        id_lattes=row["id_lattes"],
        lattes_data_atualizacao=row["lattes_data_atualizacao"],
        in_dgp=bool(row["in_dgp"]),
        resumo_cv=row["resumo_cv"],
        openalex_author_id=row["openalex_author_id"],
        orcid=row["orcid"],
        lattes_url=row["lattes_url"],
        portal_sigaa_url=row["portal_sigaa_url"],
        google_scholar_url=row["google_scholar_url"],
        wos_researcher_id=row["wos_researcher_id"],
        github_url=row["github_url"],
        redes_sociais=redes,
        external_match_confidence=row["external_match_confidence"],
        has_lattes=bool(row["has_lattes"]),
        has_openalex=bool(row["has_openalex"]),
        fonte_producao=row["fonte_producao"],
        is_elegivel_ranking=bool(row["is_elegivel_ranking"]),
        elegibilidade_motivo=row["elegibilidade_motivo"],
    )

    score = DocenteScoreDetalhe(
        versao_id=row["versao_id"],
        score_final=round(float(row["score_final"]), 2),
        estrelas=int(row["estrelas"]),
        rank_geral=row["rank_geral"],
        rank_centro=row["rank_centro"],
        rank_departamento=row["rank_departamento"],
        percentil_geral=round(float(row["percentil_geral"]), 2) if row["percentil_geral"] is not None else None,
        cobertura_dados_pct=round(float(row["cobertura_dados_pct"]), 1),
        anos_ativos_janela=round(float(row["anos_ativos_janela"]), 2),
        pilares_acima_60=int(row["pilares_acima_60"] or 0),
        score_avaliacao=round(float(row["score_avaliacao"]), 2) if row["score_avaliacao"] is not None else None,
        score_ensino=round(float(row["score_ensino"]), 2),
        score_pesquisa=round(float(row["score_pesquisa"]), 2),
        score_extensao=round(float(row["score_extensao"]), 2),
        score_aberto=round(float(row["score_aberto"]), 2),
        contrib_avaliacao=round(float(row["contrib_avaliacao"]), 2),
        contrib_ensino=round(float(row["contrib_ensino"]), 2),
        contrib_pesquisa=round(float(row["contrib_pesquisa"]), 2),
        contrib_extensao=round(float(row["contrib_extensao"]), 2),
        contrib_aberto=round(float(row["contrib_aberto"]), 2),
        aval_media_bruta=round(float(row["aval_media_bruta"]), 2) if row["aval_media_bruta"] is not None else None,
        aval_media_bayesiana=round(float(row["aval_media_bayesiana"]), 2) if row["aval_media_bayesiana"] is not None else None,
        aval_postura_media=round(float(row["aval_postura_media"]), 2) if row["aval_postura_media"] is not None else None,
        aval_atuacao_media=round(float(row["aval_atuacao_media"]), 2) if row["aval_atuacao_media"] is not None else None,
        aval_dp_medio=round(float(row["aval_dp_medio"]), 2) if row["aval_dp_medio"] is not None else None,
        aval_qtd_discentes=int(row["aval_qtd_discentes"] or 0),
        aval_qtd_turmas=int(row["aval_qtd_turmas"] or 0),
        ens_ch_total=round(float(row["ens_ch_total"] or 0.0), 1),
        ens_ch_anual_ajustada=round(float(row["ens_ch_anual_ajustada"] or 0.0), 1),
        ens_qtd_turmas=int(row["ens_qtd_turmas"] or 0),
        ens_discentes_rateados=round(float(row["ens_discentes_rateados"] or 0.0), 1),
        ens_orientacoes_total=int(row["ens_orientacoes_total"] or 0),
        ens_orientacoes_grad=int(row["ens_orientacoes_grad"] or 0),
        ens_orientacoes_pos=int(row["ens_orientacoes_pos"] or 0),
        ens_projetos_ensino=int(row["ens_projetos_ensino"] or 0),
        ens_multinivel=bool(row["ens_multinivel"]),
        pesq_projetos_coord=int(row["pesq_projetos_coord"] or 0),
        pesq_projetos_part=int(row["pesq_projetos_part"] or 0),
        pesq_bolsistas_ic=int(row["pesq_bolsistas_ic"] or 0),
        pesq_grupos_liderados=int(row["pesq_grupos_liderados"] or 0),
        pesq_grupos_consolidados=int(row["pesq_grupos_consolidados"] or 0),
        pesq_obras_openalex=int(row["pesq_obras_openalex"] or 0),
        pesq_citacoes_openalex=int(row["pesq_citacoes_openalex"] or 0),
        pesq_pct_open_access=round(float(row["pesq_pct_open_access"] or 0.0), 2),
        lattes_artigos_periodicos=int(row["lattes_artigos_periodicos"] or 0),
        lattes_artigos_jcr=int(row["lattes_artigos_jcr"] or 0),
        lattes_livros_capitulos=int(row["lattes_livros_capitulos"] or 0),
        lattes_prod_tecnica=int(row["lattes_prod_tecnica"] or 0),
        lattes_patentes=int(row["lattes_patentes"] or 0),
        lattes_prod_cultural=int(row["lattes_prod_cultural"] or 0),
        lattes_orientacoes_pos=int(row["lattes_orientacoes_pos"] or 0),
        lattes_h_scopus=int(row["lattes_h_scopus"] or 0),
        lattes_h_wos=int(row["lattes_h_wos"] or 0),
        lattes_citacoes_scholar=int(row["lattes_citacoes_scholar"] or 0),
        ext_acoes_total=int(row["ext_acoes_total"] or 0),
        ext_acoes_ponderadas=round(float(row["ext_acoes_ponderadas"] or 0.0), 2),
        ext_publico_externo=int(row["ext_publico_externo"] or 0),
        ext_discentes_bolsas=int(row["ext_discentes_bolsas"] or 0),
        ext_produtos_total=int(row["ext_produtos_total"] or 0),
        gestao_meses_funcao=round(float(row["gestao_meses_funcao"] or 0.0), 1),
        gestao_qtd_funcoes=int(row["gestao_qtd_funcoes"] or 0),
    )

    selo_rows = conn.execute(
        """
        SELECT s.*
        FROM docente_selo ds
        JOIN dim_selo s ON s.selo_codigo = ds.selo_codigo
        WHERE ds.siape = ? AND ds.versao_id = ?
        ORDER BY s.selo_codigo
        """,
        (siape, versao_id),
    ).fetchall()
    selos = [
        SeloInfo(
            selo_codigo=sr["selo_codigo"],
            nome=sr["nome"],
            categoria=sr["categoria"],
            descricao=sr["descricao"],
            criterio_regra=sr["criterio_regra"],
            icone=sr["icone"],
        )
        for sr in selo_rows
    ]

    return cabecalho, score, selos, links, row


def _fetch_unit_radar_notas(
    conn: sqlite3.Connection,
    id_unidade: int | None,
    versao_id: str,
) -> PilarNotas | None:
    if id_unidade is None:
        return None
    r = conn.execute(
        """
        SELECT media_avaliacao, media_ensino, media_pesquisa, media_extensao, media_aberto, score_medio
        FROM agg_unidade_metricas
        WHERE id_unidade = ? AND versao_id = ?
        """,
        (id_unidade, versao_id),
    ).fetchone()
    if r is None or r["score_medio"] is None:
        return None
    return PilarNotas(
        avaliacao=round(float(r["media_avaliacao"]), 2) if r["media_avaliacao"] is not None else None,
        ensino=round(float(r["media_ensino"] or 0.0), 2),
        pesquisa=round(float(r["media_pesquisa"] or 0.0), 2),
        extensao=round(float(r["media_extensao"] or 0.0), 2),
        aberto=round(float(r["media_aberto"] or 0.0), 2),
        score_final=round(float(r["score_medio"] or 0.0), 2),
    )


@router.get("/docentes/{siape}", response_model=DocenteProfileResponse)
def get_docente_profile(
    siape: str,
    conn: sqlite3.Connection = Depends(get_db),
) -> DocenteProfileResponse:
    """Retorna o perfil analítico completo de um docente por SIAPE."""
    versao = get_active_versao(conn)
    versao_id = str(versao["versao_id"])

    cabecalho, score, selos, links, raw_row = _build_docente_bundle(conn, siape.strip(), versao_id)

    radar = RadarComparativo(
        docente=PilarNotas(
            avaliacao=score.score_avaliacao,
            ensino=score.score_ensino,
            pesquisa=score.score_pesquisa,
            extensao=score.score_extensao,
            aberto=score.score_aberto,
            score_final=score.score_final,
        ),
        departamento=_fetch_unit_radar_notas(conn, raw_row["id_unidade_lotacao"], versao_id),
        centro=_fetch_unit_radar_notas(conn, raw_row["id_centro"], versao_id),
        ufrn=get_ufrn_reference(conn, versao_id),
    )

    aval_rows = conn.execute(
        """
        SELECT * FROM fato_avaliacao_semestral
        WHERE siape = ?
        ORDER BY ano ASC, periodo ASC
        """,
        (cabecalho.siape,),
    ).fetchall()
    avaliacao_semestral = [
        AvaliacaoSemestralItem(
            ano=int(a["ano"]),
            periodo=int(a["periodo"]),
            semestre=f"{a['ano']}.{a['periodo']}",
            qtd_turmas=int(a["qtd_turmas"] or 0),
            qtd_discentes=int(a["qtd_discentes"] or 0),
            postura_media_pond=round(float(a["postura_media_pond"]), 2) if a["postura_media_pond"] is not None else None,
            postura_dp_pond=round(float(a["postura_dp_pond"]), 2) if a["postura_dp_pond"] is not None else None,
            atuacao_media_pond=round(float(a["atuacao_media_pond"]), 2) if a["atuacao_media_pond"] is not None else None,
            atuacao_dp_pond=round(float(a["atuacao_dp_pond"]), 2) if a["atuacao_dp_pond"] is not None else None,
            autoavaliacao_media_pond=round(float(a["autoavaliacao_media_pond"]), 2) if a["autoavaliacao_media_pond"] is not None else None,
            nota_composta_bruta=round(float(a["nota_composta_bruta"]), 2) if a["nota_composta_bruta"] is not None else None,
            nota_composta_bayesiana=round(float(a["nota_composta_bayesiana"]), 2) if a["nota_composta_bayesiana"] is not None else None,
        )
        for a in aval_rows
    ]

    turma_rows = conn.execute(
        """
        SELECT
            t.*,
            c.codigo AS componente_codigo,
            c.nome AS componente_nome
        FROM fato_turma_docente t
        LEFT JOIN dim_componente c ON c.id_componente = t.id_componente
        WHERE t.siape = ?
        ORDER BY t.ano DESC, t.periodo DESC, c.codigo ASC
        """,
        (cabecalho.siape,),
    ).fetchall()
    turmas = [
        TurmaDocenteItem(
            id_turma=int(t["id_turma"]),
            id_componente=t["id_componente"],
            componente_codigo=t["componente_codigo"],
            componente_nome=t["componente_nome"],
            ano=int(t["ano"]),
            periodo=int(t["periodo"]),
            codigo_turma=t["codigo_turma"],
            nivel_ensino=t["nivel_ensino"],
            ch_dedicada_periodo=round(float(t["ch_dedicada_periodo"] or 0.0), 1),
            is_codocencia=bool(t["is_codocencia"]),
            qtd_matriculados_turma=int(t["qtd_matriculados_turma"] or 0),
            qtd_discentes_rateado=round(float(t["qtd_discentes_rateado"] or 0.0), 1),
            aval_qtd_discentes=t["aval_qtd_discentes"],
            aval_postura_media=round(float(t["aval_postura_media"]), 2) if t["aval_postura_media"] is not None else None,
            aval_atuacao_media=round(float(t["aval_atuacao_media"]), 2) if t["aval_atuacao_media"] is not None else None,
            aval_atuacao_dp=round(float(t["aval_atuacao_dp"]), 2) if t["aval_atuacao_dp"] is not None else None,
        )
        for t in turma_rows
    ]

    prod_rows = conn.execute(
        """
        SELECT * FROM fato_producao_anual
        WHERE siape = ?
        ORDER BY ano ASC
        """,
        (cabecalho.siape,),
    ).fetchall()
    producao_anual = [
        ProducaoAnualItem(
            ano=int(p["ano"]),
            ch_ensino=round(float(p["ch_ensino"] or 0.0), 1),
            orientacoes_grad=int(p["orientacoes_grad"] or 0),
            orientacoes_pos=int(p["orientacoes_pos"] or 0),
            projetos_ensino=int(p["projetos_ensino"] or 0),
            bolsistas_ic=int(p["bolsistas_ic"] or 0),
            obras_openalex=int(p["obras_openalex"] or 0),
            citacoes_openalex=int(p["citacoes_openalex"] or 0),
            lattes_biblio=int(p["lattes_biblio"] or 0),
            lattes_tecnica=int(p["lattes_tecnica"] or 0),
            lattes_cultural=int(p["lattes_cultural"] or 0),
            lattes_patentes=int(p["lattes_patentes"] or 0),
            lattes_orientacoes=int(p["lattes_orientacoes"] or 0),
            acoes_extensao=int(p["acoes_extensao"] or 0),
            publico_externo_extensao=int(p["publico_externo_extensao"] or 0),
            meses_funcao_gestao=round(float(p["meses_funcao_gestao"] or 0.0), 1),
        )
        for p in prod_rows
    ]

    evid_rows = conn.execute(
        """
        SELECT * FROM fato_atividade_destaque
        WHERE siape = ?
        ORDER BY COALESCE(ano_inicio, 0) DESC, id_evidencia ASC
        """,
        (cabecalho.siape,),
    ).fetchall()
    atividades_destaque = [
        AtividadeDestaqueItem(
            id_evidencia=int(ev["id_evidencia"]),
            pilar=ev["pilar"],
            subtipo=ev["subtipo"],
            titulo=ev["titulo"],
            ano_inicio=ev["ano_inicio"],
            ano_fim=ev["ano_fim"],
            situacao=ev["situacao"],
            metrica_chave=ev["metrica_chave"],
            url_externa=ev["url_externa"],
        )
        for ev in evid_rows
    ]

    return DocenteProfileResponse(
        docente=cabecalho,
        score=score,
        selos=selos,
        links_publicos=links,
        radar=radar,
        avaliacao_semestral=avaliacao_semestral,
        turmas=turmas,
        producao_anual=producao_anual,
        atividades_destaque=atividades_destaque,
    )


@router.get("/comparar", response_model=CompararResponse)
def comparar_docentes(
    siapes: str = Query(..., description="Lista de 1 a 4 SIAPEs separados por vírgula"),
    conn: sqlite3.Connection = Depends(get_db),
) -> CompararResponse:
    """Compara até 4 docentes lado a lado com médias de referência da UFRN."""
    raw_items = [item.strip() for item in siapes.split(",") if item.strip()]
    unique_siapes = list(dict.fromkeys(raw_items))
    if not unique_siapes:
        raise HTTPException(status_code=422, detail="Informe ao menos 1 SIAPE no parâmetro 'siapes'.")
    if len(unique_siapes) > 4:
        raise HTTPException(status_code=422, detail="É possível comparar no máximo 4 docentes por vez.")

    versao = get_active_versao(conn)
    versao_id = str(versao["versao_id"])
    referencia_ufrn = get_ufrn_reference(conn, versao_id)

    docentes_out: list[DocenteComparacaoItem] = []
    for s in unique_siapes:
        cabecalho, score, selos, _, _ = _build_docente_bundle(conn, s, versao_id)
        docentes_out.append(DocenteComparacaoItem(docente=cabecalho, score=score, selos=selos))

    return CompararResponse(
        versao_id=versao_id,
        referencia_ufrn=referencia_ufrn,
        docentes=docentes_out,
    )


_PHOTO_FETCH_SEMAPHORE = threading.Semaphore(4)
_PHOTO_NEGATIVE_TTL = timedelta(days=7)
_SIGAA_PORTAL_URL = "https://sigaa.ufrn.br/sigaa/public/docente/portal.jsf"


def _get_fotos_cache_dir() -> Path:
    data_dir = Path(os.environ.get("RANKING_DATA_DIR", PROJECT_ROOT / "data"))
    return data_dir / "bronze" / "cache"


@router.get("/docentes/{siape}/foto", summary="Foto pública do docente (SIGAA/Lattes com cache)")
def get_docente_foto(
    siape: str,
    conn: sqlite3.Connection = Depends(get_db),
) -> Response:
    """Retorna a foto pública do docente extraída do SIGAA/Lattes com cache persistente."""
    exists = conn.execute("SELECT 1 FROM dim_docente WHERE siape = ?", (siape,)).fetchone()
    if exists is None:
        raise HTTPException(status_code=404, detail=f"Docente SIAPE {siape} não encontrado.")

    cache_root = _get_fotos_cache_dir()
    fotos_dir = cache_root / "fotos"
    meta_path = fotos_dir / f"{siape}.meta.json"
    bin_path = fotos_dir / f"{siape}.bin"

    def _serve_cached() -> Response | None:
        meta = read_json_cache(meta_path)
        if not isinstance(meta, dict):
            return None
        if meta.get("has_photo") and bin_path.is_file() and bin_path.stat().st_size > 500:
            ctype = str(meta.get("content_type") or "image/jpeg")
            return Response(
                content=bin_path.read_bytes(),
                media_type=ctype,
                headers={"Cache-Control": "public, max-age=604800"},
            )
        if meta.get("has_photo") is False and meta.get("fetched_at"):
            try:
                dt = datetime.fromisoformat(str(meta["fetched_at"]))
                if datetime.now(timezone.utc) - dt < _PHOTO_NEGATIVE_TTL:
                    raise HTTPException(status_code=404, detail="Docente não possui foto pública.")
            except ValueError:
                pass
        return None

    cached_resp = _serve_cached()
    if cached_resp is not None:
        return cached_resp

    with _PHOTO_FETCH_SEMAPHORE:
        cached_resp = _serve_cached()
        if cached_resp is not None:
            return cached_resp

        sigaa_cache = read_json_cache(cache_root / "sigaa" / f"{siape}.json")
        photo_url: str | None = sigaa_cache.get("photo_url") if isinstance(sigaa_cache, dict) else None
        kcode: str | None = sigaa_cache.get("lattes_kcode") if isinstance(sigaa_cache, dict) else None

        ctx = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        with httpx.Client(
            timeout=httpx.Timeout(12.0),
            follow_redirects=True,
            verify=ctx,
            headers={"User-Agent": "RankingDocentesUFRN/1.0"},
        ) as client:
            if not photo_url and not kcode:
                try:
                    r_sigaa = client.get(f"{_SIGAA_PORTAL_URL}?siape={siape}")
                    if r_sigaa.status_code == 200:
                        html = r_sigaa.content.decode("latin-1", errors="replace")
                        photo_url = extract_sigaa_photo_url(html)
                        kcode = extract_lattes_kcode(html)
                except httpx.HTTPError:
                    pass

            candidates: list[tuple[str, str]] = []
            if photo_url:
                candidates.append(("sigaa", photo_url))
            if kcode:
                candidates.append(
                    ("lattes_kcode", f"https://servicosweb.cnpq.br/wspessoa/servletrecuperafoto?tipo=1&id={kcode}")
                )

            for source, url in candidates:
                try:
                    img_resp = client.get(url)
                    ctype = (img_resp.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
                    if img_resp.status_code == 200 and ctype.startswith("image/") and len(img_resp.content) > 500:
                        fotos_dir.mkdir(parents=True, exist_ok=True)
                        tmp_bin = bin_path.with_suffix(".bin.tmp")
                        tmp_bin.write_bytes(img_resp.content)
                        tmp_bin.replace(bin_path)
                        write_json_cache(
                            meta_path,
                            {
                                "siape": siape,
                                "has_photo": True,
                                "source": source,
                                "content_type": ctype,
                                "size_bytes": len(img_resp.content),
                                "fetched_at": datetime.now(timezone.utc).isoformat(),
                            },
                        )
                        return Response(
                            content=img_resp.content,
                            media_type=ctype,
                            headers={"Cache-Control": "public, max-age=604800"},
                        )
                except httpx.HTTPError:
                    continue

        write_json_cache(
            meta_path,
            {
                "siape": siape,
                "has_photo": False,
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        raise HTTPException(status_code=404, detail="Docente não possui foto pública.")
