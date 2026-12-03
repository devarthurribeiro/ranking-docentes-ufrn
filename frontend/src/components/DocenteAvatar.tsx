import { useState } from 'react';
import { getDocenteFotoUrl } from '../services/api';

interface DocenteAvatarProps {
  siape: string;
  nome: string;
  size?: 'sm' | 'md' | 'lg';
  variant?: 'light' | 'dark';
  className?: string;
}

function getInitials(nome: string): string {
  const parts = nome
    .trim()
    .split(/\s+/)
    .filter((p) => p.length > 2 || p === nome.trim().split(/\s+/)[0]);
  if (parts.length === 0) return 'U';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

const SIZE_CLASSES: Record<'sm' | 'md' | 'lg', string> = {
  sm: 'w-9 h-9 text-xs rounded-md',
  md: 'w-14 h-14 text-sm rounded-lg',
  lg: 'w-20 h-20 sm:w-24 sm:h-24 text-xl sm:text-2xl rounded-lg',
};

export function DocenteAvatar({
  siape,
  nome,
  size = 'md',
  variant = 'light',
  className = '',
}: DocenteAvatarProps) {
  const [imgState, setImgState] = useState<'loading' | 'loaded' | 'error'>('loading');
  const initials = getInitials(nome);

  const surfaceClass =
    variant === 'dark'
      ? 'bg-caderno-shell-hover border border-[#2D5E55] text-[#D6E3E0]'
      : 'bg-caderno-linen border border-caderno-line text-caderno-shell';

  return (
    <div
      className={`relative overflow-hidden shrink-0 flex items-center justify-center font-mono font-semibold select-none ${SIZE_CLASSES[size]} ${surfaceClass} ${className}`}
      title={nome}
    >
      <span aria-hidden="true" className={imgState === 'loaded' ? 'opacity-0' : 'opacity-100'}>
        {initials}
      </span>
      {imgState !== 'error' && (
        <img
          src={getDocenteFotoUrl(siape)}
          alt={`Foto de ${nome}`}
          loading="lazy"
          onLoad={() => setImgState('loaded')}
          onError={() => setImgState('error')}
          className={`absolute inset-0 w-full h-full object-cover object-top transition-opacity duration-200 ${
            imgState === 'loaded' ? 'opacity-100' : 'opacity-0'
          }`}
        />
      )}
    </div>
  );
}
