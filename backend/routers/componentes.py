"""Endpoints de busca e histórico por componente curricular (disciplina)."""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.db import get_db, sanitize_fts_query
from backend.schemas import (
    ComponenteDetalheResponse,
    ComponenteDocenteHistorico,
    ComponenteListItem,
    ComponenteOfertaItem,
    ComponentesListResponse,
)

router = APIRouter(tags=["componentes"])


@router.get("/componentes", response_model=ComponentesListResponse)
def list_componentes(
    q: str | None = Query(None, description="Busca FTS5 por código, nome da disciplina ou unidade"),
    nivel: str | None = Query(None, description="Filtro por nível de ensino (ex.: GRADUAÇÃO, STRICTO SENSU)"),
    apenas_com_ofertas: bool = Query(True, description="Priorizar/filtrar componentes com turmas registradas na janela"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    conn: sqlite3.Connection = Depends(get_db),
) -> ComponentesListResponse:
    """Busca componentes curriculares via FTS5 com estatísticas agregadas de ofertas e avaliação."""
    clauses: list[str] = []
    params: list[Any] = []

    if q and q.strip():
        q_clean = q.strip()
        fts_q = sanitize_fts_query(q_clean)
        if fts_q:
            clauses.append(
                "(c.id_componente IN (SELECT id_componente FROM fts_componente WHERE fts_componente MATCH ?) OR UPPER(c.codigo) = UPPER(?))"
            )
            params.extend([fts_q, q_clean])
        else:
            clauses.append("UPPER(c.codigo) = UPPER(?)")
            params.append(q_clean)

    if nivel and nivel.strip():
        clauses.append("UPPER(TRIM(COALESCE(c.nivel, ''))) = UPPER(TRIM(?))")
        params.append(nivel)

    if apenas_com_ofertas:
        clauses.append("COALESCE(agg.qtd_ofertas, 0) > 0")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    agg_cte = """
        WITH comp_agg AS (
            SELECT
                t.id_componente,
                COUNT(DISTINCT t.siape) AS qtd_docentes,
                COUNT(DISTINCT t.id_turma) AS qtd_ofertas,
                MAX(t.ano * 10 + t.periodo) AS ultimo_periodo,
                CASE
                    WHEN SUM(CASE WHEN t.aval_atuacao_media IS NOT NULL THEN COALESCE(t.aval_qtd_discentes, 0) ELSE 0 END) > 0
                    THEN SUM(COALESCE(t.aval_atuacao_media, 0) * COALESCE(t.aval_qtd_discentes, 0))
                         / SUM(CASE WHEN t.aval_atuacao_media IS NOT NULL THEN COALESCE(t.aval_qtd_discentes, 0) ELSE 0 END)
                    ELSE NULL
                END AS aval_atuacao_media_pond
            FROM fato_turma_docente t
            GROUP BY t.id_componente
        )
    """

    total_row = conn.execute(
        f"""
        {agg_cte}
        SELECT COUNT(*) AS total
        FROM dim_componente c
        LEFT JOIN comp_agg agg ON agg.id_componente = c.id_componente
        {where_sql}
        """,
        params,
    ).fetchone()
    total = int(total_row["total"]) if total_row else 0
    total_pages = max(1, (total + page_size - 1) // page_size)
    offset = (page - 1) * page_size

    rows = conn.execute(
        f"""
        {agg_cte}
        SELECT
            c.*,
            COALESCE(agg.qtd_docentes, 0) AS qtd_docentes,
            COALESCE(agg.qtd_ofertas, 0) AS qtd_ofertas,
            agg.ultimo_periodo,
            agg.aval_atuacao_media_pond
        FROM dim_componente c
        LEFT JOIN comp_agg agg ON agg.id_componente = c.id_componente
        {where_sql}
        ORDER BY COALESCE(agg.qtd_ofertas, 0) DESC, c.codigo ASC
        LIMIT ? OFFSET ?
        """,
        [*params, page_size, offset],
    ).fetchall()

    items = [
        ComponenteListItem(
            id_componente=int(r["id_componente"]),
            codigo=r["codigo"],
            nome=r["nome"],
            tipo_componente=r["tipo_componente"],
            nivel=r["nivel"],
            modalidade=r["modalidade"],
            ch_total=round(float(r["ch_total"]), 1) if r["ch_total"] is not None else None,
            unidade_responsavel_nome=r["unidade_responsavel_nome"],
            qtd_docentes=int(r["qtd_docentes"] or 0),
            qtd_ofertas=int(r["qtd_ofertas"] or 0),
            ultimo_periodo=r["ultimo_periodo"],
            aval_atuacao_media_pond=(
                round(float(r["aval_atuacao_media_pond"]), 2)
                if r["aval_atuacao_media_pond"] is not None
                else None
            ),
        )
        for r in rows
    ]

    return ComponentesListResponse(
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        items=items,
    )


@router.get("/componentes/{codigo}", response_model=ComponenteDetalheResponse)
def get_componente_detalhe(
    codigo: str,
    conn: sqlite3.Connection = Depends(get_db),
) -> ComponenteDetalheResponse:
    """Retorna os docentes que ministraram o componente curricular e avaliações específicas."""
    code_clean = codigo.strip()
    comp_row = conn.execute(
        """
        SELECT
            c.*,
            COUNT(DISTINCT t.siape) AS qtd_docentes,
            COUNT(DISTINCT t.id_turma) AS qtd_ofertas,
            MAX(t.ano * 10 + t.periodo) AS ultimo_periodo,
            CASE
                WHEN SUM(CASE WHEN t.aval_atuacao_media IS NOT NULL THEN COALESCE(t.aval_qtd_discentes, 0) ELSE 0 END) > 0
                THEN SUM(COALESCE(t.aval_atuacao_media, 0) * COALESCE(t.aval_qtd_discentes, 0))
                     / SUM(CASE WHEN t.aval_atuacao_media IS NOT NULL THEN COALESCE(t.aval_qtd_discentes, 0) ELSE 0 END)
                ELSE NULL
            END AS aval_atuacao_media_pond
        FROM dim_componente c
        LEFT JOIN fato_turma_docente t ON t.id_componente = c.id_componente
        WHERE UPPER(c.codigo) = UPPER(?)
        GROUP BY c.id_componente
        ORDER BY qtd_ofertas DESC, c.id_componente ASC
        LIMIT 1
        """,
        (code_clean,),
    ).fetchone()

    if comp_row is None and code_clean.isdigit():
        comp_row = conn.execute(
            """
            SELECT
                c.*,
                COUNT(DISTINCT t.siape) AS qtd_docentes,
                COUNT(DISTINCT t.id_turma) AS qtd_ofertas,
                MAX(t.ano * 10 + t.periodo) AS ultimo_periodo,
                CASE
                    WHEN SUM(CASE WHEN t.aval_atuacao_media IS NOT NULL THEN COALESCE(t.aval_qtd_discentes, 0) ELSE 0 END) > 0
                    THEN SUM(COALESCE(t.aval_atuacao_media, 0) * COALESCE(t.aval_qtd_discentes, 0))
                         / SUM(CASE WHEN t.aval_atuacao_media IS NOT NULL THEN COALESCE(t.aval_qtd_discentes, 0) ELSE 0 END)
                    ELSE NULL
                END AS aval_atuacao_media_pond
            FROM dim_componente c
            LEFT JOIN fato_turma_docente t ON t.id_componente = c.id_componente
            WHERE c.id_componente = ?
            GROUP BY c.id_componente
            LIMIT 1
            """,
            (int(code_clean),),
        ).fetchone()

    if comp_row is None:
        raise HTTPException(status_code=404, detail=f"Componente curricular '{codigo}' não encontrado.")

    id_comp = int(comp_row["id_componente"])
    componente = ComponenteListItem(
        id_componente=id_comp,
        codigo=comp_row["codigo"],
        nome=comp_row["nome"],
        tipo_componente=comp_row["tipo_componente"],
        nivel=comp_row["nivel"],
        modalidade=comp_row["modalidade"],
        ch_total=round(float(comp_row["ch_total"]), 1) if comp_row["ch_total"] is not None else None,
        unidade_responsavel_nome=comp_row["unidade_responsavel_nome"],
        qtd_docentes=int(comp_row["qtd_docentes"] or 0),
        qtd_ofertas=int(comp_row["qtd_ofertas"] or 0),
        ultimo_periodo=comp_row["ultimo_periodo"],
        aval_atuacao_media_pond=(
            round(float(comp_row["aval_atuacao_media_pond"]), 2)
            if comp_row["aval_atuacao_media_pond"] is not None
            else None
        ),
    )

    doc_rows = conn.execute(
        """
        SELECT *
        FROM vw_componente_docentes
        WHERE id_componente = ?
        ORDER BY
            aval_atuacao_media_pond IS NULL ASC,
            aval_atuacao_media_pond DESC,
            qtd_ofertas DESC,
            docente_nome ASC
        """,
        (id_comp,),
    ).fetchall()

    docentes = [
        ComponenteDocenteHistorico(
            siape=r["siape"],
            docente_nome=r["docente_nome"],
            docente_lotacao=r["docente_lotacao"],
            is_eaj=bool(r["is_eaj"]),
            is_elegivel_ranking=bool(r["is_elegivel_ranking"]),
            docente_score_final=(
                round(float(r["docente_score_final"]), 2)
                if r["docente_score_final"] is not None
                else None
            ),
            docente_estrelas=r["docente_estrelas"],
            qtd_ofertas=int(r["qtd_ofertas"] or 0),
            primeiro_periodo=int(r["primeiro_periodo"] or 0),
            ultimo_periodo=int(r["ultimo_periodo"] or 0),
            ch_total_ministrada=round(float(r["ch_total_ministrada"] or 0.0), 1),
            discentes_estimados=round(float(r["discentes_estimados"] or 0.0), 1),
            aval_qtd_discentes=int(r["aval_qtd_discentes"] or 0),
            aval_postura_media_pond=(
                round(float(r["aval_postura_media_pond"]), 2)
                if r["aval_postura_media_pond"] is not None
                else None
            ),
            aval_atuacao_media_pond=(
                round(float(r["aval_atuacao_media_pond"]), 2)
                if r["aval_atuacao_media_pond"] is not None
                else None
            ),
            aval_atuacao_dp_pond=(
                round(float(r["aval_atuacao_dp_pond"]), 2)
                if r["aval_atuacao_dp_pond"] is not None
                else None
            ),
        )
        for r in doc_rows
    ]

    oferta_rows = conn.execute(
        """
        SELECT
            t.id_turma, t.ano, t.periodo, t.codigo_turma, t.siape,
            d.nome AS docente_nome, t.ch_dedicada_periodo, t.qtd_matriculados_turma,
            t.aval_qtd_discentes, t.aval_postura_media, t.aval_atuacao_media
        FROM fato_turma_docente t
        JOIN dim_docente d ON d.siape = t.siape
        WHERE t.id_componente = ?
        ORDER BY t.ano DESC, t.periodo DESC, d.nome ASC
        LIMIT 100
        """,
        (id_comp,),
    ).fetchall()

    historico_ofertas = [
        ComponenteOfertaItem(
            id_turma=int(o["id_turma"]),
            ano=int(o["ano"]),
            periodo=int(o["periodo"]),
            codigo_turma=o["codigo_turma"],
            siape=o["siape"],
            docente_nome=o["docente_nome"],
            ch_dedicada_periodo=round(float(o["ch_dedicada_periodo"] or 0.0), 1),
            qtd_matriculados_turma=int(o["qtd_matriculados_turma"] or 0),
            aval_qtd_discentes=o["aval_qtd_discentes"],
            aval_postura_media=round(float(o["aval_postura_media"]), 2) if o["aval_postura_media"] is not None else None,
            aval_atuacao_media=round(float(o["aval_atuacao_media"]), 2) if o["aval_atuacao_media"] is not None else None,
        )
        for o in oferta_rows
    ]

    return ComponenteDetalheResponse(
        componente=componente,
        docentes=docentes,
        historico_ofertas=historico_ofertas,
    )
