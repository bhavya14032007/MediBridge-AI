import { lazy, Suspense, useEffect, useState } from 'react';
import { apiRequest, getStoredToken, setStoredToken } from '@/lib/api';
import type { FacilitySummary, NavPage, User } from '@/types';
import { AppShell } from '@/components/AppShell';
import { ErrorBoundary } from '@/components/ErrorBoundary';
import { LoginScreen } from '@/components/LoginScreen';

const OverviewDashboard = lazy(() =>
  import('@/pages/OverviewDashboard').then((m) => ({ default: m.OverviewDashboard }))
);
const InventoryManagement = lazy(() =>
  import('@/pages/InventoryManagement').then((m) => ({ default: m.InventoryManagement }))
);
const StockoutPredictions = lazy(() =>
  import('@/pages/StockoutPredictions').then((m) => ({ default: m.StockoutPredictions }))
);
const ExpiryIntelligence = lazy(() =>
  import('@/pages/ExpiryIntelligence').then((m) => ({ default: m.ExpiryIntelligence }))
);
const SmartRedistribution = lazy(() =>
  import('@/pages/SmartRedistribution').then((m) => ({ default: m.SmartRedistribution }))
);
const ProcurementPlanning = lazy(() =>
  import('@/pages/ProcurementPlanning').then((m) => ({ default: m.ProcurementPlanning }))
);
const AIInsights = lazy(() =>
  import('@/pages/AIInsights').then((m) => ({ default: m.AIInsights }))
);
const HealthcareFacilities = lazy(() =>
  import('@/pages/HealthcareFacilities').then((m) => ({ default: m.HealthcareFacilities }))
);
const ReportsAnalytics = lazy(() =>
  import('@/pages/ReportsAnalytics').then((m) => ({ default: m.ReportsAnalytics }))
);
const SettingsPage = lazy(() =>
  import('@/pages/SettingsPage').then((m) => ({ default: m.SettingsPage }))
);

export function App() {
  const [user, setUser] = useState<User | null>(null);
  const [booting, setBooting] = useState(true);
  const [activePage, setActivePage] = useState<NavPage>('overview');
  const [facilities, setFacilities] = useState<FacilitySummary[]>([]);
  const [inventorySearch, setInventorySearch] = useState('');
  const [selectedFacilityId, setSelectedFacilityId] = useState<number | null>(null);
  const [theme, setTheme] = useState<'light' | 'dark'>(() => {
    return (localStorage.getItem('medibridge_theme') as 'light' | 'dark') || 'light';
  });

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('medibridge_theme', theme);
  }, [theme]);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setBooting(false);
      return;
    }
    apiRequest<User>('/api/auth/me')
      .then((u) => setUser(u))
      .catch(() => setStoredToken(null))
      .finally(() => setBooting(false));
  }, []);

  async function refreshFacilities() {
    try {
      const facs = await apiRequest<FacilitySummary[]>('/api/facilities');
      setFacilities(facs);
    } catch {
      // Ignore if logged out
    }
  }

  useEffect(() => {
    if (user) {
      refreshFacilities();
    }
  }, [user, activePage]);

  function handleNavigate(
    page: NavPage,
    context?: { search?: string; facilityId?: number }
  ) {
    if (context?.search !== undefined) {
      setInventorySearch(context.search);
    } else if (page !== 'inventory') {
      setInventorySearch('');
    }
    if (context?.facilityId !== undefined) {
      setSelectedFacilityId(context.facilityId);
    } else if (page !== 'facilities') {
      setSelectedFacilityId(null);
    }
    setActivePage(page);
  }

  function handleLogout() {
    setStoredToken(null);
    setUser(null);
    setActivePage('overview');
  }

  if (booting) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[var(--color-bg)] text-sm text-[var(--color-text-muted)]">
        Initializing MediBridge AI...
      </div>
    );
  }

  if (!user) {
    return (
      <ErrorBoundary>
        <LoginScreen onLogin={(u) => setUser(u)} />
      </ErrorBoundary>
    );
  }

  return (
    <ErrorBoundary>
      <AppShell
        user={user}
        activePage={activePage}
        onNavigate={handleNavigate}
        onLogout={handleLogout}
        theme={theme}
        onToggleTheme={() => setTheme((t) => (t === 'light' ? 'dark' : 'light'))}
      >
        <Suspense
          fallback={
            <div className="py-12 text-center text-sm text-[var(--color-text-muted)]">
              Loading module...
            </div>
          }
        >
          {activePage === 'overview' && (
            <OverviewDashboard facilities={facilities} onNavigate={(p) => handleNavigate(p)} />
          )}
          {activePage === 'inventory' && (
            <InventoryManagement
              user={user}
              facilities={facilities}
              initialSearch={inventorySearch}
            />
          )}
          {activePage === 'predictions' && <StockoutPredictions facilities={facilities} />}
          {activePage === 'expiry' && (
            <ExpiryIntelligence
              facilities={facilities}
              onNavigate={(p) => handleNavigate(p)}
            />
          )}
          {activePage === 'redistribution' && (
            <SmartRedistribution user={user} facilities={facilities} />
          )}
          {activePage === 'procurement' && (
            <ProcurementPlanning user={user} facilities={facilities} />
          )}
          {activePage === 'insights' && <AIInsights onNavigate={(p) => handleNavigate(p)} />}
          {activePage === 'facilities' && (
            <HealthcareFacilities
              user={user}
              facilities={facilities}
              initialFacilityId={selectedFacilityId}
              onFacilitiesChanged={refreshFacilities}
            />
          )}
          {activePage === 'reports' && <ReportsAnalytics facilities={facilities} />}
          {activePage === 'settings' && (
            <SettingsPage
              user={user}
              facilities={facilities}
              theme={theme}
              onToggleTheme={() => setTheme((t) => (t === 'light' ? 'dark' : 'light'))}
            />
          )}
        </Suspense>
      </AppShell>
    </ErrorBoundary>
  );
}

export default App;
