# Ranking dos Docentes da UFRN

Sistema público de Ciência de Dados para avaliação multidimensional, auditável e transparente dos docentes ativos da **Universidade Federal do Rio Grande do Norte (UFRN)** na janela **2022–2025**, integrando bases oficiais abertas do portal `dados.ufrn.br`, Portal Público do SIGAA, API pública do **Novo Lattes (CNPq)**, **OpenAlex** e **ORCID**.

## Arquitetura do Projeto

```
dados.ufrn.br (CKAN/CSV) + SIGAA Público + Novo Lattes + OpenAlex + ORCID
        │
        ▼  etl/bronze_*.py (Ingestão imutável + cache em disco)
data/bronze/
        │
        ▼  etl/silver_transform.py (DuckDB: saneamento, codocência, bridge de IDs)
data/silver/*.parquet
        │
        ▼  etl/gold_scoring.py + etl/load_sqlite.py + etl/validate.py
data/gold/ranking_docentes_ufrn.db (13 tabelas + 2 FTS5 + 3 views)
        │
        ▼  backend/ (FastAPI + Pydantic v2, conexão SQLite read-only)
API REST /api/v1/* + SPA React (frontend/dist) em http://localhost:8000
```

### Pilares e Pesos Oficiais (`v1.0`, janela 2022–2025)

| Pilar | Peso | Principais Fontes e Controles Anti-Viés |
|---|---:|---|
| **1. Avaliação Discente** | 30% | `avaliacoes-de-docencia` — Shrinkage Bayesiano ($m = 30$) ponderado por `qtd_discentes` com priori do Centro + penalidade suave para alta dispersão |
| **2. Ensino & Formação** | 25% | `turmas`, `componentes-curriculares`, `matriculas-componentes`, `projetos-de-ensino`, `trabalhos-de-conclusao-de-curso`, Novo Lattes — ajuste por jornada e rateio de codocência |
| **3. Pesquisa & Produção** | 25% | `pesquisadores`, `bolsistas-de-iniciacao-cientifica`, `grupos-de-pesquisa`, **OpenAlex**, **Novo Lattes** (artigos/JCR, livros/capítulos, técnica, patentes, produção cultural) com operador híbrido 60% global / 40% intra-centro |
| **4. Extensão Universitária** | 15% | `atividades-de-extensao` (somente `CONCLUÍDA` e `EM EXECUÇÃO`), `produtos-de-extensao` — ponderação por tipo de ação, público externo (winsorizado P99) e engajamento discente |
| **5. Presença Aberta & Gestão** | 5% | ORCID, taxa de acesso aberto (`is_oa`), atualização recente do Lattes, links públicos e funções `CD/FG/FCC` (`funcoes`) |

- **Escala:** `0,00` a `100,00` com renormalização dinâmica caso `score_avaliacao` seja ausente.
- **Classificação:** `1★` a `5★` por faixas absolutas (5★ exige `score_final >= 80,0` **e** pelo menos 3 pilares `>= 60,0`) + **9 selos positivos de mérito**.

## Como Executar

### Pré-requisitos
- Python `>= 3.11` com [`uv`](https://docs.astral.sh/uv/)
- Node.js `>= 20` (para compilar o frontend React/Vite)

### 1. Instalar dependências
```bash
uv sync
cd frontend && npm install && npm run build && cd ..
```

### 2. Executar o pipeline ETL (opcional se `data/gold/ranking_docentes_ufrn.db` já estiver gerado)
```bash
# Coleta dados.ufrn.br + enriquecimento SIGAA/Lattes/OpenAlex/ORCID (escopo EAJ por padrão)
uv run python -m etl.run_pipeline --enrich-scope eaj

# Ou apenas reprocessar Silver -> Gold -> SQLite usando o cache local já baixado:
uv run python -m etl.run_pipeline --skip-download --skip-enrichment
```

### 3. Subir a aplicação integrada (API + Frontend) em um único comando
```bash
uv run uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
Acesse:
- Aplicação Web: `http://localhost:8000`
- Documentação OpenAPI (Swagger): `http://localhost:8000/docs`
- Healthcheck: `http://localhost:8000/api/v1/health`

### 4. Desenvolvimento separado (hot-reload)
```bash
# Terminal 1 (Backend)
uv run uvicorn backend.main:app --reload --port 8000

# Terminal 2 (Frontend Vite com proxy /api -> 127.0.0.1:8000)
cd frontend && npm run dev
```

## Endpoints da API (`/api/v1`)

| Método e Rota | Descrição |
|---|---|
| `GET /api/v1/health` | Status da API, versão ativa e contagem de docentes |
| `GET /api/v1/docentes` | Ranking paginado com busca FTS5 (`q`), filtros (`id_centro`, `id_unidade`, `apenas_eaj`, `apenas_enriquecidos`, `formacao`, `jornada`, `estrelas`, `selo`, `elegivel`), KPIs e **Simulador de Pesos** (`w_aval`, `w_ens`, `w_pesq`, `w_ext`, `w_aberto`) |
| `GET /api/v1/docentes/{siape}` | Perfil completo, ranks, radar (docente vs. depto vs. centro vs. UFRN), KPIs UFRN/Lattes/OpenAlex, séries semestrais/anuais, turmas e evidências |
| `GET /api/v1/comparar?siapes=...` | Comparação lado a lado de até 4 docentes + médias UFRN |
| `GET /api/v1/unidades` | Ranking agregado de Centros e Departamentos (`tipo=centro\|departamento\|todos`) |
| `GET /api/v1/unidades/{id_unidade}` | Detalhes da unidade, distribuição 1★–5★ e top docentes |
| `GET /api/v1/componentes` | Busca FTS5 de componentes curriculares (disciplinas) |
| `GET /api/v1/componentes/{codigo}` | Histórico de docentes e avaliações discentes na disciplina |
| `GET /api/v1/metodologia` | Pesos, faixas, 9 selos, cobertura das fontes, histograma, validação estatística e metadados do SQLite |

## Testes Automatizados

```bash
uv run pytest
```

## Nota Ética e Transparência
Todas as coletas respeitam estritamente fontes públicas abertas e APIs documentadas, sem contorno de CAPTCHA (`cv-list` do CNPq não é automatizado). As métricas refletem registros administrativos e acadêmicos públicos de 2022–2025 e têm finalidade exclusivamente acadêmica e científica. Para mais detalhes, consulte [docs/metodologia_publica.md](docs/metodologia_publica.md) e [db/DER.md](db/DER.md).
