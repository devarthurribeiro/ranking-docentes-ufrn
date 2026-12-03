"""Testes unitários da metodologia estatística e testes de integridade do banco Gold SQLite."""

from __future__ import annotations

import json
import sqlite3
from datetime import date

import numpy as np
import pytest

from etl.config import DB_PATH, EAJ_REFERENCE_LATTES, EAJ_REFERENCE_SIAPE, PESOS_OFICIAIS
from etl.gold_scoring import (
    compute_bayesian_evaluation_score,
    compute_dynamic_final_score,
    compute_effective_years,
    compute_hybrid_phi,
    compute_star_rating,
    get_jornada_factor,
)


# ---------------------------------------------------------------------------
# 1. Testes unitários das fórmulas matemáticas/estatísticas
# ---------------------------------------------------------------------------


def test_effective_years_clipping_and_absence() -> None:
    t_full, days_full = compute_effective_years("2015-01-01", dias_afastamento=0.0)
    assert t_full == pytest.approx(4.0, abs=0.05)
    assert days_full >= 1460

    # Ingresso em meados de 2024: ~1.5 anos até 2025-12-31
    t_mid, days_mid = compute_effective_years(date(2024, 7, 1), dias_afastamento=0.0)
    assert t_mid == pytest.approx(1.5, abs=0.05)
    assert 540 <= days_mid <= 560

    # Recém-ingresso em meados de 2025: piso de T_i = 1.0 ano
    t_recent, days_recent = compute_effective_years(date(2025, 7, 1), dias_afastamento=0.0)
    assert t_recent == pytest.approx(1.0)
    assert 180 <= days_recent <= 190

    # Afastamento de 1 ano reduz tempo efetivo de 4 para ~3 anos
    t_afast, _ = compute_effective_years("2010-01-01", dias_afastamento=365.25)
    assert t_afast == pytest.approx(3.0, abs=0.05)


def test_jornada_factor() -> None:
    assert get_jornada_factor("Dedicação exclusiva") == 1.00
    assert get_jornada_factor("40 horas semanais") == 0.85
    assert get_jornada_factor("20 horas semanais") == 0.50
    assert get_jornada_factor("20h") == 0.50


def test_bayesian_shrinkage_protects_small_samples() -> None:
    # Docente com 1 turma / 5 alunos nota 10.0 vs. docente com 200 alunos nota 9.7 (prior 8.5, m=30)
    r_small, s_small = compute_bayesian_evaluation_score(10.0, 5, prior_mean=8.5, dp_medio=1.2, dp_median=1.5, shrinkage_m=30)
    r_large, s_large = compute_bayesian_evaluation_score(9.7, 200, prior_mean=8.5, dp_medio=1.2, dp_median=1.5, shrinkage_m=30)
    assert r_small is not None and r_large is not None
    assert s_small is not None and s_large is not None
    assert r_small < r_large
    assert s_small < s_large

    # Sem avaliações -> retorna (None, None) para não zerar injustamente
    assert compute_bayesian_evaluation_score(None, 0, prior_mean=8.5) == (None, None)

    # Penalidade por dispersão extrema é limitada a 5 pontos
    _, s_stable = compute_bayesian_evaluation_score(9.0, 100, prior_mean=9.0, dp_medio=1.5, dp_median=1.5)
    _, s_noisy = compute_bayesian_evaluation_score(9.0, 100, prior_mean=9.0, dp_medio=6.0, dp_median=1.5)
    assert s_stable is not None and s_noisy is not None
    assert (s_stable - s_noisy) == pytest.approx(5.0, abs=0.01)


def test_hybrid_phi_zero_stays_zero_and_monotonic_with_winsorization() -> None:
    raw = np.array([0.0, 1.0, 4.0, 10.0, 25.0, 500.0] * 4)
    t_years = np.full(len(raw), 4.0)
    centers = np.array([1] * len(raw))
    elig = np.ones(len(raw), dtype=bool)

    phi = compute_hybrid_phi(raw, t_years, centers, elig)
    assert phi.shape == raw.shape
    assert np.all(phi >= 0.0) and np.all(phi <= 100.0)
    # Zero real deve permanecer exatamente zero (sem pontos fantasmas)
    assert np.all(phi[raw == 0.0] == 0.0)
    # Monotonicidade na mesma unidade
    assert phi[1] < phi[2] < phi[3] <= phi[4] <= phi[5]


def test_dynamic_final_score_renormalization() -> None:
    # Todos os 5 pilares presentes -> cobertura 100%
    sf, contribs, cob = compute_dynamic_final_score(90.0, 80.0, 70.0, 60.0, 50.0, PESOS_OFICIAIS)
    expected = 0.30 * 90 + 0.25 * 80 + 0.25 * 70 + 0.15 * 60 + 0.05 * 50
    assert sf == pytest.approx(expected, abs=0.02)
    assert cob == pytest.approx(100.0)
    assert sum(contribs.values()) == pytest.approx(sf, abs=0.05)

    # Sem avaliação discente (None) -> renormaliza pelos 70% restantes sem punir com zero
    sf_no_av, contribs_no_av, cob_no_av = compute_dynamic_final_score(None, 80.0, 80.0, 80.0, 80.0, PESOS_OFICIAIS)
    assert sf_no_av == pytest.approx(80.0, abs=0.02)
    assert contribs_no_av["avaliacao"] == 0.0
    assert cob_no_av == pytest.approx(70.0)


def test_star_rating_equilibrium_clause() -> None:
    # Score >= 80 COM >= 3 pilares >= 60 -> 5 estrelas
    assert compute_star_rating(85.0, pilares_acima_60=3) == 5
    # Score >= 80 SEM equilíbrio (< 3 pilares >= 60) -> limitado a 4 estrelas
    assert compute_star_rating(85.0, pilares_acima_60=2) == 4
    assert compute_star_rating(65.0, pilares_acima_60=1) == 4
    assert compute_star_rating(55.0, pilares_acima_60=1) == 3
    assert compute_star_rating(40.0, pilares_acima_60=0) == 2
    assert compute_star_rating(20.0, pilares_acima_60=0) == 1


# ---------------------------------------------------------------------------
# 2. Testes de integridade do banco Gold SQLite gerado pelo pipeline real
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not DB_PATH.exists(), reason="Banco Gold SQLite ainda não gerado.")
def test_sqlite_gold_integrity_and_reference_faculty() -> None:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    try:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []

        # Contagens gerais da UFRN
        total_doc = conn.execute("SELECT COUNT(*) FROM dim_docente").fetchone()[0]
        total_elig = conn.execute("SELECT COUNT(*) FROM dim_docente WHERE is_elegivel_ranking = 1").fetchone()[0]
        total_eaj = conn.execute("SELECT COUNT(*) FROM dim_docente WHERE is_eaj = 1").fetchone()[0]
        assert total_doc >= 2500
        assert total_elig >= 1800
        assert total_eaj >= 15

        # Verificação estrita de faixas e ausência de NaN
        bad = conn.execute(
            """
            SELECT COUNT(*) FROM fato_score_docente
            WHERE score_final < 0 OR score_final > 100
               OR estrelas < 1 OR estrelas > 5
               OR score_ensino < 0 OR score_ensino > 100
               OR score_pesquisa < 0 OR score_pesquisa > 100
               OR score_extensao < 0 OR score_extensao > 100
               OR score_aberto < 0 OR score_aberto > 100
            """
        ).fetchone()[0]
        assert bad == 0

        # Docente de referência da EAJ-UFRN (Prof. Josenalde Barbosa de Oliveira)
        ref = conn.execute(
            """
            SELECT d.*, f.score_final, f.estrelas, f.lattes_artigos_periodicos, f.pesq_obras_openalex
            FROM dim_docente d
            JOIN fato_score_docente f ON f.siape = d.siape
            WHERE d.siape = ?
            """,
            (EAJ_REFERENCE_SIAPE,),
        ).fetchone()
        assert ref is not None
        assert ref["is_eaj"] == 1
        assert ref["id_lattes"] == EAJ_REFERENCE_LATTES
        assert ref["has_lattes"] == 1
        assert 0.0 <= ref["score_final"] <= 100.0
        assert 1 <= ref["estrelas"] <= 5

        # FTS5 funcionando para docentes e componentes
        fts_hits = conn.execute(
            "SELECT COUNT(*) FROM fts_docente WHERE fts_docente MATCH 'Josenalde*'"
        ).fetchone()[0]
        assert fts_hits >= 1
        fts_comp_cnt = conn.execute("SELECT COUNT(*) FROM fts_componente").fetchone()[0]
        assert fts_comp_cnt > 1000

        # Validação estatística gravada em metodologia_versao
        mv = conn.execute("SELECT validacao_json FROM metodologia_versao WHERE ativa = 1").fetchone()
        assert mv is not None and mv["validacao_json"] is not None
        val_data = json.loads(mv["validacao_json"])
        assert val_data["validacao_externa"]["n_pareados"] > 100
        assert val_data["tau_medio_pesos_global"] > 0.85
    finally:
        conn.close()


def test_extract_lattes_id_from_sigaa_fallback() -> None:
    from etl.utils import extract_lattes_id_from_sigaa

    html_link = '<a href="http://lattes.cnpq.br/1118391491224309">Lattes</a>'
    assert extract_lattes_id_from_sigaa(html_link) == ("1118391491224309", "sigaa_link")

    html_legacy_plus_json = '''
    <a href="http://buscatextual.cnpq.br/buscatextual/visualizacv.jsp?id=K4782475H3">Lattes</a>
    <script>var curriculo = {"numeroidentificador": "4910598384406113", "nomecompleto": "Teste"};</script>
    '''
    assert extract_lattes_id_from_sigaa(html_legacy_plus_json) == ("4910598384406113", "sigaa_curriculo_json")
    assert extract_lattes_id_from_sigaa("<html>sem lattes</html>") == (None, None)


def test_extract_sigaa_photo_and_openalex_works_index() -> None:
    from etl.bronze_enrichment import _index_works_by_author
    from etl.utils import extract_lattes_kcode, extract_sigaa_photo_url

    html_real = '<div class="foto_professor"><img src="https://arquivos.info.ufrn.br/get?k=abc123" height="120"/></div>'
    html_placeholder = '<div class="foto_professor"><img src="/sigaa/img/no_picture.png" height="120"/></div>'
    html_kcode = '<a href="http://buscatextual.cnpq.br/buscatextual/visualizacv.jsp?id=K4782475H3">Lattes</a>'

    assert extract_sigaa_photo_url(html_real) == "https://arquivos.info.ufrn.br/get?k=abc123"
    assert extract_sigaa_photo_url(html_placeholder) is None
    assert extract_lattes_kcode(html_kcode) == "K4782475H3"

    by_author = _index_works_by_author(
        [
            {
                "id": "https://openalex.org/W1",
                "title": "Obra Teste",
                "publication_year": 2024,
                "cited_by_count": 5,
                "open_access": {"is_oa": True},
                "doi": "https://doi.org/10.1000/xyz",
                "authorships": [
                    {"author": {"id": "https://openalex.org/A5042650124"}},
                    {"author": {"id": "https://openalex.org/A5042650124"}},
                ],
            }
        ]
    )
    assert len(by_author["A5042650124"]) == 1
    assert by_author["A5042650124"][0]["title"] == "Obra Teste"
