import React, { useEffect, useState } from 'react';
import { ArrowLeft, Building2, Mail, MapPin, Phone, Plus } from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { apiRequest } from '@/lib/api';
import type {
  ExpiryRisk,
  FacilitySummary,
  RedistributionRecommendation,
  StockoutPrediction,
  User,
} from '@/types';
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  INPUT_CLASS,
  Modal,
  statusVariant,
} from '@/components/UI';

interface FacilityDetailPayload {
  facility: FacilitySummary;
  inventory_overview: StockoutPrediction[];
  critical_stock: StockoutPrediction[];
  surplus_medicines: RedistributionRecommendation[];
  expiry_risks: ExpiryRisk[];
  consumption_trends: { date: string; label: string; units: number }[];
  incoming_transfers: {
    id: number;
    transfer_code: string;
    medicine_name: string;
    counterparty: string;
    quantity: number;
    status: string;
  }[];
  outgoing_transfers: {
    id: number;
    transfer_code: string;
    medicine_name: string;
    counterparty: string;
    quantity: number;
    status: string;
  }[];
  procurement_activity: {
    id: number;
    po_number: string;
    medicine_name: string;
    quantity: number;
    supplier: string;
    status: string;
    expected_delivery_date: string;
  }[];
}

export function HealthcareFacilities({
  user,
  facilities,
  initialFacilityId,
  onFacilitiesChanged,
}: {
  user: User;
  facilities: FacilitySummary[];
  initialFacilityId?: number | null;
  onFacilitiesChanged: () => void;
}) {
  const [selectedId, setSelectedId] = useState<number | null>(initialFacilityId ?? null);
  const [detail, setDetail] = useState<FacilityDetailPayload | null>(null);
  const [addOpen, setAddOpen] = useState(false);
  const [feedback, setFeedback] = useState<{ type: 'success' | 'danger'; msg: string } | null>(null);

  const [newFac, setNewFac] = useState({
    code: '',
    name: '',
    facility_type: 'Hospital',
    address: '',
    city: '',
    state: '',
    contact_name: '',
    contact_phone: '',
    contact_email: '',
    storage_capacity_units: 10000,
    supported_categories: 'All',
  });

  useEffect(() => {
    if (initialFacilityId) setSelectedId(initialFacilityId);
  }, [initialFacilityId]);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    apiRequest<FacilityDetailPayload>(`/api/facilities/${selectedId}`).then(setDetail);
  }, [selectedId]);

  async function handleCreateFacility(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiRequest('/api/facilities', {
        method: 'POST',
        body: JSON.stringify(newFac),
      });
      setAddOpen(false);
      setFeedback({ type: 'success', msg: `Facility ${newFac.name} added to network.` });
      onFacilitiesChanged();
    } catch (err) {
      setFeedback({ type: 'danger', msg: err instanceof Error ? err.message : 'Failed.' });
    }
  }

  if (selectedId && detail) {
    const f = detail.facility;
    return (
      <div className="space-y-6">
        <div className="flex items-center justify-between gap-4">
          <Button variant="outline" size="sm" onClick={() => setSelectedId(null)}>
            <ArrowLeft className="h-4 w-4" />
            All Facilities
          </Button>
          <Badge variant={statusVariant(f.status)}>{f.status}</Badge>
        </div>

        <Card>
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div>
              <p className="text-xs font-mono text-[var(--color-teal)]">{f.code}</p>
              <h2 className="text-xl font-bold mt-0.5">{f.name}</h2>
              <p className="text-xs text-[var(--color-text-muted)] mt-1">
                {f.facility_type} • {f.address}, {f.city}, {f.state}
              </p>
            </div>
            <div className="text-xs space-y-1 text-[var(--color-text-muted)]">
              <p>
                <strong>Contact:</strong> {f.contact_name}
              </p>
              <p>
                <strong>Phone:</strong> {f.contact_phone} • <strong>Email:</strong>{' '}
                {f.contact_email}
              </p>
              <p>
                <strong>Capacity:</strong> {f.storage_capacity_units.toLocaleString()} units •{' '}
                <strong>Categories:</strong> {f.supported_categories}
              </p>
            </div>
          </div>
        </Card>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Card>
            <h3 className="text-sm font-semibold">30-Day Consumption Trend</h3>
            <div className="h-56 mt-3">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={detail.consumption_trends}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                  <XAxis dataKey="label" tick={{ fontSize: 10 }} minTickGap={14} />
                  <YAxis tick={{ fontSize: 10 }} />
                  <Tooltip />
                  <Area
                    type="monotone"
                    dataKey="units"
                    stroke="#0d9488"
                    fill="#0d9488"
                    fillOpacity={0.2}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <Card>
            <h3 className="text-sm font-semibold">Critical &amp; Shortage Risks</h3>
            <div className="mt-3 space-y-2 max-h-56 overflow-y-auto">
              {detail.critical_stock.length === 0 ? (
                <p className="text-xs text-[var(--color-text-muted)]">No shortage risks.</p>
              ) : (
                detail.critical_stock.map((p) => (
                  <div
                    key={p.medicine_id}
                    className="flex items-center justify-between rounded-lg border border-[var(--color-border)] p-2.5 text-xs"
                  >
                    <div>
                      <p className="font-semibold">{p.medicine_name}</p>
                      <p className="text-[11px] text-[var(--color-text-muted)]">
                        {p.usable_stock} {p.unit_of_measurement} • {p.days_of_inventory ?? '—'}d remaining
                      </p>
                    </div>
                    <Badge variant={statusVariant(p.shortage_risk)}>{p.shortage_risk}</Badge>
                  </div>
                ))
              )}
            </div>
          </Card>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <Card>
            <h3 className="text-sm font-semibold">Surplus Medicines</h3>
            <div className="mt-3 space-y-2 text-xs">
              {detail.surplus_medicines.length === 0 ? (
                <p className="text-[var(--color-text-muted)]">No transferable surplus identified.</p>
              ) : (
                detail.surplus_medicines.map((s) => (
                  <div
                    key={s.recommendation_key}
                    className="rounded-lg border border-[var(--color-border)] p-2.5"
                  >
                    <p className="font-semibold">{s.medicine_name}</p>
                    <p className="text-[var(--color-text-muted)]">
                      {s.available_donor_surplus} surplus • Can send {s.recommended_transfer_quantity} to{' '}
                      {s.destination_facility_code}
                    </p>
                  </div>
                ))
              )}
            </div>
          </Card>

          <Card>
            <h3 className="text-sm font-semibold">Expiry Risks</h3>
            <div className="mt-3 space-y-2 text-xs">
              {detail.expiry_risks.length === 0 ? (
                <p className="text-[var(--color-text-muted)]">No batches at expiry risk.</p>
              ) : (
                detail.expiry_risks.map((e) => (
                  <div
                    key={e.batch_id}
                    className="rounded-lg border border-[var(--color-border)] p-2.5"
                  >
                    <p className="font-semibold">
                      {e.medicine_name} ({e.batch_number})
                    </p>
                    <p className="text-[var(--color-text-muted)]">
                      {e.estimated_units_at_risk} units at risk • {e.days_until_expiry}d left
                    </p>
                  </div>
                ))
              )}
            </div>
          </Card>

          <Card>
            <h3 className="text-sm font-semibold">Transfers &amp; Procurement</h3>
            <div className="mt-3 space-y-2 text-xs">
              {detail.incoming_transfers.map((t) => (
                <div key={`in-${t.id}`} className="rounded-lg border border-[var(--color-border)] p-2">
                  <p className="font-medium">
                    IN {t.transfer_code}: {t.medicine_name} (+{t.quantity})
                  </p>
                  <Badge variant={statusVariant(t.status)}>{t.status}</Badge>
                </div>
              ))}
              {detail.outgoing_transfers.map((t) => (
                <div key={`out-${t.id}`} className="rounded-lg border border-[var(--color-border)] p-2">
                  <p className="font-medium">
                    OUT {t.transfer_code}: {t.medicine_name} (-{t.quantity})
                  </p>
                  <Badge variant={statusVariant(t.status)}>{t.status}</Badge>
                </div>
              ))}
              {detail.procurement_activity.map((po) => (
                <div key={`po-${po.id}`} className="rounded-lg border border-[var(--color-border)] p-2">
                  <p className="font-medium">
                    {po.po_number}: {po.medicine_name} ({po.quantity})
                  </p>
                  <Badge variant={statusVariant(po.status)}>{po.status}</Badge>
                </div>
              ))}
            </div>
          </Card>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {feedback && <AlertBanner type={feedback.type} message={feedback.msg} />}

      <div className="flex items-center justify-between gap-4">
        <p className="text-sm text-[var(--color-text-muted)]">
          Connected healthcare facilities across the regional supply network. Select any facility for full operational telemetry.
        </p>
        {user.role === 'System Administrator' && (
          <Button variant="primary" size="sm" onClick={() => setAddOpen(true)}>
            <Plus className="h-4 w-4" />
            Add Facility
          </Button>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {facilities.map((f) => (
          <Card key={f.id} className="flex flex-col justify-between gap-4">
            <div>
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <div className="h-9 w-9 rounded-lg bg-[var(--color-teal-soft)] text-[var(--color-teal)] flex items-center justify-center">
                    <Building2 className="h-5 w-5" />
                  </div>
                  <div>
                    <p className="text-[11px] font-mono text-[var(--color-teal)]">{f.code}</p>
                    <h2 className="text-sm font-bold">{f.name}</h2>
                  </div>
                </div>
                <Badge variant={statusVariant(f.status)}>{f.status}</Badge>
              </div>

              <div className="mt-3 space-y-1 text-xs text-[var(--color-text-muted)]">
                <p className="flex items-center gap-1.5">
                  <MapPin className="h-3.5 w-3.5" />
                  {f.facility_type} • {f.city}, {f.state}
                </p>
                <p className="flex items-center gap-1.5">
                  <Phone className="h-3.5 w-3.5" />
                  {f.contact_name} ({f.contact_phone})
                </p>
                <p className="flex items-center gap-1.5">
                  <Mail className="h-3.5 w-3.5" />
                  {f.contact_email}
                </p>
              </div>

              <div className="mt-4 grid grid-cols-3 gap-2 rounded-lg border border-[var(--color-border)] bg-[var(--color-surface-subtle)] p-2.5 text-center text-xs">
                <div>
                  <p className="text-[10px] text-[var(--color-text-muted)]">Total Units</p>
                  <p className="font-bold">{f.total_units}</p>
                </div>
                <div>
                  <p className="text-[10px] text-[var(--color-text-muted)]">Shortage Risks</p>
                  <p className="font-bold text-red-600">{f.critical_count}</p>
                </div>
                <div>
                  <p className="text-[10px] text-[var(--color-text-muted)]">Surplus Routes</p>
                  <p className="font-bold text-[var(--color-teal)]">{f.surplus_opportunities}</p>
                </div>
              </div>
            </div>

            <Button variant="outline" size="sm" onClick={() => setSelectedId(f.id)}>
              Inspect Facility Telemetry
            </Button>
          </Card>
        ))}
      </div>

      <Modal open={addOpen} onClose={() => setAddOpen(false)} title="Register Healthcare Facility">
        <form onSubmit={handleCreateFacility} className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium mb-1">Facility Code</label>
              <input
                type="text"
                required
                placeholder="e.g., FAC-F"
                value={newFac.code}
                onChange={(e) => setNewFac({ ...newFac, code: e.target.value })}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Facility Name</label>
              <input
                type="text"
                required
                value={newFac.name}
                onChange={(e) => setNewFac({ ...newFac, name: e.target.value })}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Facility Type</label>
              <select
                value={newFac.facility_type}
                onChange={(e) => setNewFac({ ...newFac, facility_type: e.target.value })}
                className={INPUT_CLASS}
              >
                <option value="Hospital">Hospital</option>
                <option value="Primary Health Centre">Primary Health Centre</option>
                <option value="Community Health Centre">Community Health Centre</option>
                <option value="Clinic">Clinic</option>
                <option value="Government Medical Store">Government Medical Store</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Storage Capacity (units)</label>
              <input
                type="number"
                min={100}
                required
                value={newFac.storage_capacity_units}
                onChange={(e) =>
                  setNewFac({ ...newFac, storage_capacity_units: Number(e.target.value) })
                }
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Address</label>
              <input
                type="text"
                required
                value={newFac.address}
                onChange={(e) => setNewFac({ ...newFac, address: e.target.value })}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">City</label>
              <input
                type="text"
                required
                value={newFac.city}
                onChange={(e) => setNewFac({ ...newFac, city: e.target.value })}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">State</label>
              <input
                type="text"
                required
                value={newFac.state}
                onChange={(e) => setNewFac({ ...newFac, state: e.target.value })}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Contact Name</label>
              <input
                type="text"
                required
                value={newFac.contact_name}
                onChange={(e) => setNewFac({ ...newFac, contact_name: e.target.value })}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Contact Phone</label>
              <input
                type="text"
                required
                value={newFac.contact_phone}
                onChange={(e) => setNewFac({ ...newFac, contact_phone: e.target.value })}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Contact Email</label>
              <input
                type="email"
                required
                value={newFac.contact_email}
                onChange={(e) => setNewFac({ ...newFac, contact_email: e.target.value })}
                className={INPUT_CLASS}
              />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setAddOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary">
              Register Facility
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
