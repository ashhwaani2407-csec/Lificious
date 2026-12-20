import { useId, useState } from "react";

interface RadialRingProps {
  percent: number;
  size?: number;
  strokeWidth?: number;
  valueText: string;
  subLabel?: string;
  colorStart?: string;
  colorEnd?: string;
}

export function RadialGaugeRing({
  percent,
  size = 112,
  strokeWidth = 9,
  valueText,
  subLabel,
  colorStart = "var(--accent)",
  colorEnd = "var(--cyan)",
}: RadialRingProps) {
  const gradId = useId();
  const clamped = Math.max(0, Math.min(100, percent));
  const r = (size - strokeWidth) / 2;
  const circ = 2 * Math.PI * r;
  const dashOffset = circ - (clamped / 100) * circ;

  return (
    <div className="ring-wrap" style={{ width: size, height: size }}>
      <svg width={size} height={size} style={{ transform: "rotate(-90deg)" }}>
        <defs>
          <linearGradient id={gradId} x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor={colorStart} />
            <stop offset="100%" stopColor={colorEnd} />
          </linearGradient>
        </defs>
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke="var(--border)"
          strokeWidth={strokeWidth}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke={`url(#${gradId})`}
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeDasharray={circ}
          strokeDashoffset={dashOffset}
          style={{ transition: "stroke-dashoffset 0.8s cubic-bezier(0.2, 0.8, 0.2, 1)" }}
        />
      </svg>
      <div className="ring-center">
        <div className="ring-val" style={{ fontSize: size >= 110 ? "1.2rem" : "0.95rem" }}>
          {valueText}
        </div>
        {subLabel && <div className="ring-sub">{subLabel}</div>}
      </div>
    </div>
  );
}

export interface SparkPoint {
  label: string;
  value: number | null;
}

interface SparklineProps {
  points: SparkPoint[];
  height?: number;
  unit?: string;
}

export function SparklineAreaChart({ points, height = 108, unit = "%" }: SparklineProps) {
  const gradId = useId();
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const valid = points.map((p, idx) => ({ ...p, idx })).filter((p) => p.value !== null) as Array<{
    label: string;
    value: number;
    idx: number;
  }>;

  if (valid.length < 2) {
    return (
      <div className="kpi-sub" style={{ padding: "18px 0" }}>
        Log 2+ days to render trend curve.
      </div>
    );
  }

  const w = 420;
  const h = height;
  const padX = 10;
  const padY = 14;
  const minV = Math.min(...valid.map((v) => v.value), 0);
  const maxV = Math.max(...valid.map((v) => v.value), 100);
  const spanV = Math.max(1, maxV - minV);

  const coords = valid.map((p) => {
    const x = padX + (p.idx / Math.max(1, points.length - 1)) * (w - padX * 2);
    const y = h - padY - ((p.value - minV) / spanV) * (h - padY * 2);
    return { ...p, x, y };
  });

  const linePath = coords
    .map((pt, i) => {
      if (i === 0) return `M ${pt.x} ${pt.y}`;
      const prev = coords[i - 1];
      const cx = (prev.x + pt.x) / 2;
      return `C ${cx} ${prev.y}, ${cx} ${pt.y}, ${pt.x} ${pt.y}`;
    })
    .join(" ");

  const areaPath = `${linePath} L ${coords[coords.length - 1].x} ${h - padY} L ${coords[0].x} ${h - padY} Z`;
  const hovered = hoverIdx !== null ? coords.find((c) => c.idx === hoverIdx) ?? null : null;

  return (
    <div style={{ position: "relative" }}>
      <svg viewBox={`0 0 ${w} ${h}`} style={{ width: "100%", height, overflow: "visible" }}>
        <defs>
          <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--accent)" stopOpacity="0.42" />
            <stop offset="100%" stopColor="var(--accent)" stopOpacity="0.0" />
          </linearGradient>
        </defs>
        <line x1={padX} y1={h - padY} x2={w - padX} y2={h - padY} stroke="var(--border)" strokeDasharray="3 4" />
        <path d={areaPath} fill={`url(#${gradId})`} />
        <path d={linePath} fill="none" stroke="var(--accent)" strokeWidth="2.5" strokeLinecap="round" />
        {coords.map((c) => (
          <g key={c.idx}>
            <circle
              cx={c.x}
              cy={c.y}
              r={hoverIdx === c.idx ? 5.5 : 3}
              fill={hoverIdx === c.idx ? "var(--cyan)" : "var(--accent)"}
              stroke="var(--bg)"
              strokeWidth="1.5"
              style={{ cursor: "pointer", transition: "r 0.15s ease" }}
              onMouseEnter={() => setHoverIdx(c.idx)}
              onMouseLeave={() => setHoverIdx(null)}
            />
          </g>
        ))}
      </svg>
      {hovered && (
        <div className="badge cyan" style={{ position: "absolute", top: 2, right: 4 }}>
          {hovered.label}: {hovered.value}
          {unit}
        </div>
      )}
    </div>
  );
}

export interface DonutSlice {
  key: string;
  label: string;
  pct: number;
  valueText: string;
  color: string;
}

interface DonutProps {
  slices: DonutSlice[];
  centerLabel: string;
  centerValue: string;
  size?: number;
}

export function DonutAllocationChart({ slices, centerLabel, centerValue, size = 164 }: DonutProps) {
  const [hoveredKey, setHoveredKey] = useState<string | null>(null);
  const stroke = 20;
  const r = (size - stroke) / 2;
  const circ = 2 * Math.PI * r;

  let accum = 0;
  const arcs = slices.map((s) => {
    const len = (Math.max(0, s.pct) / 100) * circ;
    const offset = -accum;
    accum += len;
    return { ...s, len, offset };
  });

  const active = arcs.find((a) => a.key === hoveredKey) ?? null;

  return (
    <div style={{ display: "flex", alignItems: "center", gap: 20, flexWrap: "wrap" }}>
      <div className="ring-wrap" style={{ width: size, height: size }}>
        <svg width={size} height={size} style={{ transform: "rotate(-90deg)" }}>
          <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--border)" strokeWidth={stroke} />
          {arcs.map((a) => (
            <circle
              key={a.key}
              cx={size / 2}
              cy={size / 2}
              r={r}
              fill="none"
              stroke={a.color}
              strokeWidth={hoveredKey === a.key ? stroke + 4 : stroke}
              strokeDasharray={`${a.len} ${circ}`}
              strokeDashoffset={a.offset}
              style={{ cursor: "pointer", transition: "stroke-width 0.16s ease, stroke-dasharray 0.5s ease" }}
              onMouseEnter={() => setHoveredKey(a.key)}
              onMouseLeave={() => setHoveredKey(null)}
            />
          ))}
        </svg>
        <div className="ring-center" style={{ padding: 24 }}>
          <div className="ring-sub">{active ? active.label : centerLabel}</div>
          <div className="ring-val" style={{ fontSize: "0.95rem" }}>
            {active ? `${active.pct}%` : centerValue}
          </div>
        </div>
      </div>

      <div className="list" style={{ flex: 1, minWidth: 210 }}>
        {arcs.map((a) => (
          <div
            key={a.key}
            className="list-item"
            style={{
              padding: "7px 11px",
              borderColor: hoveredKey === a.key ? a.color : undefined,
              cursor: "pointer",
            }}
            onMouseEnter={() => setHoveredKey(a.key)}
            onMouseLeave={() => setHoveredKey(null)}
          >
            <span style={{ display: "inline-flex", alignItems: "center", gap: 8, fontWeight: 600 }}>
              <span className="dot" style={{ background: a.color, width: 9, height: 9 }} />
              {a.label}
            </span>
            <span className="mono" style={{ fontSize: "0.82rem" }}>
              {a.valueText} · <span style={{ color: "var(--accent-text)" }}>{a.pct}%</span>
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

interface MacroItem {
  label: string;
  current: number;
  target: number;
  color: string;
}

export function MacroBalanceBars({ items }: { items: MacroItem[] }) {
  return (
    <div className="list">
      {items.map((m) => {
        const pct = m.target > 0 ? Math.min(100, Math.round((m.current / m.target) * 100)) : 0;
        return (
          <div key={m.label} style={{ display: "flex", flexDirection: "column", gap: 5 }}>
            <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.8rem" }}>
              <strong>{m.label}</strong>
              <span className="mono kpi-sub">
                {m.current}g / {m.target}g ({pct}%)
              </span>
            </div>
            <div className="progress-track">
              <div className="progress-fill" style={{ width: `${pct}%`, background: m.color }} />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function FdGrowthBar({
  principal,
  interest,
  principalText,
  interestText,
}: {
  principal: number;
  interest: number;
  principalText: string;
  interestText: string;
}) {
  const total = Math.max(1, principal + interest);
  const pPct = Math.round((principal / total) * 100);
  const iPct = 100 - pPct;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6, width: "100%" }}>
      <div
        style={{
          display: "flex",
          height: 12,
          borderRadius: 999,
          overflow: "hidden",
          border: "1px solid var(--border)",
          background: "var(--bg-input)",
        }}
      >
        <div style={{ width: `${pPct}%`, background: "var(--accent)", transition: "width 0.4s ease" }} />
        <div style={{ width: `${iPct}%`, background: "var(--green)", transition: "width 0.4s ease" }} />
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.76rem" }}>
        <span className="legend-item">
          <span className="dot" style={{ background: "var(--accent)" }} /> Principal {principalText} ({pPct}%)
        </span>
        <span className="legend-item">
          <span className="dot" style={{ background: "var(--green)" }} /> Interest +{interestText} ({iPct}%)
        </span>
      </div>
    </div>
  );
}

export function SpendBarChart({
  bars,
  height = 148,
  masked = false,
}: {
  bars: Array<{ label: string; amount: number }>;
  height?: number;
  masked?: boolean;
}) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const maxVal = Math.max(1, ...bars.map((b) => b.amount));

  return (
    <div style={{ position: "relative" }}>
      <div
        style={{
          display: "grid",
          gridTemplateColumns: `repeat(${Math.max(1, bars.length)}, minmax(0, 1fr))`,
          gap: bars.length > 15 ? 3 : 7,
          alignItems: "end",
          height,
          paddingTop: 18,
        }}
      >
        {bars.map((b, idx) => {
          const pct = Math.max(b.amount > 0 ? 6 : 2, Math.round((b.amount / maxVal) * 100));
          const active = hoverIdx === idx;
          return (
            <div
              key={`${b.label}-${idx}`}
              style={{
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                justifyContent: "flex-end",
                height: "100%",
                gap: 4,
                cursor: "pointer",
              }}
              onMouseEnter={() => setHoverIdx(idx)}
              onMouseLeave={() => setHoverIdx(null)}
            >
              <div
                style={{
                  width: "100%",
                  height: `${pct}%`,
                  borderRadius: 6,
                  background: active
                    ? "linear-gradient(180deg, var(--cyan), var(--accent))"
                    : b.amount > 0
                      ? "linear-gradient(180deg, var(--accent), var(--accent-2))"
                      : "var(--border)",
                  opacity: b.amount > 0 ? 0.92 : 0.45,
                  transition: "height 0.45s cubic-bezier(0.2, 0.8, 0.2, 1), background 0.15s ease",
                }}
              />
              <span style={{ fontSize: "0.64rem", color: "var(--muted)", whiteSpace: "nowrap" }}>
                {bars.length > 16 && idx % 3 !== 0 ? "" : b.label}
              </span>
            </div>
          );
        })}
      </div>
      {hoverIdx !== null && bars[hoverIdx] && (
        <div className="badge cyan" style={{ position: "absolute", top: 0, right: 0 }}>
          {bars[hoverIdx].label}: {masked ? "******" : bars[hoverIdx].amount.toLocaleString()}
        </div>
      )}
    </div>
  );
}
