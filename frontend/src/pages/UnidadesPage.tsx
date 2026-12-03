import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  Leaf,
  Search,
  Star,
  Users,
  X,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../services/api';
import type { UnidadeDetalheResponse, UnidadeResumo } from '../types/api';
import { PILLARS, formatInt, formatNumber } from '../constants/ufrn';
import { DocenteAvatar } from '../components/DocenteAvatar';
import { PillarMiniBars } from '../components/PillarMiniBars';
import { ScoreBadge } from '../components/ScoreBadge';
import { SourceChip } from '../components/SeloBadge';
import { StarRating } from '../components/StarRating';
import { EmptyState, ErrorBanner, LoadingCardGrid } from '../components/StateFeedback';

export function UnidadesPage() {
  const xrayRef = useRef<HTMLElement | null>(null);

  const [tipo, setTipo] = useState<'centro' | 'departamento' | 'todos'>('centro');
  const [q, setQ] = useState('');
  const [debouncedQ, setDebouncedQ] = useState('');
  const [sortBy, setSortBy] = useState('score_medio');

  const [items, setItems] = useState<UnidadeResumo[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadTick, setReloadTick] = useState(0);

  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<UnidadeDetalheResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  useEffect(() => {
    const t = setTimeout(() => setDebouncedQ(q.trim()), 250);
    return () => clearTimeout(t);
  }, [q]);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    api
      .getUnidades({ tipo, q: debouncedQ || undefined, sort_by: sortBy }, controller.signal)
      .then((res) => {
        setItems(res.items);
        setLoading(false);
      })
      .catch((err) => {
        if (err.name === 'AbortError') return;
        setError(err.message || 'Erro ao carregar unidades.');
        setLoading(false);
      });
    return () => controller.abort();
  }, [tipo, debouncedQ, sortBy, reloadTick]);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      setDetailError(null);
      return;
    }
    const controller = new AbortController();
    setDetailLoading(true);
    setDetailError(null);
    api
      .getUnidadeDetalhe(selectedId, controller.signal)
      .then((res) => {
        setDetail(res);
        setDetailLoading(false);
      })
      .catch((err) => {
        if (err.name === 'AbortError') return;
        setDetailError(err.message || 'Erro ao carregar Raio-X da unidade.');
        setDetailLoading(false);
      });
    return () => controller.abort();
  }, [selectedId]);

  const openXray = (id: number) => {
    setSelectedId(id);
    if (typeof window !== 'undefined') {
      window.requestAnimationFrame(() => {
        xrayRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
    }
  };

  const eajUnit = useMemo(() => items.find((u) => u.is_eaj), [items]);

  const topChartData = useMemo(() => {
    return items
      .filter((u) => u.score_medio !== null && u.qtd_docentes_elegiveis > 0)
      .slice(0, 12)
      .map((u) => ({
        nome: u.sigla || u.nome_unidade.slice(0, 12),
        fullName: u.nome_unidade,
        'Score Médio': u.score_medio ?? 0,
        Avaliação: u.media_avaliacao ?? 0,
        Pesquisa: u.media_pesquisa ?? 0,
        Extensão: u.media_extensao ?? 0,
      }));
  }, [items]);

  const starChartData = useMemo(() => {
    return items
      .filter((u) => u.qtd_docentes_elegiveis > 0)
      .slice(0, 12)
      .map((u) => ({
        nome: u.sigla || u.nome_unidade.slice(0, 12),
        fullName: u.nome_unidade,
        '5★': u.qtd_5_estrelas,
        '4★': u.qtd_4_estrelas,
        '3★': u.qtd_3_estrelas,
        '2★': u.qtd_2_estrelas,
        '1★': u.qtd_1_estrela,
      }));
  }, [items]);

  const getRankingLink = (u: UnidadeResumo) => {
    if (u.is_eaj) return '/?apenas_eaj=true';
    return u.is_centro ? `/?id_centro=${u.id_unidade}` : `/?id_unidade=${u.id_unidade}`;
  };

  return (
    <div className="bg-caderno-chalk">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-5 pb-8 space-y-5">
        {/* Operational Header */}
        <section className="flex flex-col md:flex-row md:items-end justify-between gap-3">
          <div className="min-w-0">
            <h1 className="font-display font-bold text-2xl sm:text-[26px] leading-tight text-caderno-shell tracking-tight">
              Centros &amp; Departamentos da UFRN
            </h1>
            <p className="text-xs sm:text-sm text-caderno-ink-secondary mt-1 max-w-3xl leading-snug">
              Compare médias, medianas, vocação por pilar e distribuição de estrelas entre centros, unidades acadêmicas especializadas e departamentos (2022–2025).
            </p>
          </div>

          {eajUnit && (
            <Link
              to="/?apenas_eaj=true"
              className="inline-flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-md bg-[#EAF4EE] hover:bg-[#DCEFE4] text-[#1F5937] border border-[#B7DBC5] text-xs font-semibold transition-colors shrink-0"
            >
              <Leaf className="w-3.5 h-3.5 shrink-0" />
              <span>Abrir Ranking EAJ ({formatNumber(eajUnit.score_medio, 1)} pts médios)</span>
              <ArrowRight className="w-3.5 h-3.5 shrink-0" />
            </Link>
          )}
        </section>

        {/* Unified Controls Bar */}
        <div className="bg-white rounded-lg border border-caderno-line shadow-card p-3 flex flex-col lg:flex-row lg:items-center justify-between gap-2.5">
          <div className="flex flex-wrap gap-1.5">
            {(
              [
                { value: 'centro', label: 'Centros & Unidades Acadêmicas' },
                { value: 'departamento', label: 'Departamentos & Lotações' },
                { value: 'todos', label: 'Todas as Unidades' },
              ] as const
            ).map((opt) => (
              <button
                key={opt.value}
                type="button"
                onClick={() => {
                  setTipo(opt.value);
                  setSelectedId(null);
                }}
                className={`px-3 py-1.5 rounded-md text-xs font-semibold border transition-colors ${
                  tipo === opt.value
                    ? 'bg-caderno-shell text-white border-caderno-shell'
                    : 'bg-caderno-chalk text-caderno-ink-secondary border-caderno-line hover:bg-caderno-linen hover:text-caderno-shell'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap sm:flex-nowrap items-center gap-2 shrink-0">
            <div className="relative flex-1 sm:w-64 min-w-0">
              <Search className="w-4 h-4 text-caderno-ink-muted absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="text"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Filtrar unidade ou sigla (ex: EAJ, CT, IMD)..."
                className="w-full pl-9 pr-8 py-2 rounded-md border border-caderno-line bg-caderno-chalk focus:bg-white focus:border-caderno-cobalt outline-none text-xs text-caderno-ink placeholder:text-caderno-ink-muted transition-colors"
              />
              {q && (
                <button
                  type="button"
                  onClick={() => setQ('')}
                  className="absolute right-2 top-1/2 -translate-y-1/2 p-0.5 rounded text-caderno-ink-muted hover:text-caderno-ink hover:bg-caderno-linen transition-colors"
                  aria-label="Limpar filtro de unidade"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              )}
            </div>

            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value)}
              aria-label="Ordenar unidades por"
              className="w-full sm:w-52 px-3 py-2 rounded-md border border-caderno-line bg-white text-xs font-semibold text-caderno-ink focus:border-caderno-cobalt outline-none"
            >
              <option value="score_medio">Score Médio</option>
              <option value="score_mediano">Score Mediano</option>
              <option value="qtd_docentes_elegiveis">Nº Docentes Elegíveis</option>
              <option value="qtd_5_estrelas">Nº Docentes 5★</option>
              <option value="media_avaliacao">Média Avaliação Discente</option>
              <option value="media_ensino">Média Ensino</option>
              <option value="media_pesquisa">Média Pesquisa</option>
              <option value="media_extensao">Média Extensão</option>
              <option value="nome_unidade">Nome (A–Z)</option>
            </select>
          </div>
        </div>

        {/* Side-by-Side Charts */}
        {!loading && !error && topChartData.length > 0 && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <section className="bg-white rounded-lg border border-caderno-line shadow-card p-4 sm:p-5">
              <h2 className="font-display font-bold text-caderno-shell text-base">
                Top Unidades por Score Médio &amp; Vocação
              </h2>
              <p className="text-xs text-caderno-ink-muted mt-0.5 mb-3">
                Comparativo de Score Médio e médias dos pilares principais.
              </p>
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={topChartData} margin={{ top: 8, right: 8, bottom: 4, left: -14 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#D5DBD4" />
                    <XAxis
                      dataKey="nome"
                      minTickGap={8}
                      tick={{ fontSize: 10, fill: '#3E4C47' }}
                    />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 10, fill: '#5A6964' }} />
                    <Tooltip
                      labelFormatter={(_label, payload) =>
                        String(payload?.[0]?.payload?.fullName || _label)
                      }
                      formatter={(v: number) => `${formatNumber(v, 1)} pts`}
                      contentStyle={{
                        backgroundColor: '#FFFFFF',
                        borderRadius: 8,
                        borderColor: '#D5DBD4',
                        fontSize: 12,
                        color: '#141C1A',
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: 11, color: '#3E4C47' }} />
                    <Bar dataKey="Score Médio" fill="#112A26" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="Avaliação" fill="#1B56B5" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="Pesquisa" fill="#5B4BB7" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="Extensão" fill="#2E7D4F" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>

            <section className="bg-white rounded-lg border border-caderno-line shadow-card p-4 sm:p-5">
              <h2 className="font-display font-bold text-caderno-shell text-base">
                Distribuição de Estrelas (1★ a 5★) por Unidade
              </h2>
              <p className="text-xs text-caderno-ink-muted mt-0.5 mb-3">
                Volume de docentes elegíveis em cada faixa de excelência.
              </p>
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={starChartData} margin={{ top: 8, right: 8, bottom: 4, left: -14 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#D5DBD4" />
                    <XAxis
                      dataKey="nome"
                      minTickGap={8}
                      tick={{ fontSize: 10, fill: '#3E4C47' }}
                    />
                    <YAxis tick={{ fontSize: 10, fill: '#5A6964' }} />
                    <Tooltip
                      labelFormatter={(_label, payload) =>
                        String(payload?.[0]?.payload?.fullName || _label)
                      }
                      contentStyle={{
                        backgroundColor: '#FFFFFF',
                        borderRadius: 8,
                        borderColor: '#D5DBD4',
                        fontSize: 12,
                        color: '#141C1A',
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: 11, color: '#3E4C47' }} />
                    <Bar dataKey="5★" stackId="s" fill="#B8760A" />
                    <Bar dataKey="4★" stackId="s" fill="#1B56B5" />
                    <Bar dataKey="3★" stackId="s" fill="#0E7C7B" />
                    <Bar dataKey="2★" stackId="s" fill="#8E9B95" />
                    <Bar dataKey="1★" stackId="s" fill="#CBD3CC" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>
          </div>
        )}

        {/* Selected Unit X-Ray Panel */}
        {selectedId && (
          <section
            ref={xrayRef}
            aria-label="Raio-X da Unidade"
            className="scroll-mt-16 lg:scroll-mt-6 bg-white rounded-lg border border-caderno-cobalt shadow-card p-4 sm:p-5"
          >
            <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3 pb-3.5 mb-4 border-b border-caderno-line">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="font-display font-bold text-lg sm:text-xl text-caderno-shell leading-snug break-words">
                    {detail?.unidade.nome_unidade || 'Carregando...'}
                  </h2>
                  <span className="px-2 py-0.5 rounded bg-caderno-cobalt-soft border border-caderno-cobalt-border text-[10px] font-mono font-semibold uppercase text-caderno-cobalt-hover whitespace-nowrap">
                    Raio-X da Unidade
                  </span>
                </div>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                {detail && (
                  <Link
                    to={getRankingLink(detail.unidade)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-caderno-shell hover:bg-caderno-shell-hover text-white text-xs font-semibold transition-colors whitespace-nowrap"
                  >
                    <span>Abrir ranking completo</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </Link>
                )}
                <button
                  type="button"
                  onClick={() => setSelectedId(null)}
                  className="p-1.5 rounded-md text-caderno-ink-muted hover:text-caderno-ink hover:bg-caderno-linen border border-transparent hover:border-caderno-line transition-colors"
                  aria-label="Fechar Raio-X da unidade"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>

            {detailError ? (
              <ErrorBanner message={detailError} />
            ) : detailLoading || !detail ? (
              <LoadingCardGrid count={2} />
            ) : (
              <div className="space-y-4">
                {/* 5 Pillar Averages */}
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-px bg-caderno-line border border-caderno-line rounded-md overflow-hidden">
                  {PILLARS.map((p) => {
                    const key = `media_${p.key}` as keyof UnidadeResumo;
                    const val = detail.unidade[key] as number | null;
                    return (
                      <div key={p.key} className="bg-caderno-chalk px-3 py-2.5">
                        <div className="flex items-center gap-1.5 text-[11px] font-semibold text-caderno-ink-secondary">
                          <span
                            className="w-2 h-2 rounded-[2px] shrink-0"
                            style={{ backgroundColor: p.color }}
                          />
                          <span className="truncate">{p.shortLabel}</span>
                        </div>
                        <div className="font-mono font-semibold text-lg text-caderno-shell mt-1 tabular-nums">
                          {formatNumber(val, 1)}
                        </div>
                      </div>
                    );
                  })}
                </div>

                {/* Top Docentes in Unit */}
                {detail.top_docentes.length > 0 && (
                  <div>
                    <h3 className="text-[11px] font-semibold uppercase tracking-wider text-caderno-ink-muted mb-2.5">
                      Destaques da Unidade
                    </h3>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                      {detail.top_docentes.slice(0, 6).map((doc) => (
                        <Link
                          key={doc.siape}
                          to={`/docentes/${doc.siape}`}
                          className="rounded-md border border-caderno-line hover:border-caderno-cobalt bg-caderno-chalk hover:bg-white p-3 flex items-center justify-between gap-3 transition-colors min-w-0"
                        >
                          <div className="flex items-center gap-2.5 min-w-0 flex-1">
                            <DocenteAvatar siape={doc.siape} nome={doc.nome} size="sm" />
                            <div className="min-w-0 flex-1">
                              <div className="text-xs font-bold text-caderno-shell truncate">
                                {doc.nome}
                              </div>
                              <div className="mt-1">
                                <StarRating stars={doc.estrelas} size="sm" />
                              </div>
                            </div>
                          </div>
                          <ScoreBadge score={doc.score_final} size="sm" />
                        </Link>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </section>
        )}

        {/* Units Continuous Ledger */}
        {error ? (
          <ErrorBanner message={error} onRetry={() => setReloadTick((t) => t + 1)} />
        ) : loading ? (
          <LoadingCardGrid count={6} />
        ) : items.length === 0 ? (
          <EmptyState
            title="Nenhuma unidade encontrada"
            description="Tente alterar o tipo de unidade ou o termo de busca."
            action={
              q ? (
                <button
                  type="button"
                  onClick={() => setQ('')}
                  className="px-3.5 py-1.5 rounded-md bg-caderno-shell text-white text-xs font-semibold hover:bg-caderno-shell-hover transition-colors"
                >
                  Limpar busca
                </button>
              ) : undefined
            }
          />
        ) : (
          <div className="bg-white rounded-lg border border-caderno-line shadow-card divide-y divide-caderno-line overflow-hidden">
            {items.map((u, idx) => {
              const isActive = selectedId === u.id_unidade;
              return (
                <div
                  key={u.id_unidade}
                  className={`p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-4 transition-colors ${
                    u.is_eaj ? 'border-l-[3px] border-l-[#2E7D4F]' : ''
                  } ${
                    isActive
                      ? 'bg-caderno-cobalt-soft/45'
                      : 'bg-white hover:bg-caderno-linen-hover'
                  }`}
                >
                  <div className="flex items-start gap-3 min-w-0 flex-1">
                    <div className="min-w-[40px] h-9 px-2 rounded-md bg-caderno-chalk border border-caderno-line flex items-center justify-center font-mono font-semibold text-xs text-caderno-shell shrink-0 tabular-nums">
                      #{idx + 1}
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => openXray(u.id_unidade)}
                          className="font-display font-bold text-caderno-shell hover:text-caderno-cobalt text-sm sm:text-base text-left transition-colors break-words"
                        >
                          {u.nome_unidade}
                        </button>
                        {u.sigla && (
                          <span className="px-1.5 py-0.5 rounded bg-caderno-linen border border-caderno-line text-[10px] font-mono font-semibold text-caderno-shell">
                            {u.sigla}
                          </span>
                        )}
                        {u.is_eaj && <SourceChip type="eaj" />}
                        {u.qtd_enriquecidos_lattes > 0 && (
                          <span className="px-1.5 py-0.5 rounded bg-[#EAF4EE] text-[#1F5937] border border-[#B7DBC5] text-[10px] font-mono font-semibold">
                            {formatInt(u.qtd_enriquecidos_lattes)} Lattes
                          </span>
                        )}
                      </div>

                      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-caderno-ink-muted mt-1">
                        <span className="inline-flex items-center gap-1 font-mono tabular-nums">
                          <Users className="w-3.5 h-3.5 shrink-0" />
                          {formatInt(u.qtd_docentes_elegiveis)} elegíveis ({formatInt(u.qtd_docentes_ativos)} ativos)
                        </span>
                        <span className="inline-flex items-center gap-1 text-caderno-ochre-text font-semibold font-mono tabular-nums">
                          <Star className="w-3.5 h-3.5 fill-caderno-star-fill text-caderno-ochre shrink-0" />
                          {formatInt(u.qtd_5_estrelas)} docentes 5★
                        </span>
                        {u.score_mediano !== null && (
                          <span className="font-mono tabular-nums text-caderno-ink-secondary">
                            Mediana <strong className="text-caderno-shell">{formatNumber(u.score_mediano, 1)}</strong>{' '}
                            (IQR {formatNumber(u.score_p25, 0)}–{formatNumber(u.score_p75, 0)})
                          </span>
                        )}
                      </div>
                    </div>
                  </div>

                  <div className="flex flex-wrap sm:flex-nowrap items-center justify-between lg:justify-end gap-3.5 pt-3 lg:pt-0 border-t lg:border-t-0 border-caderno-line shrink-0">
                    <PillarMiniBars
                      avaliacao={u.media_avaliacao}
                      ensino={u.media_ensino}
                      pesquisa={u.media_pesquisa}
                      extensao={u.media_extensao}
                      aberto={u.media_aberto}
                    />
                    <ScoreBadge score={u.score_medio} size="sm" />
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => openXray(u.id_unidade)}
                        aria-pressed={isActive}
                        className={`px-2.5 py-1.5 rounded-md border text-xs font-semibold transition-colors whitespace-nowrap ${
                          isActive
                            ? 'bg-caderno-cobalt text-white border-caderno-cobalt'
                            : 'bg-white border-caderno-line text-caderno-ink-secondary hover:bg-caderno-linen hover:text-caderno-shell'
                        }`}
                      >
                        Raio-X
                      </button>
                      <Link
                        to={getRankingLink(u)}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md bg-caderno-shell hover:bg-caderno-shell-hover text-white text-xs font-semibold transition-colors whitespace-nowrap"
                      >
                        <span>Docentes</span>
                        <ArrowRight className="w-3.5 h-3.5" />
                      </Link>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
