# Modelagem do Banco de Dados Final — Ranking dos Docentes da UFRN

Este documento descreve a arquitetura de dados curada (camada **Gold**) do projeto **Ranking dos Docentes da UFRN**, implementada em [schema.sql](file:///Users/arthur.ribeiro/ufrn/projeto-ranking/db/schema.sql) com DDL ANSI-SQL compatível com **SQLite 3** (com busca textual `FTS5` para execução local zero-configuração) e **PostgreSQL 16**.

O banco atua como **fonte única da verdade** tanto para os relatórios/notebooks estatísticos quanto para a API REST (`FastAPI`) e interface web (`React + Vite`).

---

## 1. Diagrama Entidade-Relacionamento (DER)

```mermaid
erDiagram
    dim_unidade ||--o{ dim_unidade : "hierarquia (pai/centro)"
    dim_unidade ||--o{ dim_docente : "lotacao / centro"
    dim_unidade ||--o{ dim_componente : "responsavel"
    dim_unidade ||--o{ agg_unidade_metricas : "agregacoes"

    metodologia_versao ||--o{ fato_score_docente : "versiona"
    metodologia_versao ||--o{ agg_unidade_metricas : "versiona"

    dim_docente ||--o{ docente_id_bridge : "mapeia IDs"
    dim_docente ||--o{ fato_score_docente : "pontuacao"
    dim_docente ||--o{ fato_avaliacao_semestral : "serie semestral"
    dim_docente ||--o{ fato_turma_docente : "turmas lecionadas"
    dim_docente ||--o{ fato_producao_anual : "serie anual"
    dim_docente ||--o{ fato_atividade_destaque : "evidencias"

    dim_componente ||--o{ fato_turma_docente : "ofertas"

    fato_score_docente ||--o{ docente_selo : "conquista"
    dim_selo ||--o{ docente_selo : "catalogo"

    dim_unidade {
        INTEGER id_unidade PK
        TEXT codigo
        TEXT nome_unidade
        TEXT sigla
        INTEGER id_unidade_pai FK
        INTEGER id_centro FK
        TEXT tipo_academica
        INTEGER is_centro
        INTEGER is_eaj
    }

    dim_docente {
        TEXT siape PK
        TEXT nome
        TEXT nome_normalizado
        TEXT formacao
        TEXT tipo_jornada_trabalho
        TEXT vinculo
        INTEGER id_unidade_lotacao FK
        INTEGER id_centro FK
        INTEGER is_eaj
        TEXT id_lattes UK
        TEXT orcid
        TEXT openalex_author_id
        TEXT fonte_producao
        INTEGER is_elegivel_ranking
        TEXT elegibilidade_motivo
    }

    docente_id_bridge {
        TEXT source_system PK
        TEXT external_id PK
        TEXT siape FK
        TEXT match_method
        REAL match_confidence
    }

    dim_componente {
        INTEGER id_componente PK
        TEXT codigo
        TEXT nome
        TEXT nivel
        TEXT modalidade
        REAL ch_total
        INTEGER id_unidade_responsavel FK
    }

    metodologia_versao {
        TEXT versao_id PK
        INTEGER janela_inicio
        INTEGER janela_fim
        REAL peso_avaliacao
        REAL peso_ensino
        REAL peso_pesquisa
        REAL peso_extensao
        REAL peso_aberto
        INTEGER shrinkage_m
        TEXT validacao_json
        INTEGER ativa
    }

    dim_selo {
        TEXT selo_codigo PK
        TEXT nome
        TEXT categoria
        TEXT descricao
        TEXT criterio_regra
    }

    fato_score_docente {
        TEXT siape PK, FK
        TEXT versao_id PK, FK
        REAL score_final
        INTEGER estrelas
        INTEGER rank_geral
        INTEGER rank_centro
        INTEGER rank_departamento
        REAL score_avaliacao
        REAL score_ensino
        REAL score_pesquisa
        REAL score_extensao
        REAL score_aberto
        REAL cobertura_dados_pct
    }

    docente_selo {
        TEXT siape PK, FK
        TEXT versao_id PK, FK
        TEXT selo_codigo PK, FK
    }

    fato_avaliacao_semestral {
        TEXT siape PK, FK
        INTEGER ano PK
        INTEGER periodo PK
        INTEGER qtd_turmas
        INTEGER qtd_discentes
        REAL nota_composta_bruta
        REAL nota_composta_bayesiana
    }

    fato_turma_docente {
        INTEGER id_turma PK
        TEXT siape PK, FK
        INTEGER id_componente FK
        INTEGER ano
        INTEGER periodo
        REAL ch_dedicada_periodo
        INTEGER is_codocencia
        REAL qtd_discentes_rateado
        REAL aval_atuacao_media
    }

    fato_producao_anual {
        TEXT siape PK, FK
        INTEGER ano PK
        REAL ch_ensino
        INTEGER bolsistas_ic
        INTEGER obras_openalex
        INTEGER lattes_biblio
        INTEGER lattes_tecnica
        INTEGER lattes_cultural
        INTEGER acoes_extensao
    }

    fato_atividade_destaque {
        INTEGER id_evidencia PK
        TEXT siape FK
        TEXT pilar
        TEXT subtipo
        TEXT titulo
        INTEGER ano_inicio
        TEXT metrica_chave
        TEXT url_externa
    }

    agg_unidade_metricas {
        INTEGER id_unidade PK, FK
        TEXT versao_id PK, FK
        INTEGER is_centro
        INTEGER is_eaj
        INTEGER qtd_docentes_elegiveis
        REAL score_medio
        REAL score_mediano
        INTEGER qtd_5_estrelas
    }
```

---

## 2. Granularidade e Dicionário de Tabelas (13 Tabelas + 2 FTS5 + 3 Views)

### 2.1 Tabelas de Dimensão e Governança

| Tabela | Grão | PK / FKs | Papel no Sistema |
|---|---|---|---|
| `dim_unidade` | 1 unidade organizacional da UFRN | PK `id_unidade`; FK `id_unidade_pai`, `id_centro` | Consolida `unidades` + `unidades-academicas`, resolvendo a árvore Departamento → Centro / Unidade Acadêmica Especializada (incluindo flag `is_eaj` para a Escola Agrícola de Jundiaí). |
| `dim_docente` | 1 docente ativo do quadro UFRN | PK `siape`; FK `id_unidade_lotacao`, `id_centro` | Tabela-mestra (`docentes`) enriquecida com identidade externa (`id_lattes`, `lattes_data_atualizacao`, `in_dgp`, `resumo_cv`, `orcid`, `openalex_author_id`, `google_scholar_url`, `wos_researcher_id`, `redes_sociais_json`), controle de cobertura (`enrichment_scope`, `has_lattes`, `has_openalex`, `fonte_producao`) e elegibilidade (`is_elegivel_ranking`, `elegibilidade_motivo`). |
| `docente_id_bridge` | 1 mapeamento de ID externo | PK `(source_system, external_id)`; FK `siape` | Auditoria completa da resolução de entidades entre os múltiplos namespaces (`sigaa_id_docente`, `sigaa_id_servidor`, `lattes`, `openalex`, `orcid`), registrando `match_method` e `match_confidence`. |
| `dim_componente` | 1 componente curricular (disciplina) | PK `id_componente`; FK `id_unidade_responsavel` | Consolida os 3 CSVs de `componentes-curriculares` (Presencial, Semi-Presencial e EAD) com `codigo`, `nome`, `nivel`, `modalidade` e carga horária. |
| `metodologia_versao` | 1 versão congelada do ranking | PK `versao_id` | Garante reprodutibilidade e transparência em `/metodologia`: janela temporal, pesos oficiais, parâmetro de shrinkage `m`, cortes das estrelas (`cortes_estrelas_json`), manifesto de fontes (`fontes_manifesto_json`) e métricas de validação estatística (`validacao_json`). |
| `dim_selo` | 1 selo positivo de mérito | PK `selo_codigo` | Catálogo público dos 9 selos positivos (`EXCELENCIA_DIDATICA`, `DESTAQUE_ENSINO`, `PESQUISA_ATIVA`, `EXTENSIONISTA`, `CIENCIA_ABERTA`, `GESTAO_ACADEMICA`, `TRIPE_EQUILIBRADO`, `INOVACAO_TECNOLOGICA`, `PRODUCAO_CULTURAL`). |

### 2.2 Tabelas Fato e Agregadas

| Tabela | Grão | PK / FKs | Papel no Sistema |
|---|---|---|---|
| `fato_score_docente` | `(siape, versao_id)` | PK `(siape, versao_id)`; FK `dim_docente`, `metodologia_versao` | Núcleo analítico do portal: `score_final` (0–100), `estrelas` (1–5), posições (`rank_geral`, `rank_centro`, `rank_departamento`), 5 notas `score_*` e 5 contribuições `contrib_*` (que alimentam o Radar, Decomposição e o Simulador "Meu Ranking"), além de ~35 KPIs brutos auditáveis (UFRN + Novo Lattes + OpenAlex). |
| `docente_selo` | `(siape, versao_id, selo_codigo)` | PK composta; FK `fato_score_docente`, `dim_selo` | Associação N:M dos selos conquistados por cada docente na versão ativa. |
| `fato_avaliacao_semestral` | `(siape, ano, periodo)` | PK composta; FK `dim_docente` | Série temporal semestral ponderada por `qtd_discentes` (inclui `2026.1` para consulta histórica no perfil sem distorcer o score 2022–2025). |
| `fato_turma_docente` | `(id_turma, siape)` | PK composta; FK `dim_docente`, `dim_componente` | Turmas consolidadas na janela, tratando codocência (`is_codocencia` + `qtd_discentes_rateado` pela fração de `ch_dedicada_periodo`) e avaliações específicas da turma. |
| `fato_producao_anual` | `(siape, ano)` | PK composta; FK `dim_docente` | Série anual unificada (ensino, orientações, IC, OpenAlex, séries anuais do `/indicadores/painel` do Novo Lattes, extensão e gestão) para evolução longitudinal no perfil. |
| `fato_atividade_destaque` | 1 evidência auditável | PK `id_evidencia`; FK `dim_docente` | Lista rastreável de projetos de ensino, grupos de pesquisa, ações de extensão, obras OpenAlex, artigos com JCR, patentes/softwares e funções de gestão exibida nas abas do perfil. |
| `agg_unidade_metricas` | `(id_unidade, versao_id)` | PK composta; FK `dim_unidade`, `metodologia_versao` | Estatísticas pré-agregadas por Centro e Departamento (médias, medianas, P25/P75, médias por pilar, contagem de 1★–5★ e cobertura Lattes) para `/unidades` e linha de referência do Radar. |

### 2.3 Busca Textual (`FTS5`) e Views Analíticas

- **`fts_docente` (`FTS5`, `unicode61 remove_diacritics 2`):** busca instantânea (< 5 ms) insensível a acentos sobre nome do docente, departamento/lotação, centro e formação.
- **`fts_componente` (`FTS5`, `unicode61 remove_diacritics 2`):** busca instantânea por código (`IMD0030`, `EAJ...`), nome da disciplina ou unidade responsável.
- **`vw_ranking_atual`:** visão consolidada da versão ativa (`fato_score_docente ⋈ dim_docente ⋈ dim_unidade [lotação + centro]`), servindo `GET /api/v1/docentes`, `GET /api/v1/docentes/{siape}` e `GET /api/v1/comparar`.
- **`vw_componente_docentes`:** agrega `fato_turma_docente ⋈ dim_componente ⋈ dim_docente ⋈ fato_score_docente` por `(id_componente, siape)` com ofertas, carga horária e médias ponderadas de avaliação na disciplina (servindo `GET /api/v1/componentes/{codigo}`).
- **`vw_metodologia_distribuicao`:** histograma global (bins de 5 pontos em `[0, 100]`) com contagem total, recorte EAJ e distribuição por estrelas (servindo `GET /api/v1/metodologia`).

---

## 3. Estratégia de Indexação e Integridade

- **Constraints explícitas:** `CHECK` garantindo `score_final` e notas de pilares em `[0, 100]` (`score_avaliacao` anulável), `estrelas` em `[1, 5]`, `cobertura_dados_pct` em `[0, 100]`, `match_confidence` em `[0, 1]` e flags booleanas em `{0, 1}`.
- **Índices compostos de leitura:** otimizados para paginação e filtros combinados da API (`idx_score_rank`, `idx_score_estrelas`, `idx_score_pilares`, `idx_docente_filtros`, `idx_docente_eaj`, `idx_turma_docente_siape`, `idx_turma_docente_comp`, `idx_agg_unidade_versao`).
- **Portabilidade PostgreSQL:** os tipos (`INTEGER`, `TEXT`, `REAL`) e chaves seguem SQL padrão; para migração para PostgreSQL, basta substituir `AUTOINCREMENT` por `GENERATED ALWAYS AS IDENTITY` e os índices `FTS5` por `GIN(to_tsvector('portuguese', ...))`.
