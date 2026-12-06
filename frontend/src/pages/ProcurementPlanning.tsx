import { useEffect, useState } from 'react';
import { CheckCircle2, ClipboardCheck, Download, ShoppingCart } from 'lucide-react';
import { apiRequest, downloadCsvReport } from '@/lib/api';
import type {
  FacilitySummary,
  ProcurementPlanItem,
  PurchaseOrder,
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

export function ProcurementPlanning({
  user,
  facilities,
}: {
  user: User;
  facilities: FacilitySummary[];
}) {
  const [facilityFilter, setFacilityFilter] = useState('');
  const [plans, setPlans] = useState<ProcurementPlanItem[]>([]);
  const [totalCost, setTotalCost] = useState(0);
  const [orders, setOrders] = useState<PurchaseOrder[]>([]);
  const [feedback, setFeedback] = useState<{ type: 'success' | 'danger'; msg: string } | null>(null);

  // Create PO modal from plan
  const [poTarget, setPoTarget] = useState<ProcurementPlanItem | null>(null);
  const [poQty, setPoQty] = useState(0);
  const [poSupplier, setPoSupplier] = useState('');
  const [poDate, setPoDate] = useState('');

  async function loadAll() {
    const qs = facilityFilter ? `?facility_id=${facilityFilter}` : '';
    const [planRes, poRes] = await Promise.all([
      apiRequest<{ plans: ProcurementPlanItem[]; total_estimated_cost: number }>(
        `/api/procurement/plan${qs}`
      ),
      apiRequest<PurchaseOrder[]>(`/api/procurement/orders${qs}`),
    ]);
    setPlans(planRes.plans);
    setTotalCost(planRes.total_estimated_cost);
    setOrders(poRes);
  }

  useEffect(() => {
    loadAll();
  }, [facilityFilter]);

  const canCreatePO = user.role !== 'Inventory Operator';
  const canApprovePO =
    user.role === 'System Administrator' || user.role === 'Supply Chain Manager';

  async function createPO() {
    if (!poTarget) return;
    try {
      await apiRequest('/api/procurement/orders', {
        method: 'POST',
        body: JSON.stringify({
          facility_id: poTarget.facility_id,
          medicine_id: poTarget.medicine_id,
          quantity: poQty,
          supplier: poSupplier,
          unit_cost: poTarget.unit_cost,
          expected_delivery_date: poDate,
          notes: `Generated from AI procurement plan (${poTarget.priority} priority)`,
        }),
      });
      setPoTarget(null);
      setFeedback({ type: 'success', msg: 'Purchase order created.' });
      await loadAll();
    } catch (err) {
      setFeedback({ type: 'danger', msg: err instanceof Error ? err.message : 'PO failed.' });
    }
  }

  async function transitionPO(po: PurchaseOrder, nextStatus: string) {
    try {
      await apiRequest(`/api/procurement/orders/${po.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ status: nextStatus }),
      });
      setFeedback({
        type: 'success',
        msg:
          nextStatus === 'Received'
            ? `PO ${po.po_number} received into facility inventory!`
            : `PO ${po.po_number} updated to ${nextStatus}.`,
      });
      await loadAll();
    } catch (err) {
      setFeedback({ type: 'danger', msg: err instanceof Error ? err.message : 'Update failed.' });
    }
  }

  return (
    <div className="space-y-6">
      {feedback && <AlertBanner type={feedback.type} message={feedback.msg} />}

      <AlertBanner
        type="info"
        title="Procurement Formula & Unapproved-Transfer Safeguard"
        message="Target Inventory = Forecast Demand (Lead Time + Review Period) + Safety Stock. Recommended Order = max(0, Target − Usable Stock − Confirmed Incoming Supply). Suggested or Pending Approval transfers are explicitly excluded until authorized."
      />

      <Card>
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <select
              aria-label="Filter procurement by facility"
              value={facilityFilter}
              onChange={(e) => setFacilityFilter(e.target.value)}
              className={`${INPUT_CLASS} w-auto`}
            >
              <option value="">All Facilities</option>
              {facilities.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.name}
                </option>
              ))}
            </select>
            <div className="text-xs">
              <span className="text-[var(--color-text-muted)]">Estimated Plan Total: </span>
              <strong className="text-sm">${totalCost.toLocaleString()}</strong>
            </div>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={() => downloadCsvReport('procurement', facilityFilter ? Number(facilityFilter) : null)}
          >
            <Download className="h-4 w-4" />
            Export Procurement Plan (CSV)
          </Button>
        </div>
      </Card>

      {/* Recommended Procurement Table */}
      <Card className="p-0 overflow-hidden">
        <div className="border-b border-[var(--color-border)] px-4 py-3 flex items-center justify-between">
          <h2 className="text-sm font-semibold">Recommended Replenishment Orders</h2>
          <Badge variant="teal">{plans.length} Items</Badge>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-[var(--color-border)] bg-[var(--color-surface-subtle)] text-[var(--color-text-muted)] uppercase tracking-wider">
                <th className="py-3 px-4">Medicine</th>
                <th className="py-3 px-3">Facility</th>
                <th className="py-3 px-3 text-right">Current</th>
                <th className="py-3 px-3 text-right">Forecast Demand</th>
                <th className="py-3 px-3 text-right">Safety / Lead</th>
                <th className="py-3 px-3 text-right">Order Qty</th>
                <th className="py-3 px-3">Order By</th>
                <th className="py-3 px-3">Priority</th>
                <th className="py-3 px-3 text-right">Est. Cost</th>
                <th className="py-3 px-4 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--color-border)]">
              {plans.map((p) => (
                <tr
                  key={`${p.facility_id}-${p.medicine_id}`}
                  className="hover:bg-[var(--color-surface-subtle)]"
                >
                  <td className="py-3 px-4">
                    <p className="font-semibold">{p.medicine_name}</p>
                    {p.pending_unapproved_transfers > 0 && (
                      <p className="text-[11px] text-amber-700 dark:text-amber-400">
                        Excludes {p.pending_unapproved_transfers} unapproved transfer(s)
                      </p>
                    )}
                  </td>
                  <td className="py-3 px-3">{p.facility_name}</td>
                  <td className="py-3 px-3 text-right">
                    {p.current_inventory} {p.unit_of_measurement}
                  </td>
                  <td className="py-3 px-3 text-right">
                    {p.forecast_demand} ({p.planning_horizon_days}d)
                  </td>
                  <td className="py-3 px-3 text-right">
                    {p.safety_stock} / {p.lead_time_days}d
                  </td>
                  <td className="py-3 px-3 text-right font-bold text-[var(--color-teal)]">
                    {p.recommended_order_quantity} {p.unit_of_measurement}
                  </td>
                  <td className="py-3 px-3">{p.suggested_procurement_date}</td>
                  <td className="py-3 px-3">
                    <Badge variant={statusVariant(p.priority)}>{p.priority}</Badge>
                  </td>
                  <td className="py-3 px-3 text-right font-medium">
                    ${p.estimated_purchasing_cost.toLocaleString()}
                  </td>
                  <td className="py-3 px-4 text-right">
                    {canCreatePO && (
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => {
                          setPoTarget(p);
                          setPoQty(p.recommended_order_quantity);
                          setPoSupplier(p.supplier);
                          const eta = new Date(Date.now() + p.lead_time_days * 86400000)
                            .toISOString()
                            .slice(0, 10);
                          setPoDate(eta);
                        }}
                      >
                        <ShoppingCart className="h-3.5 w-3.5" />
                        Create PO
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Active Purchase Orders */}
      <Card className="p-0 overflow-hidden">
        <div className="border-b border-[var(--color-border)] px-4 py-3">
          <h2 className="text-sm font-semibold">Purchase Orders &amp; Replenishment Pipeline</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-[var(--color-border)] bg-[var(--color-surface-subtle)] text-[var(--color-text-muted)] uppercase tracking-wider">
                <th className="py-3 px-4">PO Number</th>
                <th className="py-3 px-3">Facility</th>
                <th className="py-3 px-3">Medicine</th>
                <th className="py-3 px-3 text-right">Quantity</th>
                <th className="py-3 px-3">Supplier</th>
                <th className="py-3 px-3">ETA</th>
                <th className="py-3 px-3">Status</th>
                <th className="py-3 px-3 text-right">Cost</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--color-border)]">
              {orders.map((po) => (
                <tr key={po.id} className="hover:bg-[var(--color-surface-subtle)]">
                  <td className="py-3 px-4 font-mono font-medium">{po.po_number}</td>
                  <td className="py-3 px-3">{po.facility_name}</td>
                  <td className="py-3 px-3 font-semibold">{po.medicine_name}</td>
                  <td className="py-3 px-3 text-right">
                    {po.quantity} {po.unit_of_measurement}
                  </td>
                  <td className="py-3 px-3">{po.supplier}</td>
                  <td className="py-3 px-3">{po.expected_delivery_date}</td>
                  <td className="py-3 px-3">
                    <Badge variant={statusVariant(po.status)}>{po.status}</Badge>
                  </td>
                  <td className="py-3 px-3 text-right">${po.total_cost.toLocaleString()}</td>
                  <td className="py-3 px-4">
                    <div className="flex justify-end gap-1.5">
                      {po.status === 'Draft' && canApprovePO && (
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => transitionPO(po, 'Approved')}
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          Approve
                        </Button>
                      )}
                      {po.status === 'Approved' && canApprovePO && (
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => transitionPO(po, 'Ordered')}
                        >
                          Place Order
                        </Button>
                      )}
                      {(po.status === 'Approved' || po.status === 'Ordered') && canCreatePO && (
                        <Button
                          variant="primary"
                          size="sm"
                          onClick={() => transitionPO(po, 'Received')}
                        >
                          <ClipboardCheck className="h-3.5 w-3.5" />
                          Mark Received
                        </Button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Modal
        open={!!poTarget}
        onClose={() => setPoTarget(null)}
        title="Review & Submit Purchase Order"
        subtitle={poTarget ? `${poTarget.medicine_name} — ${poTarget.facility_name}` : ''}
        maxWidth="max-w-md"
      >
        {poTarget && (
          <div className="space-y-4">
            <div>
              <label htmlFor="po-qty" className="block text-xs font-medium mb-1">
                Order Quantity
              </label>
              <input
                id="po-qty"
                type="number"
                min={1}
                value={poQty}
                onChange={(e) => setPoQty(Number(e.target.value))}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label htmlFor="po-supplier" className="block text-xs font-medium mb-1">
                Supplier
              </label>
              <input
                id="po-supplier"
                type="text"
                value={poSupplier}
                onChange={(e) => setPoSupplier(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label htmlFor="po-eta" className="block text-xs font-medium mb-1">
                Expected Delivery Date
              </label>
              <input
                id="po-eta"
                type="date"
                value={poDate}
                onChange={(e) => setPoDate(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>
            <p className="text-xs text-[var(--color-text-muted)]">
              Estimated Total: <strong>${(poQty * poTarget.unit_cost).toLocaleString()}</strong>
            </p>
            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={() => setPoTarget(null)}>
                Cancel
              </Button>
              <Button variant="secondary" onClick={createPO}>
                Create Purchase Order
              </Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
