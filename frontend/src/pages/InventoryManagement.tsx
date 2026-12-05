import React, { useEffect, useMemo, useState } from 'react';
import {
  ArrowDownCircle,
  ArrowUpCircle,
  Edit3,
  Eye,
  Plus,
  Search,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { apiRequest } from '@/lib/api';
import type { FacilitySummary, InventoryRecord, Medicine, User } from '@/types';
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  ConfirmDialog,
  INPUT_CLASS,
  Modal,
  statusVariant,
} from '@/components/UI';

interface DetailPayload {
  facility: { id: number; code: string; name: string };
  medicine: Medicine;
  policy: {
    min_stock_threshold: number;
    safety_stock: number;
    lead_time_days: number;
    primary_supplier: string;
  };
  batches: {
    id: number;
    batch_number: string;
    available_quantity: number;
    reserved_quantity: number;
    usable_quantity: number;
    expiry_date: string;
    days_until_expiry: number;
    supplier: string;
  }[];
  consumption_history: {
    id: number;
    date: string;
    quantity: number;
    notes: string;
    recorded_by: string;
  }[];
}

export function InventoryManagement({
  user,
  facilities,
  initialSearch = '',
}: {
  user: User;
  facilities: FacilitySummary[];
  initialSearch?: string;
}) {
  const [records, setRecords] = useState<InventoryRecord[]>([]);
  const [medicines, setMedicines] = useState<Medicine[]>([]);
  const [search, setSearch] = useState(initialSearch);
  const [facilityFilter, setFacilityFilter] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('All');
  const [expiryFilter, setExpiryFilter] = useState('All');
  const [statusFilter, setStatusFilter] = useState('All');
  const [loading, setLoading] = useState(true);
  const [feedback, setFeedback] = useState<{ type: 'success' | 'danger'; msg: string } | null>(null);

  // Modals
  const [detailData, setDetailData] = useState<DetailPayload | null>(null);
  const [editTarget, setEditTarget] = useState<InventoryRecord | null>(null);
  const [consumeTarget, setConsumeTarget] = useState<InventoryRecord | null>(null);
  const [incomingOpen, setIncomingOpen] = useState(false);
  const [addMedOpen, setAddMedOpen] = useState(false);
  const [confirmSaveEdit, setConfirmSaveEdit] = useState(false);

  // Edit form
  const [editAvail, setEditAvail] = useState(0);
  const [editRes, setEditRes] = useState(0);
  const [editMin, setEditMin] = useState(20);
  const [editSafety, setEditSafety] = useState(10);

  // Consume form
  const [consumeQty, setConsumeQty] = useState(1);
  const [consumeNotes, setConsumeNotes] = useState('');

  // Incoming stock form
  const [incFacility, setIncFacility] = useState<number>(
    user.facility_id || (facilities[0]?.id ?? 1)
  );
  const [incMedicine, setIncMedicine] = useState<number>(1);
  const [incBatch, setIncBatch] = useState('');
  const [incQty, setIncQty] = useState(25);
  const [incExpiry, setIncExpiry] = useState('');
  const [incSupplier, setIncSupplier] = useState('MedCore Labs');
  const [incCost, setIncCost] = useState(15);

  // New Medicine form
  const [newMed, setNewMed] = useState({
    medicine_code: '',
    name: '',
    generic_name: '',
    category: 'Antibiotics',
    manufacturer: '',
    dosage: 'Oral Tablet',
    strength: '500 mg',
    unit_of_measurement: 'packs',
    unit_cost: 12,
    requires_cold_chain: false,
  });

  async function loadData() {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (facilityFilter) params.set('facility_id', facilityFilter);
      if (categoryFilter !== 'All') params.set('category', categoryFilter);
      if (expiryFilter !== 'All') params.set('expiry_window', expiryFilter);
      if (statusFilter !== 'All') params.set('stock_status', statusFilter);
      if (search.trim()) params.set('search', search.trim());

      const [recs, meds] = await Promise.all([
        apiRequest<InventoryRecord[]>(`/api/inventory/records?${params.toString()}`),
        apiRequest<Medicine[]>('/api/inventory/medicines'),
      ]);
      setRecords(recs);
      setMedicines(meds);
      if (meds.length > 0 && !meds.some((m) => m.id === incMedicine)) {
        setIncMedicine(meds[0].id);
      }
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadData();
  }, [facilityFilter, categoryFilter, expiryFilter, statusFilter, search]);

  const categories = useMemo(
    () => ['All', ...Array.from(new Set(medicines.map((m) => m.category))).sort()],
    [medicines]
  );

  async function openDetail(rec: InventoryRecord) {
    const res = await apiRequest<DetailPayload>(
      `/api/inventory/detail/${rec.facility_id}/${rec.medicine_id}`
    );
    setDetailData(res);
  }

  async function handleSaveEdit() {
    if (!editTarget) return;
    try {
      await apiRequest(`/api/inventory/batches/${editTarget.batch_id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          available_quantity: editAvail,
          reserved_quantity: editRes,
          min_stock_threshold: editMin,
          safety_stock: editSafety,
        }),
      });
      setConfirmSaveEdit(false);
      setEditTarget(null);
      setFeedback({ type: 'success', msg: 'Inventory batch updated and analytics recalculated.' });
      await loadData();
    } catch (err) {
      setConfirmSaveEdit(false);
      setFeedback({ type: 'danger', msg: err instanceof Error ? err.message : 'Update failed.' });
    }
  }

  async function handleConsume(e: React.FormEvent) {
    e.preventDefault();
    if (!consumeTarget) return;
    try {
      const res = await apiRequest<{ message: string; deducted_batches: string[] }>(
        '/api/inventory/consume',
        {
          method: 'POST',
          body: JSON.stringify({
            facility_id: consumeTarget.facility_id,
            medicine_id: consumeTarget.medicine_id,
            quantity: consumeQty,
            notes: consumeNotes,
          }),
        }
      );
      setConsumeTarget(null);
      setConsumeNotes('');
      setFeedback({
        type: 'success',
        msg: `${res.message} Batches: ${res.deducted_batches.join(', ')}`,
      });
      await loadData();
    } catch (err) {
      setFeedback({ type: 'danger', msg: err instanceof Error ? err.message : 'Consumption failed.' });
    }
  }

  async function handleIncoming(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiRequest('/api/inventory/incoming', {
        method: 'POST',
        body: JSON.stringify({
          facility_id: incFacility,
          medicine_id: incMedicine,
          batch_number: incBatch,
          quantity: incQty,
          expiry_date: incExpiry,
          supplier: incSupplier,
          unit_cost: incCost,
        }),
      });
      setIncomingOpen(false);
      setIncBatch('');
      setFeedback({ type: 'success', msg: 'Incoming stock batch recorded and analytics updated.' });
      await loadData();
    } catch (err) {
      setFeedback({ type: 'danger', msg: err instanceof Error ? err.message : 'Failed to record stock.' });
    }
  }

  async function handleCreateMedicine(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiRequest('/api/inventory/medicines', {
        method: 'POST',
        body: JSON.stringify(newMed),
      });
      setAddMedOpen(false);
      setFeedback({ type: 'success', msg: `Medicine ${newMed.name} added to master catalog.` });
      await loadData();
    } catch (err) {
      setFeedback({ type: 'danger', msg: err instanceof Error ? err.message : 'Failed to add medicine.' });
    }
  }

  const canCatalog = user.role !== 'Inventory Operator';

  return (
    <div className="space-y-6">
      {feedback && (
        <AlertBanner
          type={feedback.type}
          message={feedback.msg}
        />
      )}

      {/* Action & Filter Toolbar */}
      <Card>
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-3 flex-1">
            <div className="relative min-w-[220px] flex-1 max-w-xs">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-[var(--color-text-muted)]" />
              <input
                type="search"
                aria-label="Search inventory"
                placeholder="Search medicine, generic, batch..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className={`${INPUT_CLASS} pl-9`}
              />
            </div>

            {!user.facility_id && (
              <select
                aria-label="Filter by facility"
                value={facilityFilter}
                onChange={(e) => setFacilityFilter(e.target.value)}
                className={`${INPUT_CLASS} w-auto`}
              >
                <option value="">All Facilities</option>
                {facilities.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.code} — {f.city}
                  </option>
                ))}
              </select>
            )}

            <select
              aria-label="Filter by category"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className={`${INPUT_CLASS} w-auto`}
            >
              {categories.map((c) => (
                <option key={c} value={c}>
                  {c === 'All' ? 'All Categories' : c}
                </option>
              ))}
            </select>

            <select
              aria-label="Filter by expiry window"
              value={expiryFilter}
              onChange={(e) => setExpiryFilter(e.target.value)}
              className={`${INPUT_CLASS} w-auto`}
            >
              <option value="All">All Expiry Windows</option>
              <option value="Expired">Expired</option>
              <option value="0-7 days">0-7 days</option>
              <option value="8-15 days">8-15 days</option>
              <option value="16-30 days">16-30 days</option>
              <option value="31-60 days">31-60 days</option>
              <option value=">60 days">&gt;60 days</option>
            </select>

            <select
              aria-label="Filter by stock status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className={`${INPUT_CLASS} w-auto`}
            >
              <option value="All">All Stock Statuses</option>
              <option value="Healthy">Healthy</option>
              <option value="Low Stock">Low Stock</option>
              <option value="Critical">Critical</option>
              <option value="Out of Stock">Out of Stock</option>
            </select>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                const future = new Date(Date.now() + 180 * 86400000).toISOString().slice(0, 10);
                setIncExpiry(future);
                setIncomingOpen(true);
              }}
            >
              <ArrowDownCircle className="h-4 w-4" />
              Record Incoming Stock
            </Button>
            {canCatalog && (
              <Button variant="primary" size="sm" onClick={() => setAddMedOpen(true)}>
                <Plus className="h-4 w-4" />
                Add Medicine
              </Button>
            )}
          </div>
        </div>
      </Card>

      {/* Inventory Batch Table */}
      <Card className="p-0 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-[var(--color-border)] bg-[var(--color-surface-subtle)] text-[var(--color-text-muted)] uppercase tracking-wider">
                <th className="py-3 px-4">Medicine</th>
                <th className="py-3 px-3">Facility</th>
                <th className="py-3 px-3">Batch (FEFO)</th>
                <th className="py-3 px-3 text-right">Avail / Res</th>
                <th className="py-3 px-3 text-right">Min / Safety</th>
                <th className="py-3 px-3">Expiry</th>
                <th className="py-3 px-3">Status</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--color-border)]">
              {loading ? (
                <tr>
                  <td colSpan={8} className="p-6 text-center text-[var(--color-text-muted)]">
                    Loading batch inventory...
                  </td>
                </tr>
              ) : records.length === 0 ? (
                <tr>
                  <td colSpan={8} className="p-6 text-center text-[var(--color-text-muted)]">
                    No inventory batches match your filters.
                  </td>
                </tr>
              ) : (
                records.map((r) => (
                  <tr key={r.batch_id} className="hover:bg-[var(--color-surface-subtle)]">
                    <td className="py-3 px-4">
                      <p className="font-semibold text-[var(--color-text)]">{r.medicine_name}</p>
                      <p className="text-[11px] text-[var(--color-text-muted)]">
                        {r.medicine_code} • {r.generic_name} ({r.strength})
                      </p>
                    </td>
                    <td className="py-3 px-3">
                      <span className="font-medium">{r.facility_code}</span>
                      <p className="text-[11px] text-[var(--color-text-muted)]">{r.category}</p>
                    </td>
                    <td className="py-3 px-3">
                      <span className="font-mono font-medium">{r.batch_number}</span>
                      <p className="text-[11px] text-[var(--color-text-muted)]">{r.supplier}</p>
                    </td>
                    <td className="py-3 px-3 text-right">
                      <span className="font-semibold">
                        {r.available_quantity} {r.unit_of_measurement}
                      </span>
                      <p className="text-[11px] text-[var(--color-text-muted)]">
                        Res: {r.reserved_quantity}
                      </p>
                    </td>
                    <td className="py-3 px-3 text-right text-[var(--color-text-muted)]">
                      {r.min_stock_threshold} / {r.safety_stock}
                    </td>
                    <td className="py-3 px-3">
                      <span>{r.expiry_date}</span>
                      <p className="text-[11px] text-[var(--color-text-muted)]">
                        {r.days_until_expiry < 0
                          ? `Expired ${Math.abs(r.days_until_expiry)}d ago`
                          : `${r.days_until_expiry}d left`}
                      </p>
                    </td>
                    <td className="py-3 px-3">
                      <div className="flex flex-col gap-1 items-start">
                        <Badge variant={statusVariant(r.stock_status)}>{r.stock_status}</Badge>
                        {r.days_until_expiry <= 30 && (
                          <Badge variant={r.days_until_expiry < 0 ? 'danger' : 'warning'}>
                            {r.expiry_window}
                          </Badge>
                        )}
                      </div>
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex items-center justify-end gap-1.5">
                        <Button
                          variant="ghost"
                          size="sm"
                          title="View Details & Consumption History"
                          onClick={() => openDetail(r)}
                        >
                          <Eye className="h-3.5 w-3.5" />
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          title="Record FEFO Consumption"
                          disabled={r.usable_quantity <= 0 || r.days_until_expiry < 0}
                          onClick={() => {
                            setConsumeTarget(r);
                            setConsumeQty(1);
                          }}
                        >
                          <ArrowUpCircle className="h-3.5 w-3.5" />
                          Dispense
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          title="Edit Batch & Policy"
                          onClick={() => {
                            setEditTarget(r);
                            setEditAvail(r.available_quantity);
                            setEditRes(r.reserved_quantity);
                            setEditMin(r.min_stock_threshold);
                            setEditSafety(r.safety_stock);
                          }}
                        >
                          <Edit3 className="h-3.5 w-3.5" />
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Medicine & FEFO Detail Modal */}
      <Modal
        open={!!detailData}
        onClose={() => setDetailData(null)}
        title={detailData ? `${detailData.medicine.name} — ${detailData.facility.name}` : ''}
        subtitle={
          detailData
            ? `${detailData.medicine.generic_name} • ${detailData.medicine.manufacturer} • ${detailData.medicine.dosage} (${detailData.medicine.strength})`
            : ''
        }
        maxWidth="max-w-3xl"
      >
        {detailData && (
          <div className="space-y-5">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <div className="rounded-lg border border-[var(--color-border)] p-3">
                <p className="text-[var(--color-text-muted)]">Min Threshold</p>
                <p className="text-base font-bold mt-1">{detailData.policy.min_stock_threshold}</p>
              </div>
              <div className="rounded-lg border border-[var(--color-border)] p-3">
                <p className="text-[var(--color-text-muted)]">Safety Stock</p>
                <p className="text-base font-bold mt-1">{detailData.policy.safety_stock}</p>
              </div>
              <div className="rounded-lg border border-[var(--color-border)] p-3">
                <p className="text-[var(--color-text-muted)]">Lead Time</p>
                <p className="text-base font-bold mt-1">{detailData.policy.lead_time_days} days</p>
              </div>
              <div className="rounded-lg border border-[var(--color-border)] p-3">
                <p className="text-[var(--color-text-muted)]">Cold Chain</p>
                <p className="text-base font-bold mt-1">
                  {detailData.medicine.requires_cold_chain ? 'Required (2–8°C)' : 'Ambient'}
                </p>
              </div>
            </div>

            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--color-text-muted)] mb-2">
                Batch-Level FEFO Breakdown (Ordered by Earliest Expiry)
              </h3>
              <div className="overflow-x-auto rounded-lg border border-[var(--color-border)]">
                <table className="w-full text-xs text-left">
                  <thead className="bg-[var(--color-surface-subtle)] border-b border-[var(--color-border)]">
                    <tr>
                      <th className="p-2.5">Batch</th>
                      <th className="p-2.5 text-right">Available</th>
                      <th className="p-2.5 text-right">Reserved</th>
                      <th className="p-2.5 text-right">Usable</th>
                      <th className="p-2.5">Expiry Date</th>
                      <th className="p-2.5">Supplier</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--color-border)]">
                    {detailData.batches.map((b) => (
                      <tr key={b.id}>
                        <td className="p-2.5 font-mono">{b.batch_number}</td>
                        <td className="p-2.5 text-right">{b.available_quantity}</td>
                        <td className="p-2.5 text-right">{b.reserved_quantity}</td>
                        <td className="p-2.5 text-right font-semibold">{b.usable_quantity}</td>
                        <td className="p-2.5">
                          {b.expiry_date} ({b.days_until_expiry}d)
                        </td>
                        <td className="p-2.5">{b.supplier}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--color-text-muted)] mb-2">
                Consumption History (Last 60 Days)
              </h3>
              {detailData.consumption_history.length === 0 ? (
                <p className="text-xs text-[var(--color-text-muted)]">
                  No consumption logs recorded for this facility and medicine yet.
                </p>
              ) : (
                <div className="h-44">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={detailData.consumption_history}>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                      <XAxis dataKey="date" tick={{ fontSize: 10 }} minTickGap={14} />
                      <YAxis tick={{ fontSize: 10 }} />
                      <Tooltip />
                      <Bar dataKey="quantity" name="Consumed" fill="#0d9488" radius={[3, 3, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </div>
        )}
      </Modal>

      {/* Edit Batch Modal + Confirmation */}
      <Modal
        open={!!editTarget}
        onClose={() => setEditTarget(null)}
        title={`Edit Batch ${editTarget?.batch_number ?? ''}`}
        subtitle={`${editTarget?.medicine_name ?? ''} at ${editTarget?.facility_name ?? ''}`}
        maxWidth="max-w-md"
      >
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium mb-1">Available Quantity</label>
              <input
                type="number"
                min={0}
                value={editAvail}
                onChange={(e) => setEditAvail(Number(e.target.value))}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Reserved Quantity</label>
              <input
                type="number"
                min={0}
                max={editAvail}
                value={editRes}
                onChange={(e) => setEditRes(Number(e.target.value))}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Min Threshold</label>
              <input
                type="number"
                min={0}
                value={editMin}
                onChange={(e) => setEditMin(Number(e.target.value))}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Safety Stock</label>
              <input
                type="number"
                min={0}
                value={editSafety}
                onChange={(e) => setEditSafety(Number(e.target.value))}
                className={INPUT_CLASS}
              />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setEditTarget(null)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={() => setConfirmSaveEdit(true)}>
              Review &amp; Save
            </Button>
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        open={confirmSaveEdit}
        onClose={() => setConfirmSaveEdit(false)}
        onConfirm={handleSaveEdit}
        title="Confirm Inventory Modification"
        message={`Update batch ${editTarget?.batch_number ?? ''} to ${editAvail} available (${editRes} reserved) and recalculate all predictions?`}
        confirmLabel="Apply Update"
      />

      {/* Record FEFO Consumption Modal */}
      <Modal
        open={!!consumeTarget}
        onClose={() => setConsumeTarget(null)}
        title="Record Medicine Consumption (FEFO)"
        subtitle={`${consumeTarget?.medicine_name ?? ''} at ${consumeTarget?.facility_name ?? ''}`}
        maxWidth="max-w-md"
      >
        <form onSubmit={handleConsume} className="space-y-4">
          <AlertBanner
            type="info"
            message={`FEFO deducts from the earliest-expiring non-expired batch automatically. Total usable in batch: ${consumeTarget?.usable_quantity ?? 0}.`}
          />
          <div>
            <label className="block text-xs font-medium mb-1">Quantity Consumed</label>
            <input
              type="number"
              required
              min={1}
              value={consumeQty}
              onChange={(e) => setConsumeQty(Number(e.target.value))}
              className={INPUT_CLASS}
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Clinical / Ward Notes</label>
            <input
              type="text"
              value={consumeNotes}
              onChange={(e) => setConsumeNotes(e.target.value)}
              placeholder="e.g., ICU dispensing"
              className={INPUT_CLASS}
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setConsumeTarget(null)}>
              Cancel
            </Button>
            <Button type="submit" variant="secondary">
              Confirm Dispensing
            </Button>
          </div>
        </form>
      </Modal>

      {/* Record Incoming Stock Modal */}
      <Modal
        open={incomingOpen}
        onClose={() => setIncomingOpen(false)}
        title="Record Incoming Stock Batch"
        maxWidth="max-w-lg"
      >
        <form onSubmit={handleIncoming} className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium mb-1">Facility</label>
              <select
                value={incFacility}
                disabled={!!user.facility_id}
                onChange={(e) => setIncFacility(Number(e.target.value))}
                className={INPUT_CLASS}
              >
                {facilities.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Medicine</label>
              <select
                value={incMedicine}
                onChange={(e) => setIncMedicine(Number(e.target.value))}
                className={INPUT_CLASS}
              >
                {medicines.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Batch Number</label>
              <input
                type="text"
                required
                value={incBatch}
                onChange={(e) => setIncBatch(e.target.value)}
                placeholder="e.g., BATCH-2026-99"
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Quantity</label>
              <input
                type="number"
                required
                min={1}
                value={incQty}
                onChange={(e) => setIncQty(Number(e.target.value))}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Expiry Date</label>
              <input
                type="date"
                required
                value={incExpiry}
                onChange={(e) => setIncExpiry(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Supplier</label>
              <input
                type="text"
                required
                value={incSupplier}
                onChange={(e) => setIncSupplier(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Unit Cost ($)</label>
              <input
                type="number"
                step="0.01"
                min={0.1}
                required
                value={incCost}
                onChange={(e) => setIncCost(Number(e.target.value))}
                className={INPUT_CLASS}
              />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setIncomingOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="secondary">
              Add Stock Batch
            </Button>
          </div>
        </form>
      </Modal>

      {/* Add New Medicine Modal */}
      <Modal
        open={addMedOpen}
        onClose={() => setAddMedOpen(false)}
        title="Add New Medicine to Catalog"
        maxWidth="max-w-lg"
      >
        <form onSubmit={handleCreateMedicine} className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium mb-1">Medicine Code / ID</label>
              <input
                type="text"
                required
                placeholder="e.g., MED-16"
                value={newMed.medicine_code}
                onChange={(e) => setNewMed({ ...newMed, medicine_code: e.target.value })}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Medicine Name</label>
              <input
                type="text"
                required
                value={newMed.name}
                onChange={(e) => setNewMed({ ...newMed, name: e.target.value })}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Generic Name</label>
              <input
                type="text"
                required
                value={newMed.generic_name}
                onChange={(e) => setNewMed({ ...newMed, generic_name: e.target.value })}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Category</label>
              <input
                type="text"
                required
                value={newMed.category}
                onChange={(e) => setNewMed({ ...newMed, category: e.target.value })}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Manufacturer</label>
              <input
                type="text"
                required
                value={newMed.manufacturer}
                onChange={(e) => setNewMed({ ...newMed, manufacturer: e.target.value })}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Dosage Form</label>
              <input
                type="text"
                required
                value={newMed.dosage}
                onChange={(e) => setNewMed({ ...newMed, dosage: e.target.value })}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Strength</label>
              <input
                type="text"
                required
                value={newMed.strength}
                onChange={(e) => setNewMed({ ...newMed, strength: e.target.value })}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Unit of Measurement</label>
              <input
                type="text"
                required
                value={newMed.unit_of_measurement}
                onChange={(e) => setNewMed({ ...newMed, unit_of_measurement: e.target.value })}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Unit Cost ($)</label>
              <input
                type="number"
                step="0.01"
                min={0.1}
                required
                value={newMed.unit_cost}
                onChange={(e) => setNewMed({ ...newMed, unit_cost: Number(e.target.value) })}
                className={INPUT_CLASS}
              />
            </div>
            <label className="flex items-center gap-2 text-xs font-medium pt-5">
              <input
                type="checkbox"
                checked={newMed.requires_cold_chain}
                onChange={(e) =>
                  setNewMed({ ...newMed, requires_cold_chain: e.target.checked })
                }
              />
              Requires Cold-Chain Transport
            </label>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setAddMedOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary">
              Create Medicine
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
