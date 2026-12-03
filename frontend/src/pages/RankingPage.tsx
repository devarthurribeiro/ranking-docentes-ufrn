import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  ArrowDown,
  ArrowUp,
  BookOpen,
  Check,
  ChevronLeft,
  ChevronRight,
  Filter,
  GitCompareArrows,
  Leaf,
  ListOrdered,
  Plus,
  Search,
  SlidersHorizontal,
  UserCheck,
  Users,
  X,
} from 'lucide-react';
import { api, DocentesQueryParams } from '../services/api';
import type { DocentesListResponse, UnidadeResumo } from '../types/api';
import {
  OFFICIAL_WEIGHTS,
  PILLARS,
  SELOS_CANONICOS,
  SELO_BY_CODE,
  WeightConfig,
  formatInt,
  formatNumber,
  isOfficialWeights,
  normalizeWeightPercentages,
} from '../constants/ufrn';
import { useCompare } from '../context/CompareContext';
import { DocenteAvatar } from '../components/DocenteAvatar';
import { PillarMiniBars } from '../components/PillarMiniBars';
import { ScoreBadge } from '../components/ScoreBadge';
import { SeloBadge, SourceChip } from '../components/SeloBadge';
import { StarRating } from '../components/StarRating';
import { EmptyState, ErrorBanner, LoadingCardGrid } from '../components/StateFeedback';
import { WeightSimulatorDrawer } from '../components/WeightSimulatorDrawer';

const SORT_OPTIONS = [
  { value: 'score_final', label: 'Score Geral (Oficial / Simulado)' },
  { value: 'score_avaliacao', label: 'Pilar: Avaliação Discente' },
  { value: 'score_ensino', label: 'Pilar: Ensino & Formação' },
  { value: 'score_pesquisa', label: 'Pilar: Pesquisa & Produção' },
  { value: 'score_extensao', label: 'Pilar: Extensão Universitária' },
  { value: 'score_aberto', label: 'Pilar: Presença Aberta & Gestão' },
  { value: 'aval_media_bayesiana', label: 'Avaliação Discente (Bayesiana)' },
  { value: 'lattes_artigos_periodicos', label: 'Artigos em Periódicos (Lattes)' },
  { value: 'nome', label: 'Nome (A–Z)' },
];

export function RankingPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { toggle, has, isFull } = useCompare();

  // Initialize filter states from URL search params for shareable links
  const [searchInput, setSearchInput] = useState(searchParams.get('q') ?? '');
  const [debouncedQ, setDebouncedQ] = useState((searchParams.get('q') ?? '').trim());
  const [apenasEaj, setApenasEaj] = useState(searchParams.get('apenas_eaj') === 'true');
  const [apenasEnriquecidos, setApenasEnriquecidos] = useState(
    searchParams.get('apenas_enriquecidos') === 'true'
  );
  const [idCentro, setIdCentro] = useState<number | undefined>(
    searchParams.get('id_centro') ? Number(searchParams.get('id_centro')) : undefined
  );
  const [idUnidade, setIdUnidade] = useState<number | undefined>(
    searchParams.get('id_unidade') ? Number(searchParams.get('id_unidade')) : undefined
  );
  const [formacao, setFormacao] = useState(searchParams.get('formacao') ?? '');
  const [jornada, setJornada] = useState(searchParams.get('jornada') ?? '');
  const [estrelas, setEstrelas] = useState<number | undefined>(
    searchParams.get('estrelas') ? Number(searchParams.get('estrelas')) : undefined
  );
  const [selo, setSelo] = useState(searchParams.get('selo') ?? '');
  const [elegivel, setElegivel] = useState(searchParams.get('elegivel') !== 'false');
  const [rankNoFiltro, setRankNoFiltro] = useState(searchParams.get('rank_no_filtro') === 'true');
  const [sortBy, setSortBy] = useState(searchParams.get('sort_by') ?? 'score_final');
  const [order, setOrder] = useState<'asc' | 'desc'>(
    searchParams.get('order') === 'asc' ? 'asc' : 'desc'
  );
  const [page, setPage] = useState(Number(searchParams.get('page') ?? 1) || 1);

  const [showFilters, setShowFilters] = useState(false);
  const [showSimulator, setShowSimulator] = useState(false);
  const [weights, setWeights] = useState<WeightConfig>(OFFICIAL_WEIGHTS);

  const [centros, setCentros] = useState<UnidadeResumo[]>([]);
  const [departamentos, setDepartamentos] = useState<UnidadeResumo[]>([]);
  const [data, setData] = useState<DocentesListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadTick, setReloadTick] = useState(0);

  // Debounce search input without resetting page when query hasn't changed
  useEffect(() => {
    const trimmed = searchInput.trim();
    if (trimmed === debouncedQ) return;
    const t = setTimeout(() => {
      setDebouncedQ(trimmed);
      setPage(1);
    }, 280);
    return () => clearTimeout(t);
  }, [searchInput, debouncedQ]);

  // Load units catalog once for filter dropdowns
  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      api.getUnidades({ tipo: 'centro', sort_by: 'nome_unidade' }, controller.signal),
      api.getUnidades({ tipo: 'departamento', sort_by: 'nome_unidade' }, controller.signal),
    ])
      .then(([cRes, dRes]) => {
        setCentros(cRes.items);
        setDepartamentos(dRes.items);
      })
      .catch(() => {
        // Non-blocking catalog load
      });
    return () => controller.abort();
  }, []);

  const filteredDepartamentos = useMemo(() => {
    if (!idCentro) return departamentos;
    return departamentos.filter((d) => d.id_centro === idCentro);
  }, [departamentos, idCentro]);

  const customMode = !isOfficialWeights(weights);
  const normWeights = useMemo(() => normalizeWeightPercentages(weights), [weights]);

  // Sync key filters to URL cleanly
  useEffect(() => {
    const next = new URLSearchParams();
    if (debouncedQ) next.set('q', debouncedQ);
    if (apenasEaj) next.set('apenas_eaj', 'true');
    if (apenasEnriquecidos) next.set('apenas_enriquecidos', 'true');
    if (idCentro) next.set('id_centro', String(idCentro));
    if (idUnidade) next.set('id_unidade', String(idUnidade));
    if (formacao) next.set('formacao', formacao);
    if (jornada) next.set('jornada', jornada);
    if (estrelas) next.set('estrelas', String(estrelas));
    if (selo) next.set('selo', selo);
    if (!elegivel) next.set('elegivel', 'false');
    if (rankNoFiltro) next.set('rank_no_filtro', 'true');
    if (sortBy !== 'score_final') next.set('sort_by', sortBy);
    if (order !== 'desc') next.set('order', order);
    if (page > 1) next.set('page', String(page));
    setSearchParams(next, { replace: true });
  }, [
    debouncedQ,
    apenasEaj,
    apenasEnriquecidos,
    idCentro,
    idUnidade,
    formacao,
    jornada,
    estrelas,
    selo,
    elegivel,
    rankNoFiltro,
    sortBy,
    order,
    page,
    setSearchParams,
  ]);

  // Fetch ranking data
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);

    const params: DocentesQueryParams = {
      q: debouncedQ || undefined,
      id_centro: idCentro,
      id_unidade: idUnidade,
      apenas_eaj: apenasEaj || undefined,
      apenas_enriquecidos: apenasEnriquecidos || undefined,
      formacao: formacao || undefined,
      jornada: jornada || undefined,
      estrelas,
      selo: selo || undefined,
      elegivel,
      sort_by: customMode && sortBy === 'score_final' ? 'score_custom' : sortBy,
      order,
      page,
      page_size: 20,
    };

    if (customMode) {
      params.w_aval = weights.w_aval;
      params.w_ens = weights.w_ens;
      params.w_pesq = weights.w_pesq;
      params.w_ext = weights.w_ext;
      params.w_aberto = weights.w_aberto;
    }

    api
      .getDocentes(params, controller.signal)
      .then((res) => {
        setData(res);
        setLoading(false);
      })
      .catch((err) => {
        if (err.name === 'AbortError') return;
        setError(err.message || 'Erro ao carregar ranking.');
        setLoading(false);
      });

    return () => controller.abort();
  }, [
    debouncedQ,
    idCentro,
    idUnidade,
    apenasEaj,
    apenasEnriquecidos,
    formacao,
    jornada,
    estrelas,
    selo,
    elegivel,
    sortBy,
    order,
    page,
    weights,
    customMode,
    reloadTick,
  ]);

  const activeFiltersCount = [
    idCentro,
    idUnidade,
    apenasEnriquecidos,
    formacao,
    jornada,
    estrelas,
    selo,
    !elegivel,
    rankNoFiltro,
  ].filter(Boolean).length;

  const resetAllFilters = () => {
    setSearchInput('');
    setDebouncedQ('');
    setApenasEaj(false);
    setApenasEnriquecidos(false);
    setIdCentro(undefined);
    setIdUnidade(undefined);
    setFormacao('');
    setJornada('');
    setEstrelas(undefined);
    setSelo('');
    setElegivel(true);
    setRankNoFiltro(false);
    setSortBy('score_final');
    setOrder('desc');
    setWeights(OFFICIAL_WEIGHTS);
    setPage(1);
  };

  return (
    <div className="bg-caderno-chalk">
      {/* Operational Header + Single Hairline KPI Strip */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-3.5 pb-2.5">
        <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-2.5 mb-2.5">
          <div className="min-w-0">
            <h1 className="font-display font-bold text-xl sm:text-[26px] leading-tight text-caderno-shell tracking-tight">
              Ranking dos Docentes da UFRN
            </h1>
            <p className="text-xs sm:text-sm text-caderno-ink-secondary mt-0.5 max-w-3xl leading-snug">
              Consulta multidimensional na janela oficial <span className="font-mono font-medium text-caderno-ink">2022–2025</span> a partir de fontes públicas abertas.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2 shrink-0">
            <Link
              to="/docentes/1375337"
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md bg-white hover:bg-caderno-linen text-caderno-ink-secondary hover:text-caderno-shell border border-caderno-line text-xs font-semibold transition-colors whitespace-nowrap"
            >
              <UserCheck className="w-3.5 h-3.5 text-[#1F5937]" />
              Perfil exemplo EAJ
            </Link>
            <Link
              to="/metodologia"
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md bg-white hover:bg-caderno-linen text-caderno-cobalt hover:text-caderno-cobalt-hover border border-caderno-line text-xs font-semibold transition-colors whitespace-nowrap"
            >
              <BookOpen className="w-3.5 h-3.5" />
              Metodologia
            </Link>
          </div>
        </div>

        {/* Single 4-KPI Strip Separated by 1px #D5DBD4 Hairlines */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-px bg-caderno-line border border-caderno-line rounded-lg overflow-hidden shadow-card">
          <div className="bg-white px-3 sm:px-4 py-2">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-caderno-ink-muted">
              Docentes no Recorte
            </div>
            <div className="flex flex-col sm:flex-row sm:items-baseline sm:justify-between gap-0.5 sm:gap-2 mt-0.5">
              <span className="font-mono font-semibold text-xl sm:text-2xl text-caderno-shell tabular-nums leading-tight">
                {data ? formatInt(data.kpis.total_filtrado) : '—'}
              </span>
              <span className="text-[11px] text-caderno-ink-muted font-mono tabular-nums leading-snug">
                {data ? `${formatInt(data.kpis.total_elegiveis)} elegíveis` : 'Carregando...'}
              </span>
            </div>
          </div>

          <div className="bg-white px-3 sm:px-4 py-2">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-caderno-ink-muted">
              Score Médio (0–100)
            </div>
            <div className="flex flex-col sm:flex-row sm:items-baseline sm:justify-between gap-0.5 sm:gap-2 mt-0.5">
              <span className="font-mono font-semibold text-xl sm:text-2xl text-caderno-shell tabular-nums leading-tight">
                {data ? formatNumber(data.kpis.score_medio, 1) : '—'}
              </span>
              <span className="text-[11px] text-caderno-ink-muted font-mono tabular-nums leading-snug">
                {data ? `Mediana ${formatNumber(data.kpis.score_mediano, 1)}` : 'Carregando...'}
              </span>
            </div>
          </div>

          <div className="bg-white px-3 sm:px-4 py-2">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-caderno-ink-muted">
              Excelência (5★)
            </div>
            <div className="flex flex-col sm:flex-row sm:items-baseline sm:justify-between gap-0.5 sm:gap-2 mt-0.5">
              <span className="font-mono font-semibold text-xl sm:text-2xl text-caderno-ochre-text tabular-nums leading-tight">
                {data ? formatInt(data.kpis.total_5_estrelas) : '—'}
              </span>
              <span className="text-[11px] text-caderno-ink-muted font-mono tabular-nums leading-snug">
                {data && data.kpis.aval_media
                  ? `Aval. ${formatNumber(data.kpis.aval_media, 2)}/10`
                  : '≥ 80 pts · ≥ 3 pil. ≥ 60'}
              </span>
            </div>
          </div>

          <div className="bg-white px-3 sm:px-4 py-2">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-caderno-ink-muted">
              Novo Lattes + OpenAlex
            </div>
            <div className="flex flex-col sm:flex-row sm:items-baseline sm:justify-between gap-0.5 sm:gap-2 mt-0.5">
              <span className="font-mono font-semibold text-xl sm:text-2xl text-caderno-shell tabular-nums leading-tight">
                {data ? formatInt(data.kpis.total_enriquecidos_lattes) : '—'}
              </span>
              <span className="text-[11px] text-caderno-ink-muted font-mono tabular-nums leading-snug">
                {data
                  ? `${formatInt(data.kpis.total_eaj)} EAJ · ${formatInt(data.kpis.total_enriquecidos_openalex)} OA`
                  : 'Fontes abertas'}
              </span>
            </div>
          </div>
        </div>
      </section>

      {/* Main Ranking Workspace */}
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pb-8">
        {/* Unified Work Bar */}
        <div className="bg-white rounded-lg border border-caderno-line shadow-card mb-2.5">
          {/* Row 1: Quick Scope Switcher + Simulator Trigger */}
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-2 px-3.5 py-2 border-b border-caderno-line">
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => {
                  setApenasEaj(false);
                  setPage(1);
                }}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-semibold transition-colors border ${
                  !apenasEaj
                    ? 'bg-caderno-shell text-white border-caderno-shell'
                    : 'bg-caderno-chalk text-caderno-ink-secondary border-caderno-line hover:bg-caderno-linen'
                }`}
              >
                <Users className="w-3.5 h-3.5 shrink-0" />
                Todos os Docentes UFRN
              </button>

              <button
                type="button"
                onClick={() => {
                  setApenasEaj(true);
                  setIdCentro(undefined);
                  setIdUnidade(undefined);
                  setPage(1);
                }}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-semibold transition-colors border ${
                  apenasEaj
                    ? 'bg-[#1F5937] text-white border-[#1F5937]'
                    : 'bg-[#EAF4EE] text-[#1F5937] border-[#B7DBC5] hover:bg-[#DCEFE4]'
                }`}
              >
                <Leaf className="w-3.5 h-3.5 shrink-0" />
                <span>EAJ</span>
              </button>
            </div>

            <button
              type="button"
              onClick={() => setShowSimulator((v) => !v)}
              aria-expanded={showSimulator}
              className={`inline-flex items-center justify-center gap-2 px-3.5 py-1.5 rounded-md text-xs font-semibold border transition-colors shrink-0 ${
                customMode
                  ? 'bg-caderno-ochre-soft text-caderno-ochre-text border-caderno-ochre-border hover:bg-[#FAECD0]'
                  : showSimulator
                    ? 'bg-caderno-cobalt text-white border-caderno-cobalt'
                    : 'bg-caderno-cobalt-soft text-caderno-cobalt-hover border-caderno-cobalt-border hover:bg-[#DCE7F7]'
              }`}
            >
              <SlidersHorizontal className="w-3.5 h-3.5 shrink-0" />
              <span>Simulador de Pesos</span>
              {customMode && (
                <span className="px-1.5 py-0.5 rounded text-[10px] font-mono font-bold uppercase bg-caderno-ochre-text text-white leading-none">
                  Ativo
                </span>
              )}
            </button>
          </div>

          {/* Row 2: FTS5 Search + Sort + Collapsible Filters Trigger */}
          <div className="px-3.5 py-2.5 flex flex-col lg:flex-row gap-2">
            <div className="relative flex-1 min-w-0">
              <Search className="w-4 h-4 text-caderno-ink-muted absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="text"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Buscar por nome do docente, departamento, SIAPE ou código de disciplina (ex: Josenalde, IMD0030)..."
                className="w-full pl-9 pr-9 py-2 rounded-md border border-caderno-line bg-caderno-chalk focus:bg-white focus:border-caderno-cobalt outline-none text-sm text-caderno-ink placeholder:text-caderno-ink-muted transition-colors"
              />
              {searchInput && (
                <button
                  type="button"
                  onClick={() => setSearchInput('')}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 p-0.5 rounded text-caderno-ink-muted hover:text-caderno-ink hover:bg-caderno-linen transition-colors"
                  aria-label="Limpar busca"
                >
                  <X className="w-4 h-4" />
                </button>
              )}
            </div>

            <div className="flex flex-wrap sm:flex-nowrap items-center gap-2 shrink-0">
              <div className="flex items-center gap-1.5 flex-1 sm:flex-initial min-w-0">
                <select
                  value={sortBy}
                  onChange={(e) => {
                    setSortBy(e.target.value);
                    setPage(1);
                  }}
                  aria-label="Ordenar por"
                  className="w-full sm:w-60 px-3 py-2 rounded-md border border-caderno-line bg-white text-xs font-semibold text-caderno-ink focus:border-caderno-cobalt outline-none"
                >
                  {SORT_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={() => {
                    setOrder((prev) => (prev === 'desc' ? 'asc' : 'desc'));
                    setPage(1);
                  }}
                  title={
                    order === 'desc'
                      ? 'Ordenação decrescente (maior para menor)'
                      : 'Ordenação crescente (menor para maior)'
                  }
                  aria-label={
                    order === 'desc' ? 'Alternar para ordem crescente' : 'Alternar para ordem decrescente'
                  }
                  className="inline-flex items-center gap-1 px-2.5 py-2 rounded-md border border-caderno-line bg-white hover:bg-caderno-linen text-xs font-mono font-semibold text-caderno-ink-secondary transition-colors shrink-0"
                >
                  {order === 'desc' ? (
                    <ArrowDown className="w-3.5 h-3.5 text-caderno-cobalt" />
                  ) : (
                    <ArrowUp className="w-3.5 h-3.5 text-caderno-cobalt" />
                  )}
                  <span className="uppercase">{order}</span>
                </button>
              </div>

              <button
                type="button"
                onClick={() => setShowFilters((v) => !v)}
                aria-expanded={showFilters}
                className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-md border text-xs font-semibold transition-colors shrink-0 ${
                  showFilters || activeFiltersCount > 0
                    ? 'bg-caderno-shell text-white border-caderno-shell'
                    : 'bg-white text-caderno-ink-secondary border-caderno-line hover:bg-caderno-linen'
                }`}
              >
                <Filter className="w-3.5 h-3.5" />
                <span>Filtros</span>
                {activeFiltersCount > 0 && (
                  <span className="px-1.5 py-0.5 rounded text-[10px] font-mono font-bold bg-caderno-ochre-soft text-caderno-ochre-text leading-none tabular-nums">
                    {activeFiltersCount}
                  </span>
                )}
              </button>
            </div>
          </div>

          {/* Expandable Combinable Filters Panel */}
          {showFilters && (
            <div className="px-3.5 pb-4 pt-3.5 border-t border-caderno-line bg-caderno-chalk/60 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <div>
                <label
                  htmlFor="filter-centro"
                  className="block text-[11px] font-semibold uppercase tracking-wider text-caderno-ink-muted mb-1"
                >
                  Centro / Unidade Acadêmica
                </label>
                <select
                  id="filter-centro"
                  value={idCentro ?? ''}
                  onChange={(e) => {
                    setIdCentro(e.target.value ? Number(e.target.value) : undefined);
                    setIdUnidade(undefined);
                    setApenasEaj(false);
                    setPage(1);
                  }}
                  className="w-full px-2.5 py-2 rounded-md border border-caderno-line bg-white text-xs text-caderno-ink focus:border-caderno-cobalt outline-none"
                >
                  <option value="">Todos os Centros</option>
                  {centros.map((c) => (
                    <option key={c.id_unidade} value={c.id_unidade}>
                      {c.sigla ? `${c.sigla} — ` : ''}
                      {c.nome_unidade} ({c.qtd_docentes_elegiveis})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="filter-unidade"
                  className="block text-[11px] font-semibold uppercase tracking-wider text-caderno-ink-muted mb-1"
                >
                  Departamento / Lotação
                </label>
                <select
                  id="filter-unidade"
                  value={idUnidade ?? ''}
                  onChange={(e) => {
                    setIdUnidade(e.target.value ? Number(e.target.value) : undefined);
                    setPage(1);
                  }}
                  className="w-full px-2.5 py-2 rounded-md border border-caderno-line bg-white text-xs text-caderno-ink focus:border-caderno-cobalt outline-none"
                >
                  <option value="">Todos os Departamentos</option>
                  {filteredDepartamentos.map((d) => (
                    <option key={d.id_unidade} value={d.id_unidade}>
                      {d.nome_unidade} ({d.qtd_docentes_elegiveis})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="filter-formacao"
                  className="block text-[11px] font-semibold uppercase tracking-wider text-caderno-ink-muted mb-1"
                >
                  Titulação
                </label>
                <select
                  id="filter-formacao"
                  value={formacao}
                  onChange={(e) => {
                    setFormacao(e.target.value);
                    setPage(1);
                  }}
                  className="w-full px-2.5 py-2 rounded-md border border-caderno-line bg-white text-xs text-caderno-ink focus:border-caderno-cobalt outline-none"
                >
                  <option value="">Todas as titulações</option>
                  <option value="DOUTORADO">Doutorado</option>
                  <option value="MESTRADO">Mestrado</option>
                  <option value="ESPECIALIZAÇÃO">Especialização</option>
                  <option value="GRADUAÇÃO">Graduação</option>
                </select>
              </div>

              <div>
                <label
                  htmlFor="filter-jornada"
                  className="block text-[11px] font-semibold uppercase tracking-wider text-caderno-ink-muted mb-1"
                >
                  Regime de Trabalho
                </label>
                <select
                  id="filter-jornada"
                  value={jornada}
                  onChange={(e) => {
                    setJornada(e.target.value);
                    setPage(1);
                  }}
                  className="w-full px-2.5 py-2 rounded-md border border-caderno-line bg-white text-xs text-caderno-ink focus:border-caderno-cobalt outline-none"
                >
                  <option value="">Todos os regimes</option>
                  <option value="DE">Dedicação Exclusiva (DE)</option>
                  <option value="40H">40 horas semanais</option>
                  <option value="20H">20 horas semanais</option>
                </select>
              </div>

              <div>
                <label
                  htmlFor="filter-estrelas"
                  className="block text-[11px] font-semibold uppercase tracking-wider text-caderno-ink-muted mb-1"
                >
                  Faixa de Estrelas
                </label>
                <select
                  id="filter-estrelas"
                  value={estrelas ?? ''}
                  onChange={(e) => {
                    setEstrelas(e.target.value ? Number(e.target.value) : undefined);
                    setPage(1);
                  }}
                  className="w-full px-2.5 py-2 rounded-md border border-caderno-line bg-white text-xs text-caderno-ink focus:border-caderno-cobalt outline-none"
                >
                  <option value="">Todas (1★ a 5★)</option>
                  <option value="5">5★ — Excelência Institucional</option>
                  <option value="4">4★ — Alto Desempenho</option>
                  <option value="3">3★ — Desempenho Sólido</option>
                  <option value="2">2★ — Em Consolidação</option>
                  <option value="1">1★ — Baixa Atividade Registrada</option>
                </select>
              </div>

              <div>
                <label
                  htmlFor="filter-selo"
                  className="block text-[11px] font-semibold uppercase tracking-wider text-caderno-ink-muted mb-1"
                >
                  Selo de Mérito
                </label>
                <select
                  id="filter-selo"
                  value={selo}
                  onChange={(e) => {
                    setSelo(e.target.value);
                    setPage(1);
                  }}
                  className="w-full px-2.5 py-2 rounded-md border border-caderno-line bg-white text-xs text-caderno-ink focus:border-caderno-cobalt outline-none"
                >
                  <option value="">Qualquer selo</option>
                  {SELOS_CANONICOS.map((s) => (
                    <option key={s.selo_codigo} value={s.selo_codigo}>
                      {s.nome} ({s.categoria})
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex flex-col justify-end gap-2">
                <label className="inline-flex items-center gap-2 text-xs font-medium text-caderno-ink-secondary cursor-pointer">
                  <input
                    type="checkbox"
                    checked={apenasEnriquecidos}
                    onChange={(e) => {
                      setApenasEnriquecidos(e.target.checked);
                      setPage(1);
                    }}
                    className="rounded border-caderno-line-strong text-caderno-cobalt focus:ring-caderno-cobalt"
                  />
                  Apenas com Novo Lattes / OpenAlex
                </label>
                <label className="inline-flex items-center gap-2 text-xs font-medium text-caderno-ink-secondary cursor-pointer">
                  <input
                    type="checkbox"
                    checked={!elegivel}
                    onChange={(e) => {
                      setElegivel(!e.target.checked);
                      setPage(1);
                    }}
                    className="rounded border-caderno-line-strong text-caderno-cobalt focus:ring-caderno-cobalt"
                  />
                  Incluir não-elegíveis (recém-ingressos/substitutos)
                </label>
                <label
                  className="inline-flex items-start gap-2 text-xs font-medium text-caderno-ink-secondary cursor-pointer"
                  title="Exibe #1, #2, #3... dentro do recorte filtrado, mantendo o rank geral UFRN como referência"
                >
                  <input
                    type="checkbox"
                    checked={rankNoFiltro}
                    onChange={(e) => setRankNoFiltro(e.target.checked)}
                    className="mt-0.5 rounded border-caderno-line-strong text-caderno-cobalt focus:ring-caderno-cobalt"
                  />
                  <span>
                    Recalcular posições no filtro
                    <span className="block text-[10px] font-normal text-caderno-ink-muted">
                      Exibe #1, #2, #3... no recorte mantendo o geral abaixo
                    </span>
                  </span>
                </label>
              </div>

              <div className="flex items-end justify-end">
                <button
                  type="button"
                  onClick={resetAllFilters}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-md text-xs font-semibold text-[#9F1239] bg-[#FFF1F2] hover:bg-[#FFE4E6] border border-[#FECDD3] transition-colors"
                >
                  <X className="w-3.5 h-3.5" />
                  Limpar todos os filtros
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Weight Simulator Drawer ("Meu Ranking") */}
        <WeightSimulatorDrawer
          open={showSimulator}
          onClose={() => setShowSimulator(false)}
          weights={weights}
          onChange={(next) => {
            setWeights(next);
            setPage(1);
          }}
        />

        {/* Pillar Legend Strip + Rank Scope Toggle + Result Count */}
        <div className="flex flex-wrap items-center justify-between gap-2 px-0.5 mb-2 text-[11px] text-caderno-ink-muted">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <span className="font-semibold uppercase tracking-wider text-caderno-shell">
              5 Pilares{customMode ? ' (Simulados)' : ''}:
            </span>
            {PILLARS.map((p) => {
              const pct = Math.round(normWeights[p.key]);
              return (
                <span
                  key={p.key}
                  className={`inline-flex items-center gap-1.5 font-medium ${
                    pct === 0 ? 'opacity-45' : 'text-caderno-ink-secondary'
                  }`}
                >
                  <span
                    className="w-2.5 h-2.5 rounded-[2px] shrink-0"
                    style={{ backgroundColor: p.color }}
                  />
                  <span>{p.shortLabel}</span>
                  <span className="font-mono tabular-nums text-caderno-ink">({pct}%)</span>
                </span>
              );
            })}
          </div>

          {data && (
            <div className="flex flex-wrap items-center gap-2.5">
              <button
                type="button"
                onClick={() => setRankNoFiltro((prev) => !prev)}
                title="Alternar entre a posição geral na UFRN e a posição recalculada dentro do filtro aplicado"
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border text-[11px] font-semibold transition-colors ${
                  rankNoFiltro
                    ? 'bg-caderno-cobalt text-white border-caderno-cobalt'
                    : 'bg-white text-caderno-ink-secondary border-caderno-line hover:bg-caderno-linen'
                }`}
              >
                <ListOrdered className="w-3.5 h-3.5" />
                {rankNoFiltro ? 'Posições: No filtro' : 'Posições: Geral UFRN'}
              </button>
              <span className="tabular-nums font-medium text-caderno-ink-secondary">
                Exibindo <strong className="font-mono text-caderno-ink">{data.items.length}</strong> de{' '}
                <strong className="font-mono text-caderno-ink">{formatInt(data.total)}</strong> docentes
              </span>
            </div>
          )}
        </div>

        {/* Ranking Content */}
        {error ? (
          <ErrorBanner message={error} onRetry={() => setReloadTick((t) => t + 1)} />
        ) : loading ? (
          <LoadingCardGrid count={8} />
        ) : !data || data.items.length === 0 ? (
          <EmptyState
            title="Nenhum docente encontrado com esses filtros"
            description="Tente ampliar os critérios de busca, remover filtros de estrelas/selos ou alternar para todos os docentes da UFRN."
            action={
              <button
                type="button"
                onClick={resetAllFilters}
                className="px-4 py-2 rounded-md bg-caderno-shell text-white text-xs font-semibold hover:bg-caderno-shell-hover transition-colors"
              >
                Restaurar filtros padrão
              </button>
            }
          />
        ) : (
          <>
            {/* Desktop Dense Tabular Ledger (lg+) */}
            <div className="hidden lg:block bg-white rounded-lg border border-caderno-line shadow-card overflow-x-auto">
              <table className="w-full min-w-[960px] table-fixed border-collapse text-left">
                <thead>
                  <tr className="bg-caderno-linen border-b border-caderno-line text-[11px] font-semibold uppercase tracking-wider text-caderno-ink-secondary">
                    <th scope="col" className="py-2 pl-3.5 pr-1.5 w-16 text-center">
                      #
                    </th>
                    <th scope="col" className="py-2 px-2.5">
                      Docente &amp; Lotação
                    </th>
                    <th scope="col" className="py-2 px-2.5 w-[216px]">
                      {customMode ? '5 Pilares (Simulado)' : '5 Pilares (0–100)'}
                    </th>
                    <th scope="col" className="py-2 px-2.5 w-[172px] text-right">
                      Classificação &amp; Score
                    </th>
                    <th scope="col" className="py-2 pl-2 pr-3.5 w-[180px] text-right">
                      Ações
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-caderno-line">
                  {data.items.map((doc, idx) => {
                    const filteredRank =
                      sortBy !== 'nome' && order === 'asc'
                        ? data.total - ((data.page - 1) * data.page_size + idx)
                        : (data.page - 1) * data.page_size + idx + 1;
                    const displayRank = rankNoFiltro
                      ? filteredRank
                      : customMode
                        ? doc.rank_custom ?? filteredRank
                        : doc.rank_geral ?? filteredRank;
                    const showGeneralRef =
                      rankNoFiltro && doc.rank_geral !== null && doc.rank_geral !== displayRank;
                    const isSelected = has(doc.siape);
                    const isTop3 = rankNoFiltro
                      ? displayRank <= 3 && (order === 'desc' || sortBy === 'nome')
                      : displayRank <= 3 && order === 'desc' && !debouncedQ && !apenasEaj;

                    const visibleSelos = doc.selos.slice(0, 3);
                    const hiddenSelos = doc.selos.slice(3);
                    const hiddenTooltip = hiddenSelos
                      .map((c) => SELO_BY_CODE[c]?.nome ?? c.replace(/_/g, ' '))
                      .join(', ');

                    return (
                      <tr
                        key={doc.siape}
                        className="hover:bg-caderno-linen-hover transition-colors align-middle"
                      >
                        {/* # Position */}
                        <td className="py-2 pl-3.5 pr-1.5 align-middle text-center">
                          <div className="inline-flex flex-col items-center">
                            <span
                              className={`font-mono text-sm tabular-nums leading-none ${
                                isTop3
                                  ? 'font-bold text-caderno-ochre-text'
                                  : rankNoFiltro
                                    ? 'font-semibold text-caderno-cobalt-hover'
                                    : 'font-semibold text-caderno-ink-secondary'
                              }`}
                              title={
                                rankNoFiltro
                                  ? `Posição no filtro #${displayRank}${doc.rank_geral ? ` (Geral UFRN: #${doc.rank_geral})` : ''}`
                                  : customMode
                                    ? `Posição simulada #${displayRank} (Oficial: #${doc.rank_geral ?? '—'})`
                                    : `Posição geral #${displayRank}`
                              }
                            >
                              {displayRank}
                            </span>
                            {showGeneralRef && (
                              <span
                                className="mt-1 font-mono text-[10px] font-medium text-caderno-ink-muted tabular-nums whitespace-nowrap"
                                title={`Posição oficial no ranking geral da UFRN: #${doc.rank_geral}`}
                              >
                                Geral #{doc.rank_geral}
                              </span>
                            )}
                          </div>
                        </td>

                        {/* Docente & Lotação */}
                        <td className="py-2 px-2.5 align-middle min-w-0">
                          <div className="flex items-center gap-3 min-w-0">
                            <DocenteAvatar siape={doc.siape} nome={doc.nome} size="md" />
                            <div className="min-w-0 flex-1">
                              <div className="flex flex-wrap items-center gap-1.5">
                                <Link
                                  to={`/docentes/${doc.siape}`}
                                  className="font-display font-bold text-sm leading-snug text-caderno-shell hover:text-caderno-cobalt transition-colors truncate max-w-full"
                                >
                                  {doc.nome}
                                </Link>
                                {doc.is_eaj && <SourceChip type="eaj" />}
                                {!doc.is_elegivel_ranking && (
                                  <span className="px-1.5 py-0.5 text-[10px] font-semibold rounded bg-caderno-linen text-caderno-ink-secondary border border-caderno-line whitespace-nowrap">
                                    Não elegível ({doc.elegibilidade_motivo})
                                  </span>
                                )}
                              </div>

                              <div
                                className="text-xs text-caderno-ink-muted mt-0.5 truncate"
                                title={`${doc.lotacao_nome || 'Unidade não informada'}${
                                  doc.centro_sigla
                                    ? ` · ${doc.centro_sigla}${doc.centro_nome ? ` (${doc.centro_nome})` : ''}`
                                    : ''
                                }`}
                              >
                                <span className="font-semibold text-caderno-ink-secondary">
                                  {doc.lotacao_nome || 'Unidade não informada'}
                                </span>
                                {doc.centro_sigla && (
                                  <span>
                                    {' '}
                                    · {doc.centro_sigla}
                                    {doc.centro_nome ? ` (${doc.centro_nome})` : ''}
                                  </span>
                                )}
                              </div>

                              <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-caderno-ink-muted mt-0.5">
                                {doc.formacao && <span>{doc.formacao}</span>}
                                {doc.tipo_jornada_trabalho && (
                                  <span>· {doc.tipo_jornada_trabalho}</span>
                                )}
                                {doc.aval_media_bayesiana !== null && (
                                  <span className="font-mono tabular-nums text-caderno-ink-secondary">
                                    · Aval. {formatNumber(doc.aval_media_bayesiana, 2)}/10 (
                                    {formatInt(doc.aval_qtd_discentes)})
                                  </span>
                                )}
                                {doc.lattes_artigos_periodicos > 0 && (
                                  <span className="font-mono tabular-nums text-[#433593]">
                                    · {doc.lattes_artigos_periodicos} artigos
                                  </span>
                                )}
                              </div>

                              {doc.selos.length > 0 && (
                                <div className="flex flex-wrap items-center gap-1 mt-1">
                                  {visibleSelos.map((codigo) => (
                                    <SeloBadge key={codigo} selo={codigo} size="xs" />
                                  ))}
                                  {hiddenSelos.length > 0 && (
                                    <span
                                      title={`Mais selos: ${hiddenTooltip}`}
                                      className="inline-flex items-center px-1.5 py-0.5 rounded border border-caderno-line bg-caderno-chalk font-mono text-[10px] font-semibold text-caderno-ink-secondary cursor-help"
                                    >
                                      +{hiddenSelos.length}
                                    </span>
                                  )}
                                </div>
                              )}
                            </div>
                          </div>
                        </td>

                        {/* 5 Pilares (Proporcional) */}
                        <td className="py-2 px-2.5 align-middle">
                           <PillarMiniBars
                            avaliacao={doc.score_avaliacao}
                            ensino={doc.score_ensino}
                            pesquisa={doc.score_pesquisa}
                            extensao={doc.score_extensao}
                            aberto={doc.score_aberto}
                            weights={weights}
                          /> 
                        </td>

                        {/* Classificação & Score */}
                        <td className="py-2 px-2.5 align-middle text-right">
                          <div className="inline-flex flex-col items-end gap-1">
                            <StarRating stars={doc.estrelas} size="sm" />
                            <ScoreBadge
                              score={doc.score_final}
                              customScore={customMode ? doc.score_custom : null}
                              deltaRank={customMode ? doc.delta_rank : null}
                              size="sm"
                            />
                          </div>
                        </td>

                        {/* Ações */}
                        <td className="py-2 pl-2 pr-3.5 align-middle text-right">
                          <div className="inline-flex items-center justify-end gap-1.5">
                            <button
                              type="button"
                              disabled={!isSelected && isFull}
                              onClick={() =>
                                toggle({
                                  siape: doc.siape,
                                  nome: doc.nome,
                                  lotacao: doc.lotacao_nome,
                                  score_final: doc.score_final,
                                  estrelas: doc.estrelas,
                                })
                              }
                              title={
                                isSelected
                                  ? 'Remover da comparação'
                                  : isFull
                                    ? 'Máximo de 4 docentes na comparação'
                                    : 'Adicionar à comparação'
                              }
                              className={`inline-flex items-center gap-1 px-2 py-1.5 rounded-md text-xs font-semibold border transition-colors ${
                                isSelected
                                  ? 'bg-caderno-cobalt text-white border-caderno-cobalt'
                                  : isFull
                                    ? 'bg-caderno-chalk text-caderno-ink-muted border-caderno-line cursor-not-allowed opacity-60'
                                    : 'bg-white text-caderno-ink-secondary border-caderno-line hover:bg-caderno-linen hover:text-caderno-shell'
                              }`}
                            >
                              {isSelected ? (
                                <>
                                  <Check className="w-3.5 h-3.5 shrink-0" />
                                  <span>Selecionado</span>
                                </>
                              ) : (
                                <>
                                  <Plus className="w-3.5 h-3.5 shrink-0" />
                                  <span>Comparar</span>
                                </>
                              )}
                            </button>

                            <Link
                              to={`/docentes/${doc.siape}`}
                              className="inline-flex items-center px-2.5 py-1.5 rounded-md bg-caderno-shell hover:bg-caderno-shell-hover text-white text-xs font-semibold transition-colors whitespace-nowrap"
                            >
                              Perfil
                            </Link>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* Mobile Stacked Cards (< lg) */}
            <div className="lg:hidden space-y-2.5">
              {data.items.map((doc, idx) => {
                const filteredRank =
                  sortBy !== 'nome' && order === 'asc'
                    ? data.total - ((data.page - 1) * data.page_size + idx)
                    : (data.page - 1) * data.page_size + idx + 1;
                const displayRank = rankNoFiltro
                  ? filteredRank
                  : customMode
                    ? doc.rank_custom ?? filteredRank
                    : doc.rank_geral ?? filteredRank;
                const showGeneralRef =
                  rankNoFiltro && doc.rank_geral !== null && doc.rank_geral !== displayRank;
                const isSelected = has(doc.siape);
                const isTop3 = rankNoFiltro
                  ? displayRank <= 3 && (order === 'desc' || sortBy === 'nome')
                  : displayRank <= 3 && order === 'desc' && !debouncedQ && !apenasEaj;

                const visibleSelos = doc.selos.slice(0, 3);
                const hiddenSelos = doc.selos.slice(3);
                const hiddenTooltip = hiddenSelos
                  .map((c) => SELO_BY_CODE[c]?.nome ?? c.replace(/_/g, ' '))
                  .join(', ');

                return (
                  <article
                    key={doc.siape}
                    className="bg-white rounded-lg border border-caderno-line shadow-card p-3.5 space-y-3"
                  >
                    {/* Header Row: Position + Avatar + Identity */}
                    <div className="flex items-center gap-3 min-w-0">
                      <div className="flex flex-col items-center shrink-0 min-w-[24px]">
                        <span
                          className={`font-mono text-sm tabular-nums leading-none ${
                            isTop3
                              ? 'font-bold text-caderno-ochre-text'
                              : rankNoFiltro
                                ? 'font-semibold text-caderno-cobalt-hover'
                                : 'font-semibold text-caderno-ink-secondary'
                          }`}
                        >
                          {displayRank}
                        </span>
                        {showGeneralRef && (
                          <span className="mt-1 font-mono text-[10px] font-medium text-caderno-ink-muted tabular-nums whitespace-nowrap">
                            Geral #{doc.rank_geral}
                          </span>
                        )}
                      </div>

                      <DocenteAvatar siape={doc.siape} nome={doc.nome} size="md" />

                      <div className="min-w-0 flex-1">
                        <Link
                          to={`/docentes/${doc.siape}`}
                          className="font-display font-bold text-caderno-shell hover:text-caderno-cobalt text-sm leading-snug block break-words"
                        >
                          {doc.nome}
                        </Link>
                        <p className="text-xs text-caderno-ink-muted mt-0.5 break-words">
                          <span className="font-semibold text-caderno-ink-secondary">
                            {doc.lotacao_nome || 'Unidade não informada'}
                          </span>
                          {doc.centro_sigla && <span> · {doc.centro_sigla}</span>}
                        </p>
                      </div>
                    </div>

                    {/* Chips & Metadata */}
                    <div className="space-y-1.5">
                      <div className="flex flex-wrap items-center gap-1.5">
                        {doc.is_eaj && <SourceChip type="eaj" />}
                        {doc.has_lattes && <SourceChip type="lattes" />}
                        {doc.has_openalex && <SourceChip type="openalex" />}
                        {!doc.is_elegivel_ranking && (
                          <span className="px-1.5 py-0.5 text-[10px] font-semibold rounded bg-caderno-linen text-caderno-ink-secondary border border-caderno-line">
                            Não elegível ({doc.elegibilidade_motivo})
                          </span>
                        )}
                      </div>

                      <div className="flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-[11px] text-caderno-ink-muted">
                        {doc.formacao && <span>{doc.formacao}</span>}
                        {doc.tipo_jornada_trabalho && <span>· {doc.tipo_jornada_trabalho}</span>}
                        {doc.aval_media_bayesiana !== null && (
                          <span className="font-mono tabular-nums text-caderno-ink-secondary">
                            · Aval. {formatNumber(doc.aval_media_bayesiana, 2)}/10 (
                            {formatInt(doc.aval_qtd_discentes)})
                          </span>
                        )}
                        {doc.lattes_artigos_periodicos > 0 && (
                          <span className="font-mono tabular-nums text-[#433593]">
                            · {doc.lattes_artigos_periodicos} artigos
                          </span>
                        )}
                      </div>

                      {doc.selos.length > 0 && (
                        <div className="flex flex-wrap items-center gap-1 pt-0.5">
                          {visibleSelos.map((codigo) => (
                            <SeloBadge key={codigo} selo={codigo} size="xs" />
                          ))}
                          {hiddenSelos.length > 0 && (
                            <span
                              title={`Mais selos: ${hiddenTooltip}`}
                              className="inline-flex items-center px-1.5 py-0.5 rounded border border-caderno-line bg-caderno-chalk font-mono text-[10px] font-semibold text-caderno-ink-secondary"
                            >
                              +{hiddenSelos.length}
                            </span>
                          )}
                        </div>
                      )}
                    </div>

                    {/* Pillars + Stars + Score */}
                    <div className="pt-2.5 border-t border-caderno-line flex flex-col gap-2.5">
                      <div className="flex items-start justify-between gap-2">
                        <div className="space-y-1">
                          <StarRating stars={doc.estrelas} size="sm" />
                          <div className="text-[10px] font-semibold uppercase tracking-wider text-caderno-ink-muted">
                            5 Pilares
                          </div>
                        </div>
                        <ScoreBadge
                          score={doc.score_final}
                          customScore={customMode ? doc.score_custom : null}
                          deltaRank={customMode ? doc.delta_rank : null}
                          size="sm"
                        />
                      </div>

                      <PillarMiniBars
                        avaliacao={doc.score_avaliacao}
                        ensino={doc.score_ensino}
                        pesquisa={doc.score_pesquisa}
                        extensao={doc.score_extensao}
                        aberto={doc.score_aberto}
                        weights={weights}
                        className="max-w-none"
                      />
                    </div>

                    {/* Mobile Actions */}
                    <div className="flex items-center gap-2 pt-2 border-t border-caderno-line">
                      <button
                        type="button"
                        disabled={!isSelected && isFull}
                        onClick={() =>
                          toggle({
                            siape: doc.siape,
                            nome: doc.nome,
                            lotacao: doc.lotacao_nome,
                            score_final: doc.score_final,
                            estrelas: doc.estrelas,
                          })
                        }
                        className={`flex-1 inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-md text-xs font-semibold border transition-colors ${
                          isSelected
                            ? 'bg-caderno-cobalt text-white border-caderno-cobalt'
                            : isFull
                              ? 'bg-caderno-chalk text-caderno-ink-muted border-caderno-line cursor-not-allowed opacity-60'
                              : 'bg-white text-caderno-ink-secondary border-caderno-line hover:bg-caderno-linen'
                        }`}
                      >
                        {isSelected ? (
                          <>
                            <Check className="w-3.5 h-3.5" />
                            Selecionado
                          </>
                        ) : (
                          <>
                            <GitCompareArrows className="w-3.5 h-3.5" />
                            Comparar
                          </>
                        )}
                      </button>

                      <Link
                        to={`/docentes/${doc.siape}`}
                        className="flex-1 inline-flex items-center justify-center px-3 py-2 rounded-md bg-caderno-shell hover:bg-caderno-shell-hover text-white text-xs font-semibold transition-colors"
                      >
                        Ver Perfil
                      </Link>
                    </div>
                  </article>
                );
              })}
            </div>
          </>
        )}

        {/* Pagination */}
        {data && data.total_pages > 1 && (
          <div className="mt-4 flex flex-col sm:flex-row items-center justify-between gap-3 bg-white rounded-lg border border-caderno-line px-4 py-2.5 shadow-card">
            <span className="text-xs text-caderno-ink-muted tabular-nums">
              Página <strong className="font-mono text-caderno-shell">{data.page}</strong> de{' '}
              <strong className="font-mono text-caderno-shell">{data.total_pages}</strong> (
              <span className="font-mono">{formatInt(data.total)}</span> docentes)
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-md border border-caderno-line bg-white text-xs font-semibold text-caderno-ink-secondary disabled:opacity-40 hover:bg-caderno-linen transition-colors"
              >
                <ChevronLeft className="w-3.5 h-3.5" />
                Anterior
              </button>
              <button
                type="button"
                disabled={page >= data.total_pages}
                onClick={() => setPage((p) => Math.min(data.total_pages, p + 1))}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-md border border-caderno-line bg-white text-xs font-semibold text-caderno-ink-secondary disabled:opacity-40 hover:bg-caderno-linen transition-colors"
              >
                Próxima
                <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
