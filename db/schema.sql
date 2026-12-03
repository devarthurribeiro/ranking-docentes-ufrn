-- =============================================================================
-- Ranking dos Docentes da UFRN — Schema Curado (Camada Gold)
-- Compatibilidade: SQLite 3.35+ (com FTS5) e ANSI SQL (portavel para PostgreSQL)
-- Modelo: Relacional-Dimensional Hibrido (13 tabelas + 2 FTS5 + 3 views)
-- =============================================================================

PRAGMA foreign_keys = ON;

-- -----------------------------------------------------------------------------
-- 1. DIMENSOES (Cadastro, Hierarquia, Catalogos e Governanca)
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS dim_unidade (
    id_unidade              INTEGER PRIMARY KEY,
    codigo                  TEXT,
    nome_unidade            TEXT NOT NULL,
    sigla                   TEXT,
    municipio               TEXT,
    id_unidade_pai          INTEGER REFERENCES dim_unidade(id_unidade),
    id_centro               INTEGER REFERENCES dim_unidade(id_unidade),
    tipo_academica          TEXT NOT NULL DEFAULT 'OUTRO', -- CENTRO | UNIDADE_ESPECIALIZADA | DEPARTAMENTO | OUTRO
    classificacao_unidade   TEXT,
    area_atuacao            TEXT,
    hierarquia_path         TEXT,
    is_centro               INTEGER NOT NULL DEFAULT 0 CHECK (is_centro IN (0, 1)),
    is_eaj                  INTEGER NOT NULL DEFAULT 0 CHECK (is_eaj IN (0, 1)),
    ativa                   INTEGER NOT NULL DEFAULT 1 CHECK (ativa IN (0, 1))
);

CREATE INDEX IF NOT EXISTS idx_unidade_centro ON dim_unidade (id_centro);
CREATE INDEX IF NOT EXISTS idx_unidade_sigla ON dim_unidade (sigla);
CREATE INDEX IF NOT EXISTS idx_unidade_eaj ON dim_unidade (is_eaj, is_centro);


CREATE TABLE IF NOT EXISTS dim_docente (
    siape                       TEXT PRIMARY KEY,
    nome                        TEXT NOT NULL,
    nome_normalizado            TEXT NOT NULL,
    sexo                        TEXT,
    formacao                    TEXT,
    tipo_jornada_trabalho       TEXT, -- DEDICACAO EXCLUSIVA | 40 HORAS | 20 HORAS
    vinculo                     TEXT, -- Ativo Permanente | Substituto | Temporario | Visitante | ...
    categoria                   TEXT,
    classe_funcional            TEXT,
    id_unidade_lotacao          INTEGER REFERENCES dim_unidade(id_unidade),
    lotacao                     TEXT,
    id_centro                   INTEGER REFERENCES dim_unidade(id_unidade),
    is_eaj                      INTEGER NOT NULL DEFAULT 0 CHECK (is_eaj IN (0, 1)),
    admissao                    TEXT, -- ISO YYYY-MM-DD

    -- Enriquecimento externo (SIGAA Publico + Novo Lattes + OpenAlex + ORCID)
    enrichment_scope            TEXT NOT NULL DEFAULT 'none', -- eaj | all | none
    id_lattes                   TEXT UNIQUE,                  -- 16 digitos
    lattes_data_atualizacao     TEXT,                         -- ISO YYYY-MM-DD
    in_dgp                      INTEGER NOT NULL DEFAULT 0 CHECK (in_dgp IN (0, 1)),
    resumo_cv                   TEXT,
    openalex_author_id          TEXT,
    orcid                       TEXT,
    lattes_url                  TEXT,
    portal_sigaa_url            TEXT,
    google_scholar_url          TEXT,
    wos_researcher_id           TEXT,
    github_url                  TEXT,
    redes_sociais_json          TEXT, -- JSON array: [{"nome": "...", "endereco": "..."}]
    external_match_confidence   REAL,
    has_lattes                  INTEGER NOT NULL DEFAULT 0 CHECK (has_lattes IN (0, 1)),
    has_openalex                INTEGER NOT NULL DEFAULT 0 CHECK (has_openalex IN (0, 1)),
    fonte_producao              TEXT NOT NULL DEFAULT 'SIGAA_ONLY', -- LATTES_E_OPENALEX | LATTES_ONLY | OPENALEX_ONLY | SIGAA_ONLY

    -- Elegibilidade ao Ranking Principal
    is_elegivel_ranking         INTEGER NOT NULL DEFAULT 0 CHECK (is_elegivel_ranking IN (0, 1)),
    elegibilidade_motivo        TEXT NOT NULL DEFAULT 'ELEGIVEL'
);

CREATE INDEX IF NOT EXISTS idx_docente_unidade ON dim_docente (id_unidade_lotacao);
CREATE INDEX IF NOT EXISTS idx_docente_centro ON dim_docente (id_centro);
CREATE INDEX IF NOT EXISTS idx_docente_eaj ON dim_docente (is_eaj, is_elegivel_ranking);
CREATE INDEX IF NOT EXISTS idx_docente_filtros ON dim_docente (is_elegivel_ranking, id_centro, formacao, tipo_jornada_trabalho);
CREATE INDEX IF NOT EXISTS idx_docente_nome_norm ON dim_docente (nome_normalizado);
CREATE INDEX IF NOT EXISTS idx_docente_has_lattes ON dim_docente (has_lattes, has_openalex);


CREATE TABLE IF NOT EXISTS docente_id_bridge (
    source_system       TEXT NOT NULL, -- sigaa_id_docente | sigaa_id_servidor | lattes | openalex | orcid
    external_id         TEXT NOT NULL,
    siape               TEXT NOT NULL REFERENCES dim_docente(siape),
    match_method        TEXT NOT NULL, -- siape_direto | turma_nome | projetos_ensino | nome_unidade | sigaa_portal | orcid_exato | openalex_ror | orcid_url
    match_confidence    REAL NOT NULL CHECK (match_confidence >= 0.0 AND match_confidence <= 1.0),
    PRIMARY KEY (source_system, external_id)
);

CREATE INDEX IF NOT EXISTS idx_bridge_siape ON docente_id_bridge (siape);


CREATE TABLE IF NOT EXISTS dim_componente (
    id_componente               INTEGER PRIMARY KEY,
    codigo                      TEXT NOT NULL,
    nome                        TEXT NOT NULL,
    tipo_componente             TEXT,
    nivel                       TEXT,
    modalidade                  TEXT,
    ch_total                    REAL,
    ch_dedicada_docente         REAL,
    id_unidade_responsavel      INTEGER REFERENCES dim_unidade(id_unidade),
    unidade_responsavel_nome    TEXT
);

CREATE INDEX IF NOT EXISTS idx_comp_codigo ON dim_componente (codigo);
CREATE INDEX IF NOT EXISTS idx_comp_nivel ON dim_componente (nivel);


CREATE TABLE IF NOT EXISTS metodologia_versao (
    versao_id               TEXT PRIMARY KEY, -- ex: v1.0-2022_2025
    janela_inicio           INTEGER NOT NULL,
    janela_fim              INTEGER NOT NULL,
    data_execucao_etl       TEXT NOT NULL,    -- ISO UTC timestamp
    peso_avaliacao          REAL NOT NULL,
    peso_ensino             REAL NOT NULL,
    peso_pesquisa           REAL NOT NULL,
    peso_extensao           REAL NOT NULL,
    peso_aberto             REAL NOT NULL,
    shrinkage_m             INTEGER NOT NULL DEFAULT 30,
    cortes_estrelas_json    TEXT NOT NULL,    -- JSON com faixas 1..5 e clausula de equilibrio
    fontes_manifesto_json   TEXT NOT NULL,    -- JSON com metadados/coberturas das fontes
    validacao_json          TEXT,             -- JSON com Spearman, Kendall tau e cobertura EAJ/UFRN
    ativa                   INTEGER NOT NULL DEFAULT 1 CHECK (ativa IN (0, 1))
);


CREATE TABLE IF NOT EXISTS dim_selo (
    selo_codigo     TEXT PRIMARY KEY,
    nome            TEXT NOT NULL,
    categoria       TEXT NOT NULL, -- AVALIACAO | ENSINO | PESQUISA | EXTENSAO | ABERTO | GESTAO | INTEGRAL
    descricao       TEXT NOT NULL,
    criterio_regra  TEXT NOT NULL,
    icone           TEXT NOT NULL
);


-- -----------------------------------------------------------------------------
-- 2. TABELAS FATO ANALITICAS (Scores, Selos, Series e Evidencias)
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS fato_score_docente (
    siape                       TEXT NOT NULL REFERENCES dim_docente(siape),
    versao_id                   TEXT NOT NULL REFERENCES metodologia_versao(versao_id),

    -- Score final, classificacao e rankings
    score_final                 REAL NOT NULL CHECK (score_final >= 0.0 AND score_final <= 100.0),
    estrelas                    INTEGER NOT NULL CHECK (estrelas >= 1 AND estrelas <= 5),
    rank_geral                  INTEGER, -- NULL se nao elegivel ao ranking principal
    rank_centro                 INTEGER,
    rank_departamento           INTEGER,
    percentil_geral             REAL,
    cobertura_dados_pct         REAL NOT NULL CHECK (cobertura_dados_pct >= 0.0 AND cobertura_dados_pct <= 100.0),
    anos_ativos_janela          REAL NOT NULL CHECK (anos_ativos_janela >= 0.0),
    pilares_acima_60            INTEGER NOT NULL DEFAULT 0,

    -- Notas normalizadas dos 5 pilares (0..100; score_avaliacao pode ser NULL sem punir)
    score_avaliacao             REAL CHECK (score_avaliacao IS NULL OR (score_avaliacao >= 0.0 AND score_avaliacao <= 100.0)),
    score_ensino                REAL NOT NULL CHECK (score_ensino >= 0.0 AND score_ensino <= 100.0),
    score_pesquisa              REAL NOT NULL CHECK (score_pesquisa >= 0.0 AND score_pesquisa <= 100.0),
    score_extensao              REAL NOT NULL CHECK (score_extensao >= 0.0 AND score_extensao <= 100.0),
    score_aberto                REAL NOT NULL CHECK (score_aberto >= 0.0 AND score_aberto <= 100.0),

    -- Contribuicoes ponderadas efetivas (somam score_final)
    contrib_avaliacao           REAL NOT NULL DEFAULT 0.0,
    contrib_ensino              REAL NOT NULL DEFAULT 0.0,
    contrib_pesquisa            REAL NOT NULL DEFAULT 0.0,
    contrib_extensao            REAL NOT NULL DEFAULT 0.0,
    contrib_aberto              REAL NOT NULL DEFAULT 0.0,

    -- KPIs brutos auditaveis: Avaliacao Discente
    aval_media_bruta            REAL,
    aval_media_bayesiana        REAL,
    aval_postura_media          REAL,
    aval_atuacao_media          REAL,
    aval_dp_medio               REAL,
    aval_qtd_discentes          INTEGER NOT NULL DEFAULT 0,
    aval_qtd_turmas             INTEGER NOT NULL DEFAULT 0,

    -- KPIs brutos auditaveis: Ensino & Formacao
    ens_ch_total                REAL NOT NULL DEFAULT 0.0,
    ens_ch_anual_ajustada       REAL NOT NULL DEFAULT 0.0,
    ens_qtd_turmas              INTEGER NOT NULL DEFAULT 0,
    ens_discentes_rateados      REAL NOT NULL DEFAULT 0.0,
    ens_orientacoes_total       INTEGER NOT NULL DEFAULT 0,
    ens_orientacoes_grad        INTEGER NOT NULL DEFAULT 0,
    ens_orientacoes_pos         INTEGER NOT NULL DEFAULT 0,
    ens_projetos_ensino         INTEGER NOT NULL DEFAULT 0,
    ens_multinivel              INTEGER NOT NULL DEFAULT 0 CHECK (ens_multinivel IN (0, 1)),

    -- KPIs brutos auditaveis: Pesquisa & Producao (UFRN + OpenAlex)
    pesq_projetos_coord         INTEGER NOT NULL DEFAULT 0,
    pesq_projetos_part          INTEGER NOT NULL DEFAULT 0,
    pesq_bolsistas_ic           INTEGER NOT NULL DEFAULT 0,
    pesq_grupos_liderados       INTEGER NOT NULL DEFAULT 0,
    pesq_grupos_consolidados    INTEGER NOT NULL DEFAULT 0,
    pesq_obras_openalex         INTEGER NOT NULL DEFAULT 0,
    pesq_citacoes_openalex      INTEGER NOT NULL DEFAULT 0,
    pesq_pct_open_access        REAL NOT NULL DEFAULT 0.0,

    -- KPIs brutos auditaveis: Novo Lattes (janela 2022-2025)
    lattes_artigos_periodicos   INTEGER NOT NULL DEFAULT 0,
    lattes_artigos_jcr          INTEGER NOT NULL DEFAULT 0,
    lattes_livros_capitulos     INTEGER NOT NULL DEFAULT 0,
    lattes_prod_tecnica         INTEGER NOT NULL DEFAULT 0,
    lattes_patentes             INTEGER NOT NULL DEFAULT 0,
    lattes_prod_cultural        INTEGER NOT NULL DEFAULT 0,
    lattes_orientacoes_pos      INTEGER NOT NULL DEFAULT 0,
    lattes_h_scopus             INTEGER NOT NULL DEFAULT 0,
    lattes_h_wos                INTEGER NOT NULL DEFAULT 0,
    lattes_citacoes_scholar     INTEGER NOT NULL DEFAULT 0,

    -- KPIs brutos auditaveis: Extensao Universitaria
    ext_acoes_total             INTEGER NOT NULL DEFAULT 0,
    ext_acoes_ponderadas        REAL NOT NULL DEFAULT 0.0,
    ext_publico_externo         INTEGER NOT NULL DEFAULT 0,
    ext_discentes_bolsas        INTEGER NOT NULL DEFAULT 0,
    ext_produtos_total          INTEGER NOT NULL DEFAULT 0,

    -- KPIs brutos auditaveis: Gestao & Servico Institucional
    gestao_meses_funcao         REAL NOT NULL DEFAULT 0.0,
    gestao_qtd_funcoes          INTEGER NOT NULL DEFAULT 0,

    PRIMARY KEY (siape, versao_id)
);

CREATE INDEX IF NOT EXISTS idx_score_rank ON fato_score_docente (versao_id, rank_geral);
CREATE INDEX IF NOT EXISTS idx_score_estrelas ON fato_score_docente (versao_id, estrelas, score_final DESC);
CREATE INDEX IF NOT EXISTS idx_score_pilares ON fato_score_docente (versao_id, score_final DESC, score_avaliacao DESC, score_ensino DESC, score_pesquisa DESC, score_extensao DESC);


CREATE TABLE IF NOT EXISTS docente_selo (
    siape           TEXT NOT NULL,
    versao_id       TEXT NOT NULL,
    selo_codigo     TEXT NOT NULL REFERENCES dim_selo(selo_codigo),
    PRIMARY KEY (siape, versao_id, selo_codigo),
    FOREIGN KEY (siape, versao_id) REFERENCES fato_score_docente(siape, versao_id)
);

CREATE INDEX IF NOT EXISTS idx_docente_selo_codigo ON docente_selo (versao_id, selo_codigo);


CREATE TABLE IF NOT EXISTS fato_avaliacao_semestral (
    siape                       TEXT NOT NULL REFERENCES dim_docente(siape),
    ano                         INTEGER NOT NULL,
    periodo                     INTEGER NOT NULL,
    qtd_turmas                  INTEGER NOT NULL DEFAULT 0,
    qtd_discentes               INTEGER NOT NULL DEFAULT 0,
    postura_media_pond          REAL,
    postura_dp_pond             REAL,
    atuacao_media_pond          REAL,
    atuacao_dp_pond             REAL,
    autoavaliacao_media_pond    REAL,
    nota_composta_bruta         REAL,
    nota_composta_bayesiana     REAL,
    PRIMARY KEY (siape, ano, periodo)
);

CREATE INDEX IF NOT EXISTS idx_aval_sem_periodo ON fato_avaliacao_semestral (ano, periodo);


CREATE TABLE IF NOT EXISTS fato_turma_docente (
    id_turma                INTEGER NOT NULL,
    siape                   TEXT NOT NULL REFERENCES dim_docente(siape),
    id_componente           INTEGER REFERENCES dim_componente(id_componente),
    ano                     INTEGER NOT NULL,
    periodo                 INTEGER NOT NULL,
    codigo_turma            TEXT,
    nivel_ensino            TEXT,
    ch_dedicada_periodo     REAL NOT NULL DEFAULT 0.0,
    is_codocencia           INTEGER NOT NULL DEFAULT 0 CHECK (is_codocencia IN (0, 1)),
    qtd_matriculados_turma  INTEGER NOT NULL DEFAULT 0,
    qtd_discentes_rateado   REAL NOT NULL DEFAULT 0.0,
    aval_qtd_discentes      INTEGER,
    aval_postura_media      REAL,
    aval_atuacao_media      REAL,
    aval_atuacao_dp         REAL,
    PRIMARY KEY (id_turma, siape)
);

CREATE INDEX IF NOT EXISTS idx_turma_docente_siape ON fato_turma_docente (siape, ano DESC, periodo DESC);
CREATE INDEX IF NOT EXISTS idx_turma_docente_comp ON fato_turma_docente (id_componente, ano DESC);


CREATE TABLE IF NOT EXISTS fato_producao_anual (
    siape                       TEXT NOT NULL REFERENCES dim_docente(siape),
    ano                         INTEGER NOT NULL,
    ch_ensino                   REAL NOT NULL DEFAULT 0.0,
    orientacoes_grad            INTEGER NOT NULL DEFAULT 0,
    orientacoes_pos             INTEGER NOT NULL DEFAULT 0,
    projetos_ensino             INTEGER NOT NULL DEFAULT 0,
    bolsistas_ic                INTEGER NOT NULL DEFAULT 0,
    obras_openalex              INTEGER NOT NULL DEFAULT 0,
    citacoes_openalex           INTEGER NOT NULL DEFAULT 0,
    lattes_biblio               INTEGER NOT NULL DEFAULT 0,
    lattes_tecnica              INTEGER NOT NULL DEFAULT 0,
    lattes_cultural             INTEGER NOT NULL DEFAULT 0,
    lattes_patentes             INTEGER NOT NULL DEFAULT 0,
    lattes_orientacoes          INTEGER NOT NULL DEFAULT 0,
    acoes_extensao              INTEGER NOT NULL DEFAULT 0,
    publico_externo_extensao    INTEGER NOT NULL DEFAULT 0,
    meses_funcao_gestao         REAL NOT NULL DEFAULT 0.0,
    PRIMARY KEY (siape, ano)
);

CREATE INDEX IF NOT EXISTS idx_prod_anual_ano ON fato_producao_anual (ano);


CREATE TABLE IF NOT EXISTS fato_atividade_destaque (
    id_evidencia    INTEGER PRIMARY KEY AUTOINCREMENT,
    siape           TEXT NOT NULL REFERENCES dim_docente(siape),
    pilar           TEXT NOT NULL, -- ENSINO | PESQUISA | EXTENSAO | GESTAO | ABERTO
    subtipo         TEXT NOT NULL, -- PROJETO_ENSINO | GRUPO_PESQUISA | ACAO_EXTENSAO | OBRA_OPENALEX | ARTIGO_JCR | PATENTE_SOFTWARE | PREMIO_TITULO | FUNCAO
    titulo          TEXT NOT NULL,
    ano_inicio      INTEGER,
    ano_fim         INTEGER,
    situacao        TEXT,
    metrica_chave   TEXT,
    url_externa     TEXT
);

CREATE INDEX IF NOT EXISTS idx_evidencia_docente ON fato_atividade_destaque (siape, pilar, ano_inicio DESC);


CREATE TABLE IF NOT EXISTS agg_unidade_metricas (
    id_unidade              INTEGER NOT NULL REFERENCES dim_unidade(id_unidade),
    versao_id               TEXT NOT NULL REFERENCES metodologia_versao(versao_id),
    is_centro               INTEGER NOT NULL DEFAULT 0 CHECK (is_centro IN (0, 1)),
    is_eaj                  INTEGER NOT NULL DEFAULT 0 CHECK (is_eaj IN (0, 1)),
    qtd_docentes_ativos     INTEGER NOT NULL DEFAULT 0,
    qtd_docentes_elegiveis  INTEGER NOT NULL DEFAULT 0,
    qtd_enriquecidos_lattes INTEGER NOT NULL DEFAULT 0,
    score_medio             REAL,
    score_mediano           REAL,
    score_p25               REAL,
    score_p75               REAL,
    media_avaliacao         REAL,
    media_ensino            REAL,
    media_pesquisa          REAL,
    media_extensao          REAL,
    media_aberto            REAL,
    qtd_5_estrelas          INTEGER NOT NULL DEFAULT 0,
    qtd_4_estrelas          INTEGER NOT NULL DEFAULT 0,
    qtd_3_estrelas          INTEGER NOT NULL DEFAULT 0,
    qtd_2_estrelas          INTEGER NOT NULL DEFAULT 0,
    qtd_1_estrela           INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (id_unidade, versao_id)
);

CREATE INDEX IF NOT EXISTS idx_agg_unidade_versao ON agg_unidade_metricas (versao_id, is_centro, score_medio DESC);


-- -----------------------------------------------------------------------------
-- 3. INDICES DE BUSCA TEXTUAL INSTANTANEA (SQLite FTS5)
-- -----------------------------------------------------------------------------

CREATE VIRTUAL TABLE IF NOT EXISTS fts_docente USING fts5 (
    siape UNINDEXED,
    nome,
    nome_normalizado,
    lotacao,
    centro_nome,
    centro_sigla,
    formacao,
    tokenize = 'unicode61 remove_diacritics 2'
);

CREATE VIRTUAL TABLE IF NOT EXISTS fts_componente USING fts5 (
    id_componente UNINDEXED,
    codigo,
    nome,
    unidade_responsavel_nome,
    tokenize = 'unicode61 remove_diacritics 2'
);


-- -----------------------------------------------------------------------------
-- 4. VIEWS ANALITICAS (Servindo a API FastAPI e Relatorios)
-- -----------------------------------------------------------------------------

CREATE VIEW IF NOT EXISTS vw_ranking_atual AS
SELECT
    f.versao_id,
    d.siape,
    d.nome,
    d.nome_normalizado,
    d.sexo,
    d.formacao,
    d.tipo_jornada_trabalho,
    d.vinculo,
    d.categoria,
    d.classe_funcional,
    d.admissao,
    d.id_unidade_lotacao,
    COALESCE(u_lot.nome_unidade, d.lotacao) AS lotacao_nome,
    u_lot.sigla AS lotacao_sigla,
    d.id_centro,
    u_cen.nome_unidade AS centro_nome,
    u_cen.sigla AS centro_sigla,
    d.is_eaj,
    d.enrichment_scope,
    d.id_lattes,
    d.lattes_data_atualizacao,
    d.orcid,
    d.openalex_author_id,
    d.has_lattes,
    d.has_openalex,
    d.fonte_producao,
    d.is_elegivel_ranking,
    d.elegibilidade_motivo,
    f.score_final,
    f.estrelas,
    f.rank_geral,
    f.rank_centro,
    f.rank_departamento,
    f.percentil_geral,
    f.cobertura_dados_pct,
    f.anos_ativos_janela,
    f.pilares_acima_60,
    f.score_avaliacao,
    f.score_ensino,
    f.score_pesquisa,
    f.score_extensao,
    f.score_aberto,
    f.contrib_avaliacao,
    f.contrib_ensino,
    f.contrib_pesquisa,
    f.contrib_extensao,
    f.contrib_aberto,
    f.aval_media_bruta,
    f.aval_media_bayesiana,
    f.aval_qtd_discentes,
    f.aval_qtd_turmas,
    f.ens_ch_total,
    f.ens_qtd_turmas,
    f.ens_orientacoes_total,
    f.pesq_projetos_coord,
    f.pesq_bolsistas_ic,
    f.pesq_obras_openalex,
    f.pesq_citacoes_openalex,
    f.lattes_artigos_periodicos,
    f.lattes_artigos_jcr,
    f.lattes_livros_capitulos,
    f.lattes_prod_tecnica,
    f.lattes_patentes,
    f.lattes_prod_cultural,
    f.ext_acoes_total,
    f.ext_publico_externo,
    f.gestao_meses_funcao
FROM fato_score_docente f
JOIN metodologia_versao mv ON mv.versao_id = f.versao_id AND mv.ativa = 1
JOIN dim_docente d ON d.siape = f.siape
LEFT JOIN dim_unidade u_lot ON u_lot.id_unidade = d.id_unidade_lotacao
LEFT JOIN dim_unidade u_cen ON u_cen.id_unidade = d.id_centro;


CREATE VIEW IF NOT EXISTS vw_componente_docentes AS
SELECT
    c.id_componente,
    c.codigo AS componente_codigo,
    c.nome AS componente_nome,
    c.nivel AS componente_nivel,
    c.modalidade AS componente_modalidade,
    c.ch_total AS componente_ch_total,
    c.unidade_responsavel_nome,
    t.siape,
    d.nome AS docente_nome,
    d.lotacao AS docente_lotacao,
    d.is_eaj,
    d.is_elegivel_ranking,
    f.score_final AS docente_score_final,
    f.estrelas AS docente_estrelas,
    COUNT(DISTINCT t.id_turma) AS qtd_ofertas,
    MIN(t.ano * 10 + t.periodo) AS primeiro_periodo,
    MAX(t.ano * 10 + t.periodo) AS ultimo_periodo,
    SUM(t.ch_dedicada_periodo) AS ch_total_ministrada,
    SUM(t.qtd_discentes_rateado) AS discentes_estimados,
    SUM(COALESCE(t.aval_qtd_discentes, 0)) AS aval_qtd_discentes,
    CASE
        WHEN SUM(CASE WHEN t.aval_postura_media IS NOT NULL THEN COALESCE(t.aval_qtd_discentes, 0) ELSE 0 END) > 0
        THEN SUM(COALESCE(t.aval_postura_media, 0) * COALESCE(t.aval_qtd_discentes, 0))
             / SUM(CASE WHEN t.aval_postura_media IS NOT NULL THEN COALESCE(t.aval_qtd_discentes, 0) ELSE 0 END)
        ELSE NULL
    END AS aval_postura_media_pond,
    CASE
        WHEN SUM(CASE WHEN t.aval_atuacao_media IS NOT NULL THEN COALESCE(t.aval_qtd_discentes, 0) ELSE 0 END) > 0
        THEN SUM(COALESCE(t.aval_atuacao_media, 0) * COALESCE(t.aval_qtd_discentes, 0))
             / SUM(CASE WHEN t.aval_atuacao_media IS NOT NULL THEN COALESCE(t.aval_qtd_discentes, 0) ELSE 0 END)
        ELSE NULL
    END AS aval_atuacao_media_pond,
    CASE
        WHEN SUM(CASE WHEN t.aval_atuacao_dp IS NOT NULL THEN COALESCE(t.aval_qtd_discentes, 0) ELSE 0 END) > 0
        THEN SUM(COALESCE(t.aval_atuacao_dp, 0) * COALESCE(t.aval_qtd_discentes, 0))
             / SUM(CASE WHEN t.aval_atuacao_dp IS NOT NULL THEN COALESCE(t.aval_qtd_discentes, 0) ELSE 0 END)
        ELSE NULL
    END AS aval_atuacao_dp_pond
FROM fato_turma_docente t
JOIN dim_componente c ON c.id_componente = t.id_componente
JOIN dim_docente d ON d.siape = t.siape
LEFT JOIN metodologia_versao mv ON mv.ativa = 1
LEFT JOIN fato_score_docente f ON f.siape = t.siape AND f.versao_id = mv.versao_id
GROUP BY
    c.id_componente, c.codigo, c.nome, c.nivel, c.modalidade, c.ch_total,
    c.unidade_responsavel_nome, t.siape, d.nome, d.lotacao, d.is_eaj,
    d.is_elegivel_ranking, f.score_final, f.estrelas;


CREATE VIEW IF NOT EXISTS vw_metodologia_distribuicao AS
SELECT
    f.versao_id,
    CASE
        WHEN f.score_final >= 100.0 THEN 95
        ELSE CAST(FLOOR(f.score_final / 5.0) * 5 AS INTEGER)
    END AS faixa_inicio,
    CASE
        WHEN f.score_final >= 100.0 THEN 100
        ELSE CAST(FLOOR(f.score_final / 5.0) * 5 + 5 AS INTEGER)
    END AS faixa_fim,
    COUNT(*) AS qtd_docentes,
    SUM(CASE WHEN d.is_eaj = 1 THEN 1 ELSE 0 END) AS qtd_docentes_eaj,
    SUM(CASE WHEN f.estrelas = 5 THEN 1 ELSE 0 END) AS qtd_5_estrelas,
    SUM(CASE WHEN f.estrelas = 4 THEN 1 ELSE 0 END) AS qtd_4_estrelas,
    SUM(CASE WHEN f.estrelas = 3 THEN 1 ELSE 0 END) AS qtd_3_estrelas,
    SUM(CASE WHEN f.estrelas = 2 THEN 1 ELSE 0 END) AS qtd_2_estrelas,
    SUM(CASE WHEN f.estrelas = 1 THEN 1 ELSE 0 END) AS qtd_1_estrela
FROM fato_score_docente f
JOIN metodologia_versao mv ON mv.versao_id = f.versao_id AND mv.ativa = 1
JOIN dim_docente d ON d.siape = f.siape
WHERE d.is_elegivel_ranking = 1
GROUP BY f.versao_id, faixa_inicio, faixa_fim
ORDER BY faixa_inicio;
