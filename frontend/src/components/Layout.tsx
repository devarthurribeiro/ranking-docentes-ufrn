import React, { useEffect, useState } from 'react';
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  BarChart3,
  BookOpen,
  Building2,
  GitCompareArrows,
  GraduationCap,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Scale,
  Trash2,
  X,
} from 'lucide-react';
import { useCompare } from '../context/CompareContext';

const SIDEBAR_STORAGE_KEY = 'ranking-ufrn-sidebar-collapsed';

const NAV_ITEMS = [
  { to: '/', label: 'Ranking Geral', icon: BarChart3, end: true },
  { to: '/unidades', label: 'Unidades', icon: Building2, end: false },
  { to: '/componentes', label: 'Disciplinas', icon: BookOpen, end: false },
  { to: '/comparar', label: 'Comparar', icon: GitCompareArrows, end: false },
  { to: '/metodologia', label: 'Metodologia & Dados', icon: Scale, end: false },
];

export function Layout({ children }: { children: React.ReactNode }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState<boolean>(() => {
    try {
      return window.localStorage.getItem(SIDEBAR_STORAGE_KEY) === 'true';
    } catch {
      return false;
    }
  });

  const { items, remove, clear } = useCompare();
  const navigate = useNavigate();
  const location = useLocation();
  const showFloatingTray = items.length > 0 && location.pathname !== '/comparar';

  const compareUrl =
    items.length > 0
      ? `/comparar?siapes=${items.map((d) => d.siape).join(',')}`
      : '/comparar';

  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname, location.search]);

  useEffect(() => {
    if (!mobileOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMobileOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [mobileOpen]);

  const toggleCollapsed = () => {
    setCollapsed((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem(SIDEBAR_STORAGE_KEY, String(next));
      } catch {
        // Ignore storage errors in restricted environments
      }
      return next;
    });
  };

  return (
    <div className="min-h-screen flex flex-col bg-caderno-chalk text-caderno-ink">
      {/* Desktop Fixed Left Sidebar (lg+) */}
      <aside
        aria-label="Menu lateral"
        className={`hidden lg:flex lg:flex-col lg:fixed lg:inset-y-0 lg:left-0 z-40 bg-caderno-shell text-white border-r border-caderno-shell-active transition-[width] duration-200 ${
          collapsed ? 'w-[68px]' : 'w-[236px]'
        }`}
      >
        {/* Brand Block */}
        <div
          className={`h-16 border-b border-caderno-shell-active flex items-center shrink-0 ${
            collapsed ? 'justify-center px-2' : 'px-3.5'
          }`}
        >
          <Link
            to="/"
            title="Ranking dos Docentes da UFRN"
            className="flex items-center gap-2.5 group min-w-0"
          >
            <div className="w-9 h-9 rounded-md bg-caderno-shell-hover border border-[#2D5E55] flex items-center justify-center shrink-0 transition-colors group-hover:bg-caderno-shell-active">
              <GraduationCap className="w-4 h-4 text-white" />
            </div>
            {!collapsed && (
              <div className="leading-tight min-w-0">
                <div className="font-display font-bold text-white tracking-tight text-sm truncate">
                  Ranking Docentes
                </div>
                <div className="text-[11px] font-mono text-caderno-shell-muted truncate">
                  UFRN · 2022–2025
                </div>
              </div>
            )}
          </Link>
        </div>

        {/* Navigation Links */}
        <nav
          aria-label="Navegação principal"
          className="flex-1 overflow-y-auto py-3.5 px-2.5 space-y-1"
        >
          {!collapsed && (
            <div className="px-2.5 pb-1.5 text-[10px] font-mono font-semibold uppercase tracking-wider text-caderno-shell-muted">
              Navegação
            </div>
          )}

          {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => {
            const isCompare = to === '/comparar';
            return (
              <NavLink
                key={to}
                to={isCompare ? compareUrl : to}
                end={end}
                title={collapsed ? label : undefined}
                aria-label={label}
                className={({ isActive }) =>
                  `relative flex items-center rounded-md text-sm font-medium border transition-colors ${
                    collapsed ? 'justify-center px-0 py-2.5' : 'justify-between gap-2.5 px-3 py-2'
                  } ${
                    isActive
                      ? 'bg-caderno-shell-active text-white border-[#346E64]'
                      : 'text-[#D6E3E0] border-transparent hover:text-white hover:bg-caderno-shell-hover'
                  }`
                }
              >
                <span className="inline-flex items-center gap-2.5 min-w-0">
                  <Icon className="w-4 h-4 shrink-0" />
                  {!collapsed && <span className="truncate">{label}</span>}
                </span>

                {isCompare && items.length > 0 && (
                  <span
                    className={
                      collapsed
                        ? 'absolute top-1 right-1 min-w-[16px] h-4 px-1 rounded text-[10px] font-mono font-semibold bg-caderno-ochre-soft text-caderno-ochre-text tabular-nums flex items-center justify-center leading-none'
                        : 'px-1.5 py-0.5 rounded text-[10px] font-mono font-semibold bg-caderno-ochre-soft text-caderno-ochre-text tabular-nums leading-none shrink-0'
                    }
                  >
                    {items.length}
                  </span>
                )}
              </NavLink>
            );
          })}
        </nav>

        {/* Sidebar Footer: Institutional Note + Collapse Toggle */}
        <div className="p-2.5 border-t border-caderno-shell-active space-y-2 shrink-0">
          {!collapsed && (
            <div className="rounded-md bg-caderno-shell-hover border border-[#2D5E55] p-2.5">
              <div className="text-[11px] font-semibold text-white">
                Observatório Independente
              </div>
              <p className="text-[10px] leading-relaxed text-[#D6E3E0] mt-0.5">
                Dados abertos UFRN · Janela 2022–2025 · Projeto acadêmico não oficial.
              </p>
            </div>
          )}

          <button
            type="button"
            onClick={toggleCollapsed}
            aria-label={collapsed ? 'Expandir menu lateral' : 'Recolher menu lateral'}
            aria-pressed={collapsed}
            title={collapsed ? 'Expandir menu lateral' : 'Recolher menu lateral'}
            className={`w-full flex items-center rounded-md text-xs font-medium text-[#D6E3E0] hover:text-white hover:bg-caderno-shell-hover border border-transparent hover:border-[#2D5E55] transition-colors ${
              collapsed ? 'justify-center py-2.5 px-0' : 'justify-between px-2.5 py-2'
            }`}
          >
            {!collapsed && <span>Recolher menu</span>}
            {collapsed ? (
              <PanelLeftOpen className="w-4 h-4 shrink-0" />
            ) : (
              <PanelLeftClose className="w-4 h-4 shrink-0" />
            )}
          </button>
        </div>
      </aside>

      {/* Mobile Compact Sticky Top Bar (< lg) */}
      <header className="lg:hidden sticky top-0 z-40 bg-caderno-shell border-b border-caderno-shell-active">
        <div className="px-4 h-14 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="p-2 -ml-1.5 rounded-md text-[#D6E3E0] hover:text-white hover:bg-caderno-shell-hover border border-transparent hover:border-[#2D5E55] transition-colors shrink-0"
              aria-label="Abrir menu lateral"
              aria-expanded={mobileOpen}
              aria-controls="mobile-sidebar-drawer"
            >
              <Menu className="w-5 h-5" />
            </button>

            <Link to="/" className="flex items-center gap-2 group min-w-0">
              <div className="w-8 h-8 rounded-md bg-caderno-shell-hover border border-[#2D5E55] flex items-center justify-center shrink-0">
                <GraduationCap className="w-4 h-4 text-white" />
              </div>
              <div className="leading-tight min-w-0">
                <div className="font-display font-bold text-white tracking-tight text-sm truncate">
                  Ranking Docentes
                </div>
                <p className="text-[11px] text-caderno-shell-muted truncate">
                  Observatório Independente · Dados Abertos
                </p>
              </div>
            </Link>
          </div>

          {items.length > 0 && location.pathname !== '/comparar' && (
            <Link
              to={compareUrl}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md bg-caderno-shell-active border border-[#346E64] text-xs font-medium text-white shrink-0"
            >
              <GitCompareArrows className="w-3.5 h-3.5" />
              <span className="px-1.5 py-0.5 rounded text-[10px] font-mono font-semibold bg-caderno-ochre-soft text-caderno-ochre-text tabular-nums leading-none">
                {items.length}
              </span>
            </Link>
          )}
        </div>
      </header>

      {/* Mobile Slide-Over Sidebar Drawer (< lg) */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            aria-label="Fechar menu lateral"
            className="fixed inset-0 bg-[#0B110F]/55"
          />

          <aside
            id="mobile-sidebar-drawer"
            role="dialog"
            aria-modal="true"
            aria-label="Menu de navegação"
            className="relative z-10 w-[272px] max-w-[85vw] h-full bg-caderno-shell text-white border-r border-caderno-shell-active flex flex-col shadow-floating"
          >
            <div className="h-14 px-4 border-b border-caderno-shell-active flex items-center justify-between gap-2 shrink-0">
              <Link
                to="/"
                onClick={() => setMobileOpen(false)}
                className="flex items-center gap-2.5 min-w-0"
              >
                <div className="w-8 h-8 rounded-md bg-caderno-shell-hover border border-[#2D5E55] flex items-center justify-center shrink-0">
                  <GraduationCap className="w-4 h-4 text-white" />
                </div>
                <div className="leading-tight min-w-0">
                  <div className="font-display font-bold text-white text-sm truncate">
                    Ranking Docentes
                  </div>
                  <div className="text-[11px] font-mono text-caderno-shell-muted truncate">
                    UFRN · 2022–2025
                  </div>
                </div>
              </Link>

              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                aria-label="Fechar menu"
                className="p-1.5 rounded-md text-[#D6E3E0] hover:text-white hover:bg-caderno-shell-hover border border-transparent hover:border-[#2D5E55] transition-colors shrink-0"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <nav
              aria-label="Navegação mobile"
              className="flex-1 overflow-y-auto py-3.5 px-3 space-y-1"
            >
              <div className="px-2.5 pb-1.5 text-[10px] font-mono font-semibold uppercase tracking-wider text-caderno-shell-muted">
                Navegação
              </div>
              {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
                <NavLink
                  key={to}
                  to={to === '/comparar' ? compareUrl : to}
                  end={end}
                  onClick={() => setMobileOpen(false)}
                  className={({ isActive }) =>
                    `flex items-center justify-between px-3 py-2.5 rounded-md text-sm font-medium border transition-colors ${
                      isActive
                        ? 'bg-caderno-shell-active text-white border-[#346E64]'
                        : 'text-[#D6E3E0] border-transparent hover:bg-caderno-shell-hover hover:text-white'
                    }`
                  }
                >
                  <span className="inline-flex items-center gap-2.5">
                    <Icon className="w-4 h-4 shrink-0" />
                    {label}
                  </span>
                  {to === '/comparar' && items.length > 0 && (
                    <span className="px-2 py-0.5 rounded text-xs font-mono font-semibold bg-caderno-ochre-soft text-caderno-ochre-text tabular-nums">
                      {items.length}
                    </span>
                  )}
                </NavLink>
              ))}
            </nav>

            <div className="p-3 border-t border-caderno-shell-active shrink-0">
              <div className="rounded-md bg-caderno-shell-hover border border-[#2D5E55] p-3">
                <div className="text-[11px] font-semibold text-white">
                  Observatório Independente
                </div>
                <p className="text-[10px] leading-relaxed text-[#D6E3E0] mt-0.5">
                  Dados abertos UFRN · Janela 2022–2025 · Projeto acadêmico não oficial.
                </p>
              </div>
            </div>
          </aside>
        </div>
      )}

      {/* Workspace Column (shifted right by sidebar width on lg+) */}
      <div
        className={`flex-1 min-w-0 flex flex-col transition-[padding] duration-200 ${
          collapsed ? 'lg:pl-[68px]' : 'lg:pl-[236px]'
        }`}
      >
        <main className="flex-1 min-w-0">{children}</main>

        {/* Institutional & Ethical Notice Footer */}
        <footer className="mt-14 bg-white border-t border-caderno-line">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-7 flex flex-col md:flex-row items-start md:items-center justify-between gap-5">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-display font-bold text-caderno-shell text-sm">
                  Ranking dos Docentes da UFRN
                </span>
                <span className="text-xs font-medium text-caderno-ink-muted">
                  · Projeto Acadêmico Independente de Ciência de Dados (não é portal oficial da UFRN)
                </span>
              </div>
              <p className="text-xs text-caderno-ink-secondary mt-1.5 max-w-3xl leading-relaxed">
                Indicadores computados exclusivamente a partir de bases públicas abertas (
                <strong>dados.ufrn.br</strong>, <strong>SIGAA Público</strong>,{' '}
                <strong>Novo Lattes/CNPq</strong> e <strong>OpenAlex/ORCID</strong>) na janela
                oficial <strong>2022–2025</strong>. Caráter estritamente estatístico, transparente e
                independente — não expressa juízo pessoal nem substitui avaliações institucionais da UFRN.
              </p>
            </div>
            <div className="flex items-center gap-4 text-xs font-semibold text-caderno-cobalt shrink-0">
              <Link
                to="/metodologia"
                className="hover:text-caderno-cobalt-hover underline underline-offset-4"
              >
                Metodologia Pública
              </Link>
              <Link
                to="/unidades"
                className="hover:text-caderno-cobalt-hover underline underline-offset-4"
              >
                Centros &amp; EAJ
              </Link>
              <Link
                to="/componentes"
                className="hover:text-caderno-cobalt-hover underline underline-offset-4"
              >
                Disciplinas
              </Link>
            </div>
          </div>
        </footer>
      </div>

      {/* Persistent Floating Compare Tray (centered in workspace column, hidden on /comparar) */}
      {showFloatingTray && (
        <div
          className={`fixed bottom-4 inset-x-0 z-40 pointer-events-none px-4 flex justify-center transition-[padding] duration-200 ${
            collapsed ? 'lg:pl-[84px]' : 'lg:pl-[252px]'
          }`}
        >
          <div className="pointer-events-auto w-full max-w-4xl bg-caderno-shell text-white rounded-lg shadow-floating border border-[#2D5E55] px-4 py-3 flex flex-col sm:flex-row items-center justify-between gap-3">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="inline-flex items-center gap-1.5 text-xs font-mono font-semibold uppercase tracking-wider text-caderno-ochre-border mr-1">
                <GitCompareArrows className="w-4 h-4" />
                Comparar ({items.length}/4)
              </span>
              {items.map((d) => (
                <span
                  key={d.siape}
                  className="inline-flex items-center gap-1.5 bg-caderno-shell-hover border border-[#2D5E55] rounded-md pl-2.5 pr-1.5 py-1 text-xs"
                >
                  <span className="max-w-[140px] truncate font-medium text-white">{d.nome}</span>
                  <button
                    type="button"
                    onClick={() => remove(d.siape)}
                    className="p-0.5 rounded hover:bg-caderno-shell-active text-caderno-shell-muted hover:text-white transition-colors"
                    aria-label={`Remover ${d.nome} da comparação`}
                  >
                    <X className="w-3 h-3" />
                  </button>
                </span>
              ))}
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <button
                type="button"
                onClick={clear}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md text-xs text-caderno-shell-muted hover:text-white hover:bg-caderno-shell-hover transition-colors"
              >
                <Trash2 className="w-3.5 h-3.5" />
                Limpar
              </button>
              <button
                type="button"
                onClick={() => navigate(compareUrl)}
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-md bg-white hover:bg-caderno-linen text-caderno-shell font-bold text-xs transition-colors"
              >
                Comparar lado a lado
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
