import { useEffect, useState } from 'react';
import { Info } from 'lucide-react';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { apiRequest } from '@/lib/api';
import type { FacilitySummary, StockoutPrediction, SystemSettings } from '@/types';
import { AlertBanner, Badge, Card, INPUT_CLASS, statusVariant } from '@/components/UI';

export function StockoutPredictions({ facilities }: { facilities: FacilitySummary[] }) {
  const [facilityFilter, setFacilityFilter] = useState('');
  const [riskFilter, setRiskFilter] = useState('All');
  const [windowDays, setWindowDays] = useState<number>(30);
  const [predictions, setPredictions] = useState<StockoutPrediction[]>([]);
  const [settings, setSettings] = useState<SystemSettings | null>(null);
  const [selected, setSelected] = useState<StockoutPrediction | null>(null);
  const [depletionSeries, setDepletionSeries] = useState<
    { day: string; projected_stock: number; projected_with_incoming: number; safety_stock: number }[]
  >([]);

  useEffect(() => {
    const params = new URLSearchParams();
    if (facilityFilter) params.set('facility_id', facilityFilter);
    if (riskFilter !== 'All') params.set('risk_level', riskFilter);
    params.set('window_days', String(windowDays));

    apiRequest<{ settings: SystemSettings; predictions: StockoutPrediction[] }>(
      `/api/analytics/stockouts?${params.toString()}`
    ).then((res) => {
      setPredictions(res.predictions);
      setSettings(res.settings);
      if (res.predictions.length > 0) {
        setSelected((prev) => {
          const stillExists = prev
            ? res.predictions.find(
                (p) =>
                  p.facility_id === prev.facility_id && p.medicine_id === prev.medicine_id
              )
            : null;
          return stillExists || res.predictions[0];
        });
      } else {
        setSelected(null);
      }
    });
  }, [facilityFilter, riskFilter, windowDays]);

  useEffect(() => {
    if (!selected) {
      setDepletionSeries([]);
      return;
    }
    apiRequest<{
      series: {
        day: string;
        projected_stock: number;
        projected_with_incoming: number;
        safety_stock: number;
      }[];
    }>(`/api/analytics/stockouts/depletion/${selected.facility_id}/${selected.medicine_id}`)
      .then((res) => setDepletionSeries(res.series))
      .catch(() => {});
  }, [selected]);

  return (
    <div className="space-y-6">
      <AlertBanner
        type="info"
        title="Explainable Forecasting Methodology"
        message={
          settings
            ? `Baseline ADC = Total Consumption / ${windowDays}d, adjusted with Scikit-learn OLS LinearRegression trend (${Math.round(settings.trend_adjustment_weight * 100)}% weight when ≥7 days logged). Thresholds: Critical ≤${settings.critical_days_threshold}d, High ≤${settings.high_days_threshold}d, Moderate ≤${settings.moderate_days_threshold}d. Items with zero consumption or no logs are flagged honestly instead of fabricating dates.`
            : 'Loading forecasting thresholds...'
        }
      />

      {/* Controls */}
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-3">
            <select
              aria-label="Filter predictions by facility"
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
              aria-label="Filter predictions by risk"
              value={riskFilter}
              onChange={(e) => setRiskFilter(e.target.value)}
              className={`${INPUT_CLASS} w-auto`}
            >
              <option value="All">All Risk Levels</option>
              <option value="Critical">Critical</option>
              <option value="High">High</option>
              <option value="Moderate">Moderate</option>
              <option value="Low">Low</option>
              <option value="Insufficient Data">Insufficient Data</option>
              <option value="No Consumption">No Consumption</option>
            </select>

            <select
              aria-label="Historical consumption window"
              value={windowDays}
              onChange={(e) => setWindowDays(Number(e.target.value))}
              className={`${INPUT_CLASS} w-auto`}
            >
              <option value={14}>14-Day Window</option>
              <option value={30}>30-Day Window</option>
              <option value={60}>60-Day Window</option>
              <option value={90}>90-Day Window</option>
            </select>
          </div>
          <p className="text-xs text-[var(--color-text-muted)]">
            Click any row to inspect its depletion forecast graph.
          </p>
        </div>
      </Card>

      {/* Visual Depletion Graph for Selected Item */}
      {selected && (
        <Card>
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-2">
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-base font-semibold">
                  {selected.medicine_name} — {selected.facility_name}
                </h2>
                <Badge variant={statusVariant(selected.shortage_risk)}>
                  {selected.shortage_risk}
                </Badge>
              </div>
              <p className="text-xs text-[var(--color-text-muted)] mt-1 flex items-center gap-1.5">
                <Info className="h-3.5 w-3.5 text-[var(--color-teal)]" />
                {selected.methodology}
              </p>
            </div>
            <div className="text-right text-xs">
              <p>
                Projected after {selected.lead_time_days}d lead time:{' '}
                <strong
                  className={
                    selected.below_safety_after_lead_time ? 'text-red-600' : 'text-emerald-600'
                  }
                >
                  {selected.projected_stock_after_lead_time} {selected.unit_of_measurement}
                </strong>
              </p>
              <p className="text-[var(--color-text-muted)]">
                Safety stock: {selected.safety_stock} • Confirmed incoming:{' '}
                {selected.confirmed_incoming_lead_time}
              </p>
            </div>
          </div>

          <div className="h-64 mt-4">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={depletionSeries}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                <XAxis dataKey="day" tick={{ fontSize: 11 }} minTickGap={12} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <ReferenceLine
                  y={selected.safety_stock}
                  stroke="#dc2626"
                  strokeDasharray="4 4"
                  label={{ value: 'Safety Stock', position: 'insideTopRight', fontSize: 10, fill: '#dc2626' }}
                />
                <Line
                  type="monotone"
                  dataKey="projected_stock"
                  name="Projected Stock (No Replenishment)"
                  stroke="#0f2942"
                  strokeWidth={2.5}
                />
                <Line
                  type="monotone"
                  dataKey="projected_with_incoming"
                  name="Projected With Confirmed Incoming"
                  stroke="#0d9488"
                  strokeWidth={2}
                  strokeDasharray="5 3"
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
      )}

      {/* Predictions Table */}
      <Card className="p-0 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <caption className="sr-only">Stockout predictions across facilities and medicines</caption>
            <thead>
              <tr className="border-b border-[var(--color-border)] bg-[var(--color-surface-subtle)] text-[var(--color-text-muted)] uppercase tracking-wider">
                <th scope="col" className="py-3 px-4">Medicine</th>
                <th scope="col" className="py-3 px-3">Facility</th>
                <th scope="col" className="py-3 px-3 text-right">Usable Stock</th>
                <th scope="col" className="py-3 px-3 text-right">Avg Daily Use</th>
                <th scope="col" className="py-3 px-3">Est. Stockout Date</th>
                <th scope="col" className="py-3 px-3 text-right">Days Left</th>
                <th scope="col" className="py-3 px-3 text-right">Lead Time</th>
                <th scope="col" className="py-3 px-3">Risk</th>
                <th scope="col" className="py-3 px-4">Recommended Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--color-border)]">
              {predictions.map((p) => {
                const isSel =
                  selected?.facility_id === p.facility_id &&
                  selected?.medicine_id === p.medicine_id;
                return (
                  <tr
                    key={`${p.facility_id}-${p.medicine_id}`}
                    tabIndex={0}
                    aria-selected={isSel}
                    onClick={() => setSelected(p)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        setSelected(p);
                      }
                    }}
                    className={`cursor-pointer transition-colors ${
                      isSel
                        ? 'bg-[var(--color-teal-soft)]'
                        : 'hover:bg-[var(--color-surface-subtle)]'
                    }`}
                  >
                    <td className="py-3 px-4">
                      <p className="font-semibold">{p.medicine_name}</p>
                      <p className="text-[11px] text-[var(--color-text-muted)]">{p.trend_direction}</p>
                    </td>
                    <td className="py-3 px-3 font-medium">{p.facility_name}</td>
                    <td className="py-3 px-3 text-right font-semibold">
                      {p.usable_stock} {p.unit_of_measurement}
                    </td>
                    <td className="py-3 px-3 text-right">
                      {p.average_daily_consumption > 0 ? `${p.average_daily_consumption}/d` : '—'}
                    </td>
                    <td className="py-3 px-3">
                      {p.estimated_stockout_date ?? (
                        <span className="text-[var(--color-text-muted)] italic">N/A</span>
                      )}
                    </td>
                    <td className="py-3 px-3 text-right font-semibold">
                      {p.predicted_days_remaining !== null
                        ? `${p.predicted_days_remaining}d`
                        : '—'}
                    </td>
                    <td className="py-3 px-3 text-right">{p.lead_time_days}d</td>
                    <td className="py-3 px-3">
                      <Badge variant={statusVariant(p.shortage_risk)}>{p.shortage_risk}</Badge>
                    </td>
                    <td className="py-3 px-4 text-[var(--color-text-muted)]">
                      {p.recommended_action}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
