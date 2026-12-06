import { useEffect, useState } from 'react';
import { BarChart3, Download } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { apiRequest, downloadCsvReport } from '@/lib/api';
import type { FacilitySummary } from '@/types';
import { Button, Card, INPUT_CLASS, StatCard } from '@/components/UI';

interface ReportSummary {
  generated_at: string;
  category_breakdown: {
    category: string;
    total_units: number;
    inventory_value: number;
    shortage_items: number;
    wastage_risk_value: number;
  }[];
  metrics: {
    total_predictions: number;
    critical_or_high_shortages: number;
    at_risk_expiry_batches: number;
    total_wastage_risk_value: number;
    potential_redistribution_savings: number;
    recommended_procurement_spend: number;
  };
}

export function ReportsAnalytics({ facilities }: { facilities: FacilitySummary[] }) {
  const [facilityFilter, setFacilityFilter] = useState('');
  const [summary, setSummary] = useState<ReportSummary | null>(null);

  useEffect(() => {
    const qs = facilityFilter ? `?facility_id=${facilityFilter}` : '';
    apiRequest<ReportSummary>(`/api/analytics/reports/summary${qs}`).then(setSummary);
  }, [facilityFilter]);

  if (!summary) {
    return <p className="text-sm text-[var(--color-text-muted)]">Generating analytics report...</p>;
  }

  const { metrics } = summary;
  const fid = facilityFilter ? Number(facilityFilter) : null;

  return (
    <div className="space-y-6">
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <select
              aria-label="Filter report by facility"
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
            <span className="text-xs text-[var(--color-text-muted)]">
              Generated {new Date(summary.generated_at).toLocaleString()}
            </span>
          </div>

          <div className="flex flex-wrap gap-2">
            <Button variant="outline" size="sm" onClick={() => downloadCsvReport('stockouts', fid)}>
              <Download className="h-3.5 w-3.5" />
              Stockouts CSV
            </Button>
            <Button variant="outline" size="sm" onClick={() => downloadCsvReport('expiry', fid)}>
              <Download className="h-3.5 w-3.5" />
              Expiry Risk CSV
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => downloadCsvReport('redistribution', fid)}
            >
              <Download className="h-3.5 w-3.5" />
              Redistribution CSV
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => downloadCsvReport('procurement', fid)}
            >
              <Download className="h-3.5 w-3.5" />
              Procurement CSV
            </Button>
          </div>
        </div>
      </Card>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          label="Critical / High Shortages"
          value={metrics.critical_or_high_shortages}
          icon={<BarChart3 className="h-5 w-5" />}
          tone="danger"
        />
        <StatCard
          label="Expiry Wastage Exposure"
          value={`$${metrics.total_wastage_risk_value.toLocaleString()}`}
          icon={<BarChart3 className="h-5 w-5" />}
          tone="warning"
        />
        <StatCard
          label="Redistribution Value"
          value={`$${metrics.potential_redistribution_savings.toLocaleString()}`}
          icon={<BarChart3 className="h-5 w-5" />}
          tone="teal"
        />
        <StatCard
          label="Procurement Budget"
          value={`$${metrics.recommended_procurement_spend.toLocaleString()}`}
          icon={<BarChart3 className="h-5 w-5" />}
          tone="neutral"
        />
      </div>

      <Card>
        <h2 className="text-sm font-semibold">Inventory Valuation vs Wastage Risk by Category</h2>
        <div className="h-72 mt-4">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={summary.category_breakdown}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
              <XAxis dataKey="category" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend />
              <Bar dataKey="inventory_value" name="Inventory Value ($)" fill="#0f2942" />
              <Bar dataKey="wastage_risk_value" name="Wastage Exposure ($)" fill="#d97706" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>

      <Card className="p-0 overflow-hidden">
        <div className="border-b border-[var(--color-border)] px-4 py-3">
          <h2 className="text-sm font-semibold">Category Operational Summary</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <caption className="sr-only">Inventory and risk summary by medicine category</caption>
            <thead>
              <tr className="border-b border-[var(--color-border)] bg-[var(--color-surface-subtle)] text-[var(--color-text-muted)] uppercase tracking-wider">
                <th scope="col" className="py-3 px-4">Category</th>
                <th scope="col" className="py-3 px-3 text-right">Total Units</th>
                <th scope="col" className="py-3 px-3 text-right">Inventory Value</th>
                <th scope="col" className="py-3 px-3 text-right">Shortage Items</th>
                <th scope="col" className="py-3 px-4 text-right">Wastage Risk</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--color-border)]">
              {summary.category_breakdown.map((row) => (
                <tr key={row.category} className="hover:bg-[var(--color-surface-subtle)]">
                  <td className="py-3 px-4 font-semibold">{row.category}</td>
                  <td className="py-3 px-3 text-right">{row.total_units.toLocaleString()}</td>
                  <td className="py-3 px-3 text-right">${row.inventory_value.toLocaleString()}</td>
                  <td className="py-3 px-3 text-right">{row.shortage_items}</td>
                  <td className="py-3 px-4 text-right text-amber-700 dark:text-amber-400">
                    ${row.wastage_risk_value.toLocaleString()}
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
