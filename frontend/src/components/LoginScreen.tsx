import React, { useState } from 'react';
import { Activity, Lock, ShieldCheck, UserCheck } from 'lucide-react';
import { apiRequest, setStoredToken } from '@/lib/api';
import type { User } from '@/types';
import { AlertBanner, Button, INPUT_CLASS } from './UI';

const DEMO_ACCOUNTS = [
  {
    label: 'System Administrator',
    username: 'admin',
    password: 'Admin@123',
    desc: 'Full network access, facilities, users & thresholds',
  },
  {
    label: 'Supply Chain Manager',
    username: 'supply_mgr',
    password: 'Supply@123',
    desc: 'Cross-facility analytics, transfer approvals & POs',
  },
  {
    label: 'Facility Administrator (Fac A)',
    username: 'fac_admin_a',
    password: 'Facility@123',
    desc: 'Facility A inventory, transfers & procurement review',
  },
  {
    label: 'Inventory Operator (Fac A)',
    username: 'operator_a',
    password: 'Operator@123',
    desc: 'Stock updates, consumption logging & transfer requests',
  },
];

export function LoginScreen({ onLogin }: { onLogin: (user: User) => void }) {
  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('Admin@123');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  async function handleSubmit(e: React.FormEvent, u = username, p = password) {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const data = await apiRequest<{ access_token: string; user: User }>(
        '/api/auth/login',
        {
          method: 'POST',
          body: JSON.stringify({ username: u, password: p }),
        }
      );
      setStoredToken(data.access_token);
      onLogin(data.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sign in failed.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="min-h-screen flex items-center justify-center bg-[var(--color-bg)] p-4 md:p-8">
      <div className="w-full max-w-4xl grid grid-cols-1 lg:grid-cols-2 gap-6 items-stretch">
        <section className="card-surface p-6 md:p-8 flex flex-col justify-between bg-[var(--color-navy)] text-white border-none">
          <div>
            <div className="flex items-center gap-3">
              <div className="h-10 w-10 rounded-lg bg-[var(--color-teal)] flex items-center justify-center">
                <Activity className="h-6 w-6 text-white" />
              </div>
              <div>
                <h1 className="text-xl font-bold tracking-tight">MediBridge AI</h1>
                <p className="text-xs text-slate-300">
                  Intelligent Medicine Supply. Connected Healthcare.
                </p>
              </div>
            </div>

            <div className="mt-8 space-y-4">
              <h2 className="text-2xl font-semibold leading-snug">
                Medicines should reach the facilities that need them before shortages occur.
              </h2>
              <p className="text-sm text-slate-300 leading-relaxed">
                Connect hospitals, primary health centres, and medical depots with transparent
                stockout forecasting, FEFO expiry intelligence, and authorized resource
                redistribution.
              </p>
            </div>
          </div>

          <div className="mt-8 rounded-lg bg-white/10 p-4 text-xs text-slate-200 space-y-1.5">
            <div className="flex items-center gap-2 font-semibold text-teal-300">
              <ShieldCheck className="h-4 w-4" />
              <span>DEMO DATA Environment &amp; RBAC Security</span>
            </div>
            <p>
              All seeded facilities, batches, and consumption logs are labeled DEMO DATA and
              protected by backend-enforced role-based access control.
            </p>
          </div>
        </section>

        <section className="card-surface p-6 md:p-8">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[var(--color-teal)]">
            <Lock className="h-3.5 w-3.5" />
            <span>Authorized Sign In</span>
          </div>
          <h2 className="mt-1 text-xl font-bold text-[var(--color-text)]">
            Access Supply Intelligence Console
          </h2>

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            {error && <AlertBanner type="danger" message={error} />}

            <div>
              <label
                htmlFor="login-username"
                className="block text-xs font-medium text-[var(--color-text-muted)] mb-1"
              >
                Username
              </label>
              <input
                id="login-username"
                type="text"
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className={INPUT_CLASS}
                autoComplete="username"
              />
            </div>

            <div>
              <label
                htmlFor="login-password"
                className="block text-xs font-medium text-[var(--color-text-muted)] mb-1"
              >
                Password
              </label>
              <input
                id="login-password"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className={INPUT_CLASS}
                autoComplete="current-password"
              />
            </div>

            <Button type="submit" variant="primary" className="w-full" disabled={loading}>
              {loading ? 'Authenticating...' : 'Sign In to MediBridge AI'}
            </Button>
          </form>

          <div className="mt-6 border-t border-[var(--color-border)] pt-4">
            <p className="text-xs font-semibold uppercase tracking-wider text-[var(--color-text-muted)] mb-2.5 flex items-center gap-1.5">
              <UserCheck className="h-3.5 w-3.5 text-[var(--color-teal)]" />
              Quick Demo Role Sign-In (DEMO DATA)
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.username}
                  type="button"
                  onClick={(e) => {
                    setUsername(acc.username);
                    setPassword(acc.password);
                    handleSubmit(e, acc.username, acc.password);
                  }}
                  className="rounded-lg border border-[var(--color-border)] p-2.5 text-left hover:border-[var(--color-teal)] hover:bg-[var(--color-surface-subtle)] transition-colors"
                >
                  <p className="text-xs font-semibold text-[var(--color-text)]">{acc.label}</p>
                  <p className="text-[11px] text-[var(--color-text-muted)] mt-0.5 leading-tight">
                    {acc.desc}
                  </p>
                </button>
              ))}
            </div>
          </div>
        </section>
      </div>
    </main>
  );
}
