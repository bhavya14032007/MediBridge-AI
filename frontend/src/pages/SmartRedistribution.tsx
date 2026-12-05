import { useEffect, useState } from 'react';
import {
  ArrowRight,
  CheckCircle2,
  Clock,
  Send,
  Truck,
  XCircle,
} from 'lucide-react';
import { apiRequest } from '@/lib/api';
import type {
  FacilitySummary,
  RedistributionRecommendation,
  TransferProposal,
  User,
} from '@/types';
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

export function SmartRedistribution({
  user,
  facilities,
}: {
  user: User;
  facilities: FacilitySummary[];
}) {
  const [recs, setRecs] = useState<RedistributionRecommendation[]>([]);
  const [transfers, setTransfers] = useState<TransferProposal[]>([]);
  const [statusFilter, setStatusFilter] = useState('All');
  const [feedback, setFeedback] = useState<{ type: 'success' | 'danger'; msg: string } | null>(null);

  // Proposal creation modal
  const [selectedRec, setSelectedRec] = useState<RedistributionRecommendation | null>(null);
  const [adjustQty, setAdjustQty] = useState(0);
  const [adjustReason, setAdjustReason] = useState('');

  // Confirm workflow transition
  const [pendingAction, setPendingAction] = useState<{
    transfer: TransferProposal;
    action: 'approve' | 'reject' | 'dispatch' | 'complete' | 'cancel';
  } | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function loadAll() {
    const [recRes, trRes] = await Promise.all([
      apiRequest<{ recommendations: RedistributionRecommendation[] }>(
        '/api/transfers/recommendations'
      ),
      apiRequest<TransferProposal[]>(
        `/api/transfers${statusFilter !== 'All' ? `?status_filter=${encodeURIComponent(statusFilter)}` : ''}`
      ),
    ]);
    setRecs(recRes.recommendations);
    setTransfers(trRes);
  }

  useEffect(() => {
    loadAll();
  }, [statusFilter]);

  const canApprove =
    user.role === 'System Administrator' || user.role === 'Supply Chain Manager';
  const canManageFlow =
    user.role === 'System Administrator' ||
    user.role === 'Supply Chain Manager' ||
    user.role === 'Facility Administrator';

  async function submitProposal() {
    if (!selectedRec) return;
    setSubmitting(true);
    try {
      await apiRequest('/api/transfers', {
        method: 'POST',
        body: JSON.stringify({
          medicine_id: selectedRec.medicine_id,
          source_facility_id: selectedRec.source_facility_id,
          destination_facility_id: selectedRec.destination_facility_id,
          source_batch_id: selectedRec.source_batch_id,
          quantity: adjustQty,
          reason: adjustReason || selectedRec.reason,
        }),
      });
      setSelectedRec(null);
      setFeedback({
        type: 'success',
        msg: 'Transfer proposal created in Pending Approval status. Stock remains untouched until authorized completion.',
      });
      await loadAll();
    } catch (err) {
      setFeedback({ type: 'danger', msg: err instanceof Error ? err.message : 'Submission failed.' });
    } finally {
      setSubmitting(false);
    }
  }

  async function executeAction() {
    if (!pendingAction) return;
    setSubmitting(true);
    try {
      await apiRequest(`/api/transfers/${pendingAction.transfer.id}/action`, {
        method: 'POST',
        body: JSON.stringify({ action: pendingAction.action }),
      });
      setFeedback({
        type: 'success',
        msg: `Transfer ${pendingAction.transfer.transfer_code} updated (${pendingAction.action}).`,
      });
      setPendingAction(null);
      await loadAll();
    } catch (err) {
      setPendingAction(null);
      setFeedback({ type: 'danger', msg: err instanceof Error ? err.message : 'Action failed.' });
    } finally {
      setSubmitting(false);
    }
  }

  // Topology graph layout positions (non-geographic relationship diagram)
  const nodePositions: Record<string, { x: number; y: number }> = {};
  const cx = 300;
  const cy = 135;
  const rx = 210;
  const ry = 95;
  facilities.forEach((f, idx) => {
    const angle = (idx / Math.max(1, facilities.length)) * Math.PI * 2 - Math.PI / 2;
    nodePositions[String(f.id)] = {
      x: cx + rx * Math.cos(angle),
      y: cy + ry * Math.sin(angle),
    };
  });

  return (
    <div className="space-y-6">
      {feedback && <AlertBanner type={feedback.type} message={feedback.msg} />}

      <AlertBanner
        type="info"
        title="Governance & Shelf-Life Safeguards"
        message="Redistribution recommendations protect donor safety stock + lead-time demand, verify cold-chain route compatibility, and reject batches whose remaining shelf life on arrival falls below policy. Stock is modified ONLY when an approved transfer is marked Completed."
      />

      {/* Facility Network Relationship Topology */}
      <Card>
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-3">
          <div>
            <h2 className="text-sm font-semibold">
              Connected Facility Redistribution Network
            </h2>
            <p className="text-xs text-[var(--color-text-muted)]">
              Logical supply-chain relationship graph showing recommended surplus-to-shortage corridors (no synthetic coordinates).
            </p>
          </div>
          <Badge variant="teal">{recs.length} Active Corridors</Badge>
        </div>
        <div className="overflow-x-auto">
          <svg
            viewBox="0 0 600 270"
            className="w-full max-w-3xl mx-auto h-60"
            role="img"
            aria-label="Facility redistribution relationship diagram"
          >
            <defs>
              <marker
                id="arrow-teal"
                viewBox="0 0 10 10"
                refX="8"
                refY="5"
                markerWidth="6"
                markerHeight="6"
                orient="auto-start-reverse"
              >
                <path d="M 0 1 L 10 5 L 0 9 z" fill="#0d9488" />
              </marker>
            </defs>

            {recs.slice(0, 6).map((r) => {
              const p1 = nodePositions[String(r.source_facility_id)];
              const p2 = nodePositions[String(r.destination_facility_id)];
              if (!p1 || !p2) return null;
              const midX = (p1.x + p2.x) / 2;
              const midY = (p1.y + p2.y) / 2 - 12;
              return (
                <g key={r.recommendation_key}>
                  <line
                    x1={p1.x}
                    y1={p1.y}
                    x2={p2.x}
                    y2={p2.y}
                    stroke="#0d9488"
                    strokeWidth="2"
                    strokeDasharray="4 3"
                    markerEnd="url(#arrow-teal)"
                    opacity="0.75"
                  />
                  <rect
                    x={midX - 38}
                    y={midY - 9}
                    width="76"
                    height="18"
                    rx="4"
                    fill="var(--color-surface)"
                    stroke="var(--color-border)"
                  />
                  <text
                    x={midX}
                    y={midY + 3}
                    textAnchor="middle"
                    fontSize="9"
                    fontWeight="600"
                    fill="var(--color-text)"
                  >
                    {r.medicine_name.slice(0, 10)} ({r.recommended_transfer_quantity})
                  </text>
                </g>
              );
            })}

            {facilities.map((f) => {
              const pos = nodePositions[String(f.id)];
              if (!pos) return null;
              const hasCritical = f.critical_count > 0;
              return (
                <g key={f.id}>
                  <circle
                    cx={pos.x}
                    cy={pos.y}
                    r="24"
                    fill={hasCritical ? '#fef2f2' : '#e6f7f5'}
                    stroke={hasCritical ? '#dc2626' : '#0d9488'}
                    strokeWidth="2.5"
                  />
                  <text
                    x={pos.x}
                    y={pos.y + 4}
                    textAnchor="middle"
                    fontSize="10"
                    fontWeight="700"
                    fill="#0f2942"
                  >
                    {f.code}
                  </text>
                  <text
                    x={pos.x}
                    y={pos.y + 38}
                    textAnchor="middle"
                    fontSize="9.5"
                    fill="var(--color-text-muted)"
                  >
                    {f.city} ({f.total_units}u)
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
      </Card>

      {/* Ranked Redistribution Recommendation Cards */}
      <section aria-label="Recommended Redistribution Opportunities" className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold">Ranked Redistribution Recommendations</h2>
          <span className="text-xs text-[var(--color-text-muted)]">
            Sorted by shortage urgency, expiry rescue &amp; transit time
          </span>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {recs.map((r) => (
            <Card key={r.recommendation_key} className="flex flex-col justify-between gap-4">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="text-sm font-bold text-[var(--color-text)]">
                        {r.medicine_name}
                      </h3>
                      <Badge variant={statusVariant(r.recipient_risk)}>
                        {r.recipient_risk} Recipient Risk
                      </Badge>
                    </div>
                    <p className="text-xs text-[var(--color-text-muted)] mt-0.5">
                      Batch <span className="font-mono">{r.source_batch_number}</span> • Expires{' '}
                      {r.batch_expiry_date} ({r.remaining_shelf_life_on_arrival_days}d on arrival)
                    </p>
                  </div>
                  <Badge variant="teal">Score {r.score}</Badge>
                </div>

                {/* Source vs Destination Comparison */}
                <div className="mt-4 grid grid-cols-1 sm:grid-cols-3 items-center gap-2 rounded-lg border border-[var(--color-border)] bg-[var(--color-surface-subtle)] p-3 text-xs">
                  <div>
                    <p className="text-[10px] uppercase text-[var(--color-text-muted)]">Donor (Surplus)</p>
                    <p className="font-semibold text-[var(--color-text)]">
                      {r.source_facility_code}
                    </p>
                    <p className="text-[11px] text-emerald-700 dark:text-emerald-400">
                      {r.available_donor_surplus} transferable ({r.source_usable_stock} usable)
                    </p>
                  </div>

                  <div className="flex flex-col items-center justify-center text-center">
                    <span className="text-base font-bold text-[var(--color-teal)]">
                      {r.recommended_transfer_quantity} {r.unit_of_measurement}
                    </span>
                    <div className="flex items-center gap-1 text-[11px] text-[var(--color-text-muted)]">
                      <Truck className="h-3 w-3" />
                      <span>
                        {r.distance_km} km • {r.estimated_transit_hours}h
                      </span>
                    </div>
                  </div>

                  <div className="sm:text-right">
                    <p className="text-[10px] uppercase text-[var(--color-text-muted)]">Recipient (Need)</p>
                    <p className="font-semibold text-[var(--color-text)]">
                      {r.destination_facility_code}
                    </p>
                    <p className="text-[11px] text-red-600 dark:text-red-400">
                      Deficit: {r.recipient_predicted_shortage} ({r.recipient_days_remaining ?? '—'}d left)
                    </p>
                  </div>
                </div>

                <p className="mt-3 text-xs text-[var(--color-text)] leading-relaxed">{r.reason}</p>
                <p className="mt-1 text-xs font-medium text-[var(--color-teal)]">
                  Impact: {r.expected_impact}
                </p>
              </div>

              <div className="flex items-center justify-end gap-2 border-t border-[var(--color-border)] pt-3">
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => {
                    setSelectedRec(r);
                    setAdjustQty(r.recommended_transfer_quantity);
                    setAdjustReason(r.reason);
                  }}
                >
                  <Send className="h-3.5 w-3.5" />
                  Create Transfer Proposal
                </Button>
              </div>
            </Card>
          ))}
        </div>
      </section>

      {/* Transfer Workflow Tracking Table */}
      <Card>
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
          <div>
            <h2 className="text-base font-semibold">Transfer Proposals &amp; Approval Workflow</h2>
            <p className="text-xs text-[var(--color-text-muted)]">
              Track transfers across Suggested, Pending Approval, Approved, In Transit, and Completed states.
            </p>
          </div>
          <select
            aria-label="Filter transfers by status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className={`${INPUT_CLASS} w-auto`}
          >
            <option value="All">All Statuses</option>
            <option value="Pending Approval">Pending Approval</option>
            <option value="Approved">Approved</option>
            <option value="In Transit">In Transit</option>
            <option value="Completed">Completed</option>
            <option value="Rejected">Rejected</option>
            <option value="Cancelled">Cancelled</option>
          </select>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-[var(--color-border)] bg-[var(--color-surface-subtle)] text-[var(--color-text-muted)] uppercase tracking-wider">
                <th className="py-3 px-3">Transfer ID</th>
                <th className="py-3 px-3">Medicine</th>
                <th className="py-3 px-3">Route</th>
                <th className="py-3 px-3 text-right">Qty</th>
                <th className="py-3 px-3">Status</th>
                <th className="py-3 px-3">Requested / Approved</th>
                <th className="py-3 px-3 text-right">Workflow Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--color-border)]">
              {transfers.map((tr) => (
                <tr key={tr.id} className="hover:bg-[var(--color-surface-subtle)]">
                  <td className="py-3 px-3 font-mono font-medium">{tr.transfer_code}</td>
                  <td className="py-3 px-3">
                    <p className="font-semibold">{tr.medicine_name}</p>
                    {tr.source_batch_number && (
                      <p className="text-[11px] text-[var(--color-text-muted)]">
                        Batch {tr.source_batch_number}
                      </p>
                    )}
                  </td>
                  <td className="py-3 px-3">
                    <span className="inline-flex items-center gap-1">
                      {tr.source_facility_name.split('—')[0]}
                      <ArrowRight className="h-3 w-3" />
                      {tr.destination_facility_name.split('—')[0]}
                    </span>
                  </td>
                  <td className="py-3 px-3 text-right font-semibold">
                    {tr.quantity} {tr.unit_of_measurement}
                  </td>
                  <td className="py-3 px-3">
                    <Badge variant={statusVariant(tr.status)}>{tr.status}</Badge>
                  </td>
                  <td className="py-3 px-3 text-[var(--color-text-muted)]">
                    Req: {tr.requested_by}
                    {tr.approved_by && ` • Auth: ${tr.approved_by}`}
                  </td>
                  <td className="py-3 px-3">
                    <div className="flex items-center justify-end gap-1.5">
                      {tr.status === 'Pending Approval' && canApprove && (
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => setPendingAction({ transfer: tr, action: 'approve' })}
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          Approve
                        </Button>
                      )}
                      {tr.status === 'Pending Approval' && canManageFlow && (
                        <Button
                          variant="danger"
                          size="sm"
                          onClick={() => setPendingAction({ transfer: tr, action: 'reject' })}
                        >
                          <XCircle className="h-3.5 w-3.5" />
                          Reject
                        </Button>
                      )}
                      {tr.status === 'Approved' && canManageFlow && (
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => setPendingAction({ transfer: tr, action: 'dispatch' })}
                        >
                          <Clock className="h-3.5 w-3.5" />
                          Dispatch
                        </Button>
                      )}
                      {(tr.status === 'Approved' || tr.status === 'In Transit') &&
                        canManageFlow && (
                          <Button
                            variant="primary"
                            size="sm"
                            onClick={() => setPendingAction({ transfer: tr, action: 'complete' })}
                          >
                            Mark Completed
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

      {/* Proposal Quantity Adjustment & Validation Modal */}
      <Modal
        open={!!selectedRec}
        onClose={() => setSelectedRec(null)}
        title="Create Redistribution Proposal"
        subtitle={
          selectedRec
            ? `${selectedRec.medicine_name}: ${selectedRec.source_facility_name} → ${selectedRec.destination_facility_name}`
            : ''
        }
        maxWidth="max-w-lg"
      >
        {selectedRec && (
          <div className="space-y-4">
            <div className="rounded-lg border border-[var(--color-border)] bg-[var(--color-surface-subtle)] p-3 text-xs space-y-1">
              <p>
                <strong>Max Transferable Surplus:</strong> {selectedRec.available_donor_surplus}{' '}
                {selectedRec.unit_of_measurement}
              </p>
              <p>
                <strong>Recipient Predicted Shortage:</strong>{' '}
                {selectedRec.recipient_predicted_shortage} {selectedRec.unit_of_measurement}
              </p>
              <p>
                <strong>Batch Shelf Life on Arrival:</strong>{' '}
                {selectedRec.remaining_shelf_life_on_arrival_days} days (Batch{' '}
                {selectedRec.source_batch_number})
              </p>
            </div>

            <div>
              <label className="block text-xs font-medium mb-1">
                Transfer Quantity (1 – {selectedRec.available_donor_surplus})
              </label>
              <input
                type="number"
                min={1}
                max={selectedRec.available_donor_surplus}
                value={adjustQty}
                onChange={(e) => setAdjustQty(Number(e.target.value))}
                className={INPUT_CLASS}
              />
            </div>

            <div>
              <label className="block text-xs font-medium mb-1">Justification / Notes</label>
              <textarea
                rows={3}
                value={adjustReason}
                onChange={(e) => setAdjustReason(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>

            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={() => setSelectedRec(null)}>
                Cancel
              </Button>
              <Button
                variant="secondary"
                disabled={
                  submitting || adjustQty < 1 || adjustQty > selectedRec.available_donor_surplus
                }
                onClick={submitProposal}
              >
                {submitting ? 'Submitting...' : 'Submit Proposal for Approval'}
              </Button>
            </div>
          </div>
        )}
      </Modal>

      <ConfirmDialog
        open={!!pendingAction}
        onClose={() => setPendingAction(null)}
        onConfirm={executeAction}
        loading={submitting}
        danger={pendingAction?.action === 'reject' || pendingAction?.action === 'cancel'}
        title={`Confirm Transfer ${pendingAction?.action?.toUpperCase() ?? ''}`}
        message={
          pendingAction?.action === 'complete'
            ? `Completing ${pendingAction.transfer.transfer_code} will deduct ${pendingAction.transfer.quantity} units from ${pendingAction.transfer.source_facility_name} using FEFO and add them to ${pendingAction.transfer.destination_facility_name}.`
            : `Proceed with '${pendingAction?.action}' for transfer ${pendingAction?.transfer.transfer_code}?`
        }
        confirmLabel="Confirm"
      />
    </div>
  );
}
