export interface HealthResponse {
  status: string;
  db_connected: boolean;
  versao_ativa: string | null;
  total_docentes: number;
}

export interface SeloInfo {
  selo_codigo: string;
  nome: string;
  categoria: string;
  descricao: string;
  criterio_regra: string;
  icone: string;
}

export interface PesosConfig {
  avaliacao: number;
  ensino: number;
  pesquisa: number;
  extensao: number;
  aberto: number;
  is_custom: boolean;
}

export interface PilarNotas {
  avaliacao: number | null;
  ensino: number;
  pesquisa: number;
  extensao: number;
  aberto: number;
  score_final: number;
}

export interface DocenteListItem {
  siape: string;
  nome: string;
  formacao: string | null;
  tipo_jornada_trabalho: string | null;
  vinculo: string | null;
  classe_funcional: string | null;
  admissao: string | null;
  id_unidade_lotacao: number | null;
  lotacao_nome: string | null;
  lotacao_sigla: string | null;
  id_centro: number | null;
  centro_nome: string | null;
  centro_sigla: string | null;
  is_eaj: boolean;
  has_lattes: boolean;
  has_openalex: boolean;
  id_lattes: string | null;
  orcid: string | null;
  fonte_producao: string;
  is_elegivel_ranking: boolean;
  elegibilidade_motivo: string;

  score_final: number;
  score_custom: number | null;
  estrelas: number;
  rank_geral: number | null;
  rank_centro: number | null;
  rank_departamento: number | null;
  rank_custom: number | null;
  delta_rank: number | null;
  percentil_geral: number | null;
  cobertura_dados_pct: number;
  pilares_acima_60: number;

  score_avaliacao: number | null;
  score_ensino: number;
  score_pesquisa: number;
  score_extensao: number;
  score_aberto: number;

  contrib_avaliacao: number;
  contrib_ensino: number;
  contrib_pesquisa: number;
  contrib_extensao: number;
  contrib_aberto: number;

  aval_media_bayesiana: number | null;
  aval_qtd_discentes: number;
  ens_qtd_turmas: number;
  ens_orientacoes_total: number;
  pesq_obras_openalex: number;
  lattes_artigos_periodicos: number;
  ext_acoes_total: number;

  selos: string[];
}

export interface DocentesKPIs {
  total_filtrado: number;
  total_elegiveis: number;
  total_eaj: number;
  total_enriquecidos_lattes: number;
  total_enriquecidos_openalex: number;
  score_medio: number | null;
  score_mediano: number | null;
  aval_media: number | null;
  total_5_estrelas: number;
}

export interface DocentesListResponse {
  versao_id: string;
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  pesos_aplicados: PesosConfig;
  kpis: DocentesKPIs;
  items: DocenteListItem[];
}

export interface LinkPublico {
  tipo: string;
  label: string;
  url: string;
}

export interface DocenteCabecalho {
  siape: string;
  nome: string;
  nome_normalizado: string;
  sexo: string | null;
  formacao: string | null;
  tipo_jornada_trabalho: string | null;
  vinculo: string | null;
  categoria: string | null;
  classe_funcional: string | null;
  admissao: string | null;
  id_unidade_lotacao: number | null;
  lotacao_nome: string | null;
  lotacao_sigla: string | null;
  id_centro: number | null;
  centro_nome: string | null;
  centro_sigla: string | null;
  is_eaj: boolean;
  enrichment_scope: string;
  id_lattes: string | null;
  lattes_data_atualizacao: string | null;
  in_dgp: boolean;
  resumo_cv: string | null;
  openalex_author_id: string | null;
  orcid: string | null;
  lattes_url: string | null;
  portal_sigaa_url: string | null;
  google_scholar_url: string | null;
  wos_researcher_id: string | null;
  github_url: string | null;
  redes_sociais: Array<{ nome?: string; endereco?: string; [k: string]: unknown }>;
  external_match_confidence: number | null;
  has_lattes: boolean;
  has_openalex: boolean;
  fonte_producao: string;
  is_elegivel_ranking: boolean;
  elegibilidade_motivo: string;
}

export interface DocenteScoreDetalhe {
  versao_id: string;
  score_final: number;
  estrelas: number;
  rank_geral: number | null;
  rank_centro: number | null;
  rank_departamento: number | null;
  percentil_geral: number | null;
  cobertura_dados_pct: number;
  anos_ativos_janela: number;
  pilares_acima_60: number;

  score_avaliacao: number | null;
  score_ensino: number;
  score_pesquisa: number;
  score_extensao: number;
  score_aberto: number;

  contrib_avaliacao: number;
  contrib_ensino: number;
  contrib_pesquisa: number;
  contrib_extensao: number;
  contrib_aberto: number;

  aval_media_bruta: number | null;
  aval_media_bayesiana: number | null;
  aval_postura_media: number | null;
  aval_atuacao_media: number | null;
  aval_dp_medio: number | null;
  aval_qtd_discentes: number;
  aval_qtd_turmas: number;

  ens_ch_total: number;
  ens_ch_anual_ajustada: number;
  ens_qtd_turmas: number;
  ens_discentes_rateados: number;
  ens_orientacoes_total: number;
  ens_orientacoes_grad: number;
  ens_orientacoes_pos: number;
  ens_projetos_ensino: number;
  ens_multinivel: boolean;

  pesq_projetos_coord: number;
  pesq_projetos_part: number;
  pesq_bolsistas_ic: number;
  pesq_grupos_liderados: number;
  pesq_grupos_consolidados: number;
  pesq_obras_openalex: number;
  pesq_citacoes_openalex: number;
  pesq_pct_open_access: number;

  lattes_artigos_periodicos: number;
  lattes_artigos_jcr: number;
  lattes_livros_capitulos: number;
  lattes_prod_tecnica: number;
  lattes_patentes: number;
  lattes_prod_cultural: number;
  lattes_orientacoes_pos: number;
  lattes_h_scopus: number;
  lattes_h_wos: number;
  lattes_citacoes_scholar: number;

  ext_acoes_total: number;
  ext_acoes_ponderadas: number;
  ext_publico_externo: number;
  ext_discentes_bolsas: number;
  ext_produtos_total: number;

  gestao_meses_funcao: number;
  gestao_qtd_funcoes: number;
}

export interface RadarComparativo {
  docente: PilarNotas;
  departamento: PilarNotas | null;
  centro: PilarNotas | null;
  ufrn: PilarNotas;
}

export interface AvaliacaoSemestralItem {
  ano: number;
  periodo: number;
  semestre: string;
  qtd_turmas: number;
  qtd_discentes: number;
  postura_media_pond: number | null;
  postura_dp_pond: number | null;
  atuacao_media_pond: number | null;
  atuacao_dp_pond: number | null;
  autoavaliacao_media_pond: number | null;
  nota_composta_bruta: number | null;
  nota_composta_bayesiana: number | null;
}

export interface TurmaDocenteItem {
  id_turma: number;
  id_componente: number | null;
  componente_codigo: string | null;
  componente_nome: string | null;
  ano: number;
  periodo: number;
  codigo_turma: string | null;
  nivel_ensino: string | null;
  ch_dedicada_periodo: number;
  is_codocencia: boolean;
  qtd_matriculados_turma: number;
  qtd_discentes_rateado: number;
  aval_qtd_discentes: number | null;
  aval_postura_media: number | null;
  aval_atuacao_media: number | null;
  aval_atuacao_dp: number | null;
}

export interface ProducaoAnualItem {
  ano: number;
  ch_ensino: number;
  orientacoes_grad: number;
  orientacoes_pos: number;
  projetos_ensino: number;
  bolsistas_ic: number;
  obras_openalex: number;
  citacoes_openalex: number;
  lattes_biblio: number;
  lattes_tecnica: number;
  lattes_cultural: number;
  lattes_patentes: number;
  lattes_orientacoes: number;
  acoes_extensao: number;
  publico_externo_extensao: number;
  meses_funcao_gestao: number;
}

export interface AtividadeDestaqueItem {
  id_evidencia: number;
  pilar: string;
  subtipo: string;
  titulo: string;
  ano_inicio: number | null;
  ano_fim: number | null;
  situacao: string | null;
  metrica_chave: string | null;
  url_externa: string | null;
}

export interface DocenteProfileResponse {
  docente: DocenteCabecalho;
  score: DocenteScoreDetalhe;
  selos: SeloInfo[];
  links_publicos: LinkPublico[];
  radar: RadarComparativo;
  avaliacao_semestral: AvaliacaoSemestralItem[];
  turmas: TurmaDocenteItem[];
  producao_anual: ProducaoAnualItem[];
  atividades_destaque: AtividadeDestaqueItem[];
}

export interface DocenteComparacaoItem {
  docente: DocenteCabecalho;
  score: DocenteScoreDetalhe;
  selos: SeloInfo[];
}

export interface CompararResponse {
  versao_id: string;
  referencia_ufrn: PilarNotas;
  docentes: DocenteComparacaoItem[];
}

export interface UnidadeResumo {
  id_unidade: number;
  codigo: string | null;
  nome_unidade: string;
  sigla: string | null;
  municipio: string | null;
  id_centro: number | null;
  centro_nome: string | null;
  centro_sigla: string | null;
  tipo_academica: string;
  is_centro: boolean;
  is_eaj: boolean;
  qtd_docentes_ativos: number;
  qtd_docentes_elegiveis: number;
  qtd_enriquecidos_lattes: number;
  score_medio: number | null;
  score_mediano: number | null;
  score_p25: number | null;
  score_p75: number | null;
  media_avaliacao: number | null;
  media_ensino: number | null;
  media_pesquisa: number | null;
  media_extensao: number | null;
  media_aberto: number | null;
  qtd_5_estrelas: number;
  qtd_4_estrelas: number;
  qtd_3_estrelas: number;
  qtd_2_estrelas: number;
  qtd_1_estrela: number;
}

export interface UnidadesListResponse {
  versao_id: string;
  total: number;
  items: UnidadeResumo[];
}

export interface UnidadeDetalheResponse {
  versao_id: string;
  unidade: UnidadeResumo;
  distribuicao_estrelas: Record<string, number>;
  top_docentes: DocenteListItem[];
}

export interface ComponenteListItem {
  id_componente: number;
  codigo: string;
  nome: string;
  tipo_componente: string | null;
  nivel: string | null;
  modalidade: string | null;
  ch_total: number | null;
  unidade_responsavel_nome: string | null;
  qtd_docentes: number;
  qtd_ofertas: number;
  ultimo_periodo: number | null;
  aval_atuacao_media_pond: number | null;
}

export interface ComponentesListResponse {
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  items: ComponenteListItem[];
}

export interface ComponenteDocenteHistorico {
  siape: string;
  docente_nome: string;
  docente_lotacao: string | null;
  is_eaj: boolean;
  is_elegivel_ranking: boolean;
  docente_score_final: number | null;
  docente_estrelas: number | null;
  qtd_ofertas: number;
  primeiro_periodo: number;
  ultimo_periodo: number;
  ch_total_ministrada: number;
  discentes_estimados: number;
  aval_qtd_discentes: number;
  aval_postura_media_pond: number | null;
  aval_atuacao_media_pond: number | null;
  aval_atuacao_dp_pond: number | null;
}

export interface ComponenteOfertaItem {
  id_turma: number;
  ano: number;
  periodo: number;
  codigo_turma: string | null;
  siape: string;
  docente_nome: string;
  ch_dedicada_periodo: number;
  qtd_matriculados_turma: number;
  aval_qtd_discentes: number | null;
  aval_postura_media: number | null;
  aval_atuacao_media: number | null;
}

export interface ComponenteDetalheResponse {
  componente: ComponenteListItem;
  docentes: ComponenteDocenteHistorico[];
  historico_ofertas: ComponenteOfertaItem[];
}

export interface HistogramaFaixa {
  faixa_inicio: number;
  faixa_fim: number;
  label: string;
  qtd_docentes: number;
  qtd_docentes_eaj: number;
  qtd_5_estrelas: number;
  qtd_4_estrelas: number;
  qtd_3_estrelas: number;
  qtd_2_estrelas: number;
  qtd_1_estrela: number;
}

export interface TabelaMetadado {
  nome: string;
  tipo: string;
  linhas: number;
}

export interface CoberturaInstitucional {
  total_docentes_ativos: number;
  total_elegiveis: number;
  total_eaj: number;
  total_com_lattes: number;
  total_eaj_com_lattes: number;
  total_com_openalex: number;
  total_eaj_com_openalex: number;
  total_com_orcid: number;
  total_com_avaliacao: number;
}

export interface MetodologiaResponse {
  versao_id: string;
  janela_inicio: number;
  janela_fim: number;
  data_execucao_etl: string;
  pesos_oficiais: PesosConfig;
  shrinkage_m: number;
  faixas_estrelas: Array<Record<string, unknown>>;
  selos_catalogo: SeloInfo[];
  fontes_manifesto: Record<string, unknown>;
  cobertura_banco: CoberturaInstitucional;
  histograma_scores: HistogramaFaixa[];
  distribuicao_estrelas: Record<string, number>;
  distribuicao_estrelas_eaj: Record<string, number>;
  validacao_estatistica: Record<string, unknown> | null;
  banco_metadados: TabelaMetadado[];
  nota_etica: string;
}
