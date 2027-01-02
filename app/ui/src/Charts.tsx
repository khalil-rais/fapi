import { type ReactElement, useMemo } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatNumber, formatTime, type Metrics, type RangeKey, toChartRows } from "./metrics";

/** Grenze der Alarmregel `low_pressure` im Backend. */
export const MIN_PRESSURE_BAR = 1;

const formatTick = (value: number) => value.toLocaleString("de-DE");

interface Props {
  metrics: Metrics;
  range: RangeKey;
}

function ChartCard({ title, children }: { title: string; children: ReactElement }) {
  return (
    <section className="card shadow-sm h-100">
      <div className="card-body">
        <h2 className="h6 mb-3">{title}</h2>
        <ResponsiveContainer width="100%" height={260}>
          {children}
        </ResponsiveContainer>
      </div>
    </section>
  );
}

export function Charts({ metrics, range }: Props) {
  const rows = useMemo(() => toChartRows(metrics.series, range), [metrics.series, range]);
  const days = range === "7d" || range === "30d";

  const timeAxis = (
    <XAxis
      dataKey="time"
      type="number"
      scale="time"
      domain={[metrics.from, metrics.to]}
      tickFormatter={(time: number) => formatTime(time, "axis", days)}
      minTickGap={40}
      fontSize={12}
    />
  );
  const tooltip = (unit: string, digits: number) => (
    <Tooltip
      labelFormatter={(time) => formatTime(Number(time), "full", days)}
      formatter={(value) => formatNumber(Number(value), unit, digits)}
    />
  );
  const line = { type: "linear", dot: false, strokeWidth: 2, isAnimationActive: false } as const;

  return (
    <div className="row g-3">
      <div className="col-12">
        <ChartCard title="Temperaturen (°C)">
          <LineChart data={rows}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} />
            {timeAxis}
            <YAxis width={40} fontSize={12} tickFormatter={formatTick} />
            {tooltip("°C", 1)}
            <Legend />
            <Line {...line} dataKey="flow" name="Vorlauf" stroke="#dc3545" />
            <Line {...line} dataKey="return" name="Rücklauf" stroke="#0d6efd" />
            <Line {...line} dataKey="outdoor" name="Außen" stroke="#6c757d" />
          </LineChart>
        </ChartCard>
      </div>
      <div className="col-lg-6">
        <ChartCard title={`Anlagendruck (bar), Alarmgrenze ${formatNumber(MIN_PRESSURE_BAR, "bar")}`}>
          <LineChart data={rows}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} />
            {timeAxis}
            <YAxis
              width={40}
              fontSize={12}
              tickFormatter={formatTick}
              domain={[0, (max: number) => Math.max(2, Math.ceil(max))]}
            />
            {tooltip("bar", 2)}
            <ReferenceLine y={MIN_PRESSURE_BAR} stroke="#dc3545" strokeDasharray="4 4" />
            <Line {...line} dataKey="pressure" name="Druck" stroke="#198754" />
          </LineChart>
        </ChartCard>
      </div>
      <div className="col-lg-6">
        <ChartCard title="Energieverbrauch (kWh)">
          <BarChart data={metrics.energy}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} />
            <XAxis
              dataKey="bucket"
              tickFormatter={(time: string) => formatTime(time, "axis", days)}
              minTickGap={24}
              fontSize={12}
            />
            <YAxis width={48} fontSize={12} tickFormatter={formatTick} />
            <Tooltip
              labelFormatter={(time) => `ab ${formatTime(String(time), "full", true)}`}
              formatter={(value) => formatNumber(Number(value), "kWh", 2)}
            />
            <Bar
              dataKey="total_energy_kwh"
              name="Energie"
              fill="#fd7e14"
              maxBarSize={48}
              isAnimationActive={false}
            />
          </BarChart>
        </ChartCard>
      </div>
    </div>
  );
}
