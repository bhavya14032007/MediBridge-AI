import { useEffect, useState } from 'react';
import { apiRequest, getStoredToken, setStoredToken } from '@/lib/api';
import type { FacilitySummary, NavPage, User } from '@/types';
import { AppShell } from '@/components/AppShell';
import { LoginScreen } from '@/components/LoginScreen';
import { OverviewDashboard } from '@/pages/OverviewDashboard';
import { InventoryManagement } from '@/pages/InventoryManagement';
import { StockoutPredictions } from '@/pages/StockoutPredictions';
import { ExpiryIntelligence } from '@/pages/ExpiryIntelligence';
import { SmartRedistribution } from '@/pages/SmartRedistribution';
import { ProcurementPlanning } from '@/pages/ProcurementPlanning';
import { AIInsights } from '@/pages/AIInsights';
import { HealthcareFacilities } from '@/pages/HealthcareFacilities';
import { ReportsAnalytics } from '@/pages/ReportsAnalytics';
import { SettingsPage } from '@/pages/SettingsPage';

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
    return <LoginScreen onLogin={(u) => setUser(u)} />;
  }

  return (
    <AppShell
      user={user}
      activePage={activePage}
      onNavigate={handleNavigate}
      onLogout={handleLogout}
      theme={theme}
      onToggleTheme={() => setTheme((t) => (t === 'light' ? 'dark' : 'light'))}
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
    </AppShell>
  );
}

export default App;
