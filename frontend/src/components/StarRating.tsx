import { Star } from 'lucide-react';
import { STAR_TIERS } from '../constants/ufrn';

interface StarRatingProps {
  stars: number | null | undefined;
  size?: 'sm' | 'md' | 'lg';
  showLabel?: boolean;
}

export function StarRating({ stars, size = 'md', showLabel = false }: StarRatingProps) {
  const safeStars = Math.max(0, Math.min(5, Math.round(stars ?? 0)));
  const iconSize = size === 'sm' ? 'w-3.5 h-3.5' : size === 'lg' ? 'w-5 h-5' : 'w-4 h-4';
  const tier = STAR_TIERS[safeStars];

  return (
    <div
      className="inline-flex items-center gap-1.5"
      title={tier ? `${safeStars}★ — ${tier.label} (${tier.range})` : undefined}
    >
      <div className="inline-flex items-center gap-0.5" aria-label={`${safeStars} de 5 estrelas`}>
        {[1, 2, 3, 4, 5].map((i) => (
          <Star
            key={i}
            className={`${iconSize} ${
              i <= safeStars
                ? 'fill-caderno-star-fill text-caderno-ochre'
                : 'fill-caderno-linen text-caderno-line-strong'
            }`}
          />
        ))}
      </div>
      {showLabel && tier && (
        <span
          className={`text-[11px] font-semibold px-2 py-0.5 rounded border whitespace-nowrap ${tier.badgeClass}`}
        >
          {tier.label}
        </span>
      )}
    </div>
  );
}
