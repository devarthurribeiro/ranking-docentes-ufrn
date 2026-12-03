"""Validação estatística externa e análise de sensibilidade do Ranking dos Docentes da UFRN.

Computa:
1. Validação convergente externa: correlação de Spearman entre `score_final` e
   `avaliacoes-de-desempenho-de-docentes.pontuacao_total` (variável externa fora da fórmula).
2. Análise de sensibilidade de pesos (+/- 5 p.p. em cada pilar principal):
   estabilidade ordinal via Kendall's tau (global e Top 100).
3. Análise de sensibilidade do parâmetro de Shrinkage Bayesiano (m in {15, 30, 50}):
   estabilidade ordinal via Kendall's tau em score_avaliacao e score_final.
4. Resumo comparativo UFRN Geral vs. EAJ-UFRN (incluindo checagem do docente de referência).

Grava `data/gold/validacao_estatistica.json` e atualiza `metodologia_versao.validacao_json`.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import kendalltau, spearmanr

from etl.config import (
    DB_PATH,
    EAJ_REFERENCE_SIAPE,
    GOLD_PARQUET_DIR,
    PESOS_OFICIAIS,
    SHRINKAGE_M,
    SILVER_DIR,
    VALIDACAO_ESTATISTICA_PATH,
    VERSAO_ID,
)
from etl.gold_scoring import (
    compute_bayesian_evaluation_score,
    compute_dynamic_final_score,
)
from etl.utils import write_json_cache

logger = logging.getLogger(__name__)


def _recompute_scores_with_weights(df: pd.DataFrame, weights: dict[str, float]) -> np.ndarray:
    out = np.zeros(len(df), dtype=float)
    for i, row in enumerate(df.itertuples(index=False)):
        s_av = None if pd.isna(row.score_avaliacao) else float(row.score_avaliacao)
        sf, _, _ = compute_dynamic_final_score(
            s_av,
            float(row.score_ensino),
            float(row.score_pesquisa),
            float(row.score_extensao),
            float(row.score_aberto),
            weights,
        )
        out[i] = sf
    return out


def _perturbed_weights(base: dict[str, float], key: str, delta: float) -> dict[str, float]:
    """Perturba `key` em `delta` e renormaliza os demais proporcionalmente para somar 1.0."""
    new_w = dict(base)
    target = max(0.01, min(0.80, base[key] + delta))
    rem_target = 1.0 - target
    rem_base = sum(v for k, v in base.items() if k != key)
    new_w[key] = target
    for k in base:
        if k != key:
            new_w[k] = rem_target * (base[k] / rem_base)
    return new_w


def run_statistical_validation(
    silver_dir: Path = SILVER_DIR,
    gold_parquet_dir: Path = GOLD_PARQUET_DIR,
    db_path: Path = DB_PATH,
    output_path: Path = VALIDACAO_ESTATISTICA_PATH,
) -> dict[str, Any]:
    """Executa todas as validações estatísticas e persiste no JSON e no SQLite."""
    df_doc = pd.read_parquet(gold_parquet_dir / "dim_docente.parquet")
    df_score = pd.read_parquet(gold_parquet_dir / "fato_score_docente.parquet")
    df = df_doc.merge(df_score, on="siape", how="inner")
    elig = df[df["is_elegivel_ranking"] == 1].copy().reset_index(drop=True)

    # 1. Validação externa convergente (Spearman vs. avaliacoes-de-desempenho-de-docentes)
    spearman_res: dict[str, Any] = {
        "variavel_externa": "avaliacoes-de-desempenho-de-docentes.pontuacao_total",
        "n_pareados": 0,
        "spearman_rho": None,
        "p_value": None,
        "interpretacao": "Base externa indisponível",
    }
    desemp_path = silver_dir / "desempenho_validacao.parquet"
    if desemp_path.exists():
        df_desemp = pd.read_parquet(desemp_path)
        joined = elig[["siape", "score_final", "score_pesquisa", "score_ensino"]].merge(
            df_desemp, on="siape", how="inner"
        )
        joined = joined.dropna(subset=["score_final", "pontuacao_total"])
        if len(joined) >= 10:
            rho, pval = spearmanr(joined["score_final"], joined["pontuacao_total"])
            spearman_res = {
                "variavel_externa": "avaliacoes-de-desempenho-de-docentes.pontuacao_total",
                "n_pareados": int(len(joined)),
                "spearman_rho": round(float(rho), 4),
                "p_value": float(f"{pval:.3e}"),
                "interpretacao": (
                    "Correlação positiva estatisticamente significativa com a pontuação oficial de progressão "
                    "docente da UFRN (usada exclusivamente para validação externa, sem vazamento na fórmula)."
                    if rho > 0 and pval < 0.05
                    else "Correlação fraca ou não significativa observada na amostra."
                ),
            }

    # 2. Análise de sensibilidade de pesos (+/- 5 p.p.) via Kendall's tau
    base_scores = elig["score_final"].to_numpy(dtype=float)
    top100_idx = np.argsort(-base_scores)[: min(100, len(elig))]
    weight_sensitivity: list[dict[str, Any]] = []

    for pillar in ("avaliacao", "ensino", "pesquisa", "extensao"):
        for delta in (-0.05, 0.05):
            w_alt = _perturbed_weights(PESOS_OFICIAIS, pillar, delta)
            alt_scores = _recompute_scores_with_weights(elig, w_alt)
            tau_all, _ = kendalltau(base_scores, alt_scores)
            tau_top, _ = kendalltau(base_scores[top100_idx], alt_scores[top100_idx])
            alt_top100_set = set(np.argsort(-alt_scores)[: min(100, len(elig))])
            overlap = len(set(top100_idx) & alt_top100_set)
            weight_sensitivity.append(
                {
                    "cenario": f"{pillar} {'+' if delta > 0 else ''}{int(delta * 100)} p.p.",
                    "pilar": pillar,
                    "delta_pp": int(delta * 100),
                    "kendall_tau_global": round(float(tau_all), 4),
                    "kendall_tau_top100": round(float(tau_top), 4),
                    "sobreposicao_top100_pct": round(100.0 * overlap / max(1, len(top100_idx)), 1),
                }
            )

    # 3. Análise de sensibilidade do Shrinkage Bayesiano (m in {15, 30, 50})
    eval_valid = elig[(elig["aval_qtd_discentes"] > 0) & elig["aval_media_bruta"].notna()]
    prior_global = (
        float(
            np.sum(eval_valid["aval_qtd_discentes"] * eval_valid["aval_media_bruta"])
            / np.sum(eval_valid["aval_qtd_discentes"])
        )
        if not eval_valid.empty
        else 8.5
    )
    dp_med = float(eval_valid["aval_dp_medio"].dropna().median()) if not eval_valid.empty else 1.5

    shrinkage_sensitivity: list[dict[str, Any]] = []
    for m_alt in (15, 30, 50):
        alt_final = np.zeros(len(elig), dtype=float)
        for i, row in enumerate(elig.itertuples(index=False)):
            n_d = int(row.aval_qtd_discentes)
            m_b = None if pd.isna(row.aval_media_bruta) else float(row.aval_media_bruta)
            dp_i = None if pd.isna(row.aval_dp_medio) else float(row.aval_dp_medio)
            _, s_av_alt = compute_bayesian_evaluation_score(m_b, n_d, prior_global, dp_i, dp_med, m_alt)
            sf_alt, _, _ = compute_dynamic_final_score(
                s_av_alt,
                float(row.score_ensino),
                float(row.score_pesquisa),
                float(row.score_extensao),
                float(row.score_aberto),
                PESOS_OFICIAIS,
            )
            alt_final[i] = sf_alt
        tau_m, _ = kendalltau(base_scores, alt_final)
        shrinkage_sensitivity.append(
            {
                "shrinkage_m": m_alt,
                "referencia_oficial": m_alt == SHRINKAGE_M,
                "kendall_tau_score_final": round(float(tau_m), 4),
            }
        )

    # 4. Resumo Geral UFRN + EAJ-UFRN
    eaj_all = df[df["is_eaj"] == 1]
    eaj_elig = elig[elig["is_eaj"] == 1]
    ref_row = df[df["siape"] == EAJ_REFERENCE_SIAPE]
    ref_summary = None
    if not ref_row.empty:
        r = ref_row.iloc[0]
        ref_summary = {
            "siape": str(r["siape"]),
            "nome": str(r["nome"]),
            "id_lattes": None if pd.isna(r["id_lattes"]) else str(r["id_lattes"]),
            "has_lattes": bool(r["has_lattes"]),
            "has_openalex": bool(r["has_openalex"]),
            "score_final": float(r["score_final"]),
            "estrelas": int(r["estrelas"]),
            "rank_geral": None if pd.isna(r["rank_geral"]) else int(r["rank_geral"]),
            "rank_centro": None if pd.isna(r["rank_centro"]) else int(r["rank_centro"]),
        }

    estrelas_dist = {
        str(k): int((elig["estrelas"] == k).sum()) for k in (5, 4, 3, 2, 1)
    }

    report: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "versao_id": VERSAO_ID,
        "resumo_ufrn": {
            "total_docentes_ativos": int(len(df)),
            "total_elegiveis": int(len(elig)),
            "score_medio": round(float(elig["score_final"].mean()), 2) if not elig.empty else None,
            "score_mediano": round(float(elig["score_final"].median()), 2) if not elig.empty else None,
            "score_dp": round(float(elig["score_final"].std()), 2) if not elig.empty else None,
            "score_p25": round(float(np.percentile(elig["score_final"], 25)), 2) if not elig.empty else None,
            "score_p75": round(float(np.percentile(elig["score_final"], 75)), 2) if not elig.empty else None,
            "distribuicao_estrelas": estrelas_dist,
            "pct_com_avaliacao_discente": round(100.0 * float(elig["score_avaliacao"].notna().mean()), 1) if not elig.empty else 0.0,
        },
        "resumo_eaj": {
            "total_docentes_eaj": int(len(eaj_all)),
            "total_elegiveis_eaj": int(len(eaj_elig)),
            "com_lattes": int(eaj_all["has_lattes"].sum()),
            "com_openalex": int(eaj_all["has_openalex"].sum()),
            "cobertura_lattes_pct": round(100.0 * float(eaj_all["has_lattes"].mean()), 1) if not eaj_all.empty else 0.0,
            "cobertura_openalex_pct": round(100.0 * float(eaj_all["has_openalex"].mean()), 1) if not eaj_all.empty else 0.0,
            "score_medio_eaj": round(float(eaj_elig["score_final"].mean()), 2) if not eaj_elig.empty else None,
            "score_mediano_eaj": round(float(eaj_elig["score_final"].median()), 2) if not eaj_elig.empty else None,
            "docente_referencia": ref_summary,
        },
        "validacao_externa": spearman_res,
        "sensibilidade_pesos": weight_sensitivity,
        "sensibilidade_shrinkage": shrinkage_sensitivity,
        "tau_medio_pesos_global": round(
            float(np.mean([x["kendall_tau_global"] for x in weight_sensitivity])), 4
        ) if weight_sensitivity else None,
    }

    write_json_cache(output_path, report)

    # Atualiza metodologia_versao.validacao_json no SQLite e no Parquet
    if db_path.exists():
        conn = sqlite3.connect(str(db_path))
        try:
            conn.execute(
                "UPDATE metodologia_versao SET validacao_json = ? WHERE versao_id = ?",
                (json.dumps(report, ensure_ascii=False), VERSAO_ID),
            )
            conn.commit()
        finally:
            conn.close()

    mv_pq = gold_parquet_dir / "metodologia_versao.parquet"
    if mv_pq.exists():
        df_mv = pd.read_parquet(mv_pq)
        df_mv["validacao_json"] = json.dumps(report, ensure_ascii=False)
        df_mv.to_parquet(mv_pq, index=False)

    logger.info(
        "Validação estatística concluída: Spearman rho=%s (n=%d) | Kendall tau médio pesos=%s | EAJ Lattes=%.1f%%",
        spearman_res.get("spearman_rho"),
        spearman_res.get("n_pareados", 0),
        report.get("tau_medio_pesos_global"),
        report["resumo_eaj"]["cobertura_lattes_pct"],
    )
    return report


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    run_statistical_validation()
