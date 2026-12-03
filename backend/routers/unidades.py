"""Endpoints de ranking e detalhamento de Centros e Departamentos da UFRN."""

from __future__ import annotations

import sqlite3
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.db import get_db
from backend.routers.docentes import (
    fetch_selos_by_siape,
    get_active_versao,
    row_to_docente_list_item,
)
from backend.schemas import UnidadeDetalheResponse, UnidadesListResponse, UnidadeResumo

router = APIRouter(tags=["unidades"])

_UNIDADE_SORT_FIELDS = {
    "score_medio",
    "score_mediano",
    "qtd_docentes_elegiveis",
    "qtd_docentes_ativos",
    "qtd_enriquecidos_lattes",
    "media_avaliacao",
    "media_ensino",
    "media_pesquisa",
    "media_extensao",
    "media_aberto",
    "nome_unidade",
    "qtd_5_estrelas",
}


def _row_to_unidade_resumo(r: sqlite3.Row) -> UnidadeResumo:
    return UnidadeResumo(
        id_unidade=int(r["id_unidade"]),
        codigo=r["codigo"],
        nome_unidade=r["nome_unidade"],
        sigla=r["sigla"],
        municipio=r["municipio"],
        id_centro=r["id_centro"],
        centro_nome=r["centro_nome"],
        centro_sigla=r["centro_sigla"],
        tipo_academica=r["tipo_academica"],
        is_centro=bool(r["is_centro"]),
        is_eaj=bool(r["is_eaj"]),
        qtd_docentes_ativos=int(r["qtd_docentes_ativos"] or 0),
        qtd_docentes_elegiveis=int(r["qtd_docentes_elegiveis"] or 0),
        qtd_enriquecidos_lattes=int(r["qtd_enriquecidos_lattes"] or 0),
        score_medio=round(float(r["score_medio"]), 2) if r["score_medio"] is not None else None,
        score_mediano=round(float(r["score_mediano"]), 2) if r["score_mediano"] is not None else None,
        score_p25=round(float(r["score_p25"]), 2) if r["score_p25"] is not None else None,
        score_p75=round(float(r["score_p75"]), 2) if r["score_p75"] is not None else None,
        media_avaliacao=round(float(r["media_avaliacao"]), 2) if r["media_avaliacao"] is not None else None,
        media_ensino=round(float(r["media_ensino"]), 2) if r["media_ensino"] is not None else None,
        media_pesquisa=round(float(r["media_pesquisa"]), 2) if r["media_pesquisa"] is not None else None,
        media_extensao=round(float(r["media_extensao"]), 2) if r["media_extensao"] is not None else None,
        media_aberto=round(float(r["media_aberto"]), 2) if r["media_aberto"] is not None else None,
        qtd_5_estrelas=int(r["qtd_5_estrelas"] or 0),
        qtd_4_estrelas=int(r["qtd_4_estrelas"] or 0),
        qtd_3_estrelas=int(r["qtd_3_estrelas"] or 0),
        qtd_2_estrelas=int(r["qtd_2_estrelas"] or 0),
        qtd_1_estrela=int(r["qtd_1_estrela"] or 0),
    )


@router.get("/unidades", response_model=UnidadesListResponse)
def list_unidades(
    tipo: Literal["centro", "departamento", "todos"] = Query("todos"),
    q: str | None = Query(None, description="Filtro por nome, sigla ou código da unidade"),
    sort_by: str = Query("score_medio"),
    order: Literal["asc", "desc"] = Query("desc"),
    conn: sqlite3.Connection = Depends(get_db),
) -> UnidadesListResponse:
    """Lista centros e departamentos com métricas agregadas e distribuição de estrelas."""
    if sort_by not in _UNIDADE_SORT_FIELDS:
        raise HTTPException(status_code=422, detail=f"Campo de ordenação inválido: {sort_by}")

    versao = get_active_versao(conn)
    versao_id = str(versao["versao_id"])

    clauses = ["a.versao_id = ?"]
    params: list[Any] = [versao_id]

    if tipo == "centro":
        clauses.append("a.is_centro = 1")
    elif tipo == "departamento":
        clauses.append("a.is_centro = 0")

    if q and q.strip():
        like_term = f"%{q.strip()}%"
        clauses.append("(u.nome_unidade LIKE ? OR COALESCE(u.sigla, '') LIKE ? OR COALESCE(u.codigo, '') LIKE ?)")
        params.extend([like_term, like_term, like_term])

    where_sql = " AND ".join(clauses)
    order_dir = "DESC" if order == "desc" else "ASC"
    sort_col = "u.nome_unidade" if sort_by == "nome_unidade" else f"a.{sort_by}"
    null_order = f"{sort_col} IS NULL ASC, {sort_col} {order_dir}, a.qtd_docentes_elegiveis DESC"

    rows = conn.execute(
        f"""
        SELECT
            a.*,
            u.codigo,
            u.nome_unidade,
            u.sigla,
            u.municipio,
            u.id_centro,
            u.tipo_academica,
            c.nome_unidade AS centro_nome,
            c.sigla AS centro_sigla
        FROM agg_unidade_metricas a
        JOIN dim_unidade u ON u.id_unidade = a.id_unidade
        LEFT JOIN dim_unidade c ON c.id_unidade = u.id_centro
        WHERE {where_sql}
        ORDER BY {null_order}
        """,
        params,
    ).fetchall()

    items = [_row_to_unidade_resumo(r) for r in rows]
    return UnidadesListResponse(versao_id=versao_id, total=len(items), items=items)


@router.get("/unidades/{id_unidade}", response_model=UnidadeDetalheResponse)
def get_unidade_detalhe(
    id_unidade: int,
    conn: sqlite3.Connection = Depends(get_db),
) -> UnidadeDetalheResponse:
    """Retorna detalhes de uma unidade, distribuição 1★–5★ e seus top docentes."""
    versao = get_active_versao(conn)
    versao_id = str(versao["versao_id"])

    row = conn.execute(
        """
        SELECT
            a.*,
            u.codigo,
            u.nome_unidade,
            u.sigla,
            u.municipio,
            u.id_centro,
            u.tipo_academica,
            c.nome_unidade AS centro_nome,
            c.sigla AS centro_sigla
        FROM agg_unidade_metricas a
        JOIN dim_unidade u ON u.id_unidade = a.id_unidade
        LEFT JOIN dim_unidade c ON c.id_unidade = u.id_centro
        WHERE a.id_unidade = ? AND a.versao_id = ?
        """,
        (id_unidade, versao_id),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Unidade {id_unidade} não encontrada.")

    unidade = _row_to_unidade_resumo(row)
    dist = {
        "5": unidade.qtd_5_estrelas,
        "4": unidade.qtd_4_estrelas,
        "3": unidade.qtd_3_estrelas,
        "2": unidade.qtd_2_estrelas,
        "1": unidade.qtd_1_estrela,
    }

    doc_rows = conn.execute(
        """
        SELECT r.*
        FROM vw_ranking_atual r
        WHERE r.versao_id = ?
          AND r.is_elegivel_ranking = 1
          AND (r.id_unidade_lotacao = ? OR r.id_centro = ?)
        ORDER BY r.score_final DESC, r.aval_qtd_discentes DESC, r.nome_normalizado ASC
        LIMIT 20
        """,
        (versao_id, id_unidade, id_unidade),
    ).fetchall()

    selos_map = fetch_selos_by_siape(conn, versao_id, [d["siape"] for d in doc_rows])
    top_docentes = [
        row_to_docente_list_item(d, selos_map.get(d["siape"], []))
        for d in doc_rows
    ]

    return UnidadeDetalheResponse(
        versao_id=versao_id,
        unidade=unidade,
        distribuicao_estrelas=dist,
        top_docentes=top_docentes,
    )
