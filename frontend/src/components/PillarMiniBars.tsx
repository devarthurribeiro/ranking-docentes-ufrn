import {
  OFFICIAL_WEIGHTS,
  PILLARS,
  PillarKey,
  WeightConfig,
  formatNumber,
  normalizeWeightPercentages,
} from '../constants/ufrn';

interface PillarMiniBarsProps {
  avaliacao: number | null | undefined;
  ensino: number | null | undefined;
  pesquisa: number | null | undefined;
  extensao: number | null | undefined;
  aberto: number | null | undefined;
  compact?: boolean;
  weights?: WeightConfig;
  className?: string;
}

export function PillarMiniBars({
  avaliacao,
  ensino,
  pesquisa,
  extensao,
  aberto,
  compact = false,
  weights = OFFICIAL_WEIGHTS,
  className = '',
}: PillarMiniBarsProps) {
  const values: Record<PillarKey, number | null | undefined> = {
    avaliacao,
    ensino,
    pesquisa,
    extensao,
    aberto,
  };

  const normWeights = normalizeWeightPercentages(weights);

  return (
    <div
      className={`${compact ? 'w-36' : 'w-full min-w-[196px] max-w-[236px]'} ${className}`}
      role="img"
      aria-label={PILLARS.map((p) => {
        const val = values[p.key];
        const w = Math.round(normWeights[p.key]);
        return `${p.shortLabel} (${w}%): ${val === null || val === undefined ? 'sem dados' : formatNumber(val, 1)}`;
      }).join('; ')}
    >
      {/* Five equal-width bounded 0-100 tracks aligned directly over each pillar readout */}
      <div className={`grid grid-cols-5 ${compact ? 'gap-1' : 'gap-1.5'}`}>
        {PILLARS.map((pillar) => {
          const val = values[pillar.key];
          const weightPct = normWeights[pillar.key];
          const missing = val === null || val === undefined;
          const zeroWeight = weightPct <= 0;
          const scorePct = missing ? 0 : Math.max(0, Math.min(100, val));

          return (
            <div
              key={pillar.key}
              className={`flex flex-col items-center ${zeroWeight ? 'opacity-35' : ''}`}
              title={`${pillar.label} (peso ${Math.round(weightPct)}%): ${
                missing ? 'Sem dados na janela 2022–2025' : `${formatNumber(val, 1)} / 100`
              }`}
            >
              <div
                className={`w-full overflow-hidden rounded-[3px] border border-caderno-line bg-caderno-linen ${
                  compact ? 'h-1.5' : 'h-2'
                }`}
                style={
                  missing
                    ? {
                        backgroundImage:
                          'repeating-linear-gradient(-45deg, #ECEFEA, #ECEFEA 3px, #B8C2B7 3px, #B8C2B7 4.5px)',
                      }
                    : undefined
                }
              >
                {!missing && (
                  <div
                    className="h-full transition-[width] duration-200 ease-out"
                    style={{
                      width: `${scorePct > 0 ? Math.max(scorePct, 6) : 0}%`,
                      backgroundColor: pillar.color,
                    }}
                  />
                )}
              </div>

              {!compact && (
                <div className="inline-flex items-center justify-center gap-1 mt-1.5 font-mono text-[10px] leading-none tabular-nums text-caderno-ink-secondary">
                  <span
                    className="w-1.5 h-1.5 rounded-[1px] shrink-0"
                    style={{
                      backgroundColor: missing ? '#B8C2B7' : pillar.color,
                    }}
                  />
                  <span className="font-medium">{missing ? '—' : Math.round(val)}</span>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

/** Ribbon showing exact proportional allocation of active weights across the 5 pillars (100% total). */
export function ProportionalWeightRibbon({ weights }: { weights: WeightConfig }) {
  const normWeights = normalizeWeightPercentages(weights);
  const activePillars = PILLARS.filter((p) => normWeights[p.key] > 0);

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between text-[11px] text-caderno-ink-muted">
        <span className="font-semibold text-caderno-ink-secondary uppercase tracking-wider text-[10px]">
          Distribuição Proporcional (100%)
        </span>
        <span className="font-mono tabular-nums">
          {PILLARS.map((p) => `${Math.round(normWeights[p.key])}%`).join(' · ')}
        </span>
      </div>
      <div
        className="flex w-full h-7 overflow-hidden rounded-md border border-caderno-line bg-caderno-linen"
        role="img"
        aria-label={`Pesos normalizados: ${PILLARS.map(
          (p) => `${p.shortLabel} ${Math.round(normWeights[p.key])}%`
        ).join(', ')}`}
      >
        {activePillars.map((pillar) => {
          const pct = normWeights[pillar.key];
          const rounded = Math.round(pct);
          return (
            <div
              key={pillar.key}
              className={`h-full flex items-center justify-center overflow-hidden border-r border-white/80 last:border-r-0 text-[11px] font-mono font-semibold tabular-nums transition-[width] duration-200 ease-out px-1 ${
                pillar.key === 'aberto' ? 'text-[#0B110F]' : 'text-white'
              }`}
              style={{
                width: `${pct}%`,
                backgroundColor: pillar.color,
              }}
              title={`${pillar.label}: ${rounded}%`}
            >
              {pct >= 14 ? (
                <span className="truncate">
                  {pillar.shortLabel} {rounded}%
                </span>
              ) : pct >= 7 ? (
                <span>{rounded}%</span>
              ) : null}
            </div>
          );
        })}
      </div>
    </div>
  );
}
