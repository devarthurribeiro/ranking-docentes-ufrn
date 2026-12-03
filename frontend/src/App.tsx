import { useEffect, useRef } from 'react';
import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { Layout } from './components/Layout';
import { RankingPage } from './pages/RankingPage';
import { DocenteProfilePage } from './pages/DocenteProfilePage';
import { CompararPage } from './pages/CompararPage';
import { UnidadesPage } from './pages/UnidadesPage';
import { ComponentesPage } from './pages/ComponentesPage';
import { MetodologiaPage } from './pages/MetodologiaPage';

export function App() {
  const location = useLocation();
  const hasTrackedInitialLoad = useRef(false);

  useEffect(() => {
    if (!hasTrackedInitialLoad.current) {
      hasTrackedInitialLoad.current = true;
      return;
    }
    window.gtag?.('event', 'page_view', {
      page_path: `${location.pathname}${location.search}`,
      page_location: window.location.href,
      page_title: document.title,
    });
  }, [location.pathname, location.search]);

  return (
    <Layout>
      <Routes>
        <Route path="/" element={<RankingPage />} />
        <Route path="/docentes/:siape" element={<DocenteProfilePage />} />
        <Route path="/comparar" element={<CompararPage />} />
        <Route path="/unidades" element={<UnidadesPage />} />
        <Route path="/componentes" element={<ComponentesPage />} />
        <Route path="/metodologia" element={<MetodologiaPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Layout>
  );
}
