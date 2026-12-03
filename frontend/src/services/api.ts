import type {
  CompararResponse,
  ComponenteDetalheResponse,
  ComponentesListResponse,
  DocenteProfileResponse,
  DocentesListResponse,
  HealthResponse,
  MetodologiaResponse,
  UnidadeDetalheResponse,
  UnidadesListResponse,
} from '../types/api';

const RAW_API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim() || '';
const API_BASE = RAW_API_BASE ? `${RAW_API_BASE.replace(/\/+$/, '')}/api/v1` : '/api/v1';

export function getDocenteFotoUrl(siape: string): string {
  return `${API_BASE}/docentes/${encodeURIComponent(siape)}/foto`;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

function buildQuery(params: Record<string, string | number | boolean | undefined | null>): string {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== '') {
      qs.set(k, String(v));
    }
  }
  const str = qs.toString();
  return str ? `?${str}` : '';
}

async function fetchJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { Accept: 'application/json' },
    signal,
  });
  if (!res.ok) {
    let detail = `Erro HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (body?.detail) {
        detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
      }
    } catch {
      // ignore json parse errors
    }
    throw new ApiError(detail, res.status);
  }
  return res.json() as Promise<T>;
}

export interface DocentesQueryParams {
  q?: string;
  id_centro?: number;
  id_unidade?: number;
  apenas_eaj?: boolean;
  apenas_enriquecidos?: boolean;
  formacao?: string;
  jornada?: string;
  estrelas?: number;
  selo?: string;
  elegivel?: boolean;
  sort_by?: string;
  order?: 'asc' | 'desc';
  page?: number;
  page_size?: number;
  w_aval?: number;
  w_ens?: number;
  w_pesq?: number;
  w_ext?: number;
  w_aberto?: number;
}

export const api = {
  getHealth: (signal?: AbortSignal) => fetchJson<HealthResponse>('/health', signal),

  getDocentes: (params: DocentesQueryParams = {}, signal?: AbortSignal) =>
    fetchJson<DocentesListResponse>(
      `/docentes${buildQuery(params as Record<string, string | number | boolean | undefined>)}`,
      signal
    ),

  getDocenteProfile: (siape: string, signal?: AbortSignal) =>
    fetchJson<DocenteProfileResponse>(`/docentes/${encodeURIComponent(siape)}`, signal),

  compararDocentes: (siapes: string[], signal?: AbortSignal) =>
    fetchJson<CompararResponse>(`/comparar${buildQuery({ siapes: siapes.join(',') })}`, signal),

  getUnidades: (
    params: { tipo?: 'centro' | 'departamento' | 'todos'; q?: string; sort_by?: string } = {},
    signal?: AbortSignal
  ) => fetchJson<UnidadesListResponse>(`/unidades${buildQuery(params)}`, signal),

  getUnidadeDetalhe: (idUnidade: number, signal?: AbortSignal) =>
    fetchJson<UnidadeDetalheResponse>(`/unidades/${idUnidade}`, signal),

  getComponentes: (
    params: { q?: string; nivel?: string; page?: number; page_size?: number } = {},
    signal?: AbortSignal
  ) => fetchJson<ComponentesListResponse>(`/componentes${buildQuery(params)}`, signal),

  getComponenteDetalhe: (codigo: string, signal?: AbortSignal) =>
    fetchJson<ComponenteDetalheResponse>(`/componentes/${encodeURIComponent(codigo)}`, signal),

  getMetodologia: (signal?: AbortSignal) =>
    fetchJson<MetodologiaResponse>('/metodologia', signal),
};
