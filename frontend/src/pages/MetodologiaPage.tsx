import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  Award,
  CheckCircle2,
  Database,
  ShieldAlert,
  ShieldCheck,
  Sigma,
  Sparkles,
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
import type { MetodologiaResponse } from '../types/api';
import { OFFICIAL_WEIGHTS, PILLARS, formatInt, formatNumber } from '../constants/ufrn';
import { ProportionalWeightRibbon } from '../components/PillarMiniBars';
import { SeloBadge } from '../components/SeloBadge';
import { StarRating } from '../components/StarRating';
import { ErrorBanner, LoadingCardGrid } from '../components/StateFeedback';

const TOC_SECTIONS = [
  { id: 'formula', num: '01', label: 'Fórmula & Pesos' },
  { id: 'estrelas-selos', num: '02', label: 'Estrelas & 9 Selos' },
  { id: 'distribuicoes', num: '03', label: 'Distribuições' },
  { id: 'validacao', num: '04', label: 'Validação Estatística' },
  { id: 'banco', num: '05', label: 'Banco SQLite' },
  { id: 'etica', num: '06', label: 'Aviso Ético' },
];

export function MetodologiaPage() {
  const [data, setData] = useState<MetodologiaResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadTick, setReloadTick] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    api
      .getMetodologia(controller.signal)
      .then((res) => {
        setData(res);
        setLoading(false);
      })
      .catch((err) => {
        if (err.name === 'AbortError') return;
        setError(err.message || 'Erro ao carregar metodologia.');
        setLoading(false);
      });
    return () => controller.abort();
  }, [reloadTick]);

  const starDistData = useMemo(() => {
    if (!data) return [];
    return ['5', '4', '3', '2', '1'].map((star) => ({
      faixa: `${star}★`,
      'UFRN Geral': data.distribuicao_estrelas[star] ?? 0,
      'EAJ-UFRN': data.distribuicao_estrelas_eaj[star] ?? 0,
    }));
  }, [data]);

  const validacaoEntries = useMemo(() => {
    if (!data?.validacao_estatistica) return [];
    const v = data.validacao_estatistica;
    const rows: Array<{ label: string; value: string }> = [];
    for (const [k, val] of Object.entries(v)) {
      if (typeof val === 'number') {
        rows.push({ label: k.replace(/_/g, ' '), value: formatNumber(val, 4) });
      } else if (typeof val === 'string') {
        rows.push({ label: k.replace(/_/g, ' '), value: val });
      } else if (val && typeof val === 'object' && !Array.isArray(val)) {
        const sub = val as Record<string, unknown>;
        for (const [sk, sv] of Object.entries(sub)) {
          if (typeof sv === 'number' || typeof sv === 'string') {
            rows.push({
              label: `${k.replace(/_/g, ' ')} · ${sk.replace(/_/g, ' ')}`,
              value: typeof sv === 'number' ? formatNumber(sv, 4) : sv,
            });
          }
        }
      }
    }
    return rows.slice(0, 12);
  }, [data]);

  if (loading) {
    return (
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <LoadingCardGrid count={5} />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <ErrorBanner
          message={error || 'Não foi possível carregar os metadados metodológicos.'}
          onRetry={() => setReloadTick((t) => t + 1)}
        />
      </div>
    );
  }

  const cob = data.cobertura_banco;

  return (
    <div className="bg-caderno-chalk">
      {/* Documental Masthead */}
      <section className="bg-caderno-chalk border-b border-caderno-line">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6 sm:py-7">
          <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-4">
            <div className="min-w-0">
              <h1 className="font-display font-bold text-2xl sm:text-[28px] leading-tight text-caderno-shell tracking-tight">
                Metodologia, Fórmula &amp; Transparência de Dados
              </h1>
              <p className="text-sm sm:text-base text-caderno-ink-secondary mt-2 max-w-prose leading-relaxed">
                Documentação técnica dos pesos oficiais, normalizações, controles anti-viés, fontes
                públicas e métricas de validação estatística na janela{' '}
                <strong className="font-mono font-semibold text-caderno-ink">
                  {data.janela_inicio}–{data.janela_fim}
                </strong>{' '}
                · Versão{' '}
                <code className="font-mono text-xs px-1.5 py-0.5 rounded bg-caderno-linen border border-caderno-line text-caderno-shell font-semibold">
                  {data.versao_id}
                </code>{' '}
                (ETL em{' '}
                <code className="font-mono text-xs text-caderno-ink-secondary">
                  {data.data_execucao_etl}
                </code>
                ).
              </p>
            </div>

            <Link
              to="/"
              className="inline-flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-md bg-caderno-shell hover:bg-caderno-shell-hover text-white text-xs font-semibold transition-colors shrink-0 self-start lg:self-auto"
            >
              <span>Explorar Ranking Geral</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>

          {/* 5-Metric Tabular Coverage Strip */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-px bg-caderno-line border border-caderno-line rounded-lg overflow-hidden shadow-card mt-5">
            <CoverageMetric
              label="Docentes Ativos"
              value={formatInt(cob.total_docentes_ativos)}
              sub={`${formatInt(cob.total_elegiveis)} elegíveis ao ranking`}
            />
            <CoverageMetric
              label="Avaliação Discente"
              value={formatInt(cob.total_com_avaliacao)}
              sub={`dados.ufrn.br (${data.janela_inicio}–${data.janela_fim})`}
            />
            <CoverageMetric
              label="Escopo EAJ-UFRN"
              value={formatInt(cob.total_eaj)}
              sub={`${formatInt(cob.total_eaj_com_lattes)} com Novo Lattes`}
            />
            <CoverageMetric
              label="Novo Lattes (Total)"
              value={formatInt(cob.total_com_lattes)}
              sub={`${formatInt(cob.total_com_orcid)} ORCID verificados`}
            />
            <CoverageMetric
              label="OpenAlex Vinculado"
              value={formatInt(cob.total_com_openalex)}
              sub={`${formatInt(cob.total_eaj_com_openalex)} na EAJ`}
              className="col-span-2 sm:col-span-1"
            />
          </div>
        </div>
      </section>

      {/* Main Reading Layout with Sticky Sidebar TOC */}
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-7">
        {/* Compact Horizontal TOC for < lg */}
        <nav
          aria-label="Índice da metodologia"
          className="lg:hidden bg-white rounded-lg border border-caderno-line p-3 mb-6 shadow-card"
        >
          <div className="text-[11px] font-semibold uppercase tracking-wider text-caderno-ink-muted mb-2">
            Índice das seções
          </div>
          <div className="flex flex-wrap gap-1.5">
            {TOC_SECTIONS.map((sec) => (
              <a
                key={sec.id}
                href={`#${sec.id}`}
                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md bg-caderno-chalk hover:bg-caderno-linen border border-caderno-line text-xs font-medium text-caderno-ink-secondary hover:text-caderno-shell transition-colors"
              >
                <span className="font-mono text-[11px] text-caderno-ink-muted">{sec.num}</span>
                <span>{sec.label}</span>
              </a>
            ))}
          </div>
        </nav>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-7 items-start">
          {/* Sticky Desktop TOC */}
          <aside className="hidden lg:block lg:col-span-3 sticky top-6 space-y-4">
            <nav
              aria-label="Sumário da metodologia"
              className="bg-white rounded-lg border border-caderno-line p-4 shadow-card"
            >
              <div className="text-[11px] font-semibold uppercase tracking-wider text-caderno-ink-muted pb-2.5 border-b border-caderno-line">
                Índice do Documento
              </div>
              <ul className="mt-2.5 space-y-1">
                {TOC_SECTIONS.map((sec) => (
                  <li key={sec.id}>
                    <a
                      href={`#${sec.id}`}
                      className="flex items-center gap-2.5 px-2.5 py-2 rounded-md text-xs font-medium text-caderno-ink-secondary hover:text-caderno-shell hover:bg-caderno-linen transition-colors"
                    >
                      <span className="font-mono text-[11px] font-semibold text-caderno-ink-muted tabular-nums">
                        {sec.num}
                      </span>
                      <span>{sec.label}</span>
                    </a>
                  </li>
                ))}
              </ul>
              <div className="mt-4 pt-3.5 border-t border-caderno-line">
                <Link
                  to="/"
                  className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-md bg-caderno-cobalt-soft hover:bg-caderno-cobalt text-caderno-cobalt-hover hover:text-white border border-caderno-cobalt-border hover:border-caderno-cobalt text-xs font-semibold transition-colors"
                >
                  <span>Explorar Ranking Geral</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </div>
            </nav>
          </aside>

          {/* Reading Column */}
          <div className="lg:col-span-9 space-y-7 min-w-0">
            {/* 01 Formula & Official Weights */}
            <section
              id="formula"
              className="scroll-mt-20 lg:scroll-mt-6 bg-white rounded-lg border border-caderno-line shadow-card p-5 sm:p-6"
            >
              <div className="flex items-center gap-2.5 mb-3">
                <Sigma className="w-4 h-4 text-caderno-cobalt shrink-0" />
                <h2 className="font-display font-bold text-lg sm:text-xl text-caderno-shell">
                  <span className="font-mono text-sm font-semibold text-caderno-ink-muted mr-2">
                    01
                  </span>
                  Fórmula Matemática &amp; Pesos Oficiais (0 a 100 pontos)
                </h2>
              </div>

              <p className="text-sm text-caderno-ink-secondary leading-relaxed max-w-prose mb-4">
                Cada docente recebe notas normalizadas em cinco dimensões independentes, combinadas
                por soma ponderada. Quando a avaliação discente é nula na janela, os pesos dos
                demais pilares são renormalizados automaticamente sem penalização artificial.
              </p>

              {/* Equation Plate */}
              <div className="rounded-lg bg-caderno-shell border border-caderno-shell-active text-[#F4F7F5] p-4 sm:p-5 overflow-x-auto mb-5">
                <div className="text-[#A3BEB8] text-[11px] font-sans font-semibold uppercase tracking-wider mb-1.5">
                  Composição Linear Ponderada com Renormalização Protetiva
                </div>
                <div className="font-mono text-xs sm:text-sm font-semibold text-white whitespace-nowrap sm:whitespace-normal leading-relaxed">
                  Score_Final(i) = 0,30·S_aval(i) + 0,25·S_ens(i) + 0,25·S_pesq(i) +
                  0,15·S_ext(i) + 0,05·S_aberto(i)
                </div>
                <p className="text-[#D6E3E0] text-xs mt-2.5 leading-relaxed max-w-prose">
                  Se <code className="font-mono text-white">S_aval(i)</code> for nulo (docente sem
                  avaliações no período), o denominador é renormalizado para os 4 pilares restantes (
                  <code className="font-mono text-white">0,70</code>), preservando a equidade da
                  comparação.
                </p>
              </div>

              {/* Signature Visual: Live Proportional Ribbon with Official Weights */}
              <div className="mb-5 p-4 rounded-md border border-caderno-line bg-caderno-chalk">
                <ProportionalWeightRibbon weights={OFFICIAL_WEIGHTS} />
              </div>

              {/* 5 Pillar Cards */}
              <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-3 mb-5">
                {PILLARS.map((p) => (
                  <div
                    key={p.key}
                    className="rounded-md border border-caderno-line bg-caderno-chalk p-3.5 flex flex-col justify-between"
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2 mb-2">
                        <span
                          className="w-2.5 h-2.5 rounded-[2px] shrink-0"
                          style={{ backgroundColor: p.color }}
                        />
                        <span className="font-mono font-semibold text-sm text-caderno-shell tabular-nums">
                          {p.officialWeight}%
                        </span>
                      </div>
                      <h3 className="font-display font-bold text-sm text-caderno-shell">{p.label}</h3>
                      <p className="text-xs text-caderno-ink-secondary mt-1.5 leading-relaxed">
                        {p.description}
                      </p>
                    </div>
                  </div>
                ))}
              </div>

              {/* 3 Anti-Bias Controls */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <div className="rounded-md border border-[#BFD3F2] bg-[#EAF0FA]/60 p-4">
                  <h3 className="font-display font-bold text-sm text-caderno-shell mb-1.5">
                    Suavização Bayesiana (m = {data.shrinkage_m})
                  </h3>
                  <p className="text-xs text-caderno-ink leading-relaxed">
                    Na Avaliação Discente,{' '}
                    <code className="font-mono text-[11px] bg-white px-1 py-0.5 rounded border border-[#BFD3F2]">
                      μ_bayes = (n·μ_i + m·μ_centro) / (n + m)
                    </code>{' '}
                    evita que 1 turma pequena com 5 respostas supere injustamente um docente com 300
                    avaliações consistentes.
                  </p>
                </div>

                <div className="rounded-md border border-[#C9C3EA] bg-[#EEECF9]/60 p-4">
                  <h3 className="font-display font-bold text-sm text-caderno-shell mb-1.5">
                    Normalização Híbrida (60% Global + 40% Intra-Centro)
                  </h3>
                  <p className="text-xs text-caderno-ink leading-relaxed">
                    Indicadores de volume recebem transformação{' '}
                    <code className="font-mono text-[11px] bg-white px-1 py-0.5 rounded border border-[#C9C3EA]">
                      log(1+x)
                    </code>{' '}
                    e ranking percentílico ponderado entre toda a UFRN e o próprio Centro,
                    mitigando assimetrias entre áreas e regimes (DE / 40h / 20h).
                  </p>
                </div>

                <div className="rounded-md border border-[#B7DBC5] bg-[#EAF4EE]/60 p-4">
                  <h3 className="font-display font-bold text-sm text-caderno-shell mb-1.5">
                    Fusão Anti-Duplicação (MAX) &amp; Inclusão Interdisciplinar
                  </h3>
                  <p className="text-xs text-caderno-ink leading-relaxed">
                    Artigos utilizam{' '}
                    <code className="font-mono text-[11px] bg-white px-1 py-0.5 rounded border border-[#B7DBC5]">
                      max(Lattes, OpenAlex)
                    </code>{' '}
                    (sem dupla contagem) somados a livros, capítulos, patentes, software e produção
                    cultural — sem punir docentes sem Lattes vinculado.
                  </p>
                </div>
              </div>
            </section>

            {/* 02 Star Tiers & 9 Seals Catalog */}
            <section
              id="estrelas-selos"
              className="scroll-mt-20 lg:scroll-mt-6 grid grid-cols-1 lg:grid-cols-12 gap-6"
            >
              <div className="lg:col-span-5 bg-white rounded-lg border border-caderno-line shadow-card p-5 sm:p-6">
                <div className="flex items-center gap-2 mb-3">
                  <Award className="w-4 h-4 text-caderno-ochre shrink-0" />
                  <h2 className="font-display font-bold text-lg text-caderno-shell">
                    <span className="font-mono text-sm font-semibold text-caderno-ink-muted mr-2">
                      02
                    </span>
                    Faixas de Estrelas (1★ a 5★)
                  </h2>
                </div>
                <p className="text-xs text-caderno-ink-secondary mb-4 max-w-prose leading-relaxed">
                  Faixas absolutas de pontuação combinadas a uma cláusula de equilíbrio multidimensional
                  no nível máximo.
                </p>

                <div className="space-y-2.5">
                  {data.faixas_estrelas.map((f, idx) => {
                    const stars = Number(f.estrelas ?? 5 - idx);
                    const rotulo = String(f.rotulo ?? '');
                    const minS = Number(f.min_score ?? 0);
                    const maxS = Number(f.max_score ?? 100);
                    const clausula = f.clausula_equilibrio ? String(f.clausula_equilibrio) : null;
                    return (
                      <div
                        key={stars}
                        className="rounded-md border border-caderno-line bg-caderno-chalk p-3.5"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <StarRating stars={stars} size="sm" />
                          <span className="font-mono text-xs font-semibold text-caderno-shell tabular-nums">
                            {formatNumber(minS, 0)} – {formatNumber(maxS, 0)} pts
                          </span>
                        </div>
                        <div className="font-bold text-xs text-caderno-ink mt-2">{rotulo}</div>
                        {clausula && (
                          <p className="text-[11px] text-caderno-ochre-text mt-1 font-medium leading-snug">
                            {clausula}
                          </p>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>

              <div className="lg:col-span-7 bg-white rounded-lg border border-caderno-line shadow-card p-5 sm:p-6">
                <div className="flex items-center gap-2 mb-3">
                  <Sparkles className="w-4 h-4 text-caderno-cobalt shrink-0" />
                  <h2 className="font-display font-bold text-lg text-caderno-shell">
                    Catálogo dos 9 Selos Positivos de Mérito
                  </h2>
                </div>
                <p className="text-xs text-caderno-ink-secondary mb-4 max-w-prose leading-relaxed">
                  Distinções exclusivamente positivas atribuídas a destaques verificáveis em ensino,
                  pesquisa, extensão, ciência aberta, inovação, cultura e gestão.
                </p>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {data.selos_catalogo.map((selo) => (
                    <div
                      key={selo.selo_codigo}
                      className="rounded-md border border-caderno-line bg-caderno-chalk p-3.5 space-y-1.5"
                    >
                      <SeloBadge selo={selo} size="sm" />
                      <p className="text-xs text-caderno-ink-secondary leading-snug">
                        {selo.descricao}
                      </p>
                      <p className="text-[11px] text-caderno-ink-muted leading-snug">
                        <strong className="text-caderno-ink">Critério:</strong>{' '}
                        {selo.criterio_regra}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            </section>

            {/* 03 Global Histogram & Star Distributions */}
            <section
              id="distribuicoes"
              className="scroll-mt-20 lg:scroll-mt-6 grid grid-cols-1 xl:grid-cols-12 gap-6"
            >
              <div className="xl:col-span-7 bg-white rounded-lg border border-caderno-line shadow-card p-5 sm:p-6 min-w-0">
                <h2 className="font-display font-bold text-lg text-caderno-shell mb-1">
                  <span className="font-mono text-sm font-semibold text-caderno-ink-muted mr-2">
                    03
                  </span>
                  Distribuição Global de Scores (Histograma)
                </h2>
                <p className="text-xs text-caderno-ink-secondary mb-4 max-w-prose leading-relaxed">
                  Frequência de docentes elegíveis por faixa de 5 pontos (UFRN geral vs. EAJ-UFRN).
                </p>
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={data.histograma_scores}
                      margin={{ top: 8, right: 8, bottom: 14, left: -12 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#D5DBD4" />
                      <XAxis
                        dataKey="label"
                        tick={{ fontSize: 10, fill: '#3E4C47' }}
                        interval="preserveStartEnd"
                        minTickGap={14}
                        angle={-25}
                        textAnchor="end"
                        height={44}
                      />
                      <YAxis tick={{ fontSize: 11, fill: '#3E4C47' }} />
                      <Tooltip
                        contentStyle={{
                          borderRadius: 6,
                          borderColor: '#D5DBD4',
                          backgroundColor: '#FFFFFF',
                          color: '#141C1A',
                          fontSize: 12,
                        }}
                      />
                      <Legend wrapperStyle={{ fontSize: 12, color: '#3E4C47' }} />
                      <Bar
                        dataKey="qtd_docentes"
                        name="UFRN Elegíveis"
                        fill="#1B56B5"
                        radius={[3, 3, 0, 0]}
                      />
                      <Bar
                        dataKey="qtd_docentes_eaj"
                        name="EAJ-UFRN"
                        fill="#2E7D4F"
                        radius={[3, 3, 0, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="xl:col-span-5 bg-white rounded-lg border border-caderno-line shadow-card p-5 sm:p-6 min-w-0">
                <h2 className="font-display font-bold text-lg text-caderno-shell mb-1">
                  Distribuição por Estrelas
                </h2>
                <p className="text-xs text-caderno-ink-secondary mb-4 max-w-prose leading-relaxed">
                  Quantitativo de docentes elegíveis por nível de estrelas (1★–5★).
                </p>
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={starDistData}
                      margin={{ top: 8, right: 8, bottom: 8, left: -12 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#D5DBD4" />
                      <XAxis
                        dataKey="faixa"
                        interval={0}
                        tick={{ fontSize: 12, fill: '#112A26', fontWeight: 700 }}
                      />
                      <YAxis tick={{ fontSize: 11, fill: '#3E4C47' }} />
                      <Tooltip
                        contentStyle={{
                          borderRadius: 6,
                          borderColor: '#D5DBD4',
                          backgroundColor: '#FFFFFF',
                          color: '#141C1A',
                          fontSize: 12,
                        }}
                      />
                      <Legend wrapperStyle={{ fontSize: 12, color: '#3E4C47' }} />
                      <Bar
                        dataKey="UFRN Geral"
                        fill="#112A26"
                        radius={[3, 3, 0, 0]}
                      />
                      <Bar
                        dataKey="EAJ-UFRN"
                        fill="#B8760A"
                        radius={[3, 3, 0, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </section>

            {/* 04 Statistical Validation & 05 Database Metadata */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
              <section
                id="validacao"
                className="scroll-mt-20 lg:scroll-mt-6 lg:col-span-6 bg-white rounded-lg border border-caderno-line shadow-card p-5 sm:p-6 min-w-0"
              >
                <div className="flex items-center gap-2 mb-2.5">
                  <CheckCircle2 className="w-4 h-4 text-[#1F5937] shrink-0" />
                  <h2 className="font-display font-bold text-lg text-caderno-shell">
                    <span className="font-mono text-sm font-semibold text-caderno-ink-muted mr-2">
                      04
                    </span>
                    Validação Estatística &amp; Robustez
                  </h2>
                </div>
                <p className="text-xs text-caderno-ink-secondary mb-4 max-w-prose leading-relaxed">
                  Correlação externa (Spearman) contra a pontuação oficial de progressão docente da
                  UFRN e estabilidade de ordem (Kendall&apos;s τ) sob perturbação de pesos.
                </p>

                {validacaoEntries.length > 0 ? (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    {validacaoEntries.map((item) => (
                      <div
                        key={item.label}
                        className="rounded-md border border-caderno-line bg-caderno-chalk p-3"
                      >
                        <div className="text-[11px] font-semibold uppercase tracking-wide text-caderno-ink-muted leading-snug break-words">
                          {item.label}
                        </div>
                        <div className="font-mono font-semibold text-sm text-caderno-shell mt-1.5 tabular-nums break-words">
                          {item.value}
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-caderno-ink-muted">
                    Métricas de validação registradas no artefato do pipeline.
                  </p>
                )}
              </section>

              <section
                id="banco"
                className="scroll-mt-20 lg:scroll-mt-6 lg:col-span-6 bg-white rounded-lg border border-caderno-line shadow-card p-5 sm:p-6 min-w-0"
              >
                <div className="flex items-center gap-2 mb-2.5">
                  <Database className="w-4 h-4 text-caderno-cobalt shrink-0" />
                  <h2 className="font-display font-bold text-lg text-caderno-shell">
                    <span className="font-mono text-sm font-semibold text-caderno-ink-muted mr-2">
                      05
                    </span>
                    Modelagem do Banco Final (SQLite + FTS5)
                  </h2>
                </div>
                <p className="text-xs text-caderno-ink-secondary mb-4 max-w-prose leading-relaxed">
                  Schema relacional-dimensional curado com tabelas analíticas, índices FTS5 e views
                  populadas pelo pipeline Python/DuckDB.
                </p>

                <div className="max-h-72 overflow-auto border border-caderno-line rounded-lg">
                  <table className="w-full min-w-[340px] text-left text-xs border-collapse">
                    <thead className="bg-caderno-linen text-caderno-ink-secondary text-[11px] uppercase tracking-wider font-semibold sticky top-0 border-b border-caderno-line">
                      <tr>
                        <th scope="col" className="px-3.5 py-2">
                          Objeto
                        </th>
                        <th scope="col" className="px-3.5 py-2">
                          Tipo
                        </th>
                        <th scope="col" className="px-3.5 py-2 text-right">
                          Registros
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-caderno-line">
                      {data.banco_metadados.map((tb) => (
                        <tr key={tb.nome} className="hover:bg-caderno-linen-hover transition-colors">
                          <td className="px-3.5 py-2 font-mono font-semibold text-caderno-shell">
                            {tb.nome}
                          </td>
                          <td className="px-3.5 py-2 font-mono uppercase text-[10px] font-semibold text-caderno-ink-muted">
                            {tb.tipo}
                          </td>
                          <td className="px-3.5 py-2 text-right font-mono tabular-nums text-caderno-ink">
                            {formatInt(tb.linhas)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </div>

            {/* 06 Ethical & Transparency Notice */}
            <section
              id="etica"
              className="scroll-mt-20 lg:scroll-mt-6 rounded-lg border border-caderno-ochre-border bg-caderno-ochre-soft p-5 sm:p-6 flex items-start gap-3.5"
            >
              <div className="p-2 rounded-md bg-white border border-caderno-ochre-border text-caderno-ochre-text shrink-0">
                <ShieldAlert className="w-5 h-5" />
              </div>
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="font-display font-bold text-base text-caderno-ochre-text">
                    <span className="font-mono text-sm font-semibold mr-2">06</span>
                    Aviso Ético, Isenção e Conformidade de Coleta
                  </h2>
                  <ShieldCheck className="w-4 h-4 text-[#1F5937] shrink-0" />
                </div>
                <p className="text-xs sm:text-sm text-caderno-ink mt-2 leading-relaxed max-w-prose">
                  {data.nota_etica}
                </p>
                <p className="text-xs text-caderno-ink-secondary mt-2.5 leading-relaxed max-w-prose">
                  <strong className="text-caderno-ink">Conformidade técnica:</strong> todas as
                  coletas respeitam estritamente APIs públicas oficiais (
                  <code className="font-mono text-[11px] bg-white px-1 py-0.5 rounded border border-caderno-ochre-border text-caderno-ink">
                    dados.ufrn.br
                  </code>
                  , portal público do SIGAA, endpoints públicos REST do Novo Lattes por ID de 16
                  dígitos, OpenAlex Polite Pool e ORCID Public API), sem automação de CAPTCHAs ou
                  credenciais privadas.
                </p>
              </div>
            </section>
          </div>
        </div>
      </div>
    </div>
  );
}

function CoverageMetric({
  label,
  value,
  sub,
  className = '',
}: {
  label: string;
  value: string;
  sub: string;
  className?: string;
}) {
  return (
    <div className={`bg-white px-3.5 py-3 ${className}`}>
      <div className="text-[11px] font-semibold uppercase tracking-wider text-caderno-ink-muted">
        {label}
      </div>
      <div className="font-mono font-semibold text-xl sm:text-2xl text-caderno-shell mt-1 tabular-nums leading-tight">
        {value}
      </div>
      <div className="text-[11px] font-mono text-caderno-ink-muted mt-1 leading-snug tabular-nums">
        {sub}
      </div>
    </div>
  );
}
