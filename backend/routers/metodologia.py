"""Endpoints públicos de metodologia, transparência, cobertura e validação."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from fastapi import APIRouter, Depends

from backend.db import get_db
from backend.routers.docentes import get_active_versao
from backend.schemas import (
    CoberturaInstitucional,
    HistogramaFaixa,
    MetodologiaResponse,
    PesosConfig,
    SeloInfo,
    TabelaMetadado,
)

router = APIRouter(tags=["metodologia"])

_NOTA_ETICA = (
    "Este projeto tem finalidade exclusivamente acadêmica (Ciência de Dados — UFRN) e utiliza "
    "apenas dados públicos abertos (dados.ufrn.br, Portal Público SIGAA, API pública do Novo Lattes, "
    "OpenAlex e ORCID), sem qualquer automação ou contorno de CAPTCHA. Os indicadores refletem "
    "registros administrativos e científicos na janela 2022–2025 e não representam avaliação institucional "
    "oficial nem juízo pessoal sobre docentes."
)


def _safe_json_loads(raw: str | None, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return default


def _is_fts_shadow_table(name: str) -> bool:
    shadow_suffixes = ("_data", "_idx", "_content", "_docsize", "_config")
    return name == "sqlite_sequence" or (
        name.startswith("fts_") and name.endswith(shadow_suffixes)
    )


@router.get("/metodologia", response_model=MetodologiaResponse)
def get_metodologia(
    conn: sqlite3.Connection = Depends(get_db),
) -> MetodologiaResponse:
    """Retorna metodologia oficial, pesos, faixas, selos, histograma, cobertura e validação."""
    versao = get_active_versao(conn)
    versao_id = str(versao["versao_id"])

    pesos_oficiais = PesosConfig(
        avaliacao=float(versao["peso_avaliacao"]),
        ensino=float(versao["peso_ensino"]),
        pesquisa=float(versao["peso_pesquisa"]),
        extensao=float(versao["peso_extensao"]),
        aberto=float(versao["peso_aberto"]),
        is_custom=False,
    )

    faixas_estrelas = _safe_json_loads(versao["cortes_estrelas_json"], [])
    fontes_manifesto = _safe_json_loads(versao["fontes_manifesto_json"], {})
    validacao_estatistica = _safe_json_loads(versao["validacao_json"], None)

    selo_rows = conn.execute("SELECT * FROM dim_selo ORDER BY selo_codigo").fetchall()
    selos_catalogo = [
        SeloInfo(
            selo_codigo=r["selo_codigo"],
            nome=r["nome"],
            categoria=r["categoria"],
            descricao=r["descricao"],
            criterio_regra=r["criterio_regra"],
            icone=r["icone"],
        )
        for r in selo_rows
    ]

    cov_row = conn.execute(
        """
        SELECT
            COUNT(*) AS total_docentes_ativos,
            SUM(CASE WHEN d.is_elegivel_ranking = 1 THEN 1 ELSE 0 END) AS total_elegiveis,
            SUM(CASE WHEN d.is_eaj = 1 THEN 1 ELSE 0 END) AS total_eaj,
            SUM(CASE WHEN d.has_lattes = 1 THEN 1 ELSE 0 END) AS total_com_lattes,
            SUM(CASE WHEN d.is_eaj = 1 AND d.has_lattes = 1 THEN 1 ELSE 0 END) AS total_eaj_com_lattes,
            SUM(CASE WHEN d.has_openalex = 1 THEN 1 ELSE 0 END) AS total_com_openalex,
            SUM(CASE WHEN d.is_eaj = 1 AND d.has_openalex = 1 THEN 1 ELSE 0 END) AS total_eaj_com_openalex,
            SUM(CASE WHEN d.orcid IS NOT NULL AND TRIM(d.orcid) != '' THEN 1 ELSE 0 END) AS total_com_orcid,
            SUM(CASE WHEN f.score_avaliacao IS NOT NULL THEN 1 ELSE 0 END) AS total_com_avaliacao
        FROM dim_docente d
        LEFT JOIN fato_score_docente f ON f.siape = d.siape AND f.versao_id = ?
        """,
        (versao_id,),
    ).fetchone()

    cobertura_banco = CoberturaInstitucional(
        total_docentes_ativos=int(cov_row["total_docentes_ativos"] or 0),
        total_elegiveis=int(cov_row["total_elegiveis"] or 0),
        total_eaj=int(cov_row["total_eaj"] or 0),
        total_com_lattes=int(cov_row["total_com_lattes"] or 0),
        total_eaj_com_lattes=int(cov_row["total_eaj_com_lattes"] or 0),
        total_com_openalex=int(cov_row["total_com_openalex"] or 0),
        total_eaj_com_openalex=int(cov_row["total_eaj_com_openalex"] or 0),
        total_com_orcid=int(cov_row["total_com_orcid"] or 0),
        total_com_avaliacao=int(cov_row["total_com_avaliacao"] or 0),
    )

    hist_rows = conn.execute(
        "SELECT * FROM vw_metodologia_distribuicao WHERE versao_id = ? ORDER BY faixa_inicio ASC",
        (versao_id,),
    ).fetchall()
    histograma_scores = [
        HistogramaFaixa(
            faixa_inicio=int(h["faixa_inicio"]),
            faixa_fim=int(h["faixa_fim"]),
            label=f"{int(h['faixa_inicio'])}–{int(h['faixa_fim'])}",
            qtd_docentes=int(h["qtd_docentes"] or 0),
            qtd_docentes_eaj=int(h["qtd_docentes_eaj"] or 0),
            qtd_5_estrelas=int(h["qtd_5_estrelas"] or 0),
            qtd_4_estrelas=int(h["qtd_4_estrelas"] or 0),
            qtd_3_estrelas=int(h["qtd_3_estrelas"] or 0),
            qtd_2_estrelas=int(h["qtd_2_estrelas"] or 0),
            qtd_1_estrela=int(h["qtd_1_estrela"] or 0),
        )
        for h in hist_rows
    ]

    star_rows = conn.execute(
        """
        SELECT
            f.estrelas,
            COUNT(*) AS qtd_geral,
            SUM(CASE WHEN d.is_eaj = 1 THEN 1 ELSE 0 END) AS qtd_eaj
        FROM fato_score_docente f
        JOIN dim_docente d ON d.siape = f.siape
        WHERE f.versao_id = ? AND d.is_elegivel_ranking = 1
        GROUP BY f.estrelas
        """,
        (versao_id,),
    ).fetchall()

    dist_geral = {str(i): 0 for i in range(1, 6)}
    dist_eaj = {str(i): 0 for i in range(1, 6)}
    for sr in star_rows:
        key = str(int(sr["estrelas"]))
        if key in dist_geral:
            dist_geral[key] = int(sr["qtd_geral"] or 0)
            dist_eaj[key] = int(sr["qtd_eaj"] or 0)

    master_rows = conn.execute(
        """
        SELECT name, type, sql
        FROM sqlite_master
        WHERE type IN ('table', 'view')
        ORDER BY CASE type WHEN 'table' THEN 0 ELSE 1 END, name ASC
        """
    ).fetchall()

    banco_metadados: list[TabelaMetadado] = []
    for mr in master_rows:
        name = str(mr["name"])
        if _is_fts_shadow_table(name):
            continue
        tipo = "fts5" if (mr["sql"] and "VIRTUAL TABLE" in mr["sql"].upper()) else str(mr["type"])
        cnt_row = conn.execute(f'SELECT COUNT(*) AS cnt FROM "{name}"').fetchone()
        banco_metadados.append(
            TabelaMetadado(nome=name, tipo=tipo, linhas=int(cnt_row["cnt"]) if cnt_row else 0)
        )

    return MetodologiaResponse(
        versao_id=versao_id,
        janela_inicio=int(versao["janela_inicio"]),
        janela_fim=int(versao["janela_fim"]),
        data_execucao_etl=str(versao["data_execucao_etl"]),
        pesos_oficiais=pesos_oficiais,
        shrinkage_m=int(versao["shrinkage_m"]),
        faixas_estrelas=faixas_estrelas,
        selos_catalogo=selos_catalogo,
        fontes_manifesto=fontes_manifesto,
        cobertura_banco=cobertura_banco,
        histograma_scores=histograma_scores,
        distribuicao_estrelas=dist_geral,
        distribuicao_estrelas_eaj=dist_eaj,
        validacao_estatistica=validacao_estatistica,
        banco_metadados=banco_metadados,
        nota_etica=_NOTA_ETICA,
    )
