"""Configurações e constantes canônicas do Ranking dos Docentes da UFRN."""

from __future__ import annotations

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Diretórios e caminhos canônicos
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("RANKING_DATA_DIR", PROJECT_ROOT / "data"))
BRONZE_DIR = DATA_DIR / "bronze"
BRONZE_UFRN_DIR = BRONZE_DIR / "ufrn"
BRONZE_CACHE_DIR = BRONZE_DIR / "cache"
FOTOS_CACHE_DIR = BRONZE_CACHE_DIR / "fotos"
SILVER_DIR = DATA_DIR / "silver"
GOLD_DIR = DATA_DIR / "gold"
GOLD_PARQUET_DIR = GOLD_DIR / "parquet"

DB_PATH = Path(os.environ.get("RANKING_DB_PATH", GOLD_DIR / "ranking_docentes_ufrn.db"))
SCHEMA_PATH = PROJECT_ROOT / "db" / "schema.sql"

MANIFEST_UFRN_PATH = BRONZE_DIR / "manifest_ufrn.json"
MANIFEST_ENRICHMENT_PATH = BRONZE_DIR / "manifest_enrichment.json"
EAJ_SIAPES_PATH = BRONZE_DIR / "eaj_siapes.json"
VALIDACAO_ESTATISTICA_PATH = GOLD_DIR / "validacao_estatistica.json"

# ---------------------------------------------------------------------------
# Parâmetros da Metodologia v1.0
# ---------------------------------------------------------------------------
VERSAO_ID = "v1.0"
JANELA_INICIO = 2022
JANELA_FIM = 2025
SEMESTRES_JANELA = [
    "2022.1",
    "2022.2",
    "2023.1",
    "2023.2",
    "2024.1",
    "2024.2",
    "2025.1",
    "2025.2",
]

PESOS_OFICIAIS: dict[str, float] = {
    "avaliacao": 0.30,
    "ensino": 0.25,
    "pesquisa": 0.25,
    "extensao": 0.15,
    "aberto": 0.05,
}

SHRINKAGE_M = 30

# Ajuste proporcional por regime de trabalho (usado na CH anual de Ensino)
FATOR_JORNADA: dict[str, float] = {
    "Dedicação exclusiva": 1.00,
    "40 horas semanais": 0.85,
    "20 horas semanais": 0.50,
}

# Faixas absolutas calibradas de estrelas (1★ a 5★)
FAIXAS_ESTRELAS: list[dict[str, object]] = [
    {
        "estrelas": 5,
        "rotulo": "Excelência Institucional",
        "min_score": 80.0,
        "max_score": 100.0,
        "clausula_equilibrio": "Requer >= 3 pilares com nota >= 60.0",
        "min_pilares_60": 3,
    },
    {
        "estrelas": 4,
        "rotulo": "Alto Desempenho",
        "min_score": 65.0,
        "max_score": 80.0,
        "clausula_equilibrio": "Inclui scores >= 80.0 que não cumpram a cláusula de equilíbrio",
        "min_pilares_60": 0,
    },
    {
        "estrelas": 3,
        "rotulo": "Desempenho Sólido",
        "min_score": 50.0,
        "max_score": 65.0,
        "clausula_equilibrio": None,
        "min_pilares_60": 0,
    },
    {
        "estrelas": 2,
        "rotulo": "Em Consolidação",
        "min_score": 35.0,
        "max_score": 50.0,
        "clausula_equilibrio": None,
        "min_pilares_60": 0,
    },
    {
        "estrelas": 1,
        "rotulo": "Baixa Atividade Registrada",
        "min_score": 0.0,
        "max_score": 35.0,
        "clausula_equilibrio": None,
        "min_pilares_60": 0,
    },
]

# Catálogo oficial dos 9 selos positivos de mérito
SELOS_CATALOGO: list[dict[str, str]] = [
    {
        "selo_codigo": "EXCELENCIA_DIDATICA",
        "nome": "Excelência Didática",
        "categoria": "Avaliação",
        "descricao": "Destaque entre os docentes mais bem avaliados pelos discentes com amostra robusta.",
        "criterio_regra": "Top 10% em score_avaliacao entre elegíveis com >= 50 respostas discentes na janela 2022–2025.",
        "icone": "award",
    },
    {
        "selo_codigo": "DESTAQUE_ENSINO",
        "nome": "Destaque em Ensino",
        "categoria": "Ensino",
        "descricao": "Atuação de destaque em docência, orientações e projetos de ensino no seu Centro.",
        "criterio_regra": "Top 10% em score_ensino dentro do Centro/Unidade Acadêmica.",
        "icone": "book-open",
    },
    {
        "selo_codigo": "PESQUISA_ATIVA",
        "nome": "Pesquisa Ativa",
        "categoria": "Pesquisa",
        "descricao": "Produção científica relevante, liderança de grupo de pesquisa consolidado ou formação em IC.",
        "criterio_regra": "Top 10% em score_pesquisa no Centro ou líder de grupo consolidado com orientações de IC na janela.",
        "icone": "flask-conical",
    },
    {
        "selo_codigo": "EXTENSIONISTA",
        "nome": "Extensionista",
        "categoria": "Extensão",
        "descricao": "Forte impacto em ações de extensão universitária conectadas à sociedade.",
        "criterio_regra": "Top 10% em score_extensao no Centro com >= 2 ações concluídas/em execução na janela.",
        "icone": "globe",
    },
    {
        "selo_codigo": "CIENCIA_ABERTA",
        "nome": "Ciência Aberta",
        "categoria": "Presença Aberta",
        "descricao": "Compromisso com transparência científica via ORCID verificado e publicações em acesso aberto.",
        "criterio_regra": "ORCID verificado e >= 50% de obras em acesso aberto (is_oa) no OpenAlex.",
        "icone": "unlock",
    },
    {
        "selo_codigo": "GESTAO_ACADEMICA",
        "nome": "Gestão Acadêmica",
        "categoria": "Gestão",
        "descricao": "Serviço institucional em funções de direção, chefia ou coordenação (CD/FG/FCC).",
        "criterio_regra": "Exercício de função gratificada ou cargo de direção registrado em funcoes na janela 2022–2025.",
        "icone": "building-2",
    },
    {
        "selo_codigo": "TRIPE_EQUILIBRADO",
        "nome": "Tripé Equilibrado",
        "categoria": "Excelência",
        "descricao": "Atuação simultânea de alto nível em Ensino, Pesquisa e Extensão.",
        "criterio_regra": "Notas >= 65.0 simultaneamente em score_ensino, score_pesquisa e score_extensao.",
        "icone": "compass",
    },
    {
        "selo_codigo": "INOVACAO_TECNOLOGICA",
        "nome": "Inovação Tecnológica",
        "categoria": "Pesquisa",
        "descricao": "Registro de patentes, programas de computador ou produtos tecnológicos no Novo Lattes.",
        "criterio_regra": ">= 1 patente, software ou produto tecnológico registrado no Novo Lattes na janela 2022–2025.",
        "icone": "cpu",
    },
    {
        "selo_codigo": "PRODUCAO_CULTURAL",
        "nome": "Produção Cultural",
        "categoria": "Pesquisa",
        "descricao": "Produção artística e cultural reconhecida no Novo Lattes.",
        "criterio_regra": ">= 1 produção artística/cultural registrada no Novo Lattes na janela 2022–2025.",
        "icone": "palette",
    },
]

# ---------------------------------------------------------------------------
# Endpoints Oficiais de Coleta (Fontes Abertas — Zero burla de CAPTCHA)
# ---------------------------------------------------------------------------
CKAN_API_BASE = "https://dados.ufrn.br/api/3/action"
DADOS_UFRN_DATASET_URL = "https://dados.ufrn.br/dataset"

SIGAA_DOCENTE_URL = "https://sigaa.ufrn.br/sigaa/public/docente/portal.jsf"
LATTES_API_BASE = "https://busca-cv-lattes-api.cnpq.br/busca-textual-api/v1"
LATTES_PUBLIC_URL = "https://busca-cv-lattes.cnpq.br/curriculo"

OPENALEX_API_BASE = "https://api.openalex.org"
OPENALEX_UFRN_ID = "I35046152"
OPENALEX_UFRN_ROR = "https://ror.org/04wn09761"
OPENALEX_MAILTO = os.environ.get("OPENALEX_MAILTO", "ranking-docentes-ufrn@ufrn.br")
OPENALEX_API_KEY = os.environ.get("OPENALEX_API_KEY", "").strip() or None

ORCID_API_BASE = "https://pub.orcid.org/v3.0"

# ---------------------------------------------------------------------------
# Catálogo de Datasets do dados.ufrn.br para Ingestão Bronze
# ---------------------------------------------------------------------------
UFRN_DATASETS_SINGLE: list[str] = [
    "docentes",
    "unidades",
    "unidades-academicas",
    "avaliacoes-de-docencia",
    "avaliacoes-de-desempenho-de-docentes",
    "funcoes",
    "solicitacoes-de-afastamentos",
    "projetos-de-ensino",
    "trabalhos-de-conclusao-de-curso",
    "pesquisadores",
    "bolsistas-de-iniciacao-cientifica",
    "grupos-de-pesquisa",
    "atividades-de-extensao",
    "produtos-de-extensao",
]

# Datasets com múltiplos CSVs que devem ser baixados integralmente
UFRN_DATASETS_MULTI_ALL: list[str] = [
    "componentes-curriculares",
]

# Datasets particionados por semestre (filtrados pela janela 2022.1–2025.2)
UFRN_DATASETS_SEMESTRAL: list[str] = [
    "turmas",
    "matriculas-componentes",
]

# EAJ-UFRN (Escola Agrícola de Jundiaí) — escopo prioritário de enriquecimento
EAJ_KEYWORDS: tuple[str, ...] = ("ESCOLA AGRICOLA DE JUNDIAI", "EAJ")
EAJ_REFERENCE_SIAPE = "1375337"  # Prof. Josenalde Barbosa de Oliveira
EAJ_REFERENCE_LATTES = "0503501772199456"
