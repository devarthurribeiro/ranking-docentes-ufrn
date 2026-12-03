import { ArrowDown, ArrowUp, Minus } from 'lucide-react';
import { formatNumber } from '../constants/ufrn';

interface ScoreBadgeProps {
  score: number | null | undefined;
  customScore?: number | null;
  deltaRank?: number | null;
  size?: 'sm' | 'md' | 'lg';
}

export function ScoreBadge({
  score,
  customScore,
  deltaRank,
  size = 'md',
}: ScoreBadgeProps) {
  const isCustom = customScore !== null && customScore !== undefined;
  const primary = isCustom ? customScore : score;

  const boxClass =
    size === 'lg'
      ? 'px-3.5 py-2 text-2xl'
      : size === 'sm'
        ? 'px-2.5 py-1 text-sm'
        : 'px-3 py-1.5 text-base';

  const tone = isCustom
    ? 'bg-caderno-ochre-soft text-caderno-ochre-text border-caderno-ochre-border'
    : (primary ?? 0) >= 80
      ? 'bg-caderno-shell text-white border-caderno-shell'
      : (primary ?? 0) >= 65
        ? 'bg-caderno-cobalt-soft text-caderno-cobalt-hover border-caderno-cobalt-border'
        : 'bg-caderno-linen text-caderno-ink border-caderno-line';

  if (isCustom) {
    return (
      <div className="inline-flex flex-col items-end gap-1.5">
        <div className="flex flex-wrap items-center justify-end gap-1.5">
          <div
            className={`inline-flex items-baseline gap-1.5 rounded-md border font-mono font-semibold tabular-nums whitespace-nowrap ${boxClass} ${tone}`}
            title="Score recalculado com os pesos do simulador"
          >
            <span className="text-[10px] font-sans font-bold uppercase tracking-wide opacity-80">
              Simulado
            </span>
            <span>{formatNumber(customScore, 1)}</span>
          </div>
          <div
            className="inline-flex items-baseline gap-1 rounded-md border border-caderno-line bg-caderno-chalk px-2 py-1 text-xs font-mono tabular-nums text-caderno-ink-secondary whitespace-nowrap"
            title="Score Oficial da UFRN (30/25/25/15/5)"
          >
            <span className="text-[10px] font-sans font-semibold uppercase tracking-wide text-caderno-ink-muted">
              Oficial
            </span>
            <strong className="text-caderno-ink font-semibold">{formatNumber(score, 1)}</strong>
          </div>
        </div>
        {deltaRank !== null && deltaRank !== undefined && (
          <span
            className={`inline-flex items-center gap-1 font-mono text-[11px] font-semibold px-2 py-0.5 rounded border tabular-nums whitespace-nowrap ${
              deltaRank > 0
                ? 'bg-[#EAF4EE] text-[#1F5937] border-[#B7DBC5]'
                : deltaRank < 0
                  ? 'bg-[#FFF1F2] text-[#9F1239] border-[#FECDD3]'
                  : 'bg-caderno-linen text-caderno-ink-muted border-caderno-line'
            }`}
            title="Variação de posição (Δ Rank) em relação ao ranking oficial"
          >
            <span className="font-sans text-[10px] font-bold uppercase tracking-wide">
              Δ Rank
            </span>
            {deltaRank > 0 ? (
              <ArrowUp className="w-3 h-3 shrink-0" />
            ) : deltaRank < 0 ? (
              <ArrowDown className="w-3 h-3 shrink-0" />
            ) : (
              <Minus className="w-3 h-3 shrink-0" />
            )}
            <span>
              {deltaRank > 0 ? `+${deltaRank}` : deltaRank < 0 ? `${deltaRank}` : '0'}
            </span>
          </span>
        )}
      </div>
    );
  }

  return (
    <div className="inline-flex flex-col items-end">
      <div
        className={`inline-flex items-baseline gap-1 rounded-md border font-mono font-semibold tabular-nums whitespace-nowrap ${boxClass} ${tone}`}
      >
        <span>{formatNumber(primary, 1)}</span>
        <span
          className={`text-[10px] font-medium ${
            (primary ?? 0) >= 80 ? 'text-caderno-shell-muted' : 'text-caderno-ink-muted'
          }`}
        >
          /100
        </span>
      </div>
    </div>
  );
}
