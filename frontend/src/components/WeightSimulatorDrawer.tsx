import { RotateCcw, SlidersHorizontal, X } from 'lucide-react';
import {
  OFFICIAL_WEIGHTS,
  PILLARS,
  SIMULATOR_PRESETS,
  WeightConfig,
  isOfficialWeights,
  normalizeWeightPercentages,
} from '../constants/ufrn';
import { ProportionalWeightRibbon } from './PillarMiniBars';

interface WeightSimulatorDrawerProps {
  open: boolean;
  onClose: () => void;
  weights: WeightConfig;
  onChange: (next: WeightConfig) => void;
}

export function WeightSimulatorDrawer({
  open,
  onClose,
  weights,
  onChange,
}: WeightSimulatorDrawerProps) {
  if (!open) return null;

  const isOfficial = isOfficialWeights(weights);
  const normWeights = normalizeWeightPercentages(weights);

  const handleSlider = (param: keyof WeightConfig, value: number) => {
    onChange({
      ...weights,
      [param]: value,
    });
  };

  return (
    <section
      aria-label="Simulador de Pesos Meu Ranking"
      className={`bg-white rounded-lg border p-4 sm:p-5 mb-5 shadow-card ${
        isOfficial ? 'border-caderno-line-strong' : 'border-caderno-ochre-border'
      }`}
    >
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3 pb-4 border-b border-caderno-line">
        <div className="flex items-start gap-3">
          <div className="p-2 rounded-md bg-caderno-cobalt-soft border border-caderno-cobalt-border text-caderno-cobalt shrink-0">
            <SlidersHorizontal className="w-4 h-4" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="font-display font-bold text-caderno-shell text-base">
                Simulador de Pesos
              </h2>
              {!isOfficial ? (
                <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-semibold bg-caderno-ochre-soft text-caderno-ochre-text border border-caderno-ochre-border">
                  Simulação ativa
                </span>
              ) : (
                <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-mono font-medium bg-caderno-linen text-caderno-ink-secondary border border-caderno-line">
                  Pesos oficiais (30/25/25/15/5)
                </span>
              )}
            </div>
            <p className="text-xs text-caderno-ink-muted mt-1 max-w-2xl">
              Ajuste a prioridade de cada pilar para o seu objetivo acadêmico. Os pesos são
              normalizados para 100% mantendo o <strong className="text-caderno-ink">Score Oficial</strong>{' '}
              sempre visível ao lado.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {!isOfficial && (
            <button
              type="button"
              onClick={() => onChange(OFFICIAL_WEIGHTS)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-semibold text-caderno-shell bg-caderno-chalk hover:bg-caderno-linen border border-caderno-line-strong transition-colors"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              Restaurar Oficial
            </button>
          )}
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-md text-caderno-ink-muted hover:text-caderno-ink hover:bg-caderno-linen border border-transparent hover:border-caderno-line transition-colors"
            aria-label="Fechar simulador de pesos"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Live Proportional Ribbon */}
      <div className="py-4 border-b border-caderno-line">
        <ProportionalWeightRibbon weights={weights} />
      </div>

      {/* Presets */}
      <div className="flex flex-wrap items-center gap-2 py-4">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-caderno-ink-muted mr-1">
          Perfis rápidos:
        </span>
        {SIMULATOR_PRESETS.map((preset) => {
          const active =
            preset.weights.w_aval === weights.w_aval &&
            preset.weights.w_ens === weights.w_ens &&
            preset.weights.w_pesq === weights.w_pesq &&
            preset.weights.w_ext === weights.w_ext &&
            preset.weights.w_aberto === weights.w_aberto;
          return (
            <button
              key={preset.id}
              type="button"
              title={preset.description}
              onClick={() => onChange(preset.weights)}
              className={`px-3 py-1.5 rounded-md text-xs font-semibold border transition-colors ${
                active
                  ? 'bg-caderno-shell text-white border-caderno-shell'
                  : 'bg-caderno-chalk text-caderno-ink-secondary border-caderno-line hover:border-caderno-line-strong hover:bg-caderno-linen'
              }`}
            >
              {preset.label}
            </button>
          );
        })}
      </div>

      {/* 5 Accessible Sliders */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
        {PILLARS.map((pillar) => {
          const rawVal = weights[pillar.weightParam];
          const pct = Math.round(normWeights[pillar.key]);
          const sliderId = `simulator-slider-${pillar.key}`;
          return (
            <div
              key={pillar.key}
              className="rounded-md border border-caderno-line bg-caderno-chalk p-3 flex flex-col justify-between"
            >
              <div className="flex items-center justify-between gap-2 mb-2">
                <label
                  htmlFor={sliderId}
                  className="flex items-center gap-1.5 min-w-0 cursor-pointer"
                >
                  <span
                    className="w-2.5 h-2.5 rounded-[2px] shrink-0"
                    style={{ backgroundColor: pillar.color }}
                  />
                  <span className="text-xs font-bold text-caderno-ink truncate">
                    {pillar.shortLabel}
                  </span>
                </label>
                <span className="text-xs font-mono font-semibold text-caderno-shell tabular-nums">
                  {pct}%
                </span>
              </div>
              <input
                id={sliderId}
                type="range"
                min={0}
                max={60}
                step={5}
                value={rawVal}
                onChange={(e) => handleSlider(pillar.weightParam, Number(e.target.value))}
                className="ufrn-slider w-full"
                aria-label={`Peso de ${pillar.label}`}
              />
              <div className="flex justify-between text-[10px] font-mono text-caderno-ink-muted mt-2 tabular-nums">
                <span>Oficial: {pillar.officialWeight}%</span>
                <span>Bruto: {rawVal}</span>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
