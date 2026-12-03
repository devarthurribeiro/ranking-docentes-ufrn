import { AlertTriangle, RefreshCw, SearchX } from 'lucide-react';

export function LoadingCardGrid({ count = 6 }: { count?: number }) {
  return (
    <div className="bg-white rounded-lg border border-caderno-line divide-y divide-caderno-line overflow-hidden">
      {Array.from({ length: count }).map((_, idx) => (
        <div
          key={idx}
          className="px-4 py-3.5 animate-pulse flex items-center justify-between gap-4"
        >
          <div className="flex items-center gap-3 flex-1 min-w-0">
            <div className="w-9 h-9 rounded-md bg-caderno-linen shrink-0" />
            <div className="w-10 h-10 rounded-md bg-caderno-linen shrink-0" />
            <div className="space-y-2 flex-1 max-w-md">
              <div className="h-3.5 bg-caderno-linen rounded w-3/4" />
              <div className="h-3 bg-caderno-chalk rounded w-1/2" />
            </div>
          </div>
          <div className="hidden md:flex items-center gap-3 shrink-0">
            <div className="h-3.5 w-44 bg-caderno-linen rounded" />
            <div className="h-7 w-16 bg-caderno-linen rounded-md" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function ErrorBanner({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="bg-[#FFF5F5] border border-[#FECDD3] rounded-lg p-5 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4"
    >
      <div className="flex items-start gap-3">
        <div className="p-2 rounded-md bg-[#FFE4E6] border border-[#FECDD3] text-[#9F1239] shrink-0">
          <AlertTriangle className="w-4 h-4" />
        </div>
        <div>
          <h3 className="font-semibold text-[#881337] text-sm">
            Não foi possível carregar os dados da API
          </h3>
          <p className="text-xs text-[#9F1239] mt-0.5">{message}</p>
        </div>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-white border border-[#FDA4AF] text-[#881337] text-xs font-semibold hover:bg-[#FFE4E6] transition-colors shrink-0"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Tentar novamente
        </button>
      )}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="bg-white rounded-lg border border-caderno-line p-10 text-center flex flex-col items-center">
      <div className="w-11 h-11 rounded-lg bg-caderno-chalk border border-caderno-line flex items-center justify-center text-caderno-shell mb-3">
        <SearchX className="w-5 h-5" />
      </div>
      <h3 className="font-display font-bold text-caderno-shell text-base">{title}</h3>
      <p className="text-sm text-caderno-ink-muted mt-1 max-w-md">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
