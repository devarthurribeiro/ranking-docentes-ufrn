"""Modelos Pydantic v2 da API v1 do Ranking dos Docentes da UFRN."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    db_connected: bool
    versao_ativa: str | None = None
    total_docentes: int = 0


class SeloInfo(BaseModel):
    selo_codigo: str
    nome: str
    categoria: str
    descricao: str
    criterio_regra: str
    icone: str


class PesosConfig(BaseModel):
    avaliacao: float
    ensino: float
    pesquisa: float
    extensao: float
    aberto: float
    is_custom: bool = False


class PilarNotas(BaseModel):
    avaliacao: float | None = None
    ensino: float = 0.0
    pesquisa: float = 0.0
    extensao: float = 0.0
    aberto: float = 0.0
    score_final: float = 0.0


class DocenteListItem(BaseModel):
    siape: str
    nome: str
    formacao: str | None = None
    tipo_jornada_trabalho: str | None = None
    vinculo: str | None = None
    classe_funcional: str | None = None
    admissao: str | None = None
    id_unidade_lotacao: int | None = None
    lotacao_nome: str | None = None
    lotacao_sigla: str | None = None
    id_centro: int | None = None
    centro_nome: str | None = None
    centro_sigla: str | None = None
    is_eaj: bool = False
    has_lattes: bool = False
    has_openalex: bool = False
    id_lattes: str | None = None
    orcid: str | None = None
    fonte_producao: str = "SIGAA_ONLY"
    is_elegivel_ranking: bool = False
    elegibilidade_motivo: str = "ELEGIVEL"

    score_final: float
    score_custom: float | None = None
    estrelas: int
    rank_geral: int | None = None
    rank_centro: int | None = None
    rank_departamento: int | None = None
    rank_custom: int | None = None
    delta_rank: int | None = None
    percentil_geral: float | None = None
    cobertura_dados_pct: float
    pilares_acima_60: int = 0

    score_avaliacao: float | None = None
    score_ensino: float
    score_pesquisa: float
    score_extensao: float
    score_aberto: float

    contrib_avaliacao: float
    contrib_ensino: float
    contrib_pesquisa: float
    contrib_extensao: float
    contrib_aberto: float

    aval_media_bayesiana: float | None = None
    aval_qtd_discentes: int = 0
    ens_qtd_turmas: int = 0
    ens_orientacoes_total: int = 0
    pesq_obras_openalex: int = 0
    lattes_artigos_periodicos: int = 0
    ext_acoes_total: int = 0

    selos: list[str] = Field(default_factory=list)


class DocentesKPIs(BaseModel):
    total_filtrado: int
    total_elegiveis: int
    total_eaj: int
    total_enriquecidos_lattes: int
    total_enriquecidos_openalex: int
    score_medio: float | None = None
    score_mediano: float | None = None
    aval_media: float | None = None
    total_5_estrelas: int = 0


class DocentesListResponse(BaseModel):
    versao_id: str
    total: int
    page: int
    page_size: int
    total_pages: int
    pesos_aplicados: PesosConfig
    kpis: DocentesKPIs
    items: list[DocenteListItem]


class LinkPublico(BaseModel):
    tipo: str
    label: str
    url: str


class DocenteCabecalho(BaseModel):
    siape: str
    nome: str
    nome_normalizado: str
    sexo: str | None = None
    formacao: str | None = None
    tipo_jornada_trabalho: str | None = None
    vinculo: str | None = None
    categoria: str | None = None
    classe_funcional: str | None = None
    admissao: str | None = None
    id_unidade_lotacao: int | None = None
    lotacao_nome: str | None = None
    lotacao_sigla: str | None = None
    id_centro: int | None = None
    centro_nome: str | None = None
    centro_sigla: str | None = None
    is_eaj: bool = False
    enrichment_scope: str = "none"
    id_lattes: str | None = None
    lattes_data_atualizacao: str | None = None
    in_dgp: bool = False
    resumo_cv: str | None = None
    openalex_author_id: str | None = None
    orcid: str | None = None
    lattes_url: str | None = None
    portal_sigaa_url: str | None = None
    google_scholar_url: str | None = None
    wos_researcher_id: str | None = None
    github_url: str | None = None
    redes_sociais: list[dict[str, Any]] = Field(default_factory=list)
    external_match_confidence: float | None = None
    has_lattes: bool = False
    has_openalex: bool = False
    fonte_producao: str = "SIGAA_ONLY"
    is_elegivel_ranking: bool = False
    elegibilidade_motivo: str = "ELEGIVEL"


class DocenteScoreDetalhe(BaseModel):
    versao_id: str
    score_final: float
    estrelas: int
    rank_geral: int | None = None
    rank_centro: int | None = None
    rank_departamento: int | None = None
    percentil_geral: float | None = None
    cobertura_dados_pct: float
    anos_ativos_janela: float
    pilares_acima_60: int

    score_avaliacao: float | None = None
    score_ensino: float
    score_pesquisa: float
    score_extensao: float
    score_aberto: float

    contrib_avaliacao: float
    contrib_ensino: float
    contrib_pesquisa: float
    contrib_extensao: float
    contrib_aberto: float

    aval_media_bruta: float | None = None
    aval_media_bayesiana: float | None = None
    aval_postura_media: float | None = None
    aval_atuacao_media: float | None = None
    aval_dp_medio: float | None = None
    aval_qtd_discentes: int = 0
    aval_qtd_turmas: int = 0

    ens_ch_total: float = 0.0
    ens_ch_anual_ajustada: float = 0.0
    ens_qtd_turmas: int = 0
    ens_discentes_rateados: float = 0.0
    ens_orientacoes_total: int = 0
    ens_orientacoes_grad: int = 0
    ens_orientacoes_pos: int = 0
    ens_projetos_ensino: int = 0
    ens_multinivel: bool = False

    pesq_projetos_coord: int = 0
    pesq_projetos_part: int = 0
    pesq_bolsistas_ic: int = 0
    pesq_grupos_liderados: int = 0
    pesq_grupos_consolidados: int = 0
    pesq_obras_openalex: int = 0
    pesq_citacoes_openalex: int = 0
    pesq_pct_open_access: float = 0.0

    lattes_artigos_periodicos: int = 0
    lattes_artigos_jcr: int = 0
    lattes_livros_capitulos: int = 0
    lattes_prod_tecnica: int = 0
    lattes_patentes: int = 0
    lattes_prod_cultural: int = 0
    lattes_orientacoes_pos: int = 0
    lattes_h_scopus: int = 0
    lattes_h_wos: int = 0
    lattes_citacoes_scholar: int = 0

    ext_acoes_total: int = 0
    ext_acoes_ponderadas: float = 0.0
    ext_publico_externo: int = 0
    ext_discentes_bolsas: int = 0
    ext_produtos_total: int = 0

    gestao_meses_funcao: float = 0.0
    gestao_qtd_funcoes: int = 0


class RadarComparativo(BaseModel):
    docente: PilarNotas
    departamento: PilarNotas | None = None
    centro: PilarNotas | None = None
    ufrn: PilarNotas


class AvaliacaoSemestralItem(BaseModel):
    ano: int
    periodo: int
    semestre: str
    qtd_turmas: int
    qtd_discentes: int
    postura_media_pond: float | None = None
    postura_dp_pond: float | None = None
    atuacao_media_pond: float | None = None
    atuacao_dp_pond: float | None = None
    autoavaliacao_media_pond: float | None = None
    nota_composta_bruta: float | None = None
    nota_composta_bayesiana: float | None = None


class TurmaDocenteItem(BaseModel):
    id_turma: int
    id_componente: int | None = None
    componente_codigo: str | None = None
    componente_nome: str | None = None
    ano: int
    periodo: int
    codigo_turma: str | None = None
    nivel_ensino: str | None = None
    ch_dedicada_periodo: float
    is_codocencia: bool = False
    qtd_matriculados_turma: int
    qtd_discentes_rateado: float
    aval_qtd_discentes: int | None = None
    aval_postura_media: float | None = None
    aval_atuacao_media: float | None = None
    aval_atuacao_dp: float | None = None


class ProducaoAnualItem(BaseModel):
    ano: int
    ch_ensino: float
    orientacoes_grad: int
    orientacoes_pos: int
    projetos_ensino: int
    bolsistas_ic: int
    obras_openalex: int
    citacoes_openalex: int
    lattes_biblio: int
    lattes_tecnica: int
    lattes_cultural: int
    lattes_patentes: int
    lattes_orientacoes: int
    acoes_extensao: int
    publico_externo_extensao: int
    meses_funcao_gestao: float


class AtividadeDestaqueItem(BaseModel):
    id_evidencia: int
    pilar: str
    subtipo: str
    titulo: str
    ano_inicio: int | None = None
    ano_fim: int | None = None
    situacao: str | None = None
    metrica_chave: str | None = None
    url_externa: str | None = None


class DocenteProfileResponse(BaseModel):
    docente: DocenteCabecalho
    score: DocenteScoreDetalhe
    selos: list[SeloInfo]
    links_publicos: list[LinkPublico]
    radar: RadarComparativo
    avaliacao_semestral: list[AvaliacaoSemestralItem]
    turmas: list[TurmaDocenteItem]
    producao_anual: list[ProducaoAnualItem]
    atividades_destaque: list[AtividadeDestaqueItem]


class DocenteComparacaoItem(BaseModel):
    docente: DocenteCabecalho
    score: DocenteScoreDetalhe
    selos: list[SeloInfo]


class CompararResponse(BaseModel):
    versao_id: str
    referencia_ufrn: PilarNotas
    docentes: list[DocenteComparacaoItem]


class UnidadeResumo(BaseModel):
    id_unidade: int
    codigo: str | None = None
    nome_unidade: str
    sigla: str | None = None
    municipio: str | None = None
    id_centro: int | None = None
    centro_nome: str | None = None
    centro_sigla: str | None = None
    tipo_academica: str
    is_centro: bool
    is_eaj: bool
    qtd_docentes_ativos: int
    qtd_docentes_elegiveis: int
    qtd_enriquecidos_lattes: int
    score_medio: float | None = None
    score_mediano: float | None = None
    score_p25: float | None = None
    score_p75: float | None = None
    media_avaliacao: float | None = None
    media_ensino: float | None = None
    media_pesquisa: float | None = None
    media_extensao: float | None = None
    media_aberto: float | None = None
    qtd_5_estrelas: int
    qtd_4_estrelas: int
    qtd_3_estrelas: int
    qtd_2_estrelas: int
    qtd_1_estrela: int


class UnidadesListResponse(BaseModel):
    versao_id: str
    total: int
    items: list[UnidadeResumo]


class UnidadeDetalheResponse(BaseModel):
    versao_id: str
    unidade: UnidadeResumo
    distribuicao_estrelas: dict[str, int]
    top_docentes: list[DocenteListItem]


class ComponenteListItem(BaseModel):
    id_componente: int
    codigo: str
    nome: str
    tipo_componente: str | None = None
    nivel: str | None = None
    modalidade: str | None = None
    ch_total: float | None = None
    unidade_responsavel_nome: str | None = None
    qtd_docentes: int = 0
    qtd_ofertas: int = 0
    ultimo_periodo: int | None = None
    aval_atuacao_media_pond: float | None = None


class ComponentesListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    total_pages: int
    items: list[ComponenteListItem]


class ComponenteDocenteHistorico(BaseModel):
    siape: str
    docente_nome: str
    docente_lotacao: str | None = None
    is_eaj: bool
    is_elegivel_ranking: bool
    docente_score_final: float | None = None
    docente_estrelas: int | None = None
    qtd_ofertas: int
    primeiro_periodo: int
    ultimo_periodo: int
    ch_total_ministrada: float
    discentes_estimados: float
    aval_qtd_discentes: int
    aval_postura_media_pond: float | None = None
    aval_atuacao_media_pond: float | None = None
    aval_atuacao_dp_pond: float | None = None


class ComponenteOfertaItem(BaseModel):
    id_turma: int
    ano: int
    periodo: int
    codigo_turma: str | None = None
    siape: str
    docente_nome: str
    ch_dedicada_periodo: float
    qtd_matriculados_turma: int
    aval_qtd_discentes: int | None = None
    aval_postura_media: float | None = None
    aval_atuacao_media: float | None = None


class ComponenteDetalheResponse(BaseModel):
    componente: ComponenteListItem
    docentes: list[ComponenteDocenteHistorico]
    historico_ofertas: list[ComponenteOfertaItem]


class HistogramaFaixa(BaseModel):
    faixa_inicio: int
    faixa_fim: int
    label: str
    qtd_docentes: int
    qtd_docentes_eaj: int
    qtd_5_estrelas: int
    qtd_4_estrelas: int
    qtd_3_estrelas: int
    qtd_2_estrelas: int
    qtd_1_estrela: int


class TabelaMetadado(BaseModel):
    nome: str
    tipo: str
    linhas: int


class CoberturaInstitucional(BaseModel):
    total_docentes_ativos: int
    total_elegiveis: int
    total_eaj: int
    total_com_lattes: int
    total_eaj_com_lattes: int
    total_com_openalex: int
    total_eaj_com_openalex: int
    total_com_orcid: int
    total_com_avaliacao: int


class MetodologiaResponse(BaseModel):
    versao_id: str
    janela_inicio: int
    janela_fim: int
    data_execucao_etl: str
    pesos_oficiais: PesosConfig
    shrinkage_m: int
    faixas_estrelas: list[dict[str, Any]]
    selos_catalogo: list[SeloInfo]
    fontes_manifesto: dict[str, Any]
    cobertura_banco: CoberturaInstitucional
    histograma_scores: list[HistogramaFaixa]
    distribuicao_estrelas: dict[str, int]
    distribuicao_estrelas_eaj: dict[str, int]
    validacao_estatistica: dict[str, Any] | None = None
    banco_metadados: list[TabelaMetadado]
    nota_etica: str
