import { useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  Award,
  BookOpen,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronUp,
  ExternalLink,
  FileText,
  FlaskConical,
  GitCompareArrows,
  Globe2,
  GraduationCap,
  Info,
  Plus,
  ShieldCheck,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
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
import type { DocenteProfileResponse } from '../types/api';
import { PILLARS, formatInt, formatNumber } from '../constants/ufrn';
import { useCompare } from '../context/CompareContext';
import { DocenteAvatar } from '../components/DocenteAvatar';
import { ScoreBadge } from '../components/ScoreBadge';
import { SeloBadge, SourceChip } from '../components/SeloBadge';
import { StarRating } from '../components/StarRating';
import { ErrorBanner, LoadingCardGrid } from '../components/StateFeedback';

type TabKey = 'avaliacao' | 'ensino' | 'pesquisa' | 'extensao' | 'transparencia';

export function DocenteProfilePage() {
  const { siape = '' } = useParams<{ siape: string }>();
  const { toggle, has, isFull } = useCompare();

  const [data, setData] = useState<DocenteProfileResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<TabKey>('avaliacao');
  const [bioExpanded, setBioExpanded] = useState(false);
  const [reloadTick, setReloadTick] = useState(0);

  useEffect(() => {
    setBioExpanded(false);
  }, [siape]);

  useEffect(() => {
    if (!siape) return;
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    api
      .getDocenteProfile(siape, controller.signal)
      .then((res) => {
        setData(res);
        setLoading(false);
      })
      .catch((err) => {
        if (err.name === 'AbortError') return;
        setError(err.message || 'Erro ao carregar perfil do docente.');
        setLoading(false);
      });
    return () => controller.abort();
  }, [siape, reloadTick]);

  const radarData = useMemo(() => {
    if (!data) return [];
    const { docente, departamento, ufrn } = data.radar;
    return [
      {
        pilar: 'Avaliação',
        Docente: docente.avaliacao ?? 0,
        Departamento: departamento?.avaliacao ?? 0,
        UFRN: ufrn.avaliacao ?? 0,
      },
      {
        pilar: 'Ensino',
        Docente: docente.ensino,
        Departamento: departamento?.ensino ?? 0,
        UFRN: ufrn.ensino,
      },
      {
        pilar: 'Pesquisa',
        Docente: docente.pesquisa,
        Departamento: departamento?.pesquisa ?? 0,
        UFRN: ufrn.pesquisa,
      },
      {
        pilar: 'Extensão',
        Docente: docente.extensao,
        Departamento: departamento?.extensao ?? 0,
        UFRN: ufrn.extensao,
      },
      {
        pilar: 'Aberto & Gestão',
        Docente: docente.aberto,
        Departamento: departamento?.aberto ?? 0,
        UFRN: ufrn.aberto,
      },
    ];
  }, [data]);

  const avalChartData = useMemo(() => {
    if (!data) return [];
    return [...data.avaliacao_semestral]
      .sort((a, b) => a.ano * 10 + a.periodo - (b.ano * 10 + b.periodo))
      .map((item) => ({
        semestre: item.semestre || `${item.ano}.${item.periodo}`,
        Bruta: item.nota_composta_bruta,
        Bayesiana: item.nota_composta_bayesiana,
        Postura: item.postura_media_pond,
        Atuação: item.atuacao_media_pond,
        discentes: item.qtd_discentes,
      }));
  }, [data]);

  const prodChartData = useMemo(() => {
    if (!data) return [];
    return [...data.producao_anual]
      .sort((a, b) => a.ano - b.ano)
      .map((item) => ({
        ano: String(item.ano),
        'Biblio (Lattes)': item.lattes_biblio,
        'OpenAlex Obras': item.obras_openalex,
        'Técnica/Patentes': item.lattes_tecnica + item.lattes_patentes,
        Cultural: item.lattes_cultural,
        'Bolsistas IC': item.bolsistas_ic,
        Extensão: item.acoes_extensao,
      }));
  }, [data]);

  if (loading) {
    return (
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
        <LoadingCardGrid count={4} />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6 space-y-4">
        <Link
          to="/"
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-white border border-caderno-line text-xs font-semibold text-caderno-shell hover:bg-caderno-linen transition-colors"
        >
          <ChevronLeft className="w-4 h-4" />
          Voltar ao Ranking Geral
        </Link>
        <ErrorBanner
          message={error || 'Docente não encontrado.'}
          onRetry={() => setReloadTick((t) => t + 1)}
        />
      </div>
    );
  }

  const { docente, score, selos, links_publicos, turmas, atividades_destaque } = data;
  const isSelected = has(docente.siape);
  const longBio = Boolean(docente.resumo_cv && docente.resumo_cv.length > 260);

  const pillarBreakdown = [
    {
      ...PILLARS[0],
      scoreVal: score.score_avaliacao,
      contrib: score.contrib_avaliacao,
    },
    {
      ...PILLARS[1],
      scoreVal: score.score_ensino,
      contrib: score.contrib_ensino,
    },
    {
      ...PILLARS[2],
      scoreVal: score.score_pesquisa,
      contrib: score.contrib_pesquisa,
    },
    {
      ...PILLARS[3],
      scoreVal: score.score_extensao,
      contrib: score.contrib_extensao,
    },
    {
      ...PILLARS[4],
      scoreVal: score.score_aberto,
      contrib: score.contrib_aberto,
    },
  ];

  const pesquisaHighlights = atividades_destaque.filter((a) => a.pilar === 'PESQUISA');
  const extensaoGestaoHighlights = atividades_destaque.filter(
    (a) => a.pilar === 'EXTENSAO' || a.pilar === 'GESTAO' || a.pilar === 'ENSINO'
  );

  return (
    <div className="bg-caderno-chalk">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-4 pb-8 space-y-5">
        {/* Top Utility Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link
            to={docente.is_eaj ? '/?apenas_eaj=true' : '/'}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-white hover:bg-caderno-linen text-caderno-ink-secondary hover:text-caderno-shell border border-caderno-line text-xs font-semibold transition-colors"
          >
            <ChevronLeft className="w-3.5 h-3.5" />
            Voltar ao Ranking {docente.is_eaj ? 'EAJ-UFRN' : 'Geral'}
          </Link>

          <button
            type="button"
            disabled={!isSelected && isFull}
            onClick={() =>
              toggle({
                siape: docente.siape,
                nome: docente.nome,
                lotacao: docente.lotacao_nome,
                score_final: score.score_final,
                estrelas: score.estrelas,
              })
            }
            title={
              isSelected
                ? 'Remover docente da lista de comparação'
                : isFull
                  ? 'Máximo de 4 docentes na comparação'
                  : 'Adicionar docente à comparação'
            }
            className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-md text-xs font-semibold border transition-colors ${
              isSelected
                ? 'bg-caderno-cobalt text-white border-caderno-cobalt'
                : isFull
                  ? 'bg-caderno-linen text-caderno-ink-muted border-caderno-line cursor-not-allowed opacity-70'
                  : 'bg-white hover:bg-caderno-linen text-caderno-shell border-caderno-line-strong'
            }`}
          >
            {isSelected ? (
              <>
                <Check className="w-3.5 h-3.5 shrink-0" />
                <span>Na lista de comparação</span>
              </>
            ) : (
              <>
                <Plus className="w-3.5 h-3.5 shrink-0" />
                <GitCompareArrows className="w-3.5 h-3.5 shrink-0" />
                <span>Comparar docente</span>
              </>
            )}
          </button>
        </div>

        {/* Academic Dossier Header Card */}
        <section
          aria-label="Ficha do docente"
          className="bg-white rounded-lg border border-caderno-line shadow-card p-4 sm:p-5"
        >
          <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-5">
            {/* Left: Identity, Sources, Seals & Public Links */}
            <div className="flex-1 min-w-0">
              <div className="flex flex-col sm:flex-row sm:items-start gap-4">
                <DocenteAvatar
                  siape={docente.siape}
                  nome={docente.nome}
                  size="lg"
                  variant="light"
                />
                <div className="flex-1 min-w-0">
                  <h1 className="font-display font-bold text-2xl sm:text-[28px] leading-tight text-caderno-shell tracking-tight break-words">
                    {docente.nome}
                  </h1>

                  <div className="flex flex-wrap items-center gap-1.5 mt-2">
                    <span className="px-2 py-0.5 rounded bg-caderno-linen text-caderno-shell text-[11px] font-mono font-semibold border border-caderno-line">
                      SIAPE {docente.siape}
                    </span>
                    {docente.is_eaj && <SourceChip type="eaj" />}
                    {docente.has_lattes && <SourceChip type="lattes" />}
                    {docente.has_openalex && <SourceChip type="openalex" />}
                    {docente.orcid && <SourceChip type="orcid" />}
                    {docente.in_dgp && <SourceChip type="dgp" />}
                    {!docente.is_elegivel_ranking && (
                      <span className="px-2 py-0.5 rounded text-[11px] font-semibold bg-caderno-ochre-soft text-caderno-ochre-text border border-caderno-ochre-border">
                        Não elegível ({docente.elegibilidade_motivo})
                      </span>
                    )}
                  </div>

                  <p className="text-sm text-caderno-ink-secondary mt-2.5 leading-snug break-words">
                    <span className="font-semibold text-caderno-ink">
                      {docente.lotacao_nome || 'Unidade não informada'}
                    </span>
                    {docente.centro_nome && (
                      <span>
                        {' '}
                        · {docente.centro_sigla ? `${docente.centro_sigla} — ` : ''}
                        {docente.centro_nome}
                      </span>
                    )}
                  </p>

                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-caderno-ink-muted mt-1.5">
                    {docente.formacao && (
                      <span>
                        Formação: <strong className="font-semibold text-caderno-ink-secondary">{docente.formacao}</strong>
                      </span>
                    )}
                    {docente.tipo_jornada_trabalho && (
                      <span>
                        Regime: <strong className="font-semibold text-caderno-ink-secondary">{docente.tipo_jornada_trabalho}</strong>
                      </span>
                    )}
                    {docente.classe_funcional && (
                      <span>
                        Classe: <strong className="font-semibold text-caderno-ink-secondary">{docente.classe_funcional}</strong>
                      </span>
                    )}
                    {docente.admissao && (
                      <span>
                        Admissão: <strong className="font-mono font-semibold text-caderno-ink-secondary">{docente.admissao}</strong>
                      </span>
                    )}
                  </div>
                </div>
              </div>

              {/* Selos de Mérito */}
              {selos.length > 0 && (
                <div className="flex flex-wrap gap-1.5 mt-4 pt-3.5 border-t border-caderno-line">
                  {selos.map((s) => (
                    <SeloBadge key={s.selo_codigo} selo={s} size="sm" />
                  ))}
                </div>
              )}

              {/* Verified Public Links */}
              {links_publicos.length > 0 && (
                <div className="flex flex-wrap gap-2 mt-3">
                  {links_publicos.map((link) => (
                    <a
                      key={`${link.tipo}-${link.url}`}
                      href={link.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-caderno-chalk hover:bg-caderno-linen text-caderno-ink-secondary hover:text-caderno-cobalt-hover text-xs font-medium border border-caderno-line hover:border-caderno-cobalt-border transition-colors"
                    >
                      <span>{link.label}</span>
                      <ExternalLink className="w-3 h-3 shrink-0" />
                    </a>
                  ))}
                </div>
              )}
            </div>

            {/* Right: Tabular Official Score Card */}
            <aside
              aria-label="Resumo do Score Oficial"
              className="bg-caderno-chalk rounded-lg p-4 border border-caderno-line w-full lg:w-[336px] shrink-0"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <span className="block text-[11px] font-semibold uppercase tracking-wider text-caderno-ink-muted">
                    Score Oficial
                  </span>
                  <code className="block font-mono text-[11px] font-medium text-caderno-shell mt-0.5 truncate">
                    {score.versao_id}
                  </code>
                </div>
                <div className="shrink-0">
                  <ScoreBadge score={score.score_final} size="lg" />
                </div>
              </div>

              <div className="mt-2.5 flex flex-wrap items-center">
                <StarRating stars={score.estrelas} size="md" showLabel />
              </div>

              {/* 3 Rank Blocks Separated by #D5DBD4 Hairlines */}
              <div className="grid grid-cols-3 gap-px bg-caderno-line border border-caderno-line rounded-md overflow-hidden mt-3.5 text-center">
                <div className="bg-white px-2 py-2">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-caderno-ink-muted">
                    Geral UFRN
                  </div>
                  <div className="font-mono font-semibold text-base text-caderno-shell tabular-nums mt-0.5">
                    {score.rank_geral ? `#${score.rank_geral}` : '—'}
                  </div>
                </div>
                <div className="bg-white px-2 py-2">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-caderno-ink-muted">
                    No Centro
                  </div>
                  <div className="font-mono font-semibold text-base text-caderno-ink tabular-nums mt-0.5">
                    {score.rank_centro ? `#${score.rank_centro}` : '—'}
                  </div>
                </div>
                <div className="bg-white px-2 py-2">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-caderno-ink-muted">
                    No Depto
                  </div>
                  <div className="font-mono font-semibold text-base text-caderno-cobalt-hover tabular-nums mt-0.5">
                    {score.rank_departamento ? `#${score.rank_departamento}` : '—'}
                  </div>
                </div>
              </div>

              <div className="mt-3 flex items-center justify-between text-xs text-caderno-ink-muted tabular-nums">
                <span>
                  Percentil:{' '}
                  <strong className="font-mono text-caderno-shell">
                    {score.percentil_geral !== null
                      ? `Top ${formatNumber(100 - score.percentil_geral, 1)}%`
                      : '—'}
                  </strong>
                </span>
                <span>
                  Cobertura:{' '}
                  <strong className="font-mono text-caderno-shell">
                    {formatNumber(score.cobertura_dados_pct, 0)}%
                  </strong>
                </span>
              </div>
            </aside>
          </div>
        </section>

        {/* Biographical Summary (Novo Lattes / CNPq) */}
        {docente.resumo_cv && (
          <section
            aria-label="Resumo Biográfico"
            className="bg-white rounded-lg border border-caderno-line shadow-card p-4 sm:p-5"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
              <div className="flex items-center gap-2">
                <FileText className="w-4 h-4 text-[#1F5937] shrink-0" />
                <h2 className="font-display font-bold text-sm text-caderno-shell">
                  Resumo Biográfico (Novo Lattes / CNPq)
                </h2>
              </div>
              {docente.lattes_data_atualizacao && (
                <span className="text-[11px] text-caderno-ink-muted font-mono">
                  Atualizado em {docente.lattes_data_atualizacao}
                </span>
              )}
            </div>
            <p
              className={`text-sm text-caderno-ink-secondary leading-relaxed max-w-[75ch] ${
                longBio && !bioExpanded ? 'line-clamp-3' : ''
              }`}
            >
              {docente.resumo_cv}
            </p>
            {longBio && (
              <button
                type="button"
                onClick={() => setBioExpanded((v) => !v)}
                aria-expanded={bioExpanded}
                className="mt-2 inline-flex items-center gap-1 text-xs font-semibold text-caderno-cobalt hover:text-caderno-cobalt-hover transition-colors"
              >
                {bioExpanded ? (
                  <>
                    <ChevronUp className="w-3.5 h-3.5" />
                    Recolher resumo
                  </>
                ) : (
                  <>
                    <ChevronDown className="w-3.5 h-3.5" />
                    Ler resumo completo
                  </>
                )}
              </button>
            )}
          </section>
        )}

        {/* Analytical Center: Radar + Transparent Score Decomposition */}
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {/* Radar Card */}
          <div className="lg:col-span-6 bg-white rounded-lg border border-caderno-line shadow-card p-4 sm:p-5">
            <div className="mb-3">
              <h2 className="font-display font-bold text-caderno-shell text-base">
                Perfil Multidimensional (Radar)
              </h2>
              <p className="text-xs text-caderno-ink-muted mt-0.5">
                Comparação dos 5 pilares (0–100) entre o docente, a média do departamento e a média
                geral da UFRN.
              </p>
            </div>
            <div className="h-72 sm:h-80 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <RadarChart data={radarData} cx="50%" cy="50%" outerRadius="72%">
                  <PolarGrid stroke="#D5DBD4" />
                  <PolarAngleAxis
                    dataKey="pilar"
                    tick={{ fill: '#141C1A', fontSize: 12, fontWeight: 600 }}
                  />
                  <PolarRadiusAxis
                    angle={90}
                    domain={[0, 100]}
                    tick={{ fill: '#5A6964', fontSize: 10 }}
                  />
                  <Radar
                    name={docente.nome.split(' ')[0]}
                    dataKey="Docente"
                    stroke="#112A26"
                    fill="#1B56B5"
                    fillOpacity={0.22}
                    strokeWidth={2.5}
                  />
                  <Radar
                    name="Média Depto"
                    dataKey="Departamento"
                    stroke="#0E7C7B"
                    fill="#0E7C7B"
                    fillOpacity={0.08}
                    strokeWidth={1.8}
                  />
                  <Radar
                    name="Média UFRN"
                    dataKey="UFRN"
                    stroke="#B8760A"
                    fill="none"
                    strokeWidth={2}
                    strokeDasharray="4 4"
                  />
                  <Legend wrapperStyle={{ fontSize: 12, color: '#3E4C47' }} />
                  <Tooltip
                    formatter={(value: number) => `${formatNumber(value, 1)} pts`}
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
          </div>

          {/* Decomposition Card */}
          <div className="lg:col-span-6 bg-white rounded-lg border border-caderno-line shadow-card p-4 sm:p-5 flex flex-col justify-between">
            <div>
              <h2 className="font-display font-bold text-caderno-shell text-base">
                Decomposição Transparente do Score
              </h2>
              <p className="text-xs text-caderno-ink-muted mt-0.5 mb-4">
                Contribuição exata de cada pilar para a nota final de{' '}
                <strong className="font-mono text-caderno-shell">
                  {formatNumber(score.score_final, 2)}
                </strong>{' '}
                pontos.
              </p>

              {/* Segmented Contribution Ribbon */}
              <div
                className="h-3.5 w-full rounded overflow-hidden flex bg-caderno-linen border border-caderno-line mb-5"
                role="img"
                aria-label={pillarBreakdown
                  .map((p) => `${p.shortLabel}: +${formatNumber(p.contrib, 2)} pts`)
                  .join('; ')}
              >
                {pillarBreakdown.map((p) => (
                  <div
                    key={p.key}
                    className="h-full border-r border-white/80 last:border-r-0"
                    style={{
                      width: `${Math.max(0, p.contrib)}%`,
                      backgroundColor: p.color,
                    }}
                    title={`${p.label}: +${formatNumber(p.contrib, 2)} pts`}
                  />
                ))}
              </div>

              <div className="space-y-3.5">
                {pillarBreakdown.map((p) => {
                  const missing = p.scoreVal === null || p.scoreVal === undefined;
                  return (
                    <div key={p.key}>
                      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 text-xs mb-1.5">
                        <div className="flex items-center gap-2 min-w-0">
                          <span
                            className="w-2.5 h-2.5 rounded-[2px] shrink-0"
                            style={{ backgroundColor: p.color }}
                          />
                          <span className="font-bold text-caderno-ink">{p.label}</span>
                          <span className="font-mono text-[11px] text-caderno-ink-muted">
                            ({p.officialWeight}%)
                          </span>
                        </div>

                        <div className="flex items-center gap-2.5 tabular-nums ml-auto">
                          <span className="text-caderno-ink-muted">
                            Nota:{' '}
                            <strong className="font-mono text-caderno-ink">
                              {missing
                                ? 'Sem dados (renormalizado)'
                                : `${formatNumber(p.scoreVal, 1)}/100`}
                            </strong>
                          </span>
                          <span
                            className={`font-mono font-semibold px-2 py-0.5 rounded border text-[11px] whitespace-nowrap ${p.bgTint} ${p.borderTint} ${p.textTint}`}
                          >
                            +{formatNumber(p.contrib, 2)} pts
                          </span>
                        </div>
                      </div>

                      <div className="h-2 w-full rounded-sm bg-caderno-linen border border-caderno-line/70 overflow-hidden">
                        <div
                          className="h-full transition-[width] duration-300 ease-out"
                          style={{
                            width: `${missing ? 0 : Math.min(100, Math.max(2, p.scoreVal ?? 0))}%`,
                            backgroundColor: p.color,
                          }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="mt-5 pt-3.5 border-t border-caderno-line flex flex-wrap items-center justify-between gap-2 text-xs text-caderno-ink-muted">
              <span>
                Pilares ≥ 60 pts:{' '}
                <strong className="font-mono text-caderno-shell">{score.pilares_acima_60}/5</strong>
              </span>
              <span>
                Anos ativos na janela:{' '}
                <strong className="font-mono text-caderno-shell">
                  {formatNumber(score.anos_ativos_janela, 1)} anos
                </strong>
              </span>
            </div>
          </div>
        </section>

        {/* Detailed Pillar Tabs */}
        <section className="bg-white rounded-lg border border-caderno-line shadow-card overflow-hidden">
          <div
            role="tablist"
            aria-label="Detalhamento por pilar"
            className="border-b border-caderno-line px-3 sm:px-4 py-2 flex items-center gap-1.5 overflow-x-auto bg-caderno-linen"
          >
            {(
              [
                { key: 'avaliacao', label: 'Avaliação Discente', icon: Award },
                { key: 'ensino', label: `Ensino & Turmas (${turmas.length})`, icon: GraduationCap },
                { key: 'pesquisa', label: 'Pesquisa & Produção', icon: FlaskConical },
                { key: 'extensao', label: 'Extensão & Gestão', icon: Globe2 },
                { key: 'transparencia', label: 'Transparência & Fontes', icon: ShieldCheck },
              ] as const
            ).map(({ key, label, icon: Icon }) => {
              const isActive = activeTab === key;
              return (
                <button
                  key={key}
                  type="button"
                  role="tab"
                  aria-selected={isActive}
                  onClick={() => setActiveTab(key)}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-md border transition-colors whitespace-nowrap shrink-0 ${
                    isActive
                      ? 'bg-white text-caderno-shell border-caderno-shell shadow-card'
                      : 'bg-transparent text-caderno-ink-secondary border-transparent hover:bg-white/70 hover:text-caderno-shell'
                  }`}
                >
                  <Icon className={`w-3.5 h-3.5 shrink-0 ${isActive ? 'text-caderno-cobalt' : ''}`} />
                  <span>{label}</span>
                </button>
              );
            })}
          </div>

          <div className="p-4 sm:p-5">
            {/* TAB 1: AVALIAÇÃO DISCENTE */}
            {activeTab === 'avaliacao' && (
              <div className="space-y-5">
                <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5">
                  <KpiMini
                    label="Nota Bayesiana (m=30)"
                    value={
                      score.aval_media_bayesiana !== null
                        ? `${formatNumber(score.aval_media_bayesiana, 2)}/10`
                        : '—'
                    }
                    highlight
                  />
                  <KpiMini
                    label="Média Bruta"
                    value={
                      score.aval_media_bruta !== null
                        ? `${formatNumber(score.aval_media_bruta, 2)}/10`
                        : '—'
                    }
                  />
                  <KpiMini
                    label="Postura Prof."
                    value={score.aval_postura_media !== null ? formatNumber(score.aval_postura_media, 2) : '—'}
                  />
                  <KpiMini
                    label="Atuação Prof."
                    value={score.aval_atuacao_media !== null ? formatNumber(score.aval_atuacao_media, 2) : '—'}
                  />
                  <KpiMini
                    label="Desvio Padrão Médio"
                    value={score.aval_dp_medio !== null ? formatNumber(score.aval_dp_medio, 2) : '—'}
                  />
                  <KpiMini
                    label="Amostra Avaliada"
                    value={`${formatInt(score.aval_qtd_discentes)} resp.`}
                    sub={`${formatInt(score.aval_qtd_turmas)} turmas`}
                  />
                </div>

                {avalChartData.length > 0 ? (
                  <div>
                    <h3 className="font-display font-bold text-sm text-caderno-shell mb-3">
                      Evolução Semestral da Avaliação Discente
                    </h3>
                    <div className="h-64 sm:h-72 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={avalChartData} margin={{ top: 10, right: 16, left: 0, bottom: 5 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#D5DBD4" />
                          <XAxis dataKey="semestre" tick={{ fontSize: 11, fill: '#3E4C47' }} />
                          <YAxis domain={[0, 10]} tick={{ fontSize: 11, fill: '#3E4C47' }} />
                          <Tooltip
                            formatter={(val: number) => `${formatNumber(val, 2)} / 10`}
                            contentStyle={{
                              backgroundColor: '#FFFFFF',
                              borderRadius: 8,
                              borderColor: '#D5DBD4',
                              fontSize: 12,
                              color: '#141C1A',
                            }}
                          />
                          <Legend wrapperStyle={{ fontSize: 12, color: '#3E4C47' }} />
                          <Line
                            type="monotone"
                            dataKey="Bayesiana"
                            stroke="#112A26"
                            strokeWidth={2.5}
                            dot={{ r: 4 }}
                          />
                          <Line
                            type="monotone"
                            dataKey="Bruta"
                            stroke="#1B56B5"
                            strokeWidth={2}
                            strokeDasharray="4 4"
                            dot={{ r: 3 }}
                          />
                          <Line
                            type="monotone"
                            dataKey="Atuação"
                            stroke="#2E7D4F"
                            strokeWidth={1.8}
                            dot={{ r: 2.5 }}
                          />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                ) : (
                  <p className="text-sm text-caderno-ink-muted">
                    Sem histórico semestral de avaliação discente na janela 2022–2025. Quando
                    ausente, o peso deste pilar é renormalizado proporcionalmente nos demais pilares
                    sem punição.
                  </p>
                )}
              </div>
            )}

            {/* TAB 2: ENSINO & TURMAS */}
            {activeTab === 'ensino' && (
              <div className="space-y-5">
                <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5">
                  <KpiMini label="CH Total (2022–25)" value={`${formatInt(score.ens_ch_total)}h`} highlight />
                  <KpiMini label="CH Anual Ajustada" value={`${formatInt(score.ens_ch_anual_ajustada)}h/ano`} />
                  <KpiMini label="Turmas Ministradas" value={formatInt(score.ens_qtd_turmas)} />
                  <KpiMini label="Discentes Rateados" value={formatInt(score.ens_discentes_rateados)} />
                  <KpiMini
                    label="Orientações"
                    value={formatInt(score.ens_orientacoes_total)}
                    sub={`Grad: ${score.ens_orientacoes_grad} · Pós: ${score.ens_orientacoes_pos}`}
                  />
                  <KpiMini
                    label="Projetos de Ensino"
                    value={formatInt(score.ens_projetos_ensino)}
                    sub={score.ens_multinivel ? 'Atuação Multinível' : 'Nível Único'}
                  />
                </div>

                {turmas.length > 0 ? (
                  <div className="overflow-x-auto border border-caderno-line rounded-lg">
                    <table className="w-full text-left text-xs min-w-[640px]">
                      <thead className="bg-caderno-linen text-caderno-ink-secondary uppercase text-[10px] font-semibold tracking-wider border-b border-caderno-line">
                        <tr>
                          <th className="px-3.5 py-2.5">Período</th>
                          <th className="px-3.5 py-2.5">Componente Curricular</th>
                          <th className="px-3.5 py-2.5">Nível</th>
                          <th className="px-3.5 py-2.5 text-right">CH</th>
                          <th className="px-3.5 py-2.5 text-right">Matric.</th>
                          <th className="px-3.5 py-2.5 text-right">Aval. Atuação</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-caderno-line">
                        {turmas.slice(0, 40).map((t) => (
                          <tr key={`${t.id_turma}-${t.ano}-${t.periodo}`} className="hover:bg-caderno-linen-hover">
                            <td className="px-3.5 py-2 font-mono font-semibold text-caderno-shell whitespace-nowrap">
                              {t.ano}.{t.periodo}
                            </td>
                            <td className="px-3.5 py-2">
                              {t.componente_codigo ? (
                                <Link
                                  to={`/componentes?codigo=${encodeURIComponent(t.componente_codigo)}`}
                                  className="font-semibold text-caderno-cobalt hover:text-caderno-cobalt-hover hover:underline"
                                >
                                  {t.componente_codigo} — {t.componente_nome}
                                </Link>
                              ) : (
                                <span className="text-caderno-ink-secondary">{t.componente_nome || 'Turma'}</span>
                              )}
                              {t.is_codocencia && (
                                <span className="ml-2 px-1.5 py-0.5 text-[10px] font-semibold rounded bg-caderno-cobalt-soft text-caderno-cobalt-hover border border-caderno-cobalt-border whitespace-nowrap">
                                  Codocência
                                </span>
                              )}
                            </td>
                            <td className="px-3.5 py-2 text-caderno-ink-muted whitespace-nowrap">
                              {t.nivel_ensino || '—'}
                            </td>
                            <td className="px-3.5 py-2 text-right font-mono tabular-nums text-caderno-ink-secondary">
                              {formatInt(t.ch_dedicada_periodo)}h
                            </td>
                            <td className="px-3.5 py-2 text-right font-mono tabular-nums text-caderno-ink-secondary">
                              {formatInt(t.qtd_matriculados_turma)}
                            </td>
                            <td className="px-3.5 py-2 text-right font-mono tabular-nums font-semibold text-caderno-shell">
                              {t.aval_atuacao_media !== null ? formatNumber(t.aval_atuacao_media, 2) : '—'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="text-sm text-caderno-ink-muted">
                    Nenhuma turma consolidada na janela 2022–2025.
                  </p>
                )}
              </div>
            )}

            {/* TAB 3: PESQUISA & PRODUÇÃO */}
            {activeTab === 'pesquisa' && (
              <div className="space-y-5">
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-caderno-ink-muted mb-2.5">
                    Indicadores Institucionais UFRN (SIGAA)
                  </h3>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                    <KpiMini
                      label="Projetos Coordenados"
                      value={formatInt(score.pesq_projetos_coord)}
                      sub={`${score.pesq_projetos_part} participações`}
                      highlight
                    />
                    <KpiMini label="Bolsistas de IC" value={formatInt(score.pesq_bolsistas_ic)} />
                    <KpiMini
                      label="Grupos Liderados"
                      value={formatInt(score.pesq_grupos_liderados)}
                      sub={`${score.pesq_grupos_consolidados} consolidados`}
                    />
                    <KpiMini
                      label="OpenAlex (2022–25)"
                      value={`${formatInt(score.pesq_obras_openalex)} obras`}
                      sub={`${formatInt(score.pesq_citacoes_openalex)} citações · ${formatNumber(score.pesq_pct_open_access, 0)}% OA`}
                    />
                  </div>
                </div>

                <div>
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-2.5">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-[#1F5937]">
                      Produção Estruturada — Novo Lattes (CNPq) &amp; Impacto
                    </h3>
                    <span className="text-[11px] font-mono text-caderno-ink-muted">
                      Fonte: {docente.fonte_producao}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2.5">
                    <KpiMini
                      label="Artigos Periódicos"
                      value={formatInt(score.lattes_artigos_periodicos)}
                      sub={`${score.lattes_artigos_jcr} com JCR`}
                    />
                    <KpiMini label="Livros & Capítulos" value={formatInt(score.lattes_livros_capitulos)} />
                    <KpiMini
                      label="Técnica & Patentes"
                      value={formatInt(score.lattes_prod_tecnica + score.lattes_patentes)}
                      sub={`${score.lattes_patentes} patentes`}
                    />
                    <KpiMini label="Produção Cultural" value={formatInt(score.lattes_prod_cultural)} />
                    <KpiMini
                      label="h-index / Scholar"
                      value={`Scopus ${score.lattes_h_scopus} · WoS ${score.lattes_h_wos}`}
                      sub={
                        score.lattes_citacoes_scholar > 0
                          ? `Scholar: ${formatInt(score.lattes_citacoes_scholar)} cit.`
                          : `${score.lattes_orientacoes_pos} orient. pós`
                      }
                    />
                  </div>
                </div>

                {prodChartData.length > 0 && (
                  <div>
                    <h3 className="font-display font-bold text-sm text-caderno-shell mb-3">
                      Série Anual de Produção &amp; Formação (2022–2025)
                    </h3>
                    <div className="h-64 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={prodChartData}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#D5DBD4" />
                          <XAxis dataKey="ano" tick={{ fontSize: 12, fill: '#3E4C47' }} />
                          <YAxis tick={{ fontSize: 11, fill: '#3E4C47' }} />
                          <Tooltip
                            contentStyle={{
                              backgroundColor: '#FFFFFF',
                              borderRadius: 8,
                              borderColor: '#D5DBD4',
                              fontSize: 12,
                              color: '#141C1A',
                            }}
                          />
                          <Legend wrapperStyle={{ fontSize: 12, color: '#3E4C47' }} />
                          <Bar dataKey="Biblio (Lattes)" fill="#5B4BB7" radius={[3, 3, 0, 0]} />
                          <Bar dataKey="OpenAlex Obras" fill="#1B56B5" radius={[3, 3, 0, 0]} />
                          <Bar dataKey="Técnica/Patentes" fill="#0E7C7B" radius={[3, 3, 0, 0]} />
                          <Bar dataKey="Bolsistas IC" fill="#B8760A" radius={[3, 3, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                )}

                {pesquisaHighlights.length > 0 && (
                  <div>
                    <h3 className="font-display font-bold text-sm text-caderno-shell mb-3">
                      Evidências &amp; Grupos de Pesquisa Registrados
                    </h3>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      {pesquisaHighlights.map((ev) => (
                        <EvidenceCard key={ev.id_evidencia} item={ev} />
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* TAB 4: EXTENSÃO & GESTÃO */}
            {activeTab === 'extensao' && (
              <div className="space-y-5">
                <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5">
                  <KpiMini label="Ações de Extensão" value={formatInt(score.ext_acoes_total)} highlight />
                  <KpiMini label="Ações Ponderadas" value={formatNumber(score.ext_acoes_ponderadas, 1)} />
                  <KpiMini label="Público Externo" value={formatInt(score.ext_publico_externo)} />
                  <KpiMini label="Bolsistas Extensão" value={formatInt(score.ext_discentes_bolsas)} />
                  <KpiMini label="Produtos Extensão" value={formatInt(score.ext_produtos_total)} />
                  <KpiMini
                    label="Gestão Institucional"
                    value={`${formatNumber(score.gestao_meses_funcao, 0)} meses`}
                    sub={`${score.gestao_qtd_funcoes} função(ões)`}
                  />
                </div>

                {extensaoGestaoHighlights.length > 0 ? (
                  <div>
                    <h3 className="font-display font-bold text-sm text-caderno-shell mb-3">
                      Ações de Extensão, Ensino e Funções de Gestão
                    </h3>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      {extensaoGestaoHighlights.map((ev) => (
                        <EvidenceCard key={ev.id_evidencia} item={ev} />
                      ))}
                    </div>
                  </div>
                ) : (
                  <p className="text-sm text-caderno-ink-muted">
                    Sem evidências detalhadas de extensão ou funções de gestão listadas para este recorte.
                  </p>
                )}
              </div>
            )}

            {/* TAB 5: TRANSPARÊNCIA & FONTES */}
            {activeTab === 'transparencia' && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="rounded-lg border border-caderno-line bg-caderno-chalk p-4 space-y-2.5 text-xs">
                  <h3 className="font-display font-bold text-caderno-shell text-sm flex items-center gap-1.5">
                    <ShieldCheck className="w-4 h-4 text-caderno-cobalt shrink-0" />
                    Rastreabilidade de Identificadores
                  </h3>
                  <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-3 gap-y-2">
                    <div>
                      <dt className="text-caderno-ink-muted">SIAPE</dt>
                      <dd className="font-mono font-semibold text-caderno-ink break-all">{docente.siape}</dd>
                    </div>
                    <div>
                      <dt className="text-caderno-ink-muted">Escopo de Enriquecimento</dt>
                      <dd className="font-semibold uppercase text-caderno-shell">{docente.enrichment_scope}</dd>
                    </div>
                    <div>
                      <dt className="text-caderno-ink-muted">Fonte de Produção</dt>
                      <dd className="font-mono font-semibold text-[#1F5937] break-all">
                        {docente.fonte_producao}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-caderno-ink-muted">ID Novo Lattes (16 dígitos)</dt>
                      <dd className="font-mono text-caderno-ink break-all">
                        {docente.id_lattes || 'Não vinculado'}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-caderno-ink-muted">ORCID</dt>
                      <dd className="font-mono text-caderno-ink break-all">
                        {docente.orcid || 'Não vinculado'}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-caderno-ink-muted">OpenAlex Author ID</dt>
                      <dd className="font-mono text-caderno-ink break-all">
                        {docente.openalex_author_id || 'Não vinculado'}
                      </dd>
                    </div>
                    <div className="sm:col-span-2">
                      <dt className="text-caderno-ink-muted">Confiança de Pareamento</dt>
                      <dd className="font-mono font-semibold text-caderno-ink">
                        {docente.external_match_confidence !== null
                          ? `${formatNumber(docente.external_match_confidence * 100, 0)}%`
                          : '—'}
                      </dd>
                    </div>
                  </dl>
                </div>

                <div className="rounded-lg border border-caderno-line bg-caderno-chalk p-4 space-y-2.5 text-xs">
                  <h3 className="font-display font-bold text-caderno-shell text-sm flex items-center gap-1.5">
                    <Info className="w-4 h-4 text-caderno-ochre shrink-0" />
                    Elegibilidade &amp; Controles Anti-Viés
                  </h3>
                  <ul className="space-y-1.5 text-caderno-ink-secondary leading-relaxed list-disc pl-4">
                    <li>
                      <strong className="text-caderno-ink">Elegibilidade:</strong>{' '}
                      {docente.is_elegivel_ranking ? 'Elegível ao ranking principal' : 'Não elegível'} (
                      <code className="font-mono text-caderno-shell">{docente.elegibilidade_motivo}</code>).
                    </li>
                    <li>
                      <strong className="text-caderno-ink">Suavização Bayesiana (m=30):</strong> evita distorções por turmas
                      pequenas na Avaliação Discente.
                    </li>
                    <li>
                      <strong className="text-caderno-ink">Normalização Híbrida (60% Global + 40% Intra-Centro):</strong> reduz
                      vieses entre áreas acadêmicas distintas.
                    </li>
                    <li>
                      <strong className="text-caderno-ink">Proteção de Cobertura:</strong> docentes sem avaliação discente têm o
                      peso renormalizado nos demais pilares; docentes sem Lattes mantêm cobertura
                      via SIGAA e OpenAlex.
                    </li>
                  </ul>
                  <div className="pt-1.5">
                    <Link
                      to="/metodologia"
                      className="inline-flex items-center gap-1.5 font-semibold text-caderno-cobalt hover:text-caderno-cobalt-hover underline underline-offset-4"
                    >
                      <BookOpen className="w-3.5 h-3.5" />
                      Ler metodologia completa
                    </Link>
                  </div>
                </div>
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}

function KpiMini({
  label,
  value,
  sub,
  highlight = false,
}: {
  label: string;
  value: string;
  sub?: string;
  highlight?: boolean;
}) {
  return (
    <div
      className={`rounded-md border p-3 min-w-0 ${
        highlight
          ? 'bg-caderno-shell text-white border-caderno-shell'
          : 'bg-caderno-chalk text-caderno-ink border-caderno-line'
      }`}
    >
      <div
        className={`text-[10px] font-semibold uppercase tracking-wider leading-snug ${
          highlight ? 'text-caderno-shell-muted' : 'text-caderno-ink-muted'
        }`}
      >
        {label}
      </div>
      <div className="font-mono font-semibold text-base sm:text-lg mt-1 tabular-nums leading-tight break-words">
        {value}
      </div>
      {sub && (
        <div
          className={`text-[11px] mt-1 leading-snug break-words ${
            highlight ? 'text-[#D6E3E0]' : 'text-caderno-ink-secondary'
          }`}
        >
          {sub}
        </div>
      )}
    </div>
  );
}

function EvidenceCard({
  item,
}: {
  item: {
    pilar: string;
    subtipo: string;
    titulo: string;
    ano_inicio: number | null;
    ano_fim: number | null;
    situacao: string | null;
    metrica_chave: string | null;
    url_externa: string | null;
  };
}) {
  return (
    <div className="rounded-lg border border-caderno-line bg-caderno-chalk p-3.5 flex flex-col justify-between gap-2 min-w-0">
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
          <span className="px-2 py-0.5 rounded text-[10px] font-semibold uppercase bg-white border border-caderno-line text-caderno-shell">
            {item.subtipo.replace(/_/g, ' ')}
          </span>
          {(item.ano_inicio || item.ano_fim) && (
            <span className="text-[11px] font-mono text-caderno-ink-muted tabular-nums">
              {item.ano_inicio ?? '—'}
              {item.ano_fim && item.ano_fim !== item.ano_inicio ? `–${item.ano_fim}` : ''}
            </span>
          )}
        </div>
        <h4 className="text-xs font-bold text-caderno-shell leading-snug break-words">
          {item.titulo}
        </h4>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-caderno-ink-muted">
        <span className="break-words">{item.metrica_chave || item.situacao || item.pilar}</span>
        {item.url_externa && (
          <a
            href={item.url_externa}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 text-caderno-cobalt hover:text-caderno-cobalt-hover font-semibold hover:underline shrink-0"
          >
            Link <ExternalLink className="w-3 h-3" />
          </a>
        )}
      </div>
    </div>
  );
}
