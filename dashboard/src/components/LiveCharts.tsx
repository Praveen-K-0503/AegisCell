import React from 'react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts';

interface ChartDataPoint {
  timeLabel: string;
  Cell_1: number;
  Cell_2: number;
  Cell_3: number;
  Cell_4: number;
}

interface LiveChartsProps {
  history: ChartDataPoint[];
}

/* Option D — Blue-family palette on white chart */
const LINES: { key: keyof Omit<ChartDataPoint, 'timeLabel'>; color: string; label: string }[] = [
  { key: 'Cell_1', color: '#016fb9', label: 'Cell 1' },
  { key: 'Cell_2', color: '#0ea5e9', label: 'Cell 2' },
  { key: 'Cell_3', color: '#6366f1', label: 'Cell 3' },
  { key: 'Cell_4', color: '#f59e0b', label: 'Cell 4' },
];

/* Custom tooltip — white card, blue border */
const CustomTooltip = ({ active, payload, label }: any) => {
  if (!active || !payload?.length) return null;
  return (
    <div style={{
      background: '#ffffff',
      border: '1px solid #dde3ea',
      borderLeft: '3px solid #016fb9',
      borderRadius: 10,
      padding: '10px 14px',
      fontFamily: "'Inter', system-ui, sans-serif",
      fontSize: 12,
      color: '#111827',
      boxShadow: '0 4px 16px rgba(0,0,0,0.08)',
      minWidth: 150,
    }}>
      <div style={{ color: '#9ca3af', fontSize: 10.5, fontWeight: 600, marginBottom: 8, textTransform: 'uppercase', letterSpacing: '0.05em' }}>
        {label}
      </div>
      {payload.map((p: any) => (
        <div key={p.dataKey} style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 5 }}>
          <span style={{ width: 8, height: 8, borderRadius: '2px', background: p.color, flexShrink: 0 }} />
          <span style={{ color: '#6b7280', fontSize: 11.5 }}>{p.dataKey}:</span>
          <span style={{ color: '#111827', fontWeight: 700, fontFamily: "'Space Grotesk', system-ui, sans-serif", marginLeft: 'auto', paddingLeft: 8 }}>
            {Number(p.value).toFixed(3)} V
          </span>
        </div>
      ))}
    </div>
  );
};

/* Custom legend */
const CustomLegend = ({ payload }: any) => {
  if (!payload) return null;
  return (
    <div style={{ display: 'flex', gap: 20, justifyContent: 'flex-end', marginBottom: 8, paddingRight: 8 }}>
      {payload.map((p: any) => (
        <div key={p.dataKey} style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 11.5, fontFamily: "'Inter', sans-serif", color: '#6b7280' }}>
          <span style={{ width: 20, height: 2.5, background: p.color, borderRadius: 2, flexShrink: 0, display: 'inline-block' }} />
          {p.value}
        </div>
      ))}
    </div>
  );
};

export const LiveCharts: React.FC<LiveChartsProps> = ({ history }) => {
  return (
    <div style={{
      width: '100%',
      height: 310,
      background: '#ffffff',
      borderRadius: 10,
      border: '1px solid #dde3ea',
      padding: '14px 8px 8px 0',
    }}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart
          data={history}
          margin={{ top: 4, right: 20, left: -10, bottom: 0 }}
        >
          <CartesianGrid
            strokeDasharray="3 6"
            stroke="#f0f2f6"
            horizontal={true}
            vertical={false}
          />

          <XAxis
            dataKey="timeLabel"
            stroke="#dde3ea"
            fontSize={10.5}
            tickLine={false}
            axisLine={{ stroke: '#e8ebf0' }}
            tick={{ fill: '#9ca3af', fontFamily: 'Inter, sans-serif' }}
          />

          <YAxis
            domain={[2.5, 4.3]}
            stroke="#dde3ea"
            fontSize={10.5}
            tickLine={false}
            axisLine={false}
            tickCount={8}
            tick={{ fill: '#9ca3af', fontFamily: 'Space Grotesk, sans-serif' }}
            tickFormatter={(v) => `${v}V`}
          />

          <Tooltip content={<CustomTooltip />} />
          <Legend content={<CustomLegend />} />

          {LINES.map(({ key, color, label }) => (
            <Line
              key={key}
              type="monotone"
              dataKey={key}
              name={label}
              stroke={color}
              strokeWidth={2.2}
              dot={false}
              isAnimationActive={false}
              strokeLinecap="round"
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
};
