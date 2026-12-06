import { describe, expect, it, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { statusVariant, AlertBanner, StatCard } from '@/components/UI';
import { LoginScreen } from '@/components/LoginScreen';
import { apiRequest, getStoredToken, setStoredToken } from '@/lib/api';

describe('UI utilities and components', () => {
  it('maps operational statuses to accessible badge variants', () => {
    expect(statusVariant('Critical')).toBe('danger');
    expect(statusVariant('Expired')).toBe('danger');
    expect(statusVariant('Pending Approval')).toBe('warning');
    expect(statusVariant('In Transit')).toBe('info');
    expect(statusVariant('Healthy')).toBe('success');
    expect(statusVariant('Completed')).toBe('success');
  });

  it('renders AlertBanner with polite live region and StatCard metrics', () => {
    render(
      <div>
        <AlertBanner type="warning" title="Expiry Notice" message="27 units at risk" />
        <StatCard label="Healthcare Facilities" value={5} icon={<span aria-hidden="true">H</span>} />
      </div>
    );
    const status = screen.getByRole('status');
    expect(status).toHaveAttribute('aria-live', 'polite');
    expect(screen.getByText('Expiry Notice')).toBeInTheDocument();
    expect(screen.getByText('5')).toBeInTheDocument();
  });
});

describe('API client & LoginScreen', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it('attaches Bearer token and clears storage on 401', async () => {
    setStoredToken('sample-jwt');
    expect(getStoredToken()).toBe('sample-jwt');

    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      status: 401,
      json: async () => ({ detail: 'Unauthorized' }),
    });
    vi.stubGlobal('fetch', fetchMock);

    await expect(apiRequest('/api/auth/me')).rejects.toThrow('Unauthorized');
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/auth/me',
      expect.objectContaining({
        headers: expect.objectContaining({
          Authorization: 'Bearer sample-jwt',
        }),
      })
    );
    expect(getStoredToken()).toBeNull();
  });

  it('renders accessible LoginScreen without prefilled password and submits login', async () => {
    const onLogin = vi.fn();
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        access_token: 'tok-123',
        user: {
          id: 1,
          username: 'admin',
          full_name: 'Dr. Priya Menon',
          email: 'admin@medibridge-demo.org',
          role: 'System Administrator',
          facility_id: null,
          facility_name: null,
          is_active: true,
        },
      }),
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<LoginScreen onLogin={onLogin} />);
    const usernameInput = screen.getByLabelText('Username') as HTMLInputElement;
    const passwordInput = screen.getByLabelText('Password') as HTMLInputElement;
    expect(usernameInput.value).toBe('');
    expect(passwordInput.value).toBe('');

    fireEvent.click(screen.getByText('System Administrator'));
    await vi.waitFor(() => {
      expect(onLogin).toHaveBeenCalledTimes(1);
    });
    expect(getStoredToken()).toBe('tok-123');
  });
});
