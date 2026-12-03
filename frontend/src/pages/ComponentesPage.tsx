import { useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  Check,
  ChevronLeft,
  ChevronRight,
  Clock,
  GraduationCap,
  Plus,
  Search,
  Users,
  X,
} from 'lucide-react';
import { api } from '../services/api';
import type { ComponenteDetalheResponse, ComponentesListResponse } from '../types/api';
import { formatInt, formatNumber } from '../constants/ufrn';
import { useCompare } from '../context/CompareContext';
import { DocenteAvatar } from '../components/DocenteAvatar';
import { ScoreBadge } from '../components/ScoreBadge';
import { SourceChip } from '../components/SeloBadge';
import { StarRating } from '../components/StarRating';
import { EmptyState, ErrorBanner, LoadingCardGrid } from '../components/StateFeedback';

function formatPeriodoInt(val: number | null | undefined): string {
  if (!val) return '—';
  const ano = Math.floor(val / 10);
  const per = val % 10;
  return `${ano}.${per}`;
}

export function ComponentesPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { toggle, has, isFull } = useCompare();
  const detailRef = useRef<HTMLDivElement | null>(null);

  const [q, setQ] = useState(searchParams.get('q') ?? '');
  const [debouncedQ, setDebouncedQ] = useState((searchParams.get('q') ?? '').trim());
  const [nivel, setNivel] = useState(searchParams.get('nivel') ?? '');
  const [page, setPage] = useState(1);

  const [selectedCodigo, setSelectedCodigo] = useState<string>(searchParams.get('codigo') ?? '');
  const [listData, setListData] = useState<ComponentesListResponse | null>(null);
  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState<string | null>(null);
  const [listReloadTick, setListReloadTick] = useState(0);

  const [detail, setDetail] = useState<ComponenteDetalheResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [detailReloadTick, setDetailReloadTick] = useState(0);

  // Debounce search query without resetting page unnecessarily
  useEffect(() => {
    const trimmed = q.trim();
    if (trimmed === debouncedQ) return;
    const t = setTimeout(() => {
      setDebouncedQ(trimmed);
      setPage(1);
    }, 260);
    return () => clearTimeout(t);
  }, [q, debouncedQ]);

  // Sync URL search params (?codigo=, ?q=, ?nivel=)
  useEffect(() => {
    const next = new URLSearchParams();
    if (debouncedQ) next.set('q', debouncedQ);
    if (nivel) next.set('nivel', nivel);
    if (selectedCodigo) next.set('codigo', selectedCodigo);
    setSearchParams(next, { replace: true });
  }, [debouncedQ, nivel, selectedCodigo, setSearchParams]);

  // Load paginated component index
  useEffect(() => {
    const controller = new AbortController();
    setListLoading(true);
    setListError(null);
    api
      .getComponentes(
        { q: debouncedQ || undefined, nivel: nivel || undefined, page, page_size: 15 },
        controller.signal
      )
      .then((res) => {
        setListData(res);
        setListLoading(false);
        setSelectedCodigo((prev) => prev || (res.items.length > 0 ? res.items[0].codigo : ''));
      })
      .catch((err) => {
        if (err.name === 'AbortError') return;
        setListError(err.message || 'Erro ao carregar disciplinas.');
        setListLoading(false);
      });
    return () => controller.abort();
  }, [debouncedQ, nivel, page, listReloadTick]);

  // Load selected component detail
  useEffect(() => {
    if (!selectedCodigo) {
      setDetail(null);
      return;
    }
    const controller = new AbortController();
    setDetailLoading(true);
    setDetailError(null);
    api
      .getComponenteDetalhe(selectedCodigo, controller.signal)
      .then((res) => {
        setDetail(res);
        setDetailLoading(false);
      })
      .catch((err) => {
        if (err.name === 'AbortError') return;
        setDetailError(err.message || 'Erro ao carregar detalhes da disciplina.');
        setDetailLoading(false);
      });
    return () => controller.abort();
  }, [selectedCodigo, detailReloadTick]);

  const handleSelect = (codigo: string) => {
    setSelectedCodigo(codigo);
    if (typeof window !== 'undefined' && window.innerWidth < 1024) {
      window.requestAnimationFrame(() => {
        detailRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
    }
  };

  return (
    <div className="bg-caderno-chalk">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-5 pb-8 space-y-4">
        {/* Operational Header */}
        <section>
          <h1 className="font-display font-bold text-2xl sm:text-[26px] leading-tight text-caderno-shell tracking-tight">
            Componentes Curriculares &amp; Histórico Docente
          </h1>
          <p className="text-xs sm:text-sm text-caderno-ink-secondary mt-1 max-w-3xl leading-snug">
            Pesquise por código ou nome da disciplina para consultar quem ministrou cada turma, carga horária e avaliações discentes na janela{' '}
            <span className="font-mono font-medium text-caderno-ink">2022–2025</span>.
          </p>
        </section>

        {/* Unified Search & Filter Bar */}
        <div className="bg-white rounded-lg border border-caderno-line shadow-card p-3 flex flex-col lg:flex-row lg:items-center gap-2.5">
          <div className="relative flex-1 min-w-0">
            <Search className="w-4 h-4 text-caderno-ink-muted absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Buscar por código ou nome (ex: IMD0030, Cálculo, Algoritmos, Zootecnia, EAJ)..."
              className="w-full pl-9 pr-9 py-2 rounded-md border border-caderno-line bg-caderno-chalk focus:bg-white focus:border-caderno-cobalt outline-none text-sm text-caderno-ink placeholder:text-caderno-ink-muted transition-colors"
            />
            {q && (
              <button
                type="button"
                onClick={() => setQ('')}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 p-0.5 rounded text-caderno-ink-muted hover:text-caderno-ink hover:bg-caderno-linen transition-colors"
                aria-label="Limpar busca de disciplina"
              >
                <X className="w-4 h-4" />
              </button>
            )}
          </div>

          <div className="flex flex-wrap sm:flex-nowrap items-center justify-between gap-2.5 shrink-0">
            <select
              value={nivel}
              onChange={(e) => {
                setNivel(e.target.value);
                setPage(1);
              }}
              aria-label="Filtrar por nível de ensino"
              className="w-full sm:w-56 px-3 py-2 rounded-md border border-caderno-line bg-white text-xs font-semibold text-caderno-ink focus:border-caderno-cobalt outline-none"
            >
              <option value="">Todos os níveis</option>
              <option value="GRADUAÇÃO">Graduação</option>
              <option value="STRICTO SENSU">Pós-Graduação (Stricto Sensu)</option>
              <option value="TÉCNICO">Técnico</option>
              <option value="LATO SENSU">Lato Sensu</option>
            </select>

            <span className="text-xs font-mono font-medium text-caderno-ink-secondary tabular-nums whitespace-nowrap px-1">
              {listData ? `${formatInt(listData.total)} componentes` : 'Carregando...'}
            </span>
          </div>
        </div>

        {/* Master-Detail Split */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          {/* Left: Continuous Component Index */}
          <div className="lg:col-span-5 space-y-3">
            {listError ? (
              <ErrorBanner
                message={listError}
                onRetry={() => setListReloadTick((t) => t + 1)}
              />
            ) : listLoading ? (
              <LoadingCardGrid count={6} />
            ) : !listData || listData.items.length === 0 ? (
              <EmptyState
                title="Nenhuma disciplina encontrada"
                description="Tente outro código ou parte do nome do componente curricular."
                action={
                  (q || nivel) ? (
                    <button
                      type="button"
                      onClick={() => {
                        setQ('');
                        setDebouncedQ('');
                        setNivel('');
                        setPage(1);
                      }}
                      className="px-3.5 py-1.5 rounded-md bg-caderno-shell text-white text-xs font-semibold hover:bg-caderno-shell-hover transition-colors"
                    >
                      Limpar busca
                    </button>
                  ) : undefined
                }
              />
            ) : (
              <>
                <div className="bg-white rounded-lg border border-caderno-line shadow-card divide-y divide-caderno-line overflow-hidden">
                  {listData.items.map((comp) => {
                    const active = comp.codigo === selectedCodigo;
                    return (
                      <button
                        key={comp.id_componente}
                        type="button"
                        onClick={() => handleSelect(comp.codigo)}
                        aria-current={active ? 'true' : undefined}
                        className={`w-full text-left px-4 py-3 transition-colors ${
                          active
                            ? 'bg-caderno-shell text-white'
                            : 'bg-white text-caderno-ink hover:bg-caderno-linen-hover'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span
                            className={`px-2 py-0.5 rounded font-mono text-[11px] font-semibold border ${
                              active
                                ? 'bg-caderno-shell-hover text-[#F6D38C] border-[#346E64]'
                                : 'bg-caderno-linen text-caderno-shell border-caderno-line'
                            }`}
                          >
                            {comp.codigo}
                          </span>
                          {comp.aval_atuacao_media_pond !== null && (
                            <span
                              className={`text-xs font-mono font-semibold tabular-nums ${
                                active ? 'text-[#D6E3E0]' : 'text-caderno-cobalt-hover'
                              }`}
                            >
                              Aval. {formatNumber(comp.aval_atuacao_media_pond, 2)}/10
                            </span>
                          )}
                        </div>

                        <h3
                          className={`font-display font-bold text-sm mt-1.5 leading-snug break-words ${
                            active ? 'text-white' : 'text-caderno-shell'
                          }`}
                        >
                          {comp.nome}
                        </h3>

                        <div
                          className={`flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] mt-1.5 font-mono tabular-nums ${
                            active ? 'text-[#D6E3E0]' : 'text-caderno-ink-muted'
                          }`}
                        >
                          <span className="inline-flex items-center gap-1">
                            <Users className="w-3 h-3 shrink-0" />
                            {formatInt(comp.qtd_docentes)} docentes
                          </span>
                          <span className="inline-flex items-center gap-1">
                            <GraduationCap className="w-3 h-3 shrink-0" />
                            {formatInt(comp.qtd_ofertas)} ofertas
                          </span>
                          {comp.ch_total && (
                            <span className="inline-flex items-center gap-1">
                              <Clock className="w-3 h-3 shrink-0" />
                              {formatInt(comp.ch_total)}h
                            </span>
                          )}
                        </div>
                      </button>
                    );
                  })}
                </div>

                {listData.total_pages > 1 && (
                  <div className="flex items-center justify-between bg-white rounded-lg border border-caderno-line px-3 py-2 shadow-card">
                    <button
                      type="button"
                      disabled={page <= 1}
                      onClick={() => setPage((p) => Math.max(1, p - 1))}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md border border-caderno-line bg-white text-xs font-semibold text-caderno-ink-secondary hover:bg-caderno-linen disabled:opacity-40 transition-colors"
                    >
                      <ChevronLeft className="w-3.5 h-3.5" />
                      Anterior
                    </button>
                    <span className="text-xs font-mono text-caderno-ink-secondary tabular-nums">
                      {page} / {listData.total_pages}
                    </span>
                    <button
                      type="button"
                      disabled={page >= listData.total_pages}
                      onClick={() => setPage((p) => Math.min(listData.total_pages, p + 1))}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md border border-caderno-line bg-white text-xs font-semibold text-caderno-ink-secondary hover:bg-caderno-linen disabled:opacity-40 transition-colors"
                    >
                      Próxima
                      <ChevronRight className="w-3.5 h-3.5" />
                    </button>
                  </div>
                )}
              </>
            )}
          </div>

          {/* Right: Component Dossier & Teaching History */}
          <div ref={detailRef} className="lg:col-span-7 scroll-mt-16 lg:scroll-mt-6 min-w-0">
            {detailError ? (
              <ErrorBanner
                message={detailError}
                onRetry={() => setDetailReloadTick((t) => t + 1)}
              />
            ) : detailLoading ? (
              <LoadingCardGrid count={4} />
            ) : !detail ? (
              <EmptyState
                title="Selecione uma disciplina à esquerda"
                description="Clique em qualquer componente curricular para inspecionar os docentes e avaliações históricas."
              />
            ) : (
              <div className="space-y-4">
                {/* Component Header Card */}
                <section className="bg-white rounded-lg border border-caderno-line shadow-card overflow-hidden">
                  <div className="p-4 sm:p-5">
                    <div className="flex flex-wrap items-center gap-1.5 mb-2">
                      <span className="px-2.5 py-0.5 rounded bg-caderno-shell text-white font-mono text-xs font-semibold">
                        {detail.componente.codigo}
                      </span>
                      {detail.componente.nivel && (
                        <span className="px-2 py-0.5 rounded bg-caderno-chalk border border-caderno-line text-[11px] font-semibold text-caderno-ink-secondary">
                          {detail.componente.nivel}
                        </span>
                      )}
                      {detail.componente.modalidade && (
                        <span className="px-2 py-0.5 rounded bg-caderno-cobalt-soft border border-caderno-cobalt-border text-[11px] font-semibold text-caderno-cobalt-hover">
                          {detail.componente.modalidade}
                        </span>
                      )}
                    </div>

                    <h2 className="font-display font-bold text-lg sm:text-xl text-caderno-shell leading-snug break-words">
                      {detail.componente.nome}
                    </h2>
                    <p className="text-xs text-caderno-ink-muted mt-1 break-words">
                      {detail.componente.unidade_responsavel_nome || 'Unidade UFRN'}
                    </p>
                  </div>

                  {/* Compact Hairline KPI Strip */}
                  <div className="grid grid-cols-3 gap-px bg-caderno-line border-t border-caderno-line">
                    <div className="bg-caderno-chalk px-3 sm:px-4 py-2.5">
                      <div className="text-[10px] font-semibold uppercase tracking-wider text-caderno-ink-muted">
                        Docentes na janela
                      </div>
                      <div className="font-mono font-semibold text-base text-caderno-shell tabular-nums mt-0.5">
                        {formatInt(detail.docentes.length)}
                      </div>
                    </div>
                    <div className="bg-caderno-chalk px-3 sm:px-4 py-2.5">
                      <div className="text-[10px] font-semibold uppercase tracking-wider text-caderno-ink-muted">
                        Ofertas recentes
                      </div>
                      <div className="font-mono font-semibold text-base text-caderno-shell tabular-nums mt-0.5">
                        {formatInt(detail.componente.qtd_ofertas)}
                      </div>
                    </div>
                    <div className="bg-caderno-chalk px-3 sm:px-4 py-2.5">
                      <div className="text-[10px] font-semibold uppercase tracking-wider text-caderno-ink-muted">
                        CH Total
                      </div>
                      <div className="font-mono font-semibold text-base text-caderno-shell tabular-nums mt-0.5">
                        {detail.componente.ch_total ? `${formatInt(detail.componente.ch_total)}h` : '—'}
                      </div>
                    </div>
                  </div>
                </section>

                {/* Docentes Ledger */}
                <section className="bg-white rounded-lg border border-caderno-line shadow-card overflow-hidden">
                  <div className="px-4 sm:px-5 py-3 border-b border-caderno-line bg-caderno-linen flex flex-wrap items-center justify-between gap-2">
                    <h3 className="font-display font-bold text-sm text-caderno-shell">
                      Docentes que Ministraram esta Disciplina
                    </h3>
                    <span className="text-[11px] text-caderno-ink-secondary">
                      Atuação específica na disciplina vs. Score Geral
                    </span>
                  </div>

                  {detail.docentes.length === 0 ? (
                    <div className="p-5 text-xs text-caderno-ink-muted">
                      Nenhum docente vinculado a ofertas consolidadas na janela.
                    </div>
                  ) : (
                    <div className="divide-y divide-caderno-line">
                      {detail.docentes.map((doc) => {
                        const isSelected = has(doc.siape);
                        return (
                          <div
                            key={doc.siape}
                            className="p-3.5 sm:px-5 sm:py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:bg-caderno-linen-hover transition-colors"
                          >
                            <div className="flex items-start gap-2.5 min-w-0 flex-1">
                              <DocenteAvatar siape={doc.siape} nome={doc.docente_nome} size="sm" />
                              <div className="min-w-0 flex-1">
                                <div className="flex flex-wrap items-center gap-1.5">
                                  <Link
                                    to={`/docentes/${doc.siape}`}
                                    className="font-display font-bold text-sm text-caderno-shell hover:text-caderno-cobalt transition-colors break-words"
                                  >
                                    {doc.docente_nome}
                                  </Link>
                                  {doc.is_eaj && <SourceChip type="eaj" />}
                                  {!doc.is_elegivel_ranking && (
                                    <span className="px-1.5 py-0.5 text-[10px] font-semibold rounded bg-caderno-linen text-caderno-ink-secondary border border-caderno-line">
                                      Não elegível
                                    </span>
                                  )}
                                </div>
                                <div className="text-[11px] text-caderno-ink-muted mt-0.5 flex flex-wrap gap-x-2.5 gap-y-0.5 font-mono tabular-nums">
                                  <span>{doc.qtd_ofertas} oferta(s)</span>
                                  <span>
                                    · {formatPeriodoInt(doc.primeiro_periodo)}–
                                    {formatPeriodoInt(doc.ultimo_periodo)}
                                  </span>
                                  <span>· {formatInt(doc.ch_total_ministrada)}h</span>
                                  <span>· {formatInt(doc.aval_qtd_discentes)} aval.</span>
                                </div>
                              </div>
                            </div>

                            <div className="flex flex-wrap sm:flex-nowrap items-center justify-between sm:justify-end gap-3 shrink-0 pt-2 sm:pt-0 border-t sm:border-t-0 border-caderno-line/70">
                              <div className="text-left sm:text-right tabular-nums">
                                <div className="text-[10px] font-semibold uppercase tracking-wider text-caderno-ink-muted">
                                  Atuação na Disc.
                                </div>
                                <div className="font-mono font-semibold text-sm text-caderno-cobalt-hover">
                                  {doc.aval_atuacao_media_pond !== null
                                    ? `${formatNumber(doc.aval_atuacao_media_pond, 2)}/10`
                                    : '—'}
                                </div>
                                {doc.aval_atuacao_dp_pond !== null && (
                                  <div className="font-mono text-[10px] text-caderno-ink-muted">
                                    DP ±{formatNumber(doc.aval_atuacao_dp_pond, 2)}
                                  </div>
                                )}
                              </div>

                              <div className="flex flex-col items-end gap-1">
                                <ScoreBadge score={doc.docente_score_final} size="sm" />
                                {doc.docente_estrelas !== null && doc.docente_estrelas > 0 && (
                                  <StarRating stars={doc.docente_estrelas} size="sm" />
                                )}
                              </div>

                              <button
                                type="button"
                                disabled={!isSelected && isFull}
                                onClick={() =>
                                  toggle({
                                    siape: doc.siape,
                                    nome: doc.docente_nome,
                                    lotacao: doc.docente_lotacao,
                                    score_final: doc.docente_score_final,
                                    estrelas: doc.docente_estrelas,
                                  })
                                }
                                title={
                                  isSelected
                                    ? 'Remover da comparação'
                                    : isFull
                                      ? 'Máximo de 4 docentes na comparação'
                                      : 'Adicionar à comparação'
                                }
                                className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md text-xs font-semibold border transition-colors whitespace-nowrap ${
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
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </section>

                {/* Recent Offerings Table */}
                {detail.historico_ofertas.length > 0 && (
                  <section className="bg-white rounded-lg border border-caderno-line shadow-card overflow-hidden">
                    <div className="px-4 sm:px-5 py-3 border-b border-caderno-line">
                      <h3 className="font-display font-bold text-sm text-caderno-shell">
                        Histórico Recente de Ofertas (Turmas)
                      </h3>
                    </div>
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs min-w-[520px]">
                        <thead className="bg-caderno-linen text-caderno-ink-secondary text-[10px] uppercase font-semibold tracking-wider border-b border-caderno-line">
                          <tr>
                            <th className="px-4 py-2.5">Semestre</th>
                            <th className="px-4 py-2.5">Docente</th>
                            <th className="px-4 py-2.5 text-right">Matric.</th>
                            <th className="px-4 py-2.5 text-right">Postura</th>
                            <th className="px-4 py-2.5 text-right">Atuação</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-caderno-line">
                          {detail.historico_ofertas.slice(0, 20).map((of) => (
                            <tr key={`${of.id_turma}-${of.siape}`} className="hover:bg-caderno-linen-hover">
                              <td className="px-4 py-2 font-mono font-semibold text-caderno-shell whitespace-nowrap">
                                {of.ano}.{of.periodo}
                              </td>
                              <td className="px-4 py-2">
                                <Link
                                  to={`/docentes/${of.siape}`}
                                  className="font-medium text-caderno-ink hover:text-caderno-cobalt hover:underline"
                                >
                                  {of.docente_nome}
                                </Link>
                              </td>
                              <td className="px-4 py-2 text-right font-mono tabular-nums text-caderno-ink-secondary">
                                {formatInt(of.qtd_matriculados_turma)}
                              </td>
                              <td className="px-4 py-2 text-right font-mono tabular-nums text-caderno-ink-secondary">
                                {of.aval_postura_media !== null
                                  ? formatNumber(of.aval_postura_media, 2)
                                  : '—'}
                              </td>
                              <td className="px-4 py-2 text-right font-mono tabular-nums font-semibold text-caderno-shell">
                                {of.aval_atuacao_media !== null
                                  ? formatNumber(of.aval_atuacao_media, 2)
                                  : '—'}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </section>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
