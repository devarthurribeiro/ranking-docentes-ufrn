import {
  Award,
  BookOpen,
  Building2,
  Compass,
  Cpu,
  FlaskConical,
  Globe2,
  Palette,
  ShieldCheck,
  Sparkles,
  Unlock,
} from 'lucide-react';
import { SELO_BY_CODE } from '../constants/ufrn';

export interface SeloDisplay {
  selo_codigo: string;
  nome: string;
  categoria?: string | null;
  descricao?: string | null;
}

const CODE_STYLES: Record<string, { bg: string; text: string; border: string }> = {
  EXCELENCIA_DIDATICA: {
    bg: 'bg-[#EAF0FA]',
    text: 'text-[#14438F]',
    border: 'border-[#BFD3F2]',
  },
  DESTAQUE_ENSINO: {
    bg: 'bg-[#E6F4F3]',
    text: 'text-[#0A5C5B]',
    border: 'border-[#B2DFDD]',
  },
  PESQUISA_ATIVA: {
    bg: 'bg-[#EEECF9]',
    text: 'text-[#433593]',
    border: 'border-[#C9C3EA]',
  },
  EXTENSIONISTA: {
    bg: 'bg-[#EAF4EE]',
    text: 'text-[#1F5937]',
    border: 'border-[#B7DBC5]',
  },
  CIENCIA_ABERTA: {
    bg: 'bg-[#FDF6E7]',
    text: 'text-[#7A4D04]',
    border: 'border-[#E8CFA0]',
  },
  GESTAO_ACADEMICA: {
    bg: 'bg-[#ECEFEA]',
    text: 'text-[#141C1A]',
    border: 'border-[#B8C2B7]',
  },
  TRIPE_EQUILIBRADO: {
    bg: 'bg-[#FDF6E7]',
    text: 'text-[#7A4D04]',
    border: 'border-[#E8CFA0]',
  },
  INOVACAO_TECNOLOGICA: {
    bg: 'bg-[#EEECF9]',
    text: 'text-[#433593]',
    border: 'border-[#C9C3EA]',
  },
  PRODUCAO_CULTURAL: {
    bg: 'bg-[#F5EEF8]',
    text: 'text-[#6B2D7B]',
    border: 'border-[#D8BFE2]',
  },
};

function getSeloIcon(codigo: string) {
  switch (codigo) {
    case 'EXCELENCIA_DIDATICA':
      return Award;
    case 'DESTAQUE_ENSINO':
      return BookOpen;
    case 'PESQUISA_ATIVA':
      return FlaskConical;
    case 'EXTENSIONISTA':
      return Globe2;
    case 'CIENCIA_ABERTA':
      return Unlock;
    case 'GESTAO_ACADEMICA':
      return Building2;
    case 'TRIPE_EQUILIBRADO':
      return Compass;
    case 'INOVACAO_TECNOLOGICA':
      return Cpu;
    case 'PRODUCAO_CULTURAL':
      return Palette;
    default:
      return Sparkles;
  }
}

export function SeloBadge({
  selo,
  size = 'sm',
}: {
  selo: SeloDisplay | string;
  size?: 'xs' | 'sm' | 'md';
}) {
  const obj: SeloDisplay =
    typeof selo === 'string'
      ? SELO_BY_CODE[selo] ?? { selo_codigo: selo, nome: selo.replace(/_/g, ' ') }
      : selo;

  const Icon = getSeloIcon(obj.selo_codigo);
  const style = CODE_STYLES[obj.selo_codigo] ?? {
    bg: 'bg-caderno-cobalt-soft',
    text: 'text-caderno-cobalt-hover',
    border: 'border-caderno-cobalt-border',
  };

  const padding =
    size === 'xs'
      ? 'px-1.5 py-0.5 text-[10px] gap-1'
      : size === 'md'
        ? 'px-2.5 py-1 text-xs gap-1.5'
        : 'px-2 py-0.5 text-[11px] gap-1';

  return (
    <span
      title={obj.descricao ?? obj.nome}
      className={`inline-flex items-center font-semibold rounded border whitespace-nowrap ${style.bg} ${style.text} ${style.border} ${padding}`}
    >
      <Icon className={size === 'xs' ? 'w-2.5 h-2.5 shrink-0' : 'w-3 h-3 shrink-0'} />
      <span>{obj.nome}</span>
    </span>
  );
}

export function SourceChip({
  type,
}: {
  type: 'lattes' | 'openalex' | 'orcid' | 'eaj' | 'sigaa' | 'dgp';
}) {
  const map = {
    lattes: {
      label: 'Novo Lattes',
      cls: 'bg-[#EAF4EE] text-[#1F5937] border-[#B7DBC5]',
    },
    openalex: {
      label: 'OpenAlex',
      cls: 'bg-[#EEECF9] text-[#433593] border-[#C9C3EA]',
    },
    orcid: {
      label: 'ORCID',
      cls: 'bg-[#EAF4EE] text-[#1F5937] border-[#B7DBC5]',
    },
    eaj: {
      label: 'EAJ-UFRN',
      cls: 'bg-[#FDF6E7] text-[#7A4D04] border-[#E8CFA0]',
    },
    sigaa: {
      label: 'SIGAA',
      cls: 'bg-[#EAF0FA] text-[#14438F] border-[#BFD3F2]',
    },
    dgp: {
      label: 'DGP/CNPq',
      cls: 'bg-[#E6F4F3] text-[#0A5C5B] border-[#B2DFDD]',
    },
  };
  const cfg = map[type];
  return (
    <span
      className={`inline-flex items-center gap-1 px-1.5 py-0.5 text-[10px] font-mono font-semibold uppercase tracking-wide rounded border whitespace-nowrap ${cfg.cls}`}
    >
      <ShieldCheck className="w-2.5 h-2.5 shrink-0" />
      {cfg.label}
    </span>
  );
}
