import { useEffect, useState } from 'react';
import { ArrowRight, CalendarClock, DollarSign, ShieldAlert } from 'lucide-react';
import { apiRequest } from '@/lib/api';
import type { ExpiryRisk, FacilitySummary, NavPage } from '@/types';
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  INPUT_CLASS,
  StatCard,
  statusVariant,
} from '@/components/UI';

export function ExpiryIntelligence({
  facilities,
  onNavigate,
}: {
  facilities: FacilitySummary[];
  onNavigate: (page: NavPage) => void;
}) {
  const [facilityFilter, setFacilityFilter] = useState('');
  const [severityFilter, setSeverityFilter] = useState('All');
  const [risks, setRisks] = useState<ExpiryRisk[]>([]);
  const [totalUnitsAtRisk, setTotalUnitsAtRisk] = useState(0);
  const [totalValue, setTotalValue] = useState(0);

  useEffect(() => {
    const params = new URLSearchParams();
    if (facilityFilter) params.set('facility_id', facilityFilter);
    if (severityFilter !== 'All') params.set('severity', severityFilter);

    apiRequest<{
      total_units_at_risk: number;
      total_wastage_value: number;
      expiry_risks: ExpiryRisk[];
    }>(`/api/analytics/expiry?${params.toString()}`).then((res) => {
      setRisks(res.expiry_risks);
      setTotalUnitsAtRisk(res.total_units_at_risk);
      setTotalValue(res.total_wastage_value);
    });
  }, [facilityFilter, severityFilter]);

  return (
    <div className="space-y-6">
      <AlertBanner
        type="info"
        title="FEFO Batch Expiry Intelligence"
        message="Calculations allocate expected facility consumption across batches in strict First-Expiry-First-Out (FEFO) order to avoid double-counting inventory. Expired batches or batches failing arrival shelf-life rules are never recommended for transfer."
      />

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <StatCard
          label="Flagged Batches"
          value={risks.length}
          subtext="Expiring or carrying expiry surplus"
          icon={<CalendarClock className="h-5 w-5" />}
          tone="warning"
        />
        <StatCard
          label="Estimated Units at Risk"
          value={totalUnitsAtRisk.toLocaleString()}
          subtext="Projected unconsumed before expiry"
          icon={<ShieldAlert className="h-5 w-5" />}
          tone="danger"
        />
        <StatCard
          label="Total Wastage Exposure"
          value={`$${totalValue.toLocaleString()}`}
          subtext="Actionable value via FEFO & transfer"
          icon={<DollarSign className="h-5 w-5" />}
          tone="warning"
        />
      </div>

      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-3">
            <select
              aria-label="Filter expiry risks by facility"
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

            <select
              aria-label="Filter expiry risks by severity"
              value={severityFilter}
              onChange={(e) => setSeverityFilter(e.target.value)}
              className={`${INPUT_CLASS} w-auto`}
            >
              <option value="All">All Severities</option>
              <option value="Expired">Expired (Quarantine)</option>
              <option value="Critical">Critical</option>
              <option value="High">High</option>
              <option value="Moderate">Moderate</option>
              <option value="Low">Low</option>
            </select>
          </div>

          <Button variant="secondary" size="sm" onClick={() => onNavigate('redistribution')}>
            View Transfer Opportunities
            <ArrowRight className="h-3.5 w-3.5" />
          </Button>
        </div>
      </Card>

      <Card className="p-0 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <caption className="sr-only">FEFO medicine expiry risk analysis</caption>
            <thead>
              <tr className="border-b border-[var(--color-border)] bg-[var(--color-surface-subtle)] text-[var(--color-text-muted)] uppercase tracking-wider">
                <th scope="col" className="py-3 px-4">Medicine</th>
                <th scope="col" className="py-3 px-3">Facility</th>
                <th scope="col" className="py-3 px-3">Batch</th>
                <th scope="col" className="py-3 px-3 text-right">Available</th>
                <th scope="col" className="py-3 px-3">Expiry Date</th>
                <th scope="col" className="py-3 px-3 text-right">Days Left</th>
                <th scope="col" className="py-3 px-3 text-right">Est. Units at Risk</th>
                <th scope="col" className="py-3 px-3">Severity</th>
                <th scope="col" className="py-3 px-4">Suggested Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--color-border)]">
              {risks.map((e) => (
                <tr key={e.batch_id} className="hover:bg-[var(--color-surface-subtle)]">
                  <td className="py-3 px-4">
                    <p className="font-semibold">{e.medicine_name}</p>
                    <p className="text-[11px] text-[var(--color-text-muted)]">
                      ADC: {e.average_daily_consumption}/d • Expected use: {e.expected_consumption_before_expiry}
                    </p>
                  </td>
                  <td className="py-3 px-3 font-medium">{e.facility_name}</td>
                  <td className="py-3 px-3 font-mono">{e.batch_number}</td>
                  <td className="py-3 px-3 text-right">
                    {e.available_units} {e.unit_of_measurement}
                  </td>
                  <td className="py-3 px-3">{e.expiry_date}</td>
                  <td className="py-3 px-3 text-right font-semibold">
                    {e.days_until_expiry < 0 ? `${e.days_until_expiry}d` : `${e.days_until_expiry}d`}
                  </td>
                  <td className="py-3 px-3 text-right font-bold text-amber-700 dark:text-amber-400">
                    {e.estimated_units_at_risk} (${e.estimated_wastage_value.toLocaleString()})
                  </td>
                  <td className="py-3 px-3">
                    <Badge variant={statusVariant(e.risk_severity)}>{e.risk_severity}</Badge>
                  </td>
                  <td className="py-3 px-4 text-[var(--color-text-muted)]">
                    {e.suggested_action}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
