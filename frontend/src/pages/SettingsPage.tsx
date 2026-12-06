import React, { useEffect, useState } from 'react';
import { RefreshCw, Save, Shield, UserPlus } from 'lucide-react';
import { apiRequest } from '@/lib/api';
import type { FacilitySummary, SystemSettings, User, UserRole } from '@/types';
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  ConfirmDialog,
  INPUT_CLASS,
  Modal,
} from '@/components/UI';

export function SettingsPage({
  user,
  facilities,
  theme,
  onToggleTheme,
}: {
  user: User;
  facilities: FacilitySummary[];
  theme: 'light' | 'dark';
  onToggleTheme: () => void;
}) {
  const [settings, setSettings] = useState<SystemSettings | null>(null);
  const [users, setUsers] = useState<User[]>([]);
  const [feedback, setFeedback] = useState<{ type: 'success' | 'danger'; msg: string } | null>(null);
  const [resetConfirmOpen, setResetConfirmOpen] = useState(false);
  const [addUserOpen, setAddUserOpen] = useState(false);

  const [newUser, setNewUser] = useState({
    username: '',
    full_name: '',
    email: '',
    password: '',
    role: 'Inventory Operator' as UserRole,
    facility_id: facilities[0]?.id ?? 1,
  });

  const isAdmin = user.role === 'System Administrator';

  async function loadAll() {
    const s = await apiRequest<SystemSettings>('/api/settings');
    setSettings(s);
    if (isAdmin) {
      const u = await apiRequest<User[]>('/api/auth/users');
      setUsers(u);
    }
  }

  useEffect(() => {
    loadAll();
  }, [isAdmin]);

  async function saveSettings(e: React.FormEvent) {
    e.preventDefault();
    if (!settings) return;
    try {
      const updated = await apiRequest<SystemSettings>('/api/settings', {
        method: 'PUT',
        body: JSON.stringify(settings),
      });
      setSettings(updated);
      setFeedback({ type: 'success', msg: 'Forecasting thresholds and policy settings saved.' });
    } catch (err) {
      setFeedback({ type: 'danger', msg: err instanceof Error ? err.message : 'Save failed.' });
    }
  }

  async function handleResetDemo() {
    try {
      await apiRequest('/api/settings/reset-demo', { method: 'POST' });
      setResetConfirmOpen(false);
      setFeedback({ type: 'success', msg: 'DEMO DATA reset to clean Medicine X / Y / Z scenario.' });
    } catch (err) {
      setResetConfirmOpen(false);
      setFeedback({ type: 'danger', msg: err instanceof Error ? err.message : 'Reset failed.' });
    }
  }

  async function handleCreateUser(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiRequest('/api/auth/users', {
        method: 'POST',
        body: JSON.stringify({
          ...newUser,
          facility_id:
            newUser.role === 'Facility Administrator' || newUser.role === 'Inventory Operator'
              ? newUser.facility_id
              : null,
        }),
      });
      setAddUserOpen(false);
      setFeedback({ type: 'success', msg: `User ${newUser.username} created.` });
      await loadAll();
    } catch (err) {
      setFeedback({ type: 'danger', msg: err instanceof Error ? err.message : 'Create failed.' });
    }
  }

  return (
    <div className="space-y-6">
      {feedback && <AlertBanner type={feedback.type} message={feedback.msg} />}

      {/* Appearance & Theme */}
      <Card>
        <div className="flex items-center justify-between gap-4">
          <div>
            <h2 className="text-sm font-semibold">Interface Theme &amp; Accessibility</h2>
            <p className="text-xs text-[var(--color-text-muted)] mt-0.5">
              Powered by CSS color variables. Respects system prefers-reduced-motion automatically.
            </p>
          </div>
          <Button variant="outline" size="sm" onClick={onToggleTheme}>
            Active Theme: {theme === 'light' ? 'Light Clinical' : 'Dark Night Shift'} (Switch)
          </Button>
        </div>
      </Card>

      {/* Forecasting & Supply Policy Thresholds */}
      {settings && (
        <Card>
          <div className="flex items-center justify-between gap-4 border-b border-[var(--color-border)] pb-3 mb-4">
            <div>
              <h2 className="text-sm font-semibold">
                Forecasting &amp; Supply Chain Risk Thresholds
              </h2>
              <p className="text-xs text-[var(--color-text-muted)]">
                Only System Administrators may persist changes to analytical thresholds.
              </p>
            </div>
            {isAdmin && (
              <Button variant="danger" size="sm" onClick={() => setResetConfirmOpen(true)}>
                <RefreshCw className="h-3.5 w-3.5" />
                Reset DEMO DATA
              </Button>
            )}
          </div>

          <form onSubmit={saveSettings} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div>
              <label htmlFor="cfg-window" className="block text-xs font-medium mb-1">
                Forecast Window (Days)
              </label>
              <input
                id="cfg-window"
                type="number"
                min={7}
                max={90}
                disabled={!isAdmin}
                value={settings.forecast_window_days}
                onChange={(e) =>
                  setSettings({ ...settings, forecast_window_days: Number(e.target.value) })
                }
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label htmlFor="cfg-crit" className="block text-xs font-medium mb-1">
                Critical Risk (≤ Days)
              </label>
              <input
                id="cfg-crit"
                type="number"
                min={1}
                max={14}
                disabled={!isAdmin}
                value={settings.critical_days_threshold}
                onChange={(e) =>
                  setSettings({ ...settings, critical_days_threshold: Number(e.target.value) })
                }
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label htmlFor="cfg-high" className="block text-xs font-medium mb-1">
                High Risk (≤ Days)
              </label>
              <input
                id="cfg-high"
                type="number"
                min={2}
                max={30}
                disabled={!isAdmin}
                value={settings.high_days_threshold}
                onChange={(e) =>
                  setSettings({ ...settings, high_days_threshold: Number(e.target.value) })
                }
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label htmlFor="cfg-mod" className="block text-xs font-medium mb-1">
                Moderate Risk (≤ Days)
              </label>
              <input
                id="cfg-mod"
                type="number"
                min={5}
                max={60}
                disabled={!isAdmin}
                value={settings.moderate_days_threshold}
                onChange={(e) =>
                  setSettings({ ...settings, moderate_days_threshold: Number(e.target.value) })
                }
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label htmlFor="cfg-exp" className="block text-xs font-medium mb-1">
                Expiry Alert Window (Days)
              </label>
              <input
                id="cfg-exp"
                type="number"
                min={7}
                max={120}
                disabled={!isAdmin}
                value={settings.expiry_alert_days}
                onChange={(e) =>
                  setSettings({ ...settings, expiry_alert_days: Number(e.target.value) })
                }
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label htmlFor="cfg-shelf" className="block text-xs font-medium mb-1">
                Min Arrival Shelf Life (Days)
              </label>
              <input
                id="cfg-shelf"
                type="number"
                min={1}
                max={60}
                disabled={!isAdmin}
                value={settings.min_arrival_shelf_life_days}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    min_arrival_shelf_life_days: Number(e.target.value),
                  })
                }
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">
                Procurement Review Period (Days)
              </label>
              <input
                type="number"
                min={7}
                max={60}
                disabled={!isAdmin}
                value={settings.procurement_review_period_days}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    procurement_review_period_days: Number(e.target.value),
                  })
                }
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">
                OLS Trend Blend Weight (0–0.75)
              </label>
              <input
                type="number"
                step="0.05"
                min={0}
                max={0.75}
                disabled={!isAdmin}
                value={settings.trend_adjustment_weight}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    trend_adjustment_weight: Number(e.target.value),
                  })
                }
                className={INPUT_CLASS}
              />
            </div>

            {isAdmin && (
              <div className="sm:col-span-2 lg:col-span-4 flex justify-end">
                <Button type="submit" variant="secondary">
                  <Save className="h-4 w-4" />
                  Save Threshold Configuration
                </Button>
              </div>
            )}
          </form>
        </Card>
      )}

      {/* User & Role Management (System Admin) */}
      {isAdmin && (
        <Card>
          <div className="flex items-center justify-between gap-4 mb-4">
            <div className="flex items-center gap-2">
              <Shield className="h-4 w-4 text-[var(--color-teal)]" />
              <h2 className="text-sm font-semibold">User Accounts &amp; RBAC Roles</h2>
            </div>
            <Button variant="primary" size="sm" onClick={() => setAddUserOpen(true)}>
              <UserPlus className="h-4 w-4" />
              Add User
            </Button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-[var(--color-border)] bg-[var(--color-surface-subtle)] text-[var(--color-text-muted)] uppercase">
                  <th className="py-2.5 px-3">Username</th>
                  <th className="py-2.5 px-3">Full Name</th>
                  <th className="py-2.5 px-3">Email</th>
                  <th className="py-2.5 px-3">Role</th>
                  <th className="py-2.5 px-3">Facility Scope</th>
                  <th className="py-2.5 px-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--color-border)]">
                {users.map((u) => (
                  <tr key={u.id}>
                    <td className="py-2.5 px-3 font-mono">{u.username}</td>
                    <td className="py-2.5 px-3 font-medium">{u.full_name}</td>
                    <td className="py-2.5 px-3">{u.email}</td>
                    <td className="py-2.5 px-3">
                      <Badge variant="teal">{u.role}</Badge>
                    </td>
                    <td className="py-2.5 px-3">{u.facility_name ?? 'All Facilities'}</td>
                    <td className="py-2.5 px-3">
                      <Badge variant={u.is_active ? 'success' : 'danger'}>
                        {u.is_active ? 'Active' : 'Disabled'}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <ConfirmDialog
        open={resetConfirmOpen}
        onClose={() => setResetConfirmOpen(false)}
        onConfirm={handleResetDemo}
        danger
        title="Reset Demo Dataset"
        message="This will restore all facilities, inventory batches, consumption logs, and transfers back to the original Medicine X / Y / Z demonstration baseline."
        confirmLabel="Reset Demo Data"
      />

      <Modal open={addUserOpen} onClose={() => setAddUserOpen(false)} title="Create User Account">
        <form onSubmit={handleCreateUser} className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium mb-1">Username</label>
              <input
                type="text"
                required
                value={newUser.username}
                onChange={(e) => setNewUser({ ...newUser, username: e.target.value })}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Full Name</label>
              <input
                type="text"
                required
                value={newUser.full_name}
                onChange={(e) => setNewUser({ ...newUser, full_name: e.target.value })}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Email</label>
              <input
                type="email"
                required
                value={newUser.email}
                onChange={(e) => setNewUser({ ...newUser, email: e.target.value })}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Password</label>
              <input
                type="password"
                required
                minLength={6}
                value={newUser.password}
                onChange={(e) => setNewUser({ ...newUser, password: e.target.value })}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Role</label>
              <select
                value={newUser.role}
                onChange={(e) => setNewUser({ ...newUser, role: e.target.value as UserRole })}
                className={INPUT_CLASS}
              >
                <option value="System Administrator">System Administrator</option>
                <option value="Supply Chain Manager">Supply Chain Manager</option>
                <option value="Facility Administrator">Facility Administrator</option>
                <option value="Inventory Operator">Inventory Operator</option>
              </select>
            </div>
            {(newUser.role === 'Facility Administrator' ||
              newUser.role === 'Inventory Operator') && (
              <div>
                <label className="block text-xs font-medium mb-1">Assigned Facility</label>
                <select
                  value={newUser.facility_id}
                  onChange={(e) =>
                    setNewUser({ ...newUser, facility_id: Number(e.target.value) })
                  }
                  className={INPUT_CLASS}
                >
                  {facilities.map((f) => (
                    <option key={f.id} value={f.id}>
                      {f.name}
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setAddUserOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary">
              Create User
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
