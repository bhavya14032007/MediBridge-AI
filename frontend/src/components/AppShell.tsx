import React, { useEffect, useState } from 'react';
import {
  Activity,
  ArrowLeftRight,
  BarChart3,
  Bell,
  Building2,
  CalendarClock,
  ClipboardList,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Package,
  Search,
  Settings,
  Sparkles,
  Sun,
  TrendingDown,
  X,
} from 'lucide-react';
import { apiRequest } from '@/lib/api';
import type { NavPage, User } from '@/types';
import { Badge } from './UI';

interface NavItem {
  id: NavPage;
  label: string;
  icon: React.ReactNode;
}

const NAV_ITEMS: NavItem[] = [
  { id: 'overview', label: 'Overview Dashboard', icon: <LayoutDashboard className="h-4 w-4" /> },
  { id: 'inventory', label: 'Inventory Management', icon: <Package className="h-4 w-4" /> },
  { id: 'predictions', label: 'Stockout Predictions', icon: <TrendingDown className="h-4 w-4" /> },
  { id: 'expiry', label: 'Expiry Intelligence', icon: <CalendarClock className="h-4 w-4" /> },
  { id: 'redistribution', label: 'Smart Redistribution', icon: <ArrowLeftRight className="h-4 w-4" /> },
  { id: 'procurement', label: 'Procurement Planning', icon: <ClipboardList className="h-4 w-4" /> },
  { id: 'insights', label: 'AI Insights', icon: <Sparkles className="h-4 w-4" /> },
  { id: 'facilities', label: 'Healthcare Facilities', icon: <Building2 className="h-4 w-4" /> },
  { id: 'reports', label: 'Reports & Analytics', icon: <BarChart3 className="h-4 w-4" /> },
  { id: 'settings', label: 'Settings', icon: <Settings className="h-4 w-4" /> },
];

interface NotificationItem {
  id: string;
  type: string;
  severity: string;
  title: string;
  message: string;
  target_page: NavPage;
}

interface SearchResults {
  medicines: { id: number; code: string; name: string; category: string }[];
  facilities: { id: number; code: string; name: string; city: string }[];
  batches: { id: number; batch_number: string; available_quantity: number }[];
}

export function AppShell({
  user,
  activePage,
  onNavigate,
  onLogout,
  theme,
  onToggleTheme,
  children,
}: {
  user: User;
  activePage: NavPage;
  onNavigate: (page: NavPage, context?: { search?: string; facilityId?: number }) => void;
  onLogout: () => void;
  theme: 'light' | 'dark';
  onToggleTheme: () => void;
  children: React.ReactNode;
}) {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState<SearchResults | null>(null);

  useEffect(() => {
    apiRequest<{ count: number; items: NotificationItem[] }>('/api/dashboard/notifications')
      .then((res) => setNotifications(res.items))
      .catch(() => {});
  }, [activePage]);

  useEffect(() => {
    const q = searchQuery.trim();
    if (q.length < 2) {
      setSearchResults(null);
      return;
    }
    const timer = setTimeout(() => {
      apiRequest<SearchResults>(`/api/dashboard/search?q=${encodeURIComponent(q)}`)
        .then(setSearchResults)
        .catch(() => {});
    }, 220);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setNotifOpen(false);
        setProfileOpen(false);
        setSearchResults(null);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  const activeTitle = NAV_ITEMS.find((n) => n.id === activePage)?.label ?? 'MediBridge AI';

  return (
    <div className="min-h-screen flex bg-[var(--color-bg)] text-[var(--color-text)]">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-lg focus:bg-[var(--color-navy)] focus:px-4 focus:py-2 focus:text-xs focus:font-semibold focus:text-white"
      >
        Skip to main content
      </a>
      {/* Mobile Sidebar Backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/40 lg:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Sidebar */}
      <aside
        aria-label="Primary Sidebar Navigation"
        className={`fixed inset-y-0 left-0 z-40 w-64 shrink-0 border-r border-[var(--color-border)] bg-[var(--color-surface)] flex flex-col transition-transform lg:static lg:translate-x-0 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex items-center justify-between gap-2 border-b border-[var(--color-border)] px-4 py-4">
          <button
            type="button"
            onClick={() => {
              onNavigate('overview');
              setSidebarOpen(false);
            }}
            className="flex items-center gap-2.5 text-left"
          >
            <div className="h-9 w-9 rounded-lg bg-[var(--color-navy)] flex items-center justify-center text-white">
              <Activity className="h-5 w-5 text-teal-300" />
            </div>
            <div>
              <span className="block text-sm font-bold tracking-tight text-[var(--color-text)]">
                MediBridge AI
              </span>
              <span className="block text-[10px] font-medium text-[var(--color-teal)]">
                Connected Healthcare
              </span>
            </div>
          </button>
          <button
            type="button"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close navigation menu"
            className="rounded-lg p-1 text-[var(--color-text-muted)] lg:hidden"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto p-3 space-y-1" aria-label="Main Menu">
          {NAV_ITEMS.map((item) => {
            const isActive = item.id === activePage;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  onNavigate(item.id);
                  setSidebarOpen(false);
                }}
                aria-current={isActive ? 'page' : undefined}
                className={`w-full flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                  isActive
                    ? 'bg-[var(--color-navy)] text-white'
                    : 'text-[var(--color-text-muted)] hover:bg-[var(--color-surface-subtle)] hover:text-[var(--color-text)]'
                }`}
              >
                <span className={isActive ? 'text-teal-300' : ''}>{item.icon}</span>
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="border-t border-[var(--color-border)] p-4 space-y-2">
          <div className="rounded-lg bg-[var(--color-teal-soft)] px-3 py-2">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-[var(--color-teal)]">
              DEMO DATA MODE
            </p>
            <p className="text-[11px] text-[var(--color-text-muted)] mt-0.5">
              Simulated healthcare supply network active.
            </p>
          </div>
          <p className="text-[11px] text-[var(--color-text-muted)]">
            Role: <strong className="text-[var(--color-text)]">{user.role}</strong>
          </p>
        </div>
      </aside>

      {/* Main Content Column */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Navigation Bar */}
        <header className="sticky top-0 z-20 border-b border-[var(--color-border)] bg-[var(--color-surface)] px-4 md:px-6 py-3">
          <div className="flex items-center justify-between gap-4">
            <div className="flex items-center gap-3 min-w-0">
              <button
                type="button"
                onClick={() => setSidebarOpen(true)}
                aria-label="Open navigation menu"
                className="rounded-lg p-2 text-[var(--color-text-muted)] hover:bg-[var(--color-surface-subtle)] lg:hidden"
              >
                <Menu className="h-5 w-5" />
              </button>
              <div className="min-w-0">
                <h1 className="text-base md:text-lg font-semibold truncate text-[var(--color-text)]">
                  {activeTitle}
                </h1>
                <p className="hidden sm:block text-xs text-[var(--color-text-muted)]">
                  Intelligent Medicine Supply. Connected Healthcare.
                </p>
              </div>
            </div>

            {/* Global Search */}
            <div className="relative hidden md:block w-72 lg:w-80">
              <label htmlFor="global-search" className="sr-only">
                Search medicines, batches, or facilities
              </label>
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-[var(--color-text-muted)]" />
              <input
                id="global-search"
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search medicine, batch, facility..."
                className="w-full rounded-lg border border-[var(--color-border)] bg-[var(--color-surface-subtle)] pl-9 pr-3 py-1.5 text-sm text-[var(--color-text)]"
              />
              {searchResults && (
                <div className="absolute left-0 right-0 mt-1 rounded-xl border border-[var(--color-border)] bg-[var(--color-surface)] p-2 shadow-lg z-50 max-h-80 overflow-y-auto">
                  {searchResults.medicines.length === 0 &&
                  searchResults.facilities.length === 0 &&
                  searchResults.batches.length === 0 ? (
                    <p className="p-2 text-xs text-[var(--color-text-muted)]">No matches found.</p>
                  ) : (
                    <div className="space-y-2 text-xs">
                      {searchResults.medicines.map((m) => (
                        <button
                          key={`m-${m.id}`}
                          type="button"
                          onClick={() => {
                            onNavigate('inventory', { search: m.name });
                            setSearchQuery('');
                            setSearchResults(null);
                          }}
                          className="w-full flex items-center justify-between rounded-md px-2.5 py-1.5 hover:bg-[var(--color-surface-subtle)] text-left"
                        >
                          <span className="font-medium">{m.name}</span>
                          <Badge variant="teal">{m.category}</Badge>
                        </button>
                      ))}
                      {searchResults.facilities.map((f) => (
                        <button
                          key={`f-${f.id}`}
                          type="button"
                          onClick={() => {
                            onNavigate('facilities', { facilityId: f.id });
                            setSearchQuery('');
                            setSearchResults(null);
                          }}
                          className="w-full flex items-center justify-between rounded-md px-2.5 py-1.5 hover:bg-[var(--color-surface-subtle)] text-left"
                        >
                          <span className="font-medium">{f.name}</span>
                          <Badge variant="info">{f.city}</Badge>
                        </button>
                      ))}
                      {searchResults.batches.map((b) => (
                        <button
                          key={`b-${b.id}`}
                          type="button"
                          onClick={() => {
                            onNavigate('inventory', { search: b.batch_number });
                            setSearchQuery('');
                            setSearchResults(null);
                          }}
                          className="w-full flex items-center justify-between rounded-md px-2.5 py-1.5 hover:bg-[var(--color-surface-subtle)] text-left"
                        >
                          <span className="font-mono">{b.batch_number}</span>
                          <span>{b.available_quantity} units</span>
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Right Controls */}
            <div className="flex items-center gap-2">
              <Badge variant="warning" className="hidden sm:inline-flex">
                DEMO DATA
              </Badge>

              <button
                type="button"
                onClick={onToggleTheme}
                aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`}
                className="rounded-lg border border-[var(--color-border)] p-2 text-[var(--color-text-muted)] hover:bg-[var(--color-surface-subtle)]"
              >
                {theme === 'light' ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
              </button>

              {/* Notifications */}
              <div className="relative">
                <button
                  type="button"
                  onClick={() => {
                    setNotifOpen((v) => !v);
                    setProfileOpen(false);
                  }}
                  aria-label="Open supply notifications"
                  aria-expanded={notifOpen}
                  aria-haspopup="true"
                  className="relative rounded-lg border border-[var(--color-border)] p-2 text-[var(--color-text-muted)] hover:bg-[var(--color-surface-subtle)]"
                >
                  <Bell className="h-4 w-4" />
                  {notifications.length > 0 && (
                    <span className="absolute -right-1 -top-1 flex h-4 w-4 items-center justify-center rounded-full bg-red-600 text-[10px] font-bold text-white">
                      {notifications.length > 9 ? '9+' : notifications.length}
                    </span>
                  )}
                </button>
                {notifOpen && (
                  <div className="absolute right-0 mt-2 w-80 rounded-xl border border-[var(--color-border)] bg-[var(--color-surface)] p-3 shadow-xl z-50">
                    <div className="flex items-center justify-between border-b border-[var(--color-border)] pb-2 mb-2">
                      <span className="text-xs font-semibold">Operational Alerts</span>
                      <button
                        type="button"
                        onClick={() => setNotifOpen(false)}
                        className="text-xs text-[var(--color-text-muted)]"
                      >
                        Close
                      </button>
                    </div>
                    <div className="max-h-72 overflow-y-auto space-y-2">
                      {notifications.length === 0 ? (
                        <p className="text-xs text-[var(--color-text-muted)] py-3 text-center">
                          No active alerts.
                        </p>
                      ) : (
                        notifications.map((n) => (
                          <button
                            key={n.id}
                            type="button"
                            onClick={() => {
                              onNavigate(n.target_page);
                              setNotifOpen(false);
                            }}
                            className="w-full rounded-lg border border-[var(--color-border)] p-2.5 text-left hover:bg-[var(--color-surface-subtle)]"
                          >
                            <p className="text-xs font-semibold text-[var(--color-text)]">
                              {n.title}
                            </p>
                            <p className="text-[11px] text-[var(--color-text-muted)] mt-0.5">
                              {n.message}
                            </p>
                          </button>
                        ))
                      )}
                    </div>
                  </div>
                )}
              </div>

              {/* Profile Menu */}
              <div className="relative">
                <button
                  type="button"
                  onClick={() => {
                    setProfileOpen((v) => !v);
                    setNotifOpen(false);
                  }}
                  aria-label="Open user profile menu"
                  aria-expanded={profileOpen}
                  aria-haspopup="menu"
                  className="flex items-center gap-2 rounded-lg border border-[var(--color-border)] px-2.5 py-1.5 text-left hover:bg-[var(--color-surface-subtle)]"
                >
                  <div className="h-6 w-6 rounded-full bg-[var(--color-teal)] text-white flex items-center justify-center text-xs font-bold">
                    {user.full_name.charAt(0)}
                  </div>
                  <div className="hidden sm:block">
                    <p className="text-xs font-semibold leading-none">{user.full_name}</p>
                    <p className="text-[10px] text-[var(--color-text-muted)] mt-0.5">
                      {user.role}
                    </p>
                  </div>
                </button>
                {profileOpen && (
                  <div className="absolute right-0 mt-2 w-60 rounded-xl border border-[var(--color-border)] bg-[var(--color-surface)] p-3 shadow-xl z-50 space-y-2">
                    <div className="border-b border-[var(--color-border)] pb-2">
                      <p className="text-xs font-semibold">{user.full_name}</p>
                      <p className="text-[11px] text-[var(--color-text-muted)]">{user.email}</p>
                      <Badge variant="teal" className="mt-1">
                        {user.role}
                      </Badge>
                      {user.facility_name && (
                        <p className="text-[11px] text-[var(--color-text-muted)] mt-1">
                          Scope: {user.facility_name}
                        </p>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        setProfileOpen(false);
                        onLogout();
                      }}
                      className="w-full flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50 dark:hover:bg-red-950/40"
                    >
                      <LogOut className="h-3.5 w-3.5" />
                      Sign Out
                    </button>
                  </div>
                )}
              </div>
            </div>
          </div>
        </header>

        {/* Main Workspace */}
        <main id="main-content" tabIndex={-1} className="flex-1 p-4 md:p-6 space-y-6 outline-none">
          {children}
        </main>

        {/* Semantic Footer */}
        <footer className="border-t border-[var(--color-border)] bg-[var(--color-surface)] px-4 md:px-6 py-4 text-xs text-[var(--color-text-muted)] flex flex-col sm:flex-row items-center justify-between gap-2">
          <p>
            <strong>MediBridge AI</strong> — Intelligent Medicine Supply. Connected Healthcare.
            (DEMO DATA Environment)
          </p>
          <div className="flex items-center gap-4">
            <a
              href="https://github.com/medibridge-ai/medibridge-ai"
              target="_blank"
              rel="noreferrer"
              className="text-[var(--color-teal)] hover:underline font-medium"
            >
              Public GitHub Repository
            </a>
          </div>
        </footer>
      </div>
    </div>
  );
}
