"""Motor matemático e estatístico de pontuação (Camada Silver -> Gold).

Implementa a metodologia pública v1.0 do Ranking dos Docentes da UFRN:
- Elegibilidade transparente e anualização por tempo efetivo T_i
- Shrinkage Bayesiano Empírico (m=30) em Avaliação Discente
- Operador robusto híbrido Phi_c(x_i) (60% escala global + 40% ECDF intra-centro)
- Fusão anti-duplicação (MAX) entre SIGAA, Novo Lattes e OpenAlex
- Renormalização dinâmica de pesos quando Avaliação Discente é ausente (NULL)
- Faixas absolutas 1★–5★ com cláusula de equilíbrio + 9 selos positivos
"""

from __future__ import annotations

import json
import logging
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from etl.config import (
    FAIXAS_ESTRELAS,
    FATOR_JORNADA,
    GOLD_DIR,
    GOLD_PARQUET_DIR,
    JANELA_FIM,
    JANELA_INICIO,
    MANIFEST_ENRICHMENT_PATH,
    MANIFEST_UFRN_PATH,
    PESOS_OFICIAIS,
    SELOS_CATALOGO,
    SHRINKAGE_M,
    SILVER_DIR,
    VERSAO_ID,
)
from etl.utils import norm_name, read_json_cache

logger = logging.getLogger(__name__)

MIN_CENTER_SIZE_FOR_STRATUM = 15


# ---------------------------------------------------------------------------
# Funções matemáticas puras (testáveis isoladamente em tests/test_etl_scoring.py)
# ---------------------------------------------------------------------------


def compute_effective_years(
    admissao: str | date | None,
    dias_afastamento: float = 0.0,
    janela_inicio: int = JANELA_INICIO,
    janela_fim: int = JANELA_FIM,
) -> tuple[float, float]:
    """Retorna (T_i_clipped_1_4, dias_ativos_reais) dentro da janela [inicio, fim]."""
    win_start = date(janela_inicio, 1, 1)
    win_end = date(janela_fim, 12, 31)
    max_years = float(janela_fim - janela_inicio + 1)

    start = win_start
    if admissao:
        if isinstance(admissao, date):
            adm_date = admissao
        else:
            try:
                adm_date = date.fromisoformat(str(admissao)[:10])
            except ValueError:
                adm_date = win_start
        if adm_date > win_start:
            start = adm_date

    if start > win_end:
        return 1.0, 0.0

    gross_days = (win_end - start).days + 1
    net_days = max(0.0, float(gross_days) - max(0.0, float(dias_afastamento or 0.0)))
    t_years = float(np.clip(net_days / 365.25, 1.0, max_years))
    return t_years, net_days


def get_jornada_factor(tipo_jornada: str | None) -> float:
    """Retorna fator de ajuste de carga horária de ensino por regime de trabalho."""
    if not tipo_jornada:
        return 1.0
    txt = str(tipo_jornada).strip()
    if txt in FATOR_JORNADA:
        return FATOR_JORNADA[txt]
    norm = norm_name(txt)
    if "20" in norm:
        return 0.50
    if "40" in norm and "EXCLUSIV" not in norm:
        return 0.85
    return 1.00


def compute_bayesian_evaluation_score(
    media_bruta: float | None,
    qtd_discentes: int,
    prior_mean: float,
    dp_medio: float | None = None,
    dp_median: float = 1.5,
    shrinkage_m: int = SHRINKAGE_M,
) -> tuple[float | None, float | None]:
    """Calcula (nota_bayesiana_0_10, score_avaliacao_0_100) com penalidade leve de dispersão."""
    if media_bruta is None or np.isnan(media_bruta) or qtd_discentes <= 0:
        return None, None
    n = float(qtd_discentes)
    m = float(shrinkage_m)
    r_hat = (n * float(media_bruta) + m * float(prior_mean)) / (n + m)
    r_hat = float(np.clip(r_hat, 0.0, 10.0))

    penalty = 0.0
    if dp_medio is not None and not np.isnan(dp_medio):
        penalty = min(5.0, 2.0 * max(0.0, float(dp_medio) - float(dp_median)))

    score = float(np.clip(10.0 * r_hat - penalty, 0.0, 100.0))
    return round(r_hat, 4), round(score, 2)


def compute_hybrid_phi(
    raw_values: np.ndarray,
    t_years: np.ndarray,
    centers: np.ndarray,
    eligible_mask: np.ndarray,
    global_weight: float = 0.60,
    center_weight: float = 0.40,
) -> np.ndarray:
    """Operador anti-viés Phi_c(x_i) em [0, 100]:

    1. Taxa anualizada v_i = max(0, x_i) / T_i
    2. Retornos decrescentes y_i = ln(1 + v_i)
    3. Winsorização P99 calculada sobre docentes elegíveis
    4. Combinação 60% escala global (y* / P95_elig) + 40% ECDF intra-centro (para v_i > 0)
    """
    n = len(raw_values)
    if n == 0:
        return np.zeros(0, dtype=float)

    x = np.maximum(0.0, np.nan_to_num(raw_values.astype(float), nan=0.0, posinf=0.0, neginf=0.0))
    t = np.maximum(1.0, np.nan_to_num(t_years.astype(float), nan=1.0, posinf=4.0, neginf=1.0))
    v = x / t
    y = np.log1p(v)

    ref_mask = eligible_mask.astype(bool)
    if not np.any(ref_mask):
        ref_mask = np.ones(n, dtype=bool)
    y_ref = y[ref_mask]

    if np.max(y_ref) <= 0.0:
        return np.zeros(n, dtype=float)

    p99 = float(np.percentile(y_ref, 99))
    if p99 <= 0.0:
        p99 = float(np.max(y_ref))
    y_win = np.minimum(y, p99)
    y_win_ref = y_win[ref_mask]

    scale_ref = float(np.percentile(y_win_ref, 95))
    if scale_ref <= 0.0:
        scale_ref = float(np.percentile(y_win_ref, 99))
    if scale_ref <= 0.0:
        scale_ref = float(np.max(y_win_ref))

    if scale_ref <= 0.0:
        g_score = np.zeros(n, dtype=float)
    else:
        g_score = np.where(v > 0.0, np.clip(100.0 * (y_win / scale_ref), 0.0, 100.0), 0.0)

    # ECDF global de referência (fallback para centros muito pequenos)
    y_sorted_global = np.sort(y_win_ref)

    def _ecdf_pct(val: float, sorted_ref: np.ndarray) -> float:
        if len(sorted_ref) == 0:
            return 0.0
        # Percentil médio (mid-rank) para empates
        left = int(np.searchsorted(sorted_ref, val, side="left"))
        right = int(np.searchsorted(sorted_ref, val, side="right"))
        return 100.0 * (0.5 * (left + right)) / float(len(sorted_ref))

    # Pré-computa arrays ordenados por centro sobre os docentes elegíveis
    center_sorted: dict[Any, np.ndarray] = {}
    unique_centers = pd.unique(centers)
    for c in unique_centers:
        if pd.isna(c):
            continue
        c_mask = ref_mask & (centers == c)
        if int(np.sum(c_mask)) >= MIN_CENTER_SIZE_FOR_STRATUM:
            arr = np.sort(y_win[c_mask])
            if np.max(arr) > 0.0:
                center_sorted[c] = arr

    p_score = np.zeros(n, dtype=float)
    for i in range(n):
        if v[i] <= 0.0:
            p_score[i] = 0.0
            continue
        c = centers[i]
        ref_arr = center_sorted.get(c, y_sorted_global)
        p_score[i] = _ecdf_pct(float(y_win[i]), ref_arr)

    phi = np.clip(global_weight * g_score + center_weight * p_score, 0.0, 100.0)
    return np.round(phi, 4)


def compute_dynamic_final_score(
    score_avaliacao: float | None,
    score_ensino: float,
    score_pesquisa: float,
    score_extensao: float,
    score_aberto: float,
    pesos: dict[str, float] | None = None,
) -> tuple[float, dict[str, float], float]:
    """Calcula score final com renormalização dinâmica quando score_avaliacao é None.

    Retorna (score_final, contribuicoes_por_pilar, cobertura_dados_pct).
    """
    w = pesos or PESOS_OFICIAIS
    valores: dict[str, float | None] = {
        "avaliacao": score_avaliacao,
        "ensino": float(score_ensino),
        "pesquisa": float(score_pesquisa),
        "extensao": float(score_extensao),
        "aberto": float(score_aberto),
    }
    total_w_all = sum(w.values())
    active_w = {k: float(w[k]) for k, val in valores.items() if val is not None and not np.isnan(val)}
    sum_active_w = sum(active_w.values())

    if sum_active_w <= 0.0:
        return 0.0, {k: 0.0 for k in w}, 0.0

    contribs: dict[str, float] = {}
    total_score = 0.0
    for k in w:
        val = valores[k]
        if val is None or np.isnan(val):
            contribs[k] = 0.0
        else:
            eff_w = active_w[k] / sum_active_w
            c = float(val) * eff_w
            contribs[k] = round(c, 2)
            total_score += c

    score_final = round(float(np.clip(total_score, 0.0, 100.0)), 2)
    cobertura_pct = round(100.0 * sum_active_w / total_w_all, 1) if total_w_all > 0 else 0.0
    return score_final, contribs, cobertura_pct


def compute_star_rating(score_final: float, pilares_acima_60: int) -> int:
    """Converte score final (0..100) + cláusula de equilíbrio em estrelas (1..5)."""
    if score_final >= 80.0 and pilares_acima_60 >= 3:
        return 5
    if score_final >= 65.0:
        return 4
    if score_final >= 50.0:
        return 3
    if score_final >= 35.0:
        return 2
    return 1


# ---------------------------------------------------------------------------
# Orquestração Silver -> Gold
# ---------------------------------------------------------------------------


def _evaluate_eligibility(row: pd.Series) -> tuple[int, str]:
    """Define elegibilidade ao Ranking Principal sem penalizar injustamente."""
    vinculo_norm = norm_name(str(row.get("vinculo") or ""))
    if vinculo_norm != "ATIVO PERMANENTE":
        v_raw = str(row.get("vinculo") or "Não efetivo").strip()
        return 0, f"Vínculo {v_raw} (fora do quadro permanente)"

    admissao_str = str(row.get("admissao") or "").strip()
    if admissao_str:
        try:
            adm_dt = date.fromisoformat(admissao_str[:10])
            if adm_dt > date(JANELA_FIM - 1, 12, 31):
                return 0, "Em formação / recém-ingresso (< 1 ano na janela)"
        except ValueError:
            pass

    if float(row.get("dias_ativos_janela", 0.0)) < 180.0:
        return 0, "Afastamento prolongado na janela 2022–2025"

    # Evidência de atividade acadêmica por pilar
    has_aval = int(row.get("aval_qtd_discentes", 0)) > 0
    has_ens = (
        float(row.get("ens_ch_total", 0.0)) > 0
        or int(row.get("ens_orientacoes_total", 0)) > 0
        or int(row.get("ens_projetos_ensino", 0)) > 0
    )
    has_pesq = (
        int(row.get("pesq_projetos_coord", 0)) > 0
        or int(row.get("pesq_projetos_part", 0)) > 0
        or int(row.get("pesq_bolsistas_ic", 0)) > 0
        or int(row.get("pesq_grupos_liderados", 0)) > 0
        or int(row.get("pesq_obras_openalex", 0)) > 0
        or int(row.get("lattes_artigos_periodicos", 0)) > 0
        or int(row.get("lattes_livros", 0)) > 0
        or int(row.get("lattes_capitulos", 0)) > 0
        or int(row.get("lattes_prod_tecnica", 0)) > 0
        or int(row.get("lattes_patentes", 0)) > 0
        or int(row.get("lattes_prod_cultural", 0)) > 0
    )
    has_ext = int(row.get("ext_acoes_total", 0)) > 0
    has_gestao_ab = (
        float(row.get("gestao_meses_funcao", 0.0)) > 0
        or bool(row.get("orcid"))
        or bool(row.get("has_lattes"))
    )

    pilares_ativos = sum([has_aval, has_ens, has_pesq, has_ext, has_gestao_ab])
    any_core = has_aval or has_ens or has_pesq or has_ext or float(row.get("gestao_meses_funcao", 0.0)) > 0
    if not any_core:
        return 0, "Sem atividade acadêmica registrada em 2022–2025"
    if pilares_ativos < 2:
        return 0, "Histórico insuficiente (< 2 pilares com evidência)"

    return 1, "ELEGIVEL"


def _build_fontes_manifesto(df_doc: pd.DataFrame) -> dict[str, Any]:
    """Compila manifesto público das fontes e cobertura real para /metodologia."""
    m_ufrn = read_json_cache(MANIFEST_UFRN_PATH) or {}
    m_enrich = read_json_cache(MANIFEST_ENRICHMENT_PATH) or {}
    total = int(len(df_doc))
    elegiveis = int(df_doc["is_elegivel_ranking"].sum())
    eaj_df = df_doc[df_doc["is_eaj"] == 1]
    eaj_total = int(len(eaj_df))
    eaj_lattes = int(eaj_df["has_lattes"].sum()) if eaj_total else 0
    eaj_openalex = int(eaj_df["has_openalex"].sum()) if eaj_total else 0

    return {
        "dados_ufrn_coleta": m_ufrn.get("generated_at"),
        "dados_ufrn_datasets_total": len(m_ufrn.get("datasets", {})) if isinstance(m_ufrn.get("datasets"), dict) else len(m_ufrn.get("datasets", [])),
        "enrichment_scope": m_enrich.get("enrich_scope", "eaj"),
        "enrichment_coleta": m_enrich.get("generated_at"),
        "total_docentes_ativos": total,
        "total_docentes_elegiveis": elegiveis,
        "total_com_lattes": int(df_doc["has_lattes"].sum()),
        "total_com_openalex": int(df_doc["has_openalex"].sum()),
        "total_com_orcid": int(df_doc["orcid"].notna().sum()),
        "eaj_total_docentes": eaj_total,
        "eaj_com_lattes": eaj_lattes,
        "eaj_cobertura_lattes_pct": round(100.0 * eaj_lattes / eaj_total, 1) if eaj_total else 0.0,
        "eaj_com_openalex": eaj_openalex,
        "eaj_cobertura_openalex_pct": round(100.0 * eaj_openalex / eaj_total, 1) if eaj_total else 0.0,
        "politica_etica": (
            "Coleta 100% restrita a bases abertas (dados.ufrn.br, SIGAA público por SIAPE, "
            "endpoints REST abertos do Novo Lattes por ID de 16 dígitos, OpenAlex e ORCID). "
            "Endpoints protegidos por reCAPTCHA (ex.: busca textual do Lattes) nunca são automatizados."
        ),
        "datasets_descartados": [
            {"slug": "projetos-de-pesquisa", "motivo": "id_coordenador vazio em >99% das linhas e série cessa em 2019"},
            {"slug": "indicadores-de-pesquisa", "motivo": "Série congelada em 2020 (substituída por OpenAlex + Novo Lattes 2022–2025)"},
            {"slug": "orientacoes-docentes", "motivo": "Série congelada em 2020 (substituída por trabalhos-de-conclusao-de-curso + Novo Lattes)"},
            {"slug": "planos-individuais-docentes", "motivo": "Série congelada em 2021.2"},
        ],
    }


def compute_gold_scores_from_silver(
    silver_dir: Path = SILVER_DIR,
    gold_parquet_dir: Path = GOLD_PARQUET_DIR,
    shrinkage_m: int = SHRINKAGE_M,
    pesos: dict[str, float] | None = None,
) -> dict[str, pd.DataFrame]:
    """Executa toda a modelagem estatística Gold e retorna os DataFrames finais."""
    gold_parquet_dir.mkdir(parents=True, exist_ok=True)
    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    w = pesos or PESOS_OFICIAIS

    df_uni = pd.read_parquet(silver_dir / "dim_unidade.parquet")
    df_doc_base = pd.read_parquet(silver_dir / "dim_docente_base.parquet")
    df_bridge = pd.read_parquet(silver_dir / "docente_id_bridge.parquet")
    df_comp = pd.read_parquet(silver_dir / "dim_componente.parquet")
    df_aval_sem = pd.read_parquet(silver_dir / "fato_avaliacao_semestral.parquet")
    df_turma_doc = pd.read_parquet(silver_dir / "fato_turma_docente.parquet")
    df_prod_anual = pd.read_parquet(silver_dir / "fato_producao_anual.parquet")
    df_evid = pd.read_parquet(silver_dir / "fato_atividade_destaque.parquet")
    df_met = pd.read_parquet(silver_dir / "docente_metricas_janela.parquet")

    df = df_doc_base.merge(df_met, on="siape", how="left")

    # Preenche colunas numéricas ausentes com 0 (exceto médias de avaliação que ficam NaN)
    zero_int_cols = [
        "aval_qtd_turmas", "aval_qtd_discentes",
        "ens_qtd_turmas", "ens_orientacoes_grad", "ens_orientacoes_esp",
        "ens_orientacoes_mest", "ens_orientacoes_dout", "ens_orientacoes_posdoc",
        "ens_projetos_ensino", "ens_multinivel",
        "pesq_projetos_coord", "pesq_projetos_part", "pesq_bolsistas_ic",
        "pesq_grupos_liderados", "pesq_grupos_consolidados",
        "pesq_obras_openalex", "pesq_citacoes_openalex",
        "lattes_artigos_periodicos", "lattes_artigos_jcr", "lattes_livros",
        "lattes_capitulos", "lattes_anais_completos", "lattes_prod_tecnica",
        "lattes_patentes", "lattes_prod_cultural", "lattes_orient_mest",
        "lattes_orient_dout", "lattes_orient_posdoc", "lattes_h_scopus",
        "lattes_h_wos", "lattes_citacoes_scholar", "lattes_has_public_links",
        "ext_acoes_total", "ext_publico_externo", "ext_discentes_bolsas",
        "ext_produtos_total", "gestao_qtd_funcoes",
    ]
    zero_float_cols = [
        "dias_afastamento_janela", "ens_ch_total", "ens_discentes_rateados",
        "pesq_pct_open_access", "ext_acoes_ponderadas", "gestao_meses_funcao",
    ]
    for col in zero_int_cols:
        if col not in df.columns:
            df[col] = 0
        df[col] = df[col].fillna(0).astype(int)
    for col in zero_float_cols:
        if col not in df.columns:
            df[col] = 0.0
        df[col] = df[col].fillna(0.0).astype(float)

    # Fusão anti-duplicação (MAX) de orientações pós-graduação SIGAA x Novo Lattes
    df["orient_mest_fused"] = np.maximum(df["ens_orientacoes_mest"], df["lattes_orient_mest"])
    df["orient_dout_fused"] = np.maximum(df["ens_orientacoes_dout"], df["lattes_orient_dout"])
    df["orient_posdoc_fused"] = np.maximum(df["ens_orientacoes_posdoc"], df["lattes_orient_posdoc"])
    df["ens_orientacoes_pos"] = df["orient_mest_fused"] + df["orient_dout_fused"] + df["orient_posdoc_fused"]
    df["ens_orientacoes_total"] = df["ens_orientacoes_grad"] + df["ens_orientacoes_esp"] + df["ens_orientacoes_pos"]
    df["lattes_orientacoes_pos"] = df["lattes_orient_mest"] + df["lattes_orient_dout"] + df["lattes_orient_posdoc"]
    df["lattes_livros_capitulos"] = df["lattes_livros"] + df["lattes_capitulos"]

    # 1. Tempo efetivo na janela T_i e Elegibilidade
    eff_res = [
        compute_effective_years(adm, afast)
        for adm, afast in zip(df["admissao"], df["dias_afastamento_janela"])
    ]
    df["anos_ativos_janela"] = [round(r[0], 2) for r in eff_res]
    df["dias_ativos_janela"] = [r[1] for r in eff_res]

    elig_res = [_evaluate_eligibility(row) for _, row in df.iterrows()]
    df["is_elegivel_ranking"] = [r[0] for r in elig_res]
    df["elegibilidade_motivo"] = [r[1] for r in elig_res]

    elig_mask = df["is_elegivel_ranking"].to_numpy(dtype=bool)
    t_arr = df["anos_ativos_janela"].to_numpy(dtype=float)
    centers_arr = df["id_centro"].to_numpy()

    # 2. Pilar 1 — Avaliação Discente (Shrinkage Bayesiano Empírico)
    eval_valid_elig = elig_mask & (df["aval_qtd_discentes"].to_numpy() > 0) & df["aval_media_bruta"].notna().to_numpy()
    if np.any(eval_valid_elig):
        weights_global = df.loc[eval_valid_elig, "aval_qtd_discentes"].to_numpy(dtype=float)
        medias_global = df.loc[eval_valid_elig, "aval_media_bruta"].to_numpy(dtype=float)
        prior_global = float(np.sum(weights_global * medias_global) / np.sum(weights_global))
        dp_vals = df.loc[eval_valid_elig, "aval_dp_medio"].dropna().to_numpy(dtype=float)
        dp_median = float(np.median(dp_vals)) if len(dp_vals) > 0 else 1.5
    else:
        prior_global = 8.5
        dp_median = 1.5

    # Prior por centro (se >= 20 docentes avaliados elegíveis no centro)
    center_priors: dict[Any, float] = {}
    for c in pd.unique(df["id_centro"].dropna()):
        c_mask = eval_valid_elig & (df["id_centro"].to_numpy() == c)
        if int(np.sum(c_mask)) >= 20:
            wc = df.loc[c_mask, "aval_qtd_discentes"].to_numpy(dtype=float)
            mc = df.loc[c_mask, "aval_media_bruta"].to_numpy(dtype=float)
            center_priors[c] = float(np.sum(wc * mc) / np.sum(wc))

    aval_bayes_list: list[float | None] = []
    score_aval_list: list[float | None] = []
    for _, row in df.iterrows():
        n_disp = int(row["aval_qtd_discentes"])
        m_bruta = None if pd.isna(row["aval_media_bruta"]) else float(row["aval_media_bruta"])
        dp_med = None if pd.isna(row["aval_dp_medio"]) else float(row["aval_dp_medio"])
        prior_c = center_priors.get(row["id_centro"], prior_global)
        r_hat, s_aval = compute_bayesian_evaluation_score(
            m_bruta, n_disp, prior_c, dp_med, dp_median, shrinkage_m
        )
        aval_bayes_list.append(r_hat)
        score_aval_list.append(s_aval)

    df["aval_media_bayesiana"] = aval_bayes_list
    df["score_avaliacao"] = score_aval_list

    # Atualiza nota_composta_bayesiana na série semestral usando o mesmo prior
    if not df_aval_sem.empty:
        centro_map = dict(zip(df["siape"], df["id_centro"]))
        sem_bayes = []
        for _, srow in df_aval_sem.iterrows():
            c_id = centro_map.get(srow["siape"])
            p_c = center_priors.get(c_id, prior_global)
            n_s = int(srow.get("qtd_discentes") or 0)
            r_s = None if pd.isna(srow.get("nota_composta_bruta")) else float(srow["nota_composta_bruta"])
            r_b, _ = compute_bayesian_evaluation_score(r_s, n_s, p_c, None, dp_median, shrinkage_m)
            sem_bayes.append(r_b)
        df_aval_sem["nota_composta_bayesiana"] = sem_bayes

    # 3. Pilar 2 — Ensino & Formação (S_ens)
    jornada_f = np.array([get_jornada_factor(j) for j in df["tipo_jornada_trabalho"]], dtype=float)
    ch_ajust_total = df["ens_ch_total"].to_numpy(dtype=float) / jornada_f
    df["ens_ch_anual_ajustada"] = np.round(ch_ajust_total / t_arr, 2)

    e1_phi = compute_hybrid_phi(ch_ajust_total, t_arr, centers_arr, elig_mask)
    e2_phi = compute_hybrid_phi(df["ens_discentes_rateados"].to_numpy(dtype=float), t_arr, centers_arr, elig_mask)

    orient_ponderadas = (
        1.0 * df["ens_orientacoes_grad"].to_numpy(dtype=float)
        + 0.75 * df["ens_orientacoes_esp"].to_numpy(dtype=float)
        + 2.0 * df["orient_mest_fused"].to_numpy(dtype=float)
        + 3.5 * df["orient_dout_fused"].to_numpy(dtype=float)
        + 3.5 * df["orient_posdoc_fused"].to_numpy(dtype=float)
    )
    e3_phi = compute_hybrid_phi(orient_ponderadas, t_arr, centers_arr, elig_mask)

    proj_ens_comp = (
        df["ens_projetos_ensino"].to_numpy(dtype=float)
        + 0.75 * df["ens_multinivel"].to_numpy(dtype=float)
    )
    e4_phi = compute_hybrid_phi(proj_ens_comp, t_arr, centers_arr, elig_mask)

    df["score_ensino"] = np.round(
        np.clip(0.40 * e1_phi + 0.15 * e2_phi + 0.30 * e3_phi + 0.15 * e4_phi, 0.0, 100.0), 2
    )

    # 4. Pilar 3 — Pesquisa & Produção (S_pesq) — Fusão SIGAA + OpenAlex + Novo Lattes
    pesq_inst_raw = (
        df["pesq_projetos_coord"].to_numpy(dtype=float)
        + 0.5 * df["pesq_projetos_part"].to_numpy(dtype=float)
        + 1.5 * df["pesq_grupos_consolidados"].to_numpy(dtype=float)
        + 0.5 * np.maximum(0, df["pesq_grupos_liderados"].to_numpy(dtype=float) - df["pesq_grupos_consolidados"].to_numpy(dtype=float))
    )
    # Projetos ativos em pesquisadores é snapshot acumulado (não anualizar por T_i=4 para não distorcer)
    q1_phi = compute_hybrid_phi(pesq_inst_raw, np.ones(len(df), dtype=float), centers_arr, elig_mask)
    q2_phi = compute_hybrid_phi(df["pesq_bolsistas_ic"].to_numpy(dtype=float), t_arr, centers_arr, elig_mask)

    # Máscara de docentes efetivamente consultados nas fontes externas (Lattes/OpenAlex)
    # Evita distorcer P95/P99 com zeros não-consultados quando --enrich-scope eaj
    enriched_mask = (df["enrichment_scope"].fillna("none").astype(str) != "none").to_numpy(dtype=bool)
    ext_ref_mask = elig_mask & enriched_mask
    if int(np.sum(ext_ref_mask)) < 10:
        ext_ref_mask = elig_mask

    # q3: Produção Científica, Técnica & Cultural (MAX sem dupla contagem em artigos + bônus JCR até +20%)
    artigos_base = np.maximum(
        df["lattes_artigos_periodicos"].to_numpy(dtype=float),
        df["pesq_obras_openalex"].to_numpy(dtype=float),
    )
    jcr_ratio = np.where(
        artigos_base > 0,
        np.minimum(1.0, df["lattes_artigos_jcr"].to_numpy(dtype=float) / np.maximum(1.0, artigos_base)),
        0.0,
    )
    artigos_qual = artigos_base * (1.0 + 0.20 * jcr_ratio)

    prod_complementar = np.where(
        df["has_lattes"].to_numpy(dtype=bool),
        1.5 * df["lattes_livros"].to_numpy(dtype=float)
        + 0.7 * df["lattes_capitulos"].to_numpy(dtype=float)
        + 1.0 * (df["lattes_prod_tecnica"].to_numpy(dtype=float) + df["lattes_patentes"].to_numpy(dtype=float))
        + 1.0 * df["lattes_prod_cultural"].to_numpy(dtype=float)
        + 0.3 * df["lattes_anais_completos"].to_numpy(dtype=float),
        0.0,
    )
    q3_phi = compute_hybrid_phi(artigos_qual + prod_complementar, t_arr, centers_arr, ext_ref_mask)

    # q4: Impacto Científico (citações OpenAlex + fallback/sinal h-index Scopus/WoS)
    h_max = np.maximum(df["lattes_h_scopus"].to_numpy(dtype=float), df["lattes_h_wos"].to_numpy(dtype=float))
    cit_oa = df["pesq_citacoes_openalex"].to_numpy(dtype=float)
    impacto_raw = np.where(cit_oa > 0, cit_oa + 2.0 * h_max, np.maximum(df["lattes_citacoes_scholar"].to_numpy(dtype=float) * 0.25, 5.0 * h_max))
    q4_phi = compute_hybrid_phi(impacto_raw, t_arr, centers_arr, ext_ref_mask)

    # Docentes enriquecidos usam os 4 sub-indicadores; fora do escopo externo renormalizam sobre q1+q2 (SIGAA universal)
    score_pesq_full = 0.25 * q1_phi + 0.25 * q2_phi + 0.30 * q3_phi + 0.20 * q4_phi
    score_pesq_sigaa = 0.50 * q1_phi + 0.50 * q2_phi
    df["score_pesquisa"] = np.round(
        np.clip(np.where(enriched_mask, score_pesq_full, score_pesq_sigaa), 0.0, 100.0), 2
    )

    # 5. Pilar 4 — Extensão Universitária (S_ext)
    x1_phi = compute_hybrid_phi(df["ext_acoes_ponderadas"].to_numpy(dtype=float), t_arr, centers_arr, elig_mask)
    x2_phi = compute_hybrid_phi(df["ext_publico_externo"].to_numpy(dtype=float), t_arr, centers_arr, elig_mask)
    x3_phi = compute_hybrid_phi(df["ext_discentes_bolsas"].to_numpy(dtype=float), t_arr, centers_arr, elig_mask)
    x4_phi = compute_hybrid_phi(df["ext_produtos_total"].to_numpy(dtype=float), t_arr, centers_arr, elig_mask)

    df["score_extensao"] = np.round(
        np.clip(0.45 * x1_phi + 0.25 * x2_phi + 0.20 * x3_phi + 0.10 * x4_phi, 0.0, 100.0), 2
    )

    # 6. Pilar 5 — Presença Aberta & Gestão Institucional (S_aberto)
    has_orcid = df["orcid"].notna() & (df["orcid"].astype(str).str.strip() != "")
    pts_orcid = np.where(has_orcid, 20.0, 0.0)
    pts_oa = 20.0 * np.clip(df["pesq_pct_open_access"].to_numpy(dtype=float), 0.0, 1.0)

    lattes_recent = []
    for dt_str, hl in zip(df["lattes_data_atualizacao"], df["has_lattes"]):
        if not hl or not dt_str or pd.isna(dt_str):
            lattes_recent.append(0.0)
            continue
        try:
            d = date.fromisoformat(str(dt_str)[:10])
            lattes_recent.append(10.0 if d >= date(2024, 1, 1) else 0.0)
        except ValueError:
            lattes_recent.append(0.0)
    pts_lattes_rec = np.array(lattes_recent, dtype=float)

    has_public_channels = (
        df["google_scholar_url"].notna()
        | df["wos_researcher_id"].notna()
        | df["github_url"].notna()
        | (df["lattes_has_public_links"] > 0)
        | (df["redes_sociais_json"].fillna("[]").astype(str).str.len() > 4)
    )
    pts_channels = np.where(has_public_channels, 10.0, 0.0)
    gestao_frac = np.clip(df["gestao_meses_funcao"].to_numpy(dtype=float) / 24.0, 0.0, 1.0)
    pts_gestao = 40.0 * gestao_frac

    # Para docentes fora do escopo externo, renormaliza o pilar 5 sobre o sinal universal observado (Gestão)
    score_aberto_enriched = pts_orcid + pts_oa + pts_lattes_rec + pts_channels + pts_gestao
    score_aberto_sigaa = 100.0 * gestao_frac
    df["score_aberto"] = np.round(
        np.clip(np.where(enriched_mask, score_aberto_enriched, score_aberto_sigaa), 0.0, 100.0), 2
    )

    # 7. Score Final, Contribuições, Cobertura e Estrelas
    scores_final = []
    c_aval, c_ens, c_pesq, c_ext, c_ab = [], [], [], [], []
    coberturas = []
    pilares60 = []
    estrelas = []

    for _, row in df.iterrows():
        s_av = None if pd.isna(row["score_avaliacao"]) else float(row["score_avaliacao"])
        s_en = float(row["score_ensino"])
        s_pe = float(row["score_pesquisa"])
        s_ex = float(row["score_extensao"])
        s_ab = float(row["score_aberto"])

        sf, contribs, cob = compute_dynamic_final_score(s_av, s_en, s_pe, s_ex, s_ab, w)
        p60 = sum(
            1 for v in (s_av, s_en, s_pe, s_ex, s_ab)
            if v is not None and not np.isnan(v) and v >= 60.0
        )
        st = compute_star_rating(sf, p60)

        scores_final.append(sf)
        c_aval.append(contribs["avaliacao"])
        c_ens.append(contribs["ensino"])
        c_pesq.append(contribs["pesquisa"])
        c_ext.append(contribs["extensao"])
        c_ab.append(contribs["aberto"])
        coberturas.append(cob)
        pilares60.append(p60)
        estrelas.append(st)

    df["score_final"] = scores_final
    df["contrib_avaliacao"] = c_aval
    df["contrib_ensino"] = c_ens
    df["contrib_pesquisa"] = c_pesq
    df["contrib_extensao"] = c_ext
    df["contrib_aberto"] = c_ab
    df["cobertura_dados_pct"] = coberturas
    df["pilares_acima_60"] = pilares60
    df["estrelas"] = estrelas

    # 8. Desempate Determinístico e Rankings (somente elegíveis recebem rank)
    df["rank_geral"] = pd.Series([pd.NA] * len(df), dtype="Int64")
    df["rank_centro"] = pd.Series([pd.NA] * len(df), dtype="Int64")
    df["rank_departamento"] = pd.Series([pd.NA] * len(df), dtype="Int64")
    df["percentil_geral"] = np.nan

    elig_df = df[df["is_elegivel_ranking"] == 1].copy()
    if not elig_df.empty:
        elig_df["_sort_aval"] = elig_df["score_avaliacao"].fillna(-1.0)
        elig_df["_sort_adm"] = elig_df["admissao"].fillna("9999-12-31").astype(str)
        elig_df = elig_df.sort_values(
            by=[
                "score_final",
                "pilares_acima_60",
                "_sort_aval",
                "aval_qtd_discentes",
                "_sort_adm",
                "nome_normalizado",
                "siape",
            ],
            ascending=[False, False, False, False, True, True, True],
            kind="mergesort",
        )
        n_elig = len(elig_df)
        elig_df["rank_geral"] = np.arange(1, n_elig + 1, dtype=int)
        elig_df["percentil_geral"] = np.round(100.0 * (n_elig - elig_df["rank_geral"] + 1) / float(n_elig), 2)
        elig_df["rank_centro"] = elig_df.groupby("id_centro", dropna=False).cumcount() + 1
        elig_df["rank_departamento"] = elig_df.groupby("id_unidade_lotacao", dropna=False).cumcount() + 1

        rank_map = elig_df.set_index("siape")[["rank_geral", "rank_centro", "rank_departamento", "percentil_geral"]]
        for col in ["rank_geral", "rank_centro", "rank_departamento"]:
            df[col] = df["siape"].map(rank_map[col]).astype("Int64")
        df["percentil_geral"] = df["siape"].map(rank_map["percentil_geral"])

    # 9. Atribuição dos 9 Selos Positivos (sobre docentes elegíveis)
    selo_rows: list[dict[str, str]] = []
    if not elig_df.empty:
        # Limiar global Top 10% para Excelência Didática (com N >= 50)
        aval_rob = elig_df[(elig_df["aval_qtd_discentes"] >= 50) & elig_df["score_avaliacao"].notna()]
        p90_aval = float(np.percentile(aval_rob["score_avaliacao"], 90)) if len(aval_rob) >= 10 else 92.0

        # Limiares Top 10% por Centro (com fallback global se centro < 10)
        p90_ens_global = float(np.percentile(elig_df["score_ensino"], 90))
        p90_pesq_global = float(np.percentile(elig_df["score_pesquisa"], 90))
        p90_ext_global = float(np.percentile(elig_df["score_extensao"], 90))

        c_p90_ens, c_p90_pesq, c_p90_ext = {}, {}, {}
        for c_id, grp in elig_df.groupby("id_centro", dropna=True):
            if len(grp) >= 10:
                c_p90_ens[c_id] = float(np.percentile(grp["score_ensino"], 90))
                c_p90_pesq[c_id] = float(np.percentile(grp["score_pesquisa"], 90))
                c_p90_ext[c_id] = float(np.percentile(grp["score_extensao"], 90))

        for _, row in elig_df.iterrows():
            siape = str(row["siape"])
            c_id = row["id_centro"]

            if not pd.isna(row["score_avaliacao"]) and int(row["aval_qtd_discentes"]) >= 50 and float(row["score_avaliacao"]) >= p90_aval:
                selo_rows.append({"siape": siape, "versao_id": VERSAO_ID, "selo_codigo": "EXCELENCIA_DIDATICA"})

            if float(row["score_ensino"]) > 0 and float(row["score_ensino"]) >= c_p90_ens.get(c_id, p90_ens_global):
                selo_rows.append({"siape": siape, "versao_id": VERSAO_ID, "selo_codigo": "DESTAQUE_ENSINO"})

            is_top_pesq = float(row["score_pesquisa"]) > 0 and float(row["score_pesquisa"]) >= c_p90_pesq.get(c_id, p90_pesq_global)
            is_leader_ic = int(row["pesq_grupos_consolidados"]) >= 1 and int(row["pesq_bolsistas_ic"]) >= 1
            if is_top_pesq or is_leader_ic:
                selo_rows.append({"siape": siape, "versao_id": VERSAO_ID, "selo_codigo": "PESQUISA_ATIVA"})

            if int(row["ext_acoes_total"]) >= 2 and float(row["score_extensao"]) >= c_p90_ext.get(c_id, p90_ext_global):
                selo_rows.append({"siape": siape, "versao_id": VERSAO_ID, "selo_codigo": "EXTENSIONISTA"})

            has_orc = pd.notna(row["orcid"]) and str(row["orcid"]).strip() != ""
            if has_orc and int(row["pesq_obras_openalex"]) >= 1 and float(row["pesq_pct_open_access"]) >= 0.50:
                selo_rows.append({"siape": siape, "versao_id": VERSAO_ID, "selo_codigo": "CIENCIA_ABERTA"})

            if float(row["gestao_meses_funcao"]) >= 1.0:
                selo_rows.append({"siape": siape, "versao_id": VERSAO_ID, "selo_codigo": "GESTAO_ACADEMICA"})

            if float(row["score_ensino"]) >= 65.0 and float(row["score_pesquisa"]) >= 65.0 and float(row["score_extensao"]) >= 65.0:
                selo_rows.append({"siape": siape, "versao_id": VERSAO_ID, "selo_codigo": "TRIPE_EQUILIBRADO"})

            if int(row["lattes_patentes"]) >= 1 or int(row["lattes_prod_tecnica"]) >= 2:
                selo_rows.append({"siape": siape, "versao_id": VERSAO_ID, "selo_codigo": "INOVACAO_TECNOLOGICA"})

            if int(row["lattes_prod_cultural"]) >= 1:
                selo_rows.append({"siape": siape, "versao_id": VERSAO_ID, "selo_codigo": "PRODUCAO_CULTURAL"})

    df_docente_selo = pd.DataFrame(selo_rows, columns=["siape", "versao_id", "selo_codigo"]).drop_duplicates()

    # 10. Tabela Agregada agg_unidade_metricas (Centros + Departamentos)
    agg_rows: list[dict[str, Any]] = []
    uni_info = df_uni.set_index("id_unidade")[["is_centro", "is_eaj"]].to_dict("index")

    def _summarize_unit(unit_id: int, sub_all: pd.DataFrame, force_centro: int) -> dict[str, Any]:
        sub_el = sub_all[sub_all["is_elegivel_ranking"] == 1]
        info = uni_info.get(unit_id, {"is_centro": force_centro, "is_eaj": 0})
        if sub_el.empty:
            return {
                "id_unidade": int(unit_id),
                "versao_id": VERSAO_ID,
                "is_centro": int(info["is_centro"] or force_centro),
                "is_eaj": int(info["is_eaj"]),
                "qtd_docentes_ativos": int(len(sub_all)),
                "qtd_docentes_elegiveis": 0,
                "qtd_enriquecidos_lattes": int(sub_all["has_lattes"].sum()),
                "score_medio": None, "score_mediano": None, "score_p25": None, "score_p75": None,
                "media_avaliacao": None, "media_ensino": None, "media_pesquisa": None,
                "media_extensao": None, "media_aberto": None,
                "qtd_5_estrelas": 0, "qtd_4_estrelas": 0, "qtd_3_estrelas": 0,
                "qtd_2_estrelas": 0, "qtd_1_estrela": 0,
            }
        sc = sub_el["score_final"].to_numpy(dtype=float)
        av_valid = sub_el["score_avaliacao"].dropna()
        return {
            "id_unidade": int(unit_id),
            "versao_id": VERSAO_ID,
            "is_centro": int(info["is_centro"] or force_centro),
            "is_eaj": int(info["is_eaj"]),
            "qtd_docentes_ativos": int(len(sub_all)),
            "qtd_docentes_elegiveis": int(len(sub_el)),
            "qtd_enriquecidos_lattes": int(sub_all["has_lattes"].sum()),
            "score_medio": round(float(np.mean(sc)), 2),
            "score_mediano": round(float(np.median(sc)), 2),
            "score_p25": round(float(np.percentile(sc, 25)), 2),
            "score_p75": round(float(np.percentile(sc, 75)), 2),
            "media_avaliacao": round(float(av_valid.mean()), 2) if not av_valid.empty else None,
            "media_ensino": round(float(sub_el["score_ensino"].mean()), 2),
            "media_pesquisa": round(float(sub_el["score_pesquisa"].mean()), 2),
            "media_extensao": round(float(sub_el["score_extensao"].mean()), 2),
            "media_aberto": round(float(sub_el["score_aberto"].mean()), 2),
            "qtd_5_estrelas": int((sub_el["estrelas"] == 5).sum()),
            "qtd_4_estrelas": int((sub_el["estrelas"] == 4).sum()),
            "qtd_3_estrelas": int((sub_el["estrelas"] == 3).sum()),
            "qtd_2_estrelas": int((sub_el["estrelas"] == 2).sum()),
            "qtd_1_estrela": int((sub_el["estrelas"] == 1).sum()),
        }

    seen_units: set[int] = set()
    # Centros primeiro (agregam todos os docentes cujo id_centro == c_id)
    for c_id, grp in df.dropna(subset=["id_centro"]).groupby("id_centro"):
        uid = int(c_id)
        if uid in uni_info:
            agg_rows.append(_summarize_unit(uid, grp, force_centro=1))
            seen_units.add(uid)
    # Departamentos / Lotações que ainda não entraram como centro
    for u_id, grp in df.dropna(subset=["id_unidade_lotacao"]).groupby("id_unidade_lotacao"):
        uid = int(u_id)
        if uid not in seen_units and uid in uni_info:
            agg_rows.append(_summarize_unit(uid, grp, force_centro=0))
            seen_units.add(uid)

    df_agg_unidade = pd.DataFrame(agg_rows)

    # 11. Monta tabelas finais alinhadas exatamente ao db/schema.sql
    dim_docente_cols = [
        "siape", "nome", "nome_normalizado", "sexo", "formacao",
        "tipo_jornada_trabalho", "vinculo", "categoria", "classe_funcional",
        "id_unidade_lotacao", "lotacao", "id_centro", "is_eaj", "admissao",
        "enrichment_scope", "id_lattes", "lattes_data_atualizacao", "in_dgp",
        "resumo_cv", "openalex_author_id", "orcid", "lattes_url",
        "portal_sigaa_url", "google_scholar_url", "wos_researcher_id",
        "github_url", "redes_sociais_json", "external_match_confidence",
        "has_lattes", "has_openalex", "fonte_producao",
        "is_elegivel_ranking", "elegibilidade_motivo",
    ]
    df_dim_docente = df[dim_docente_cols].copy()

    df["versao_id"] = VERSAO_ID
    fato_score_cols = [
        "siape", "versao_id",
        "score_final", "estrelas", "rank_geral", "rank_centro", "rank_departamento",
        "percentil_geral", "cobertura_dados_pct", "anos_ativos_janela", "pilares_acima_60",
        "score_avaliacao", "score_ensino", "score_pesquisa", "score_extensao", "score_aberto",
        "contrib_avaliacao", "contrib_ensino", "contrib_pesquisa", "contrib_extensao", "contrib_aberto",
        "aval_media_bruta", "aval_media_bayesiana", "aval_postura_media",
        "aval_atuacao_media", "aval_dp_medio", "aval_qtd_discentes", "aval_qtd_turmas",
        "ens_ch_total", "ens_ch_anual_ajustada", "ens_qtd_turmas", "ens_discentes_rateados",
        "ens_orientacoes_total", "ens_orientacoes_grad", "ens_orientacoes_pos",
        "ens_projetos_ensino", "ens_multinivel",
        "pesq_projetos_coord", "pesq_projetos_part", "pesq_bolsistas_ic",
        "pesq_grupos_liderados", "pesq_grupos_consolidados",
        "pesq_obras_openalex", "pesq_citacoes_openalex", "pesq_pct_open_access",
        "lattes_artigos_periodicos", "lattes_artigos_jcr", "lattes_livros_capitulos",
        "lattes_prod_tecnica", "lattes_patentes", "lattes_prod_cultural",
        "lattes_orientacoes_pos", "lattes_h_scopus", "lattes_h_wos", "lattes_citacoes_scholar",
        "ext_acoes_total", "ext_acoes_ponderadas", "ext_publico_externo",
        "ext_discentes_bolsas", "ext_produtos_total",
        "gestao_meses_funcao", "gestao_qtd_funcoes",
    ]
    df_fato_score = df[fato_score_cols].copy()

    manifesto = _build_fontes_manifesto(df_dim_docente)
    df_metodologia = pd.DataFrame([{
        "versao_id": VERSAO_ID,
        "janela_inicio": JANELA_INICIO,
        "janela_fim": JANELA_FIM,
        "data_execucao_etl": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "peso_avaliacao": w["avaliacao"],
        "peso_ensino": w["ensino"],
        "peso_pesquisa": w["pesquisa"],
        "peso_extensao": w["extensao"],
        "peso_aberto": w["aberto"],
        "shrinkage_m": shrinkage_m,
        "cortes_estrelas_json": json.dumps(FAIXAS_ESTRELAS, ensure_ascii=False),
        "fontes_manifesto_json": json.dumps(manifesto, ensure_ascii=False),
        "validacao_json": None,
        "ativa": 1,
    }])

    df_dim_selo = pd.DataFrame(SELOS_CATALOGO)

    tables: dict[str, pd.DataFrame] = {
        "dim_unidade": df_uni,
        "dim_docente": df_dim_docente,
        "docente_id_bridge": df_bridge,
        "dim_componente": df_comp,
        "metodologia_versao": df_metodologia,
        "dim_selo": df_dim_selo,
        "fato_score_docente": df_fato_score,
        "docente_selo": df_docente_selo,
        "fato_avaliacao_semestral": df_aval_sem,
        "fato_turma_docente": df_turma_doc,
        "fato_producao_anual": df_prod_anual,
        "fato_atividade_destaque": df_evid,
        "agg_unidade_metricas": df_agg_unidade,
    }

    for name, tdf in tables.items():
        tdf.to_parquet(gold_parquet_dir / f"{name}.parquet", index=False)

    logger.info(
        "Gold concluído: %d docentes ativos | %d elegíveis | média score=%.2f | 5★=%d | selos=%d",
        len(df_dim_docente),
        int(df_dim_docente["is_elegivel_ranking"].sum()),
        float(df_fato_score.loc[df_dim_docente["is_elegivel_ranking"] == 1, "score_final"].mean()),
        int((df_fato_score.loc[df_dim_docente["is_elegivel_ranking"] == 1, "estrelas"] == 5).sum()),
        len(df_docente_selo),
    )
    return tables


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    compute_gold_scores_from_silver()
