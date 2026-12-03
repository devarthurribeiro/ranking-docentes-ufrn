import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  ArrowRight,
  Leaf,
  Plus,
  Search,
  Trash2,
  X,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../services/api';
import type { CompararResponse, DocenteListItem } from '../types/api';
import { COMPARE_COLORS, formatInt, formatNumber } from '../constants/ufrn';
import { useCompare } from '../context/CompareContext';
import { DocenteAvatar } from '../components/DocenteAvatar';
import { PillarMiniBars } from '../components/PillarMiniBars';
import { ScoreBadge } from '../components/ScoreBadge';
import { SeloBadge, SourceChip } from '../components/SeloBadge';
import { StarRating } from '../components/StarRating';
import { EmptyState, ErrorBanner, LoadingCardGrid } from '../components/StateFeedback';

type CompareDocItem = CompararResponse['docentes'][number];

interface IndicatorRow {
  label: string;
  render: (item: CompareDocItem) => string;
  metricValue?: (item: CompareDocItem) => number | null;
  preferLower?: boolean;
  isText?: boolean;
}

const INDICATOR_ROWS: IndicatorRow[] = [
  {
    label: 'Score Final (0–100)',
    render: (i) => formatNumber(i.score.score_final, 2),
    metricValue: (i) => i.score.score_final,
  },
  {
    label: 'Posição Geral UFRN',
    render: (i) => (i.score.rank_geral ? `#${i.score.rank_geral}` : '—'),
    metricValue: (i) => i.score.rank_geral,
    preferLower: true,
  },
  {
    label: 'Avaliação Discente (Bayesiana)',
    render: (i) =>
      i.score.aval_media_bayesiana !== null
        ? `${formatNumber(i.score.aval_media_bayesiana, 2)}/10 (${formatInt(i.score.aval_qtd_discentes)} resp.)`
        : 'Sem dados',
    metricValue: (i) => i.score.aval_media_bayesiana,
  },
  {
    label: 'Carga Horária Ensino (2022–25)',
    render: (i) => `${formatInt(i.score.ens_ch_total)}h (${i.score.ens_qtd_turmas} turmas)`,
    metricValue: (i) => i.score.ens_ch_total,
  },
  {
    label: 'Orientações Concluídas',
    render: (i) =>
      `${i.score.ens_orientacoes_total} (Grad ${i.score.ens_orientacoes_grad} · Pós ${i.score.ens_orientacoes_pos})`,
    metricValue: (i) => i.score.ens_orientacoes_total,
  },
  {
    label: 'Artigos Periódicos (Lattes / JCR)',
    render: (i) => `${i.score.lattes_artigos_periodicos} (${i.score.lattes_artigos_jcr} JCR)`,
    metricValue: (i) => i.score.lattes_artigos_periodicos,
  },
  {
    label: 'Obras / Citações (OpenAlex)',
    render: (i) =>
      `${i.score.pesq_obras_openalex} obras · ${formatInt(i.score.pesq_citacoes_openalex)} cit.`,
    metricValue: (i) => i.score.pesq_obras_openalex,
  },
  {
    label: 'Bolsistas IC & Projetos Coord.',
    render: (i) => `${i.score.pesq_bolsistas_ic} IC · ${i.score.pesq_projetos_coord} proj.`,
    metricValue: (i) => i.score.pesq_bolsistas_ic + i.score.pesq_projetos_coord,
  },
  {
    label: 'Ações de Extensão & Público',
    render: (i) =>
      `${i.score.ext_acoes_total} ações · ${formatInt(i.score.ext_publico_externo)} pessoas`,
    metricValue: (i) => i.score.ext_acoes_total,
  },
  {
    label: 'Regime & Formação',
    render: (i) => `${i.docente.formacao ?? '—'} · ${i.docente.tipo_jornada_trabalho ?? '—'}`,
    isText: true,
  },
];

export function CompararPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { items: trayItems, add, remove, clear } = useCompare();

  const urlSiapes = useMemo(() => {
    const raw = searchParams.get('siapes') ?? '';
    return raw
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean)
      .slice(0, 4);
  }, [searchParams]);

  const activeSiapes = useMemo(() => {
    if (urlSiapes.length > 0) return urlSiapes;
    return trayItems.map((i) => i.siape).slice(0, 4);
  }, [urlSiapes, trayItems]);

  const [data, setData] = useState<CompararResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reloadTick, setReloadTick] = useState(0);

  const [query, setQuery] = useState('');
  const [suggestions, setSuggestions] = useState<DocenteListItem[]>([]);
  const [searching, setSearching] = useState(false);

  // Sync URL with activeSiapes
  useEffect(() => {
    if (activeSiapes.length > 0 && searchParams.get('siapes') !== activeSiapes.join(',')) {
      setSearchParams({ siapes: activeSiapes.join(',') }, { replace: true });
    }
  }, [activeSiapes, searchParams, setSearchParams]);

  // Load comparison data
  useEffect(() => {
    if (activeSiapes.length === 0) {
      setData(null);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    api
      .compararDocentes(activeSiapes, controller.signal)
      .then((res) => {
        setData(res);
        setLoading(false);
      })
      .catch((err) => {
        if (err.name === 'AbortError') return;
        setError(err.message || 'Erro ao comparar docentes.');
        setLoading(false);
      });
    return () => controller.abort();
  }, [activeSiapes, reloadTick]);

  // Search suggestions to add docentes directly on the compare page
  useEffect(() => {
    if (query.trim().length < 2) {
      setSuggestions([]);
      return;
    }
    const controller = new AbortController();
    const timer = setTimeout(() => {
      setSearching(true);
      api
        .getDocentes({ q: query.trim(), page_size: 6, elegivel: false }, controller.signal)
        .then((res) => {
          setSuggestions(res.items.filter((d) => !activeSiapes.includes(d.siape)));
          setSearching(false);
        })
        .catch(() => {
          setSearching(false);
        });
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query, activeSiapes]);

  const handleAdd = (doc: DocenteListItem) => {
    if (activeSiapes.length >= 4) return;
    add({
      siape: doc.siape,
      nome: doc.nome,
      lotacao: doc.lotacao_nome,
      score_final: doc.score_final,
      estrelas: doc.estrelas,
    });
    const next = [...activeSiapes, doc.siape].slice(0, 4);
    setSearchParams({ siapes: next.join(',') }, { replace: true });
    setQuery('');
    setSuggestions([]);
  };

  const handleRemove = (siape: string) => {
    remove(siape);
    const next = activeSiapes.filter((s) => s !== siape);
    if (next.length > 0) {
      setSearchParams({ siapes: next.join(',') }, { replace: true });
    } else {
      setSearchParams({}, { replace: true });
    }
  };

  const loadSampleEaj = async () => {
    try {
      const res = await api.getDocentes({ apenas_eaj: true, page_size: 3 });
      const top = res.items.slice(0, 3);
      clear();
      top.forEach((d) =>
        add({
          siape: d.siape,
          nome: d.nome,
          lotacao: d.lotacao_nome,
          score_final: d.score_final,
          estrelas: d.estrelas,
        })
      );
      setSearchParams({ siapes: top.map((d) => d.siape).join(',') }, { replace: true });
    } catch {
      // ignore sample load errors
    }
  };

  const radarData = useMemo(() => {
    if (!data) return [];
    const pillars = [
      { label: 'Avaliação', key: 'score_avaliacao' as const, refKey: 'avaliacao' as const },
      { label: 'Ensino', key: 'score_ensino' as const, refKey: 'ensino' as const },
      { label: 'Pesquisa', key: 'score_pesquisa' as const, refKey: 'pesquisa' as const },
      { label: 'Extensão', key: 'score_extensao' as const, refKey: 'extensao' as const },
      { label: 'Aberto & Gestão', key: 'score_aberto' as const, refKey: 'aberto' as const },
    ];
    return pillars.map((p) => {
      const row: Record<string, string | number> = {
        pilar: p.label,
        'Média UFRN': data.referencia_ufrn[p.refKey] ?? 0,
      };
      data.docentes.forEach((item) => {
        row[item.docente.siape] = item.score[p.key] ?? 0;
      });
      return row;
    });
  }, [data]);

  return (
    <div className="bg-caderno-chalk">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-5 pb-8 space-y-5">
        {/* Operational Header */}
        <section className="flex flex-col md:flex-row md:items-end justify-between gap-3">
          <div className="min-w-0">
            <h1 className="font-display font-bold text-2xl sm:text-[26px] leading-tight text-caderno-shell tracking-tight">
              Comparador de Docentes
            </h1>
            <p className="text-xs sm:text-sm text-caderno-ink-secondary mt-1 max-w-3xl leading-snug">
              Compare até 4 docentes simultaneamente nos 5 pilares, indicadores do SIGAA, produção Lattes/OpenAlex e selos de mérito.
            </p>
          </div>

          <button
            type="button"
            onClick={loadSampleEaj}
            className="inline-flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-md bg-[#EAF4EE] hover:bg-[#DCEFE4] text-[#1F5937] border border-[#B7DBC5] text-xs font-semibold transition-colors shrink-0"
          >
            <Leaf className="w-3.5 h-3.5 shrink-0" />
            <span>Carregar exemplo (Top 3 EAJ-UFRN)</span>
          </button>
        </section>

        {/* Search & Slot Management Bar */}
        <div className="bg-white rounded-lg border border-caderno-line shadow-card p-3.5">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
            <div className="relative flex-1 min-w-0">
              <Search className="w-4 h-4 text-caderno-ink-muted absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="text"
                disabled={activeSiapes.length >= 4}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={
                  activeSiapes.length >= 4
                    ? 'Limite de 4 docentes atingido — remova um para adicionar outro'
                    : 'Adicionar docente por nome ou SIAPE (ex: Josenalde)...'
                }
                className="w-full pl-9 pr-9 py-2 rounded-md border border-caderno-line bg-caderno-chalk focus:bg-white focus:border-caderno-cobalt outline-none text-sm text-caderno-ink placeholder:text-caderno-ink-muted disabled:opacity-60 disabled:cursor-not-allowed transition-colors"
              />
              {query && activeSiapes.length < 4 && (
                <button
                  type="button"
                  onClick={() => {
                    setQuery('');
                    setSuggestions([]);
                  }}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 p-0.5 rounded text-caderno-ink-muted hover:text-caderno-ink hover:bg-caderno-linen transition-colors"
                  aria-label="Limpar busca de docente"
                >
                  <X className="w-4 h-4" />
                </button>
              )}

              {(suggestions.length > 0 || searching) && (
                <div className="absolute left-0 right-0 top-full mt-1.5 bg-white rounded-lg border border-caderno-line shadow-floating z-30 divide-y divide-caderno-line overflow-hidden">
                  {searching ? (
                    <div className="p-3 text-xs text-caderno-ink-muted">Buscando docentes...</div>
                  ) : (
                    suggestions.map((s) => (
                      <button
                        key={s.siape}
                        type="button"
                        onClick={() => handleAdd(s)}
                        className="w-full px-3.5 py-2.5 text-left hover:bg-caderno-linen-hover flex items-center justify-between gap-3 transition-colors"
                      >
                        <div className="min-w-0">
                          <div className="text-xs font-bold text-caderno-shell truncate">{s.nome}</div>
                          <div className="text-[11px] text-caderno-ink-muted truncate font-mono tabular-nums">
                            {s.lotacao_nome || 'Unidade UFRN'} · Score {formatNumber(s.score_final, 1)}
                          </div>
                        </div>
                        <span className="inline-flex items-center gap-1 text-xs font-semibold text-caderno-cobalt hover:text-caderno-cobalt-hover shrink-0">
                          <Plus className="w-3.5 h-3.5" />
                          Adicionar
                        </span>
                      </button>
                    ))
                  )}
                </div>
              )}
            </div>

            <div className="flex flex-wrap items-center justify-between sm:justify-end gap-2.5 shrink-0">
              <span className="px-2.5 py-1.5 rounded-md bg-caderno-chalk border border-caderno-line font-mono text-xs font-semibold text-caderno-shell tabular-nums">
                {activeSiapes.length}/4 selecionados
              </span>

              {activeSiapes.length > 0 && (
                <button
                  type="button"
                  onClick={() => {
                    clear();
                    setSearchParams({}, { replace: true });
                  }}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-semibold text-[#9F1239] bg-[#FFF1F2] hover:bg-[#FFE4E6] border border-[#FECDD3] transition-colors"
                >
                  <Trash2 className="w-3.5 h-3.5 shrink-0" />
                  <span>Limpar comparação</span>
                </button>
              )}
            </div>
          </div>
        </div>

        {error && (
          <ErrorBanner message={error} onRetry={() => setReloadTick((t) => t + 1)} />
        )}

        {loading ? (
          <LoadingCardGrid count={3} />
        ) : !data || data.docentes.length === 0 ? (
          <EmptyState
            title="Selecione 2 a 4 docentes para comparar"
            description="Use o campo de busca acima, clique em '+ Comparar' no Ranking Geral ou carregue o exemplo com docentes da EAJ-UFRN."
            action={
              <div className="flex flex-wrap items-center justify-center gap-3">
                <button
                  type="button"
                  onClick={loadSampleEaj}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-md bg-caderno-shell hover:bg-caderno-shell-hover text-white text-xs font-semibold transition-colors"
                >
                  <Leaf className="w-3.5 h-3.5 text-[#A3BEB8]" />
                  Comparar Top 3 da EAJ-UFRN
                </button>
                <Link
                  to="/"
                  className="inline-flex items-center gap-1 text-xs font-semibold text-caderno-cobalt hover:text-caderno-cobalt-hover underline underline-offset-4"
                >
                  Ir ao Ranking Geral
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </div>
            }
          />
        ) : (
          <>
            {/* Selected Docente Header Cards */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
              {data.docentes.map((item, idx) => {
                const color = COMPARE_COLORS[idx % COMPARE_COLORS.length];
                return (
                  <article
                    key={item.docente.siape}
                    className="bg-white rounded-lg border border-caderno-line shadow-card overflow-hidden flex flex-col justify-between"
                  >
                    <div className="h-[3px] w-full shrink-0" style={{ backgroundColor: color }} />
                    <div className="p-3.5 flex-1 flex flex-col justify-between gap-3">
                      <div>
                        <div className="flex items-start justify-between gap-2">
                          <div className="flex items-start gap-2.5 min-w-0 flex-1">
                            <DocenteAvatar
                              siape={item.docente.siape}
                              nome={item.docente.nome}
                              size="sm"
                            />
                            <div className="min-w-0 flex-1">
                              <Link
                                to={`/docentes/${item.docente.siape}`}
                                className="font-display font-bold text-sm text-caderno-shell hover:text-caderno-cobalt leading-snug block break-words"
                              >
                                {item.docente.nome}
                              </Link>
                              <p
                                className="text-[11px] text-caderno-ink-muted mt-0.5 truncate"
                                title={item.docente.lotacao_nome || 'Unidade não informada'}
                              >
                                {item.docente.lotacao_nome || 'Unidade não informada'}
                              </p>
                            </div>
                          </div>

                          <button
                            type="button"
                            onClick={() => handleRemove(item.docente.siape)}
                            className="p-1 rounded text-caderno-ink-muted hover:text-[#9F1239] hover:bg-[#FFF1F2] transition-colors shrink-0"
                            aria-label={`Remover ${item.docente.nome}`}
                          >
                            <X className="w-3.5 h-3.5" />
                          </button>
                        </div>

                        <div className="flex flex-wrap gap-1 mt-2.5">
                          {item.docente.is_eaj && <SourceChip type="eaj" />}
                          {item.docente.has_lattes && <SourceChip type="lattes" />}
                          {item.docente.has_openalex && <SourceChip type="openalex" />}
                        </div>

                        <div className="mt-3">
                          <PillarMiniBars
                            avaliacao={item.score.score_avaliacao}
                            ensino={item.score.score_ensino}
                            pesquisa={item.score.score_pesquisa}
                            extensao={item.score.score_extensao}
                            aberto={item.score.score_aberto}
                            compact
                            className="!w-full"
                          />
                        </div>
                      </div>

                      <div className="pt-2.5 border-t border-caderno-line flex items-center justify-between gap-2">
                        <StarRating stars={item.score.estrelas} size="sm" />
                        <ScoreBadge score={item.score.score_final} size="sm" />
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>

            {/* Side-by-side Charts: Overlaid Radar + Grouped Pillar Bars */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
              <section className="bg-white rounded-lg border border-caderno-line shadow-card p-4 sm:p-5">
                <h2 className="font-display font-bold text-caderno-shell text-base">
                  Radar Sobreposto (5 Pilares)
                </h2>
                <p className="text-xs text-caderno-ink-muted mt-0.5 mb-3">
                  Comparação direta contra a linha tracejada da média UFRN.
                </p>
                <div className="h-72 sm:h-80 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <RadarChart
                      data={radarData}
                      cx="50%"
                      cy="50%"
                      outerRadius="58%"
                      margin={{ top: 8, right: 24, bottom: 8, left: 24 }}
                    >
                      <PolarGrid stroke="#D5DBD4" />
                      <PolarAngleAxis
                        dataKey="pilar"
                        tick={{ fill: '#141C1A', fontSize: 11, fontWeight: 600 }}
                      />
                      <PolarRadiusAxis
                        domain={[0, 100]}
                        tick={{ fontSize: 10, fill: '#5A6964' }}
                      />
                      {data.docentes.map((item, idx) => (
                        <Radar
                          key={item.docente.siape}
                          name={item.docente.nome.split(' ').slice(0, 2).join(' ')}
                          dataKey={item.docente.siape}
                          stroke={COMPARE_COLORS[idx % COMPARE_COLORS.length]}
                          fill={COMPARE_COLORS[idx % COMPARE_COLORS.length]}
                          fillOpacity={0.16}
                          strokeWidth={2.2}
                        />
                      ))}
                      <Radar
                        name="Média UFRN"
                        dataKey="Média UFRN"
                        stroke="#B8760A"
                        fill="none"
                        strokeWidth={2}
                        strokeDasharray="4 4"
                      />
                      <Legend wrapperStyle={{ fontSize: 11, color: '#3E4C47' }} />
                      <Tooltip
                        formatter={(v: number) => `${formatNumber(v, 1)} pts`}
                        contentStyle={{
                          backgroundColor: '#FFFFFF',
                          borderRadius: 8,
                          borderColor: '#D5DBD4',
                          fontSize: 12,
                          color: '#141C1A',
                        }}
                      />
                    </RadarChart>
                  </ResponsiveContainer>
                </div>
              </section>

              <section className="bg-white rounded-lg border border-caderno-line shadow-card p-4 sm:p-5">
                <h2 className="font-display font-bold text-caderno-shell text-base">
                  Barras Agrupadas por Pilar
                </h2>
                <p className="text-xs text-caderno-ink-muted mt-0.5 mb-3">
                  Notas normalizadas (0–100) em cada dimensão do ranking.
                </p>
                <div className="h-72 sm:h-80 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={radarData} margin={{ top: 8, right: 8, bottom: 4, left: -12 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#D5DBD4" />
                      <XAxis
                        dataKey="pilar"
                        interval={0}
                        tick={{ fontSize: 10, fill: '#3E4C47' }}
                        tickFormatter={(val: string) => (val === 'Aberto & Gestão' ? 'Aberto' : val)}
                      />
                      <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: '#5A6964' }} />
                      <Tooltip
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
                      {data.docentes.map((item, idx) => (
                        <Bar
                          key={item.docente.siape}
                          name={item.docente.nome.split(' ').slice(0, 2).join(' ')}
                          dataKey={item.docente.siape}
                          fill={COMPARE_COLORS[idx % COMPARE_COLORS.length]}
                          radius={[3, 3, 0, 0]}
                        />
                      ))}
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </section>
            </div>

            {/* Comparative Indicator Matrix */}
            <section className="bg-white rounded-lg border border-caderno-line shadow-card overflow-hidden">
              <div className="px-4 sm:px-5 py-3.5 border-b border-caderno-line flex flex-wrap items-center justify-between gap-2">
                <h2 className="font-display font-bold text-caderno-shell text-base">
                  Tabela Comparativa de Indicadores
                </h2>
                {data.docentes.length >= 2 && (
                  <span className="text-[11px] text-caderno-ink-muted">
                    Melhor desempenho na linha destacado em verde suave
                  </span>
                )}
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs min-w-[600px]">
                  <thead className="bg-caderno-linen text-caderno-ink-secondary text-[11px] uppercase font-semibold tracking-wider border-b border-caderno-line">
                    <tr>
                      <th className="px-4 py-2.5 min-w-[190px]">Indicador</th>
                      {data.docentes.map((item, idx) => (
                        <th key={item.docente.siape} className="px-4 py-2.5 min-w-[160px]">
                          <div className="flex items-center gap-2">
                            <span
                              className="w-2.5 h-2.5 rounded-[2px] shrink-0"
                              style={{ backgroundColor: COMPARE_COLORS[idx % COMPARE_COLORS.length] }}
                            />
                            <span className="truncate">{item.docente.nome}</span>
                          </div>
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-caderno-line">
                    {INDICATOR_ROWS.map((row) => {
                      const values = row.metricValue
                        ? data.docentes.map((item) => row.metricValue!(item))
                        : [];
                      const valid = values.filter(
                        (v): v is number => v !== null && v !== undefined && !Number.isNaN(v)
                      );
                      const hasLeadership =
                        data.docentes.length >= 2 &&
                        valid.length >= 2 &&
                        new Set(valid).size > 1;
                      const bestVal = hasLeadership
                        ? row.preferLower
                          ? Math.min(...valid)
                          : Math.max(...valid)
                        : null;

                      return (
                        <tr key={row.label} className="hover:bg-caderno-linen-hover">
                          <td className="px-4 py-2.5 font-semibold text-caderno-shell">
                            {row.label}
                          </td>
                          {data.docentes.map((item, idx) => {
                            const val = values[idx];
                            const isLeader =
                              hasLeadership &&
                              bestVal !== null &&
                              val !== null &&
                              val !== undefined &&
                              val === bestVal;

                            return (
                              <td
                                key={item.docente.siape}
                                className={`px-4 py-2.5 tabular-nums ${
                                  row.isText ? 'font-sans' : 'font-mono'
                                } ${
                                  isLeader
                                    ? 'font-bold text-[#1F5937] bg-[#EAF4EE]/60'
                                    : 'text-caderno-ink-secondary'
                                }`}
                              >
                                {row.render(item)}
                              </td>
                            );
                          })}
                        </tr>
                      );
                    })}
                    <tr>
                      <td className="px-4 py-3 font-semibold text-caderno-shell align-top">
                        Selos de Mérito
                      </td>
                      {data.docentes.map((item) => (
                        <td key={item.docente.siape} className="px-4 py-3 align-top">
                          <div className="flex flex-wrap gap-1">
                            {item.selos.length > 0 ? (
                              item.selos.map((s) => (
                                <SeloBadge key={s.selo_codigo} selo={s} size="xs" />
                              ))
                            ) : (
                              <span className="text-caderno-ink-muted">—</span>
                            )}
                          </div>
                        </td>
                      ))}
                    </tr>
                  </tbody>
                </table>
              </div>
            </section>
          </>
        )}
      </div>
    </div>
  );
}
