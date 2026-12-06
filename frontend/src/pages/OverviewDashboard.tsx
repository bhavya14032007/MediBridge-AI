import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeftRight,
  Building2,
  CalendarClock,
  DollarSign,
  Package,
  Pill,
  TrendingDown,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { apiRequest } from '@/lib/api';
import type { FacilitySummary, NavPage, StockoutPrediction } from '@/types';
import { Badge, Card, INPUT_CLASS, StatCard, statusVariant } from '@/components/UI';

interface OverviewResponse {
  kpis: {
    total_facilities: number;
    unique_medicines: number;
    total_available_units: number;
    critical_stock_count: number;
    shortages_within_7_days: number;
    approaching_expiry_batches: number;
    redistribution_opportunities: number;
    estimated_wastage_risk: number;
  };
  inventory_health: { status: string; count: number; color: string }[];
  consumption_trends: { date: string; label: string; units: number }[];
  shortage_forecast: {
    selected: StockoutPrediction | null;
    series: {
      day: string;
      date: string;
      projected_stock: number;
      projected_with_incoming: number;
      safety_stock: number;
    }[];
  };
  expiry_overview: { window: string; batches: number; units: number }[];
  facility_comparison: {
    facility_id: number;
    code: string;
    name: string;
    healthy: number;
    low_stock: number;
    critical: number;
    shortage_risks: number;
    total_units: number;
  }[];
  recent_activity: {
    id: number;
    event_type: string;
    title: string;
    description: string;
    actor: string;
    severity: string;
    created_at: string;
  }[];
  medicines_list: { id: number; name: string; code: string }[];
}

export function OverviewDashboard({
  facilities,
  onNavigate,
}: {
  facilities: FacilitySummary[];
  onNavigate: (page: NavPage) => void;
}) {
  const [facilityId, setFacilityId] = useState<string>('');
  const [trendDays, setTrendDays] = useState<number>(30);
  const [startDate, setStartDate] = useState<string>('');
  const [endDate, setEndDate] = useState<string>('');
  const [forecastMedId, setForecastMedId] = useState<string>('');
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (facilityId) params.set('facility_id', facilityId);
    params.set('trend_days', String(trendDays));
    if (startDate && endDate) {
      params.set('start_date', startDate);
      params.set('end_date', endDate);
    }
    if (forecastMedId) params.set('forecast_medicine_id', forecastMedId);

    apiRequest<OverviewResponse>(`/api/dashboard/overview?${params.toString()}`)
      .then((res) => setData(res))
      .finally(() => setLoading(false));
  }, [facilityId, trendDays, startDate, endDate, forecastMedId]);

  if (loading && !data) {
    return <p className="text-sm text-[var(--color-text-muted)]">Loading operational dashboard...</p>;
  }
  if (!data) return null;

  const { kpis } = data;

  return (
    <div className="space-y-6">
      {/* Filter Bar */}
      <section
        aria-label="Dashboard Filters"
        className="card-surface p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
      >
        <div>
          <h2 className="text-sm font-semibold text-[var(--color-text)]">
            Network Operational Intelligence
          </h2>
          <p className="text-xs text-[var(--color-text-muted)]">
            Live metrics computed from SQLite inventory batches, consumption logs, and FEFO rules.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <div>
            <label htmlFor="dash-facility" className="sr-only">
              Filter by facility
            </label>
            <select
              id="dash-facility"
              value={facilityId}
              onChange={(e) => setFacilityId(e.target.value)}
              className={`${INPUT_CLASS} min-w-[200px]`}
            >
              <option value="">All Healthcare Facilities</option>
              {facilities.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.name}
                </option>
              ))}
            </select>
          </div>
          <div className="inline-flex rounded-lg border border-[var(--color-border)] bg-[var(--color-surface-subtle)] p-1">
            {[7, 30, 90].map((d) => (
              <button
                key={d}
                type="button"
                onClick={() => {
                  setStartDate('');
                  setEndDate('');
                  setTrendDays(d);
                }}
                className={`rounded-md px-3 py-1 text-xs font-medium transition-colors ${
                  !startDate && !endDate && trendDays === d
                    ? 'bg-[var(--color-navy)] text-white'
                    : 'text-[var(--color-text-muted)] hover:text-[var(--color-text)]'
                }`}
              >
                {d}D
              </button>
            ))}
          </div>
          <div className="flex items-center gap-1.5 text-xs">
            <label htmlFor="dash-start-date" className="sr-only">
              Start date
            </label>
            <input
              id="dash-start-date"
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="rounded-lg border border-[var(--color-border)] bg-[var(--color-surface)] px-2 py-1 text-xs"
            />
            <span className="text-[var(--color-text-muted)]">to</span>
            <label htmlFor="dash-end-date" className="sr-only">
              End date
            </label>
            <input
              id="dash-end-date"
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="rounded-lg border border-[var(--color-border)] bg-[var(--color-surface)] px-2 py-1 text-xs"
            />
          </div>
        </div>
      </section>

      {/* 8 KPI Cards */}
      <section aria-label="Key Performance Indicators" className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <StatCard
          label="Healthcare Facilities"
          value={kpis.total_facilities}
          subtext="Active connected nodes"
          icon={<Building2 className="h-5 w-5" />}
          tone="teal"
          onClick={() => onNavigate('facilities')}
        />
        <StatCard
          label="Unique Medicines"
          value={kpis.unique_medicines}
          subtext="Tracked catalog items"
          icon={<Pill className="h-5 w-5" />}
          tone="neutral"
          onClick={() => onNavigate('inventory')}
        />
        <StatCard
          label="Available Medicine Units"
          value={kpis.total_available_units.toLocaleString()}
          subtext="Non-expired stock across network"
          icon={<Package className="h-5 w-5" />}
          tone="success"
          onClick={() => onNavigate('inventory')}
        />
        <StatCard
          label="Critical Stock Items"
          value={kpis.critical_stock_count}
          subtext="Below safety or out of stock"
          icon={<AlertTriangle className="h-5 w-5" />}
          tone="danger"
          onClick={() => onNavigate('inventory')}
        />
        <StatCard
          label="Predicted Shortages (7d)"
          value={kpis.shortages_within_7_days}
          subtext="Expected depletion within 7 days"
          icon={<TrendingDown className="h-5 w-5" />}
          tone="danger"
          onClick={() => onNavigate('predictions')}
        />
        <StatCard
          label="Approaching Expiry (≤30d)"
          value={kpis.approaching_expiry_batches}
          subtext="Active batches needing FEFO action"
          icon={<CalendarClock className="h-5 w-5" />}
          tone="warning"
          onClick={() => onNavigate('expiry')}
        />
        <StatCard
          label="Redistribution Opportunities"
          value={kpis.redistribution_opportunities}
          subtext="Validated surplus-to-need matches"
          icon={<ArrowLeftRight className="h-5 w-5" />}
          tone="teal"
          onClick={() => onNavigate('redistribution')}
        />
        <StatCard
          label="Estimated Wastage Risk"
          value={`$${kpis.estimated_wastage_risk.toLocaleString()}`}
          subtext="Unconsumed expiry exposure"
          icon={<DollarSign className="h-5 w-5" />}
          tone="warning"
          onClick={() => onNavigate('expiry')}
        />
      </section>

      {/* Row 1: Inventory Health & Consumption Trends */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card>
          <h3 className="text-sm font-semibold">A. Inventory Health Distribution</h3>
          <p className="text-xs text-[var(--color-text-muted)] mt-0.5">
            Facility-medicine pairs by stock status
          </p>
          <div className="h-64 mt-4">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={data.inventory_health}
                  dataKey="count"
                  nameKey="status"
                  cx="50%"
                  cy="50%"
                  innerRadius={52}
                  outerRadius={82}
                  paddingAngle={3}
                >
                  {data.inventory_health.map((entry) => (
                    <Cell key={entry.status} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip />
                <Legend verticalAlign="bottom" height={36} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="lg:col-span-2">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold">
                B. Consumption Trends (Last {trendDays} Days)
              </h3>
              <p className="text-xs text-[var(--color-text-muted)] mt-0.5">
                Aggregated daily units dispensed across selected scope
              </p>
            </div>
          </div>
          <div className="h-64 mt-4">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data.consumption_trends}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} minTickGap={18} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Area
                  type="monotone"
                  dataKey="units"
                  name="Units Consumed"
                  stroke="#0d9488"
                  fill="#0d9488"
                  fillOpacity={0.18}
                  strokeWidth={2}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Row 2: Shortage Forecast & Expiry Overview */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold">C. Shortage Depletion Forecast</h3>
              <p className="text-xs text-[var(--color-text-muted)] mt-0.5">
                {data.shortage_forecast.selected
                  ? `${data.shortage_forecast.selected.medicine_name} at ${data.shortage_forecast.selected.facility_name}`
                  : 'Select a medicine'}
              </p>
            </div>
            <select
              aria-label="Select medicine for shortage forecast"
              value={forecastMedId}
              onChange={(e) => setForecastMedId(e.target.value)}
              className="rounded-lg border border-[var(--color-border)] bg-[var(--color-surface)] px-2.5 py-1.5 text-xs"
            >
              <option value="">Highest Risk (Auto)</option>
              {data.medicines_list.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name}
                </option>
              ))}
            </select>
          </div>

          <div className="h-64 mt-4">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.shortage_forecast.series}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                <XAxis dataKey="day" tick={{ fontSize: 11 }} minTickGap={12} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                {data.shortage_forecast.selected && (
                  <ReferenceLine
                    y={data.shortage_forecast.selected.safety_stock}
                    stroke="#dc2626"
                    strokeDasharray="4 4"
                    label={{ value: 'Safety Stock', position: 'insideTopRight', fontSize: 10, fill: '#dc2626' }}
                  />
                )}
                <Line
                  type="monotone"
                  dataKey="projected_stock"
                  name="Projected Stock"
                  stroke="#0f2942"
                  strokeWidth={2.5}
                  dot={false}
                />
                <Line
                  type="monotone"
                  dataKey="projected_with_incoming"
                  name="With Confirmed Supply"
                  stroke="#0d9488"
                  strokeWidth={2}
                  strokeDasharray="5 3"
                  dot={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <h3 className="text-sm font-semibold">D. Expiry Overview by Window</h3>
          <p className="text-xs text-[var(--color-text-muted)] mt-0.5">
            Active stock units grouped by remaining shelf-life buckets
          </p>
          <div className="h-64 mt-4">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.expiry_overview}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                <XAxis dataKey="window" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="units" name="Units" radius={[6, 6, 0, 0]}>
                  {data.expiry_overview.map((entry, idx) => (
                    <Cell
                      key={entry.window}
                      fill={
                        idx === 0
                          ? '#dc2626'
                          : idx === 1
                          ? '#ea580c'
                          : idx === 2
                          ? '#d97706'
                          : idx === 3
                          ? '#0284c7'
                          : '#0d9488'
                      }
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Row 3: Facility Comparison & Recent Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <h3 className="text-sm font-semibold">E. Facility Comparison</h3>
          <p className="text-xs text-[var(--color-text-muted)] mt-0.5">
            Inventory health breakdown across connected facilities
          </p>
          <div className="h-64 mt-4">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.facility_comparison}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                <XAxis dataKey="code" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="healthy" name="Healthy" stackId="a" fill="#0d9488" />
                <Bar dataKey="low_stock" name="Low Stock" stackId="a" fill="#d97706" />
                <Bar dataKey="critical" name="Critical / Out" stackId="a" fill="#dc2626" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-sm font-semibold">F. Recent Activity &amp; Proposals</h3>
              <p className="text-xs text-[var(--color-text-muted)] mt-0.5">
                Audit trail of updates, alerts, transfers, and procurement
              </p>
            </div>
          </div>
          <div className="mt-4 space-y-2.5 max-h-64 overflow-y-auto pr-1">
            {data.recent_activity.map((act) => (
              <div
                key={act.id}
                className="rounded-lg border border-[var(--color-border)] bg-[var(--color-surface-subtle)] p-3"
              >
                <div className="flex items-center justify-between gap-2">
                  <p className="text-xs font-semibold text-[var(--color-text)]">{act.title}</p>
                  <Badge variant={statusVariant(act.severity)}>{act.event_type}</Badge>
                </div>
                <p className="text-xs text-[var(--color-text-muted)] mt-1">{act.description}</p>
                <p className="text-[10px] text-[var(--color-text-muted)] mt-1">
                  By {act.actor} • {new Date(act.created_at).toLocaleString()}
                </p>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
