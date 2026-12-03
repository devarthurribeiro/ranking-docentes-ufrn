export type PillarKey = 'avaliacao' | 'ensino' | 'pesquisa' | 'extensao' | 'aberto';

export interface PillarMeta {
  key: PillarKey;
  label: string;
  shortLabel: string;
  color: string;
  bgTint: string;
  borderTint: string;
  textTint: string;
  officialWeight: number;
  weightParam: 'w_aval' | 'w_ens' | 'w_pesq' | 'w_ext' | 'w_aberto';
  description: string;
}

export const PILLARS: PillarMeta[] = [
  {
    key: 'avaliacao',
    label: 'Avaliação Discente',
    shortLabel: 'Avaliação',
    color: '#1B56B5',
    bgTint: 'bg-[#EAF0FA]',
    borderTint: 'border-[#BFD3F2]',
    textTint: 'text-[#14438F]',
    officialWeight: 30,
    weightParam: 'w_aval',
    description: 'Postura e atuação profissional nas turmas (SIGAA), com suavização bayesiana (m=30).',
  },
  {
    key: 'ensino',
    label: 'Ensino & Formação',
    shortLabel: 'Ensino',
    color: '#0E7C7B',
    bgTint: 'bg-[#E6F4F3]',
    borderTint: 'border-[#B2DFDD]',
    textTint: 'text-[#0A5C5B]',
    officialWeight: 25,
    weightParam: 'w_ens',
    description: 'Carga horária efetiva, turmas consolidadas, orientações (graduação/pós) e projetos de ensino.',
  },
  {
    key: 'pesquisa',
    label: 'Pesquisa & Produção',
    shortLabel: 'Pesquisa',
    color: '#5B4BB7',
    bgTint: 'bg-[#EEECF9]',
    borderTint: 'border-[#C9C3EA]',
    textTint: 'text-[#433593]',
    officialWeight: 25,
    weightParam: 'w_pesq',
    description: 'Projetos/grupos de pesquisa, bolsistas IC, produção bibliográfica/técnica/cultural (Lattes + OpenAlex) e impacto.',
  },
  {
    key: 'extensao',
    label: 'Extensão Universitária',
    shortLabel: 'Extensão',
    color: '#2E7D4F',
    bgTint: 'bg-[#EAF4EE]',
    borderTint: 'border-[#B7DBC5]',
    textTint: 'text-[#1F5937]',
    officialWeight: 15,
    weightParam: 'w_ext',
    description: 'Ações, coordenação de projetos, produtos e público atingido pela extensão na sociedade.',
  },
  {
    key: 'aberto',
    label: 'Presença Aberta & Gestão',
    shortLabel: 'Aberto & Gestão',
    color: '#B8760A',
    bgTint: 'bg-[#FDF6E7]',
    borderTint: 'border-[#E8CFA0]',
    textTint: 'text-[#7A4D04]',
    officialWeight: 5,
    weightParam: 'w_aberto',
    description: 'ORCID, Acesso Aberto, Lattes atualizado, canais públicos verificados e funções de gestão.',
  },
];

export const PILLAR_MAP: Record<PillarKey, PillarMeta> = PILLARS.reduce(
  (acc, item) => {
    acc[item.key] = item;
    return acc;
  },
  {} as Record<PillarKey, PillarMeta>
);

export interface WeightConfig {
  w_aval: number;
  w_ens: number;
  w_pesq: number;
  w_ext: number;
  w_aberto: number;
}

export const OFFICIAL_WEIGHTS: WeightConfig = {
  w_aval: 30,
  w_ens: 25,
  w_pesq: 25,
  w_ext: 15,
  w_aberto: 5,
};

export interface SimulatorPreset {
  id: string;
  label: string;
  description: string;
  weights: WeightConfig;
}

export const SIMULATOR_PRESETS: SimulatorPreset[] = [
  {
    id: 'oficial',
    label: 'Oficial UFRN',
    description: 'Pesos canônicos do ranking multidimensional (30/25/25/15/5).',
    weights: OFFICIAL_WEIGHTS,
  },
  {
    id: 'sala',
    label: 'Foco Sala de Aula',
    description: 'Prioriza avaliação discente e carga/orientações de ensino.',
    weights: { w_aval: 50, w_ens: 30, w_pesq: 10, w_ext: 5, w_aberto: 5 },
  },
  {
    id: 'pesquisa',
    label: 'Foco Pesquisa & Pós',
    description: 'Ideal para buscar orientação em IC, mestrado ou doutorado.',
    weights: { w_aval: 15, w_ens: 20, w_pesq: 50, w_ext: 5, w_aberto: 10 },
  },
  {
    id: 'extensao',
    label: 'Foco Extensão & Sociedade',
    description: 'Destaca projetos com impacto comunitário e articulação.',
    weights: { w_aval: 20, w_ens: 20, w_pesq: 15, w_ext: 40, w_aberto: 5 },
  },
  {
    id: 'equilibrado',
    label: 'Equilibrado (5×20%)',
    description: 'Peso igualitário entre todos os cinco pilares.',
    weights: { w_aval: 20, w_ens: 20, w_pesq: 20, w_ext: 20, w_aberto: 20 },
  },
];

export const STAR_TIERS: Record<number, { label: string; range: string; badgeClass: string }> = {
  5: {
    label: 'Excelência Institucional',
    range: '≥ 80 pts (≥ 3 pilares ≥ 60)',
    badgeClass: 'bg-caderno-ochre-soft text-caderno-ochre-text border-caderno-ochre-border',
  },
  4: {
    label: 'Alto Desempenho',
    range: '65 – 79,9 pts',
    badgeClass: 'bg-caderno-cobalt-soft text-caderno-cobalt-hover border-caderno-cobalt-border',
  },
  3: {
    label: 'Desempenho Sólido',
    range: '50 – 64,9 pts',
    badgeClass: 'bg-[#EEECF9] text-[#433593] border-[#C9C3EA]',
  },
  2: {
    label: 'Em Consolidação',
    range: '35 – 49,9 pts',
    badgeClass: 'bg-caderno-linen text-caderno-ink-secondary border-caderno-line',
  },
  1: {
    label: 'Baixa Atividade Registrada',
    range: '< 35 pts',
    badgeClass: 'bg-caderno-linen text-caderno-ink-muted border-caderno-line',
  },
};

export interface CanonicalSelo {
  selo_codigo: string;
  nome: string;
  categoria: string;
  descricao: string;
}

export const SELOS_CANONICOS: CanonicalSelo[] = [
  {
    selo_codigo: 'EXCELENCIA_DIDATICA',
    nome: 'Excelência Didática',
    categoria: 'Avaliação',
    descricao: 'Top 10% em avaliação discente com ≥ 50 respostas.',
  },
  {
    selo_codigo: 'DESTAQUE_ENSINO',
    nome: 'Destaque em Ensino',
    categoria: 'Ensino',
    descricao: 'Top 10% em ensino no Centro/Unidade Acadêmica.',
  },
  {
    selo_codigo: 'PESQUISA_ATIVA',
    nome: 'Pesquisa Ativa',
    categoria: 'Pesquisa',
    descricao: 'Top 10% em pesquisa no Centro ou líder de grupo consolidado.',
  },
  {
    selo_codigo: 'EXTENSIONISTA',
    nome: 'Extensionista',
    categoria: 'Extensão',
    descricao: 'Top 10% em extensão no Centro com ≥ 2 ações.',
  },
  {
    selo_codigo: 'CIENCIA_ABERTA',
    nome: 'Ciência Aberta',
    categoria: 'Presença Aberta',
    descricao: 'ORCID verificado e ≥ 50% de obras em acesso aberto.',
  },
  {
    selo_codigo: 'GESTAO_ACADEMICA',
    nome: 'Gestão Acadêmica',
    categoria: 'Gestão',
    descricao: 'Exercício de função gratificada ou cargo de direção (CD/FG/FCC).',
  },
  {
    selo_codigo: 'TRIPE_EQUILIBRADO',
    nome: 'Tripé Equilibrado',
    categoria: 'Excelência',
    descricao: 'Notas ≥ 65 simultaneamente em Ensino, Pesquisa e Extensão.',
  },
  {
    selo_codigo: 'INOVACAO_TECNOLOGICA',
    nome: 'Inovação Tecnológica',
    categoria: 'Pesquisa',
    descricao: '≥ 1 patente, software ou produto tecnológico no Novo Lattes.',
  },
  {
    selo_codigo: 'PRODUCAO_CULTURAL',
    nome: 'Produção Cultural',
    categoria: 'Pesquisa',
    descricao: '≥ 1 produção artística ou cultural no Novo Lattes.',
  },
];

export const SELO_BY_CODE: Record<string, CanonicalSelo> = SELOS_CANONICOS.reduce(
  (acc, s) => {
    acc[s.selo_codigo] = s;
    return acc;
  },
  {} as Record<string, CanonicalSelo>
);

export const COMPARE_COLORS = ['#112A26', '#1B56B5', '#5B4BB7', '#0E7C7B'];

export function isOfficialWeights(w: WeightConfig): boolean {
  return (
    w.w_aval === OFFICIAL_WEIGHTS.w_aval &&
    w.w_ens === OFFICIAL_WEIGHTS.w_ens &&
    w.w_pesq === OFFICIAL_WEIGHTS.w_pesq &&
    w.w_ext === OFFICIAL_WEIGHTS.w_ext &&
    w.w_aberto === OFFICIAL_WEIGHTS.w_aberto
  );
}

/** Normalizes any WeightConfig into percentages summing to 100 (or equal 20% if total <= 0). */
export function normalizeWeightPercentages(weights: WeightConfig = OFFICIAL_WEIGHTS): Record<PillarKey, number> {
  const raw: Record<PillarKey, number> = {
    avaliacao: Math.max(0, weights.w_aval),
    ensino: Math.max(0, weights.w_ens),
    pesquisa: Math.max(0, weights.w_pesq),
    extensao: Math.max(0, weights.w_ext),
    aberto: Math.max(0, weights.w_aberto),
  };
  const total = Object.values(raw).reduce((acc, v) => acc + v, 0);
  if (total <= 0) {
    return { avaliacao: 20, ensino: 20, pesquisa: 20, extensao: 20, aberto: 20 };
  }
  return {
    avaliacao: (raw.avaliacao / total) * 100,
    ensino: (raw.ensino / total) * 100,
    pesquisa: (raw.pesquisa / total) * 100,
    extensao: (raw.extensao / total) * 100,
    aberto: (raw.aberto / total) * 100,
  };
}

export function formatNumber(value: number | null | undefined, decimals = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  return value.toLocaleString('pt-BR', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

export function formatInt(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  return Math.round(value).toLocaleString('pt-BR');
}
