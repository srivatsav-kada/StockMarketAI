import React from "react";
import { Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig, Easing } from "remotion";
import { C, L, chgStr, fmt, inter, mono, pctStr, tone } from "./theme";

type SceneProps = { data: any; accent: string; frames: number; brand?: { name: string; handle: string; logo?: string } };

const TOP = 250; // V1 scenes (candles, ladder) only
const LEFT = L.side;
const RIGHT = L.side;
const STAGE_INNER_H = L.stageBottom - L.stageTop - 2 * L.stagePad; // ~672px of usable card height
const STAGE_INNER_W = 1080 - 2 * L.side - 2 * L.stagePad; // ~892px

// ---------- helpers ----------
const useSpring = (delay = 0, damping = 16) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  return spring({ frame: f - delay, fps, config: { damping, stiffness: 160 } });
};

/** frame at which an item should appear: its voice cue (seconds) or a stagger fallback */
const revealFrame = (item: any, i: number, fps: number, base = 8, step = 14) =>
  typeof item?.at === "number" ? Math.max(0, Math.round(item.at * fps) - 4) : base + i * step;

/** "Text with **accent** words" */
const Rich: React.FC<{ text: string; accent: string }> = ({ text, accent }) => (
  <>
    {text.split("**").map((part, i) =>
      i % 2 ? (
        <span key={i} style={{ color: accent }}>
          {part}
        </span>
      ) : (
        <React.Fragment key={i}>{part}</React.Fragment>
      )
    )}
  </>
);

/** Brand mark: two small candles */
export const Logo: React.FC<{ accent: string; size?: number }> = ({ accent, size = 44 }) => (
  <svg width={size * 0.85} height={size} viewBox="0 0 34 40">
    <line x1={9} x2={9} y1={6} y2={38} stroke={accent} strokeWidth={3} strokeLinecap="round" />
    <rect x={3} y={14} width={12} height={17} rx={2} fill={accent} />
    <line x1={25} x2={25} y1={2} y2={30} stroke={C.text} strokeWidth={3} strokeLinecap="round" opacity={0.85} />
    <rect x={19} y={6} width={12} height={14} rx={2} fill={C.text} opacity={0.85} />
  </svg>
);

/** V1 title (candles / ladder only) */
const Title: React.FC<{ title?: string; sub?: string; accent: string }> = ({ title, sub, accent }) => {
  const s = useSpring(0);
  if (!title) return null;
  return (
    <div style={{ position: "absolute", top: TOP, left: LEFT, right: RIGHT, opacity: s, transform: `translateX(${(1 - s) * -40}px)` }}>
      <div style={{ fontFamily: inter, fontWeight: 900, fontSize: 66, color: C.text, lineHeight: 1.08 }}>
        <Rich text={title} accent={accent} />
      </div>
      {sub ? <div style={{ fontFamily: inter, fontWeight: 600, fontSize: 32, color: C.dim, marginTop: 14 }}>{sub}</div> : null}
    </div>
  );
};

/**
 * Content inside the fixed card (the card itself is drawn once in Short.tsx so it stays put
 * between scenes). Small title row on top, like a panel header; the big headline above the
 * card is the spoken sentence.
 */
const Stage: React.FC<{ title?: string; sub?: React.ReactNode; right?: React.ReactNode; accent: string; children: React.ReactNode }> = ({
  title,
  sub,
  right,
  accent,
  children,
}) => {
  const s = useSpring(0, 16);
  return (
    <div
      style={{
        position: "absolute",
        top: L.stageTop + L.stagePad,
        left: LEFT + L.stagePad,
        right: RIGHT + L.stagePad,
        height: STAGE_INNER_H,
        display: "flex",
        flexDirection: "column",
      }}
    >
      {title ? (
        <div style={{ marginBottom: 22, opacity: s, transform: `translateY(${(1 - s) * -14}px)` }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 20 }}>
            <div style={{ fontFamily: inter, fontWeight: 800, fontSize: 40, color: C.text, lineHeight: 1.12 }}>
              <Rich text={title} accent={accent} />
            </div>
            {right}
          </div>
          {sub ? (
            typeof sub === "string" ? (
              <div style={{ fontFamily: inter, fontWeight: 600, fontSize: 26, color: C.dim, marginTop: 6 }}>{sub}</div>
            ) : (
              <div style={{ marginTop: 10 }}>{sub}</div>
            )
          ) : null}
        </div>
      ) : null}
      <div style={{ position: "relative", flex: 1 }}>{children}</div>
    </div>
  );
};

const Pill: React.FC<{ change: number; pct: number; size?: number; decimals?: number }> = ({ change, pct, size = 40, decimals = 2 }) => (
  <span
    style={{
      display: "inline-flex",
      alignItems: "center",
      gap: 12,
      fontFamily: mono,
      fontWeight: 800,
      fontSize: size,
      color: tone(change),
      background: `${tone(change)}1F`,
      border: `2px solid ${tone(change)}55`,
      borderRadius: 14,
      padding: `${size * 0.2}px ${size * 0.45}px`,
      whiteSpace: "nowrap",
    }}
  >
    {change >= 0 ? "▲" : "▼"} {chgStr(change, decimals)} ({pctStr(pct)})
  </span>
);

const Spark: React.FC<{ values: number[]; color: string; w: number; h: number; progress: number }> = ({ values, color, w, h, progress }) => {
  const min = Math.min(...values);
  const max = Math.max(...values);
  const pts = values.map((v, i) => [(i / (values.length - 1)) * w, h - ((v - min) / (max - min || 1)) * h]);
  const d = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
  const len = w * 2;
  return (
    <svg width={w} height={h} style={{ overflow: "visible" }}>
      <path d={d} fill="none" stroke={color} strokeWidth={5} strokeLinecap="round" strokeLinejoin="round"
        strokeDasharray={len} strokeDashoffset={len * (1 - progress)} />
      {progress > 0.98 ? <circle cx={pts[pts.length - 1][0]} cy={pts[pts.length - 1][1]} r={8} fill={color} /> : null}
    </svg>
  );
};

/** price level: round numbers without decimals (26,000), others with two (25,909.15) */
const fmtLevel = (p: number) => fmt(p, Number.isInteger(p) ? 0 : 2);

const card: React.CSSProperties = { background: "rgba(255,255,255,0.045)", border: `2px solid ${C.panelBorder}`, borderRadius: 22 };

// ---------- scenes ----------

/**
 * Opening scene: the spoken sentence is the big hero text (Short.tsx); this draws the
 * counting index value and badge underneath it.
 */
const Hook: React.FC<SceneProps> = ({ data }) => {
  const f = useCurrentFrame();
  const n = useSpring(10, 14);
  // a hook may be headline-only, so only count when there's a value
  const count = data.value == null ? 0 : interpolate(f, [10, 45], [data.from ?? data.value, data.value], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.out(Easing.cubic),
  });
  const pill = useSpring(40, 12);
  const valueTop = 1000;
  return (
    <>
      {data.value != null ? (
        <div style={{ position: "absolute", top: valueTop, left: LEFT, right: RIGHT, opacity: n, transform: `translateY(${(1 - n) * 50}px)` }}>
          <div style={{ fontFamily: inter, fontWeight: 800, fontSize: 32, color: C.dim, letterSpacing: 6 }}>{data.label}</div>
          <div style={{ fontFamily: mono, fontWeight: 800, fontSize: 140, color: C.text, letterSpacing: -4, lineHeight: 1.08 }}>
            {fmt(count, data.decimals ?? 2)}
          </div>
          {data.change != null ? (
            <div style={{ marginTop: 14, opacity: pill, transform: `scale(${0.8 + 0.2 * pill})`, transformOrigin: "left center" }}>
              <Pill change={data.change} pct={data.changePct} size={42} />
            </div>
          ) : null}
        </div>
      ) : null}
      {data.badge ? (
        <div style={{ position: "absolute", top: data.value != null ? valueTop + 330 : valueTop, left: LEFT, opacity: pill, fontFamily: inter, fontWeight: 700, fontSize: 30, color: C.dim }}>
          {data.badge}
        </div>
      ) : null}
    </>
  );
};

/** Index cards with sparklines */
const IndexCards: React.FC<SceneProps> = ({ data, accent }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  return (
    <Stage title={data.title} sub={data.sub} accent={accent}>
      <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
        {data.items.map((it: any, i: number) => {
          const rf = revealFrame(it, i, fps, 10, 16);
          const s = spring({ frame: f - rf, fps, config: { damping: 15, stiffness: 150 } });
          const prog = interpolate(f, [rf + 6, rf + 30], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          return (
            <div key={i} style={{ ...card, borderLeft: `8px solid ${tone(it.change)}`, padding: "16px 26px", display: "flex", justifyContent: "space-between", alignItems: "center",
              opacity: s, transform: `translateX(${(1 - s) * 100}px)` }}>
              <div>
                <div style={{ fontFamily: inter, fontWeight: 800, fontSize: 28, color: C.dim, letterSpacing: 3 }}>{it.name}</div>
                <div style={{ fontFamily: mono, fontWeight: 800, fontSize: 60, color: C.text, letterSpacing: -2, lineHeight: 1.1 }}>{fmt(it.close)}</div>
              </div>
              <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 12 }}>
                <Pill change={it.change} pct={it.changePct} size={26} />
                {it.spark ? <Spark values={it.spark} color={tone(it.change)} w={220} h={60} progress={prog} /> : null}
              </div>
            </div>
          );
        })}
      </div>
    </Stage>
  );
};

/** Candlestick chart with level lines and annotations */
const Candles: React.FC<SceneProps> = ({ data, accent }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const bars: any[] = data.bars;
  const cw = 960, ch = 760;
  const padR = 210; // room for level labels
  const levels: any[] = data.levels ?? [];
  const prices = bars.flatMap((b) => [b.high, b.low]).concat(levels.map((l) => l.price));
  let lo = Math.min(...prices), hi = Math.max(...prices);
  const pad = (hi - lo) * 0.08;
  lo -= pad; hi += pad;
  const y = (p: number) => ch - ((p - lo) / (hi - lo)) * ch;
  const step = (cw - padR) / bars.length;
  const bw = step * 0.62;
  const top = TOP + (data.sub ? 210 : 150);
  return (
    <>
      <Title title={data.title} sub={data.sub} accent={accent} />
      <svg width={cw} height={ch + 60} style={{ position: "absolute", left: LEFT, top, overflow: "visible" }}>
        {bars.map((b, i) => {
          const appear = interpolate(f, [6 + i * 2.2, 14 + i * 2.2], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          const up = b.close >= b.open;
          const col = up ? C.up : C.down;
          const x = i * step + step / 2;
          const bodyTop = y(Math.max(b.open, b.close));
          const bodyH = Math.max(4, Math.abs(y(b.open) - y(b.close)));
          const isLast = i === bars.length - 1 && data.highlightLast;
          return (
            <g key={i} opacity={appear} transform={`translate(0, ${(1 - appear) * 30})`}>
              <line x1={x} x2={x} y1={y(b.high)} y2={y(b.low)} stroke={col} strokeWidth={4} />
              <rect x={x - bw / 2} y={bodyTop} width={bw} height={bodyH} fill={col} rx={3}
                stroke={isLast ? accent : "none"} strokeWidth={isLast ? 4 : 0} />
              {data.dateLabels && (i === bars.length - 1 || (i % 3 === 0 && i < bars.length - 2)) ? (
                <text x={x} y={ch + 46} fill={C.faint} fontFamily={mono} fontSize={24} textAnchor="middle">{b.date.slice(5).replace("-", "/")}</text>
              ) : null}
            </g>
          );
        })}
        {levels.map((l, i) => {
          const rf = revealFrame(l, i, fps, 40, 18);
          const p = interpolate(f, [rf, rf + 16], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          const ly = y(l.price);
          const col = l.color === "accent" ? accent : l.color ?? C.gold;
          return (
            <g key={`l${i}`} opacity={p}>
              <line x1={0} x2={(cw - padR + 10) * p} y1={ly} y2={ly} stroke={col} strokeWidth={3} strokeDasharray="14 10" />
              <rect x={cw - padR + 18} y={ly - 30} width={padR - 10} height={60} rx={10} fill={`${col}26`} stroke={col} strokeWidth={2} />
              <text x={cw - padR + 18 + (padR - 10) / 2} y={ly - 4} fill={col} fontFamily={mono} fontWeight={800} fontSize={24} textAnchor="middle">{fmt(l.price, Number.isInteger(l.price) ? 0 : 2)}</text>
              <text x={cw - padR + 18 + (padR - 10) / 2} y={ly + 22} fill={C.dim} fontFamily={inter} fontWeight={700} fontSize={18} textAnchor="middle">{l.label}</text>
            </g>
          );
        })}
        {(data.annotations ?? []).map((a: any, i: number) => {
          const idx = a.bar < 0 ? bars.length + a.bar : a.bar;
          const b = bars[idx];
          const rf = revealFrame(a, i, fps, 50, 20);
          const s = spring({ frame: f - rf, fps, config: { damping: 12, stiffness: 180 } });
          const x = idx * step + step / 2;
          const above = a.pos !== "below";
          const yy = above ? y(b.high) - 34 : y(b.low) + 50;
          const col = a.color === "up" ? C.up : a.color === "down" ? C.down : accent;
          return (
            <g key={`a${i}`} opacity={s} transform={`translate(${x}, ${yy}) scale(${s})`}>
              <rect x={-a.text.length * 9.5 - 14} y={-30} width={a.text.length * 19 + 28} height={46} rx={10} fill={col} />
              <text x={0} y={2} fill={C.bg} fontFamily={inter} fontWeight={900} fontSize={26} textAnchor="middle">{a.text}</text>
            </g>
          );
        })}
      </svg>
    </>
  );
};

/** Horizontal bar chart of % movers */
const Movers: React.FC<SceneProps> = ({ data, accent }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const items: any[] = data.items;
  const maxAbs = Math.max(...items.map((i) => Math.abs(i.pct)));
  const gap = items.length > 5 ? 16 : 26;
  return (
    <Stage title={data.title} sub={data.sub} accent={accent}>
      <div style={{ display: "flex", flexDirection: "column", gap }}>
        {items.map((it, i) => {
          const rf = revealFrame(it, i, fps, 8, 8);
          const p = interpolate(f, [rf, rf + 18], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });
          const col = tone(it.pct);
          return (
            <div key={i} style={{ opacity: Math.min(1, p * 2) }}>
              <div style={{ display: "flex", justifyContent: "space-between", fontFamily: inter, fontWeight: 800, fontSize: 32, color: C.text, marginBottom: 8 }}>
                <span>{it.name}</span>
                <span style={{ fontFamily: mono, color: col }}>{pctStr(it.pct * p)}</span>
              </div>
              <div style={{ height: 26, borderRadius: 13, background: "rgba(255,255,255,0.06)" }}>
                <div style={{ height: 26, borderRadius: 13, width: `${(Math.abs(it.pct) / maxAbs) * 100 * p}%`, background: `linear-gradient(90deg, ${col}88, ${col})`, boxShadow: `0 0 20px ${col}66` }} />
              </div>
            </div>
          );
        })}
      </div>
    </Stage>
  );
};

/** Numbered reasons / alert points, each revealed on its voice cue */
const Reasons: React.FC<SceneProps> = ({ data, accent }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const alert = data.style === "alert";
  return (
    <Stage title={data.title} sub={data.sub} accent={accent}>
      <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
        {data.items.map((it: any, i: number) => {
          const rf = revealFrame(it, i, fps, 10, 24);
          const s = spring({ frame: f - rf, fps, config: { damping: 15, stiffness: 160 } });
          const col = alert ? C.gold : accent;
          return (
            <div key={i} style={{ ...card, opacity: s, transform: `translateY(${(1 - s) * 40}px)`, display: "flex", gap: 24, alignItems: "center", padding: "20px 24px" }}>
              <div style={{ minWidth: 68, height: 68, borderRadius: 34, background: `${col}26`, border: `3px solid ${col}`, display: "flex", alignItems: "center", justifyContent: "center", fontFamily: inter, fontWeight: 900, fontSize: 28, color: col }}>
                {it.icon ?? (alert ? "!" : i + 1)}
              </div>
              <div>
                <div style={{ fontFamily: inter, fontWeight: 800, fontSize: 36, color: C.text, lineHeight: 1.15 }}>{it.text}</div>
                {it.detail ? <div style={{ fontFamily: inter, fontWeight: 600, fontSize: 27, color: C.dim, marginTop: 4 }}>{it.detail}</div> : null}
              </div>
            </div>
          );
        })}
      </div>
    </Stage>
  );
};

/** Vertical price ladder: levels to watch around the current price */
const Ladder: React.FC<SceneProps> = ({ data, accent }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const levels: any[] = [...data.levels].sort((a, b) => b.price - a.price);
  const all = levels.map((l) => l.price).concat([data.current]);
  let lo = Math.min(...all), hi = Math.max(...all);
  const pad = (hi - lo) * 0.1;
  lo -= pad; hi += pad;
  const top = TOP + (data.sub ? 230 : 170);
  const h = 1180 - top;
  const y = (p: number) => ((hi - p) / (hi - lo)) * h;
  const kindCol = (k: string) => (k === "resistance" ? C.down : k === "support" ? C.up : k === "key" ? C.gold : C.dim);
  const cur = useSpring(6, 14);
  const pulse = 0.5 + 0.5 * Math.sin(f / 5);
  return (
    <>
      <Title title={data.title} sub={data.sub} accent={accent} />
      <div style={{ position: "absolute", top, left: LEFT, right: RIGHT, height: h }}>
        {data.zone ? (() => {
          const zs = useZone(f, data.zone, fps);
          return (
            <div style={{ position: "absolute", left: 0, right: 0, top: y(data.zone.to), height: y(data.zone.from) - y(data.zone.to), background: `${accent}18`, border: `2px dashed ${accent}88`, borderRadius: 16, opacity: zs }}>
              <span style={{ position: "absolute", right: 16, bottom: 10, fontFamily: inter, fontWeight: 800, fontSize: 24, letterSpacing: 2, color: accent }}>{data.zone.label}</span>
            </div>
          );
        })() : null}
        {levels.map((l, i) => {
          const rf = revealFrame(l, i, fps, 14, 14);
          const p = interpolate(f, [rf, rf + 14], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          const col = kindCol(l.kind);
          // label goes above the line unless the level above is too close; then below
          const prevGap = i > 0 ? y(l.price) - y(levels[i - 1].price) : 999;
          const labelTop = prevGap < 62 ? 10 : -50;
          return (
            <div key={i} style={{ position: "absolute", top: y(l.price) - 2, left: 0, right: 0, opacity: p }}>
              <div style={{ height: 4, width: `${p * 100}%`, background: col, opacity: 0.85 }} />
              <div style={{ position: "absolute", top: labelTop, left: 0, display: "flex", gap: 16, alignItems: "baseline" }}>
                <span style={{ fontFamily: mono, fontWeight: 800, fontSize: 40, color: col }}>{fmt(l.price, l.decimals ?? (Number.isInteger(l.price) ? 0 : 2))}</span>
                <span style={{ fontFamily: inter, fontWeight: 700, fontSize: 28, color: C.dim }}>{l.label}</span>
              </div>
            </div>
          );
        })}
        <div style={{ position: "absolute", top: y(data.current) - 34, right: 0, opacity: cur, transform: `translateX(${(1 - cur) * 80}px)`, display: "flex", alignItems: "center", gap: 14 }}>
          <div style={{ width: 22, height: 22, borderRadius: 11, background: accent, boxShadow: `0 0 ${10 + pulse * 24}px ${accent}` }} />
          <div style={{ background: accent, color: C.bg, fontFamily: mono, fontWeight: 800, fontSize: 38, padding: "10px 20px", borderRadius: 12 }}>
            {data.currentLabel ?? "CLOSE"} {fmt(data.current)}
          </div>
        </div>
      </div>
    </>
  );
};
const useZone = (f: number, zone: any, fps: number) =>
  interpolate(f, [revealFrame(zone, 0, fps, 30), revealFrame(zone, 0, fps, 30) + 14], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

/** Grouped tiles for global markets */
const GlobalGrid: React.FC<SceneProps> = ({ data, accent }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  let k = 0;
  return (
    <Stage title={data.title} sub={data.sub} accent={accent}>
      <div style={{ display: "flex", flexDirection: "column", gap: 26 }}>
        {data.groups.map((g: any, gi: number) => (
          <div key={gi}>
            <div style={{ fontFamily: inter, fontWeight: 800, fontSize: 24, letterSpacing: 4, color: accent, marginBottom: 12 }}>{g.label}</div>
            <div style={{ display: "grid", gridTemplateColumns: g.items.length === 1 ? "1fr" : "1fr 1fr", gap: 16 }}>
              {g.items.map((it: any) => {
                const i = k++;
                const rf = revealFrame(it.at != null ? it : g, i, fps, 8, 7) + (it.at == null && g.at != null ? (i % 4) * 4 : 0);
                const s = spring({ frame: f - rf, fps, config: { damping: 15, stiffness: 170 } });
                const col = tone(it.pct);
                return (
                  <div key={i} style={{ ...card, opacity: s, transform: `scale(${0.85 + 0.15 * s})`, borderTop: `6px solid ${col}`, borderRadius: 20, padding: "16px 22px" }}>
                    <div style={{ fontFamily: inter, fontWeight: 800, fontSize: 26, color: C.dim }}>{it.name}</div>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginTop: 4 }}>
                      <span style={{ fontFamily: mono, fontWeight: 800, fontSize: 36, color: C.text }}>{it.valueText ?? fmt(it.value, it.decimals ?? 2)}</span>
                      <span style={{ fontFamily: mono, fontWeight: 800, fontSize: 28, color: col }}>{it.pct >= 0 ? "▲" : "▼"} {pctStr(it.pct)}</span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        ))}
      </div>
    </Stage>
  );
};

/**
 * Closing call to action. The spoken line is the headline above; this draws the time box
 * (teaser for the next slot) or the brand mark, the sub line and the button.
 */
const Outro: React.FC<SceneProps> = ({ data, accent, brand }) => {
  const f = useCurrentFrame();
  const a = useSpring(0, 12);
  const b = useSpring(14, 12);
  const glow = 0.5 + 0.5 * Math.sin(f / 6);
  if (brand?.logo) {
    // channel logo as the closing image; the time box (next-slot teaser) sits under it
    return (
      <div style={{ position: "absolute", top: 700, left: LEFT, right: RIGHT, display: "flex", flexDirection: "column", alignItems: "center" }}>
        <Img src={staticFile(brand.logo)} style={{ width: data.time ? 300 : 380, height: data.time ? 300 : 380, borderRadius: "50%", opacity: a, transform: `scale(${0.8 + 0.2 * a})`,
          boxShadow: `0 0 ${30 + glow * 40}px ${C.gold}55` }} />
        {data.time ? (
          <div style={{ marginTop: 34, opacity: b, fontFamily: mono, fontWeight: 800, fontSize: 76, color: accent, border: `5px solid ${accent}`, borderRadius: 26, padding: "4px 36px", boxShadow: `0 0 ${20 + glow * 30}px ${accent}55` }}>
            {data.time}
          </div>
        ) : null}
        {data.sub ? <div style={{ marginTop: 24, opacity: b, fontFamily: inter, fontWeight: 600, fontSize: 32, color: C.dim }}>{data.sub}</div> : null}
        {data.cta ? (
          <div style={{ marginTop: 40, opacity: b, transform: `translateY(${(1 - b) * 30}px)` }}>
            <span style={{ fontFamily: inter, fontWeight: 900, fontSize: 38, letterSpacing: 2, color: C.bg, background: accent, padding: "18px 46px", borderRadius: 60, boxShadow: `0 0 ${20 + glow * 30}px ${accent}66` }}>{data.cta}</span>
          </div>
        ) : null}
      </div>
    );
  }
  return (
    <>
      <div style={{ position: "absolute", top: 760, left: LEFT, right: RIGHT, textAlign: "center", opacity: a, transform: `scale(${0.85 + 0.15 * a})` }}>
        {data.time ? (
          <div style={{ display: "inline-block", fontFamily: mono, fontWeight: 800, fontSize: 120, color: accent, border: `6px solid ${accent}`, borderRadius: 32, padding: "10px 46px", boxShadow: `0 0 ${30 + glow * 40}px ${accent}66` }}>
            {data.time}
          </div>
        ) : (
          <>
            <div style={{ display: "inline-flex", filter: `drop-shadow(0 0 ${16 + glow * 20}px ${accent}88)` }}>
              <Logo accent={accent} size={150} />
            </div>
            {brand ? <div style={{ fontFamily: inter, fontWeight: 900, fontSize: 50, letterSpacing: 3, color: C.text, marginTop: 26 }}>{brand.name}</div> : null}
          </>
        )}
        {data.sub ? <div style={{ fontFamily: inter, fontWeight: 600, fontSize: 34, color: C.dim, marginTop: 30 }}>{data.sub}</div> : null}
      </div>
      {data.cta ? (
        <div style={{ position: "absolute", top: 1190, left: 0, right: 0, textAlign: "center", opacity: b, transform: `translateY(${(1 - b) * 40}px)` }}>
          <span style={{ fontFamily: inter, fontWeight: 900, fontSize: 40, letterSpacing: 2, color: C.bg, background: accent, padding: "20px 48px", borderRadius: 60, boxShadow: `0 0 ${20 + glow * 30}px ${accent}66` }}>{data.cta}</span>
        </div>
      ) : null}
    </>
  );
};

/**
 * V2 trading chart: close + change, then candlesticks with price axis,
 * support/resistance zones and level lines that light up on their voice cue.
 */
const niceStep = (range: number, ticks: number) => {
  const raw = range / ticks;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const n = raw / mag;
  return (n < 1.5 ? 1 : n < 3 ? 2 : n < 7 ? 5 : 10) * mag;
};

const Chart: React.FC<SceneProps> = ({ data, accent }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const bars: any[] = data.bars;
  const zones: any[] = data.zones ?? [];
  const levels: any[] = data.levels ?? [];
  const last = bars[bars.length - 1];

  // layout inside the card: title row (~50) + close row (~60) + gaps, the rest is chart
  const cw = STAGE_INNER_W;
  const ch = STAGE_INNER_H - 140 - 44; // 44px for date labels
  const axisW = 160;
  const plotW = cw - axisW;
  const prices = bars.flatMap((b) => [b.high, b.low])
    .concat(levels.map((l) => l.price))
    .concat(zones.flatMap((z) => [z.from, z.to]));
  let lo = Math.min(...prices), hi = Math.max(...prices);
  const pad = (hi - lo) * 0.07;
  lo -= pad; hi += pad;
  const y = (p: number) => ((hi - p) / (hi - lo)) * ch;
  const step = plotW / bars.length;
  const bw = step * 0.6;
  const tick = niceStep(hi - lo, 5);
  const ticks: number[] = [];
  for (let t = Math.ceil(lo / tick) * tick; t <= hi; t += tick) ticks.push(t);
  const zoom = interpolate(f, [0, 90], [1.04, 1], { extrapolateRight: "clamp", easing: Easing.out(Easing.quad) });
  const kindCol = (k: string) => (k === "resistance" ? C.down : k === "support" ? C.up : k === "key" ? C.gold : accent);
  // axis tags (levels + current price) never overlap: nudge apart, the dashed line stays at the true price
  const tags = levels.map((l, i) => ({ key: `l${i}`, y: y(l.price) })).concat([{ key: "cur", y: y(data.close ?? last.close) }]).sort((a, b) => a.y - b.y);
  for (let i = 1; i < tags.length; i++) if (tags[i].y - tags[i - 1].y < 48) tags[i].y = tags[i - 1].y + 48;
  const tagY: Record<string, number> = Object.fromEntries(tags.map((t) => [t.key, t.y]));
  const tickHidden = (ty: number) => tags.some((t) => Math.abs(t.y - ty) < 32);

  const closeRow = (
    <div style={{ display: "flex", alignItems: "center", gap: 18 }}>
      <span style={{ fontFamily: mono, fontWeight: 800, fontSize: 44, color: C.text }}>{fmt(data.close ?? last.close)}</span>
      {data.change != null ? <Pill change={data.change} pct={data.changePct} size={26} /> : null}
    </div>
  );

  return (
    <Stage title={data.title} sub={closeRow} accent={accent}>
      <svg width={cw} height={ch + 44} style={{ position: "absolute", left: 0, top: 6, overflow: "visible", transform: `scale(${zoom})`, transformOrigin: "70% 50%" }}>
        {/* grid + price axis */}
        {ticks.map((t, i) => (
          <g key={`t${i}`}>
            <line x1={0} x2={plotW} y1={y(t)} y2={y(t)} stroke="rgba(255,255,255,0.07)" strokeWidth={2} />
            {tickHidden(y(t)) ? null : <text x={plotW + 14} y={y(t) + 8} fill={C.faint} fontFamily={mono} fontSize={22}>{fmt(t, 0)}</text>}
          </g>
        ))}
        {/* zones */}
        {zones.map((z, i) => {
          const rf = revealFrame(z, i, fps, 20, 20);
          const p = interpolate(f, [rf, rf + 12], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });
          const col = kindCol(z.kind);
          const top = y(Math.max(z.from, z.to));
          const h = Math.max(6, Math.abs(y(z.from) - y(z.to)));
          return (
            <g key={`z${i}`} opacity={p}>
              <rect x={0} y={top} width={plotW * p} height={h} fill={`${col}24`} stroke={`${col}AA`} strokeWidth={2} strokeDasharray="10 8" rx={6} />
              <rect x={6} y={z.labelBelow ? top + h + 4 : top - 42} width={z.label.length * 19 + 24} height={36} rx={8} fill={C.bg} opacity={0.85} />
              <text x={18} y={z.labelBelow ? top + h + 30 : top - 16} fill={col} fontFamily={inter} fontWeight={900} fontSize={26} letterSpacing={2}>{z.label}</text>
            </g>
          );
        })}
        {/* candles */}
        {bars.map((b, i) => {
          const appear = interpolate(f, [4 + i * 1.6, 10 + i * 1.6], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          const up = b.close >= b.open;
          const col = up ? C.up : C.down;
          const x = i * step + step / 2;
          const bodyTop = y(Math.max(b.open, b.close));
          const bodyH = Math.max(4, Math.abs(y(b.open) - y(b.close)));
          const isLast = i === bars.length - 1;
          return (
            <g key={i} opacity={appear}>
              <line x1={x} x2={x} y1={y(b.high)} y2={y(b.low)} stroke={col} strokeWidth={4} />
              <rect x={x - bw / 2} y={bodyTop} width={bw} height={bodyH} fill={col} rx={3} />
              {isLast ? <rect x={x - bw / 2 - 8} y={y(b.high) - 8} width={bw + 16} height={y(b.low) - y(b.high) + 16} fill="none" stroke={accent} strokeWidth={3} rx={8} opacity={0.8} /> : null}
              {i === bars.length - 1 || (i % 3 === 0 && i < bars.length - 2) ? (
                <text x={x} y={ch + 38} fill={C.faint} fontFamily={mono} fontSize={22} textAnchor="middle">{b.date.slice(5).replace("-", "/")}</text>
              ) : null}
            </g>
          );
        })}
        {/* levels: line + axis tag; flash when cued */}
        {levels.map((l, i) => {
          const rf = revealFrame(l, i, fps, 30, 18);
          const p = interpolate(f, [rf, rf + 12], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          const flash = interpolate(f, [rf, rf + 8, rf + 30], [0, 1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          const col = kindCol(l.kind);
          const ly = y(l.price);
          return (
            <g key={`l${i}`} opacity={p}>
              <line x1={0} x2={plotW * p} y1={ly} y2={ly} stroke={col} strokeWidth={3 + flash * 4} strokeDasharray="16 10" />
              <rect x={plotW + 4} y={tagY[`l${i}`] - 22} width={axisW - 4} height={44} rx={8} fill={col} />
              <text x={plotW + 4 + (axisW - 4) / 2} y={tagY[`l${i}`] + 9} fill={C.bg} fontFamily={mono} fontWeight={800} fontSize={24} textAnchor="middle">
                {fmt(l.price, Number.isInteger(l.price) ? 0 : 2)}
              </text>
              {/* label on the left (older candles), on a dark pill so candles never hide it */}
              <rect x={6} y={(l.labelBelow ? ly + 10 : ly - 44)} width={l.label.length * 17 + 24} height={36} rx={8} fill={C.bg} opacity={0.85} />
              <text x={18} y={l.labelBelow ? ly + 36 : ly - 18} fill={col} fontFamily={inter} fontWeight={800} fontSize={26}>{l.label}</text>
            </g>
          );
        })}
        {/* current price tag */}
        {(() => {
          const p = interpolate(f, [16, 28], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          const cy = y(data.close ?? last.close);
          return (
            <g opacity={p}>
              <line x1={0} x2={plotW} y1={cy} y2={cy} stroke={accent} strokeWidth={2} opacity={0.5} />
              <rect x={plotW + 4} y={tagY.cur - 22} width={axisW - 4} height={44} rx={8} fill={C.bg} stroke={accent} strokeWidth={3} />
              <text x={plotW + 4 + (axisW - 4) / 2} y={tagY.cur + 9} fill={accent} fontFamily={mono} fontWeight={800} fontSize={24} textAnchor="middle">{fmt(data.close ?? last.close, 0)}</text>
            </g>
          );
        })()}
      </svg>
    </Stage>
  );
};

/**
 * Daily plan card: resistance / support columns, breakout & breakdown triggers, no-trade zone.
 * All prices are observed levels from the snapshot (session highs/lows, round numbers), never targets.
 */
const TradePlan: React.FC<SceneProps> = ({ data, accent }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pop = (obj: any, i: number) => {
    const rf = revealFrame(obj, i, fps, 10, 22);
    return spring({ frame: f - rf, fps, config: { damping: 15, stiffness: 170 } });
  };
  const column = (group: any, title: string, col: string, i: number) => {
    const s = pop(group, i);
    return (
      <div style={{ flex: 1, opacity: s, transform: `translateY(${(1 - s) * 30}px)`, background: "rgba(255,255,255,0.045)", border: `2px solid ${col}66`, borderRadius: 20, overflow: "hidden" }}>
        <div style={{ background: `${col}26`, borderBottom: `2px solid ${col}66`, padding: "9px 20px", fontFamily: inter, fontWeight: 900, fontSize: 26, letterSpacing: 3, color: col }}>
          {title}
        </div>
        {group.items.map((it: any, k: number) => {
          const rs = spring({ frame: f - revealFrame(group, i, fps, 10, 22) - 6 - k * 5, fps, config: { damping: 16, stiffness: 180 } });
          return (
            <div key={k} style={{ padding: "7px 20px", borderTop: k ? `1px solid ${C.panelBorder}` : "none", opacity: rs, display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
              <span style={{ fontFamily: mono, fontWeight: 800, fontSize: 36, color: C.text }}>{fmt(it.price, Number.isInteger(it.price) ? 0 : 2)}</span>
              <span style={{ fontFamily: inter, fontWeight: 700, fontSize: 20, color: C.dim }}>{it.label}</span>
            </div>
          );
        })}
      </div>
    );
  };
  const t = pop(data.triggers, 2);
  const z = pop(data.zone, 3);
  const zPulse = 0.5 + 0.5 * Math.sin(f / 6);
  const trigger = (label: string, price: number, col: string, arrow: string) => (
    <div style={{ flex: 1, opacity: t, transform: `scale(${0.9 + 0.1 * t})`, background: `${col}1A`, border: `2px solid ${col}88`, borderRadius: 20, padding: "10px 20px" }}>
      <div style={{ fontFamily: inter, fontWeight: 900, fontSize: 23, letterSpacing: 2, color: col }}>{arrow} {label}</div>
      <div style={{ fontFamily: mono, fontWeight: 800, fontSize: 42, color: C.text }}>{fmtLevel(price)}</div>
    </div>
  );
  return (
    <Stage title={data.title} sub={data.sub} accent={accent}>
      <div style={{ display: "flex", flexDirection: "column", gap: 13, marginTop: -6 }}>
        <div style={{ display: "flex", gap: 18 }}>
          {column(data.resistance, "RESISTANCE", C.down, 0)}
          {column(data.support, "SUPPORT", C.up, 1)}
        </div>
        <div style={{ display: "flex", gap: 18 }}>
          {trigger("BREAKOUT ABOVE", data.triggers.above, C.up, "▲")}
          {trigger("BREAKDOWN BELOW", data.triggers.below, C.down, "▼")}
        </div>
        <div style={{ opacity: z, transform: `translateY(${(1 - z) * 30}px)`, background: `${C.gold}14`, border: `3px solid ${C.gold}`, borderRadius: 22, padding: "9px 24px", textAlign: "center",
          boxShadow: `0 0 ${12 + zPulse * 22}px ${C.gold}44` }}>
          <div style={{ fontFamily: inter, fontWeight: 900, fontSize: 28, letterSpacing: 5, color: C.gold }}>NO-TRADE ZONE</div>
          <div style={{ fontFamily: mono, fontWeight: 800, fontSize: 52, color: C.text, margin: "2px 0" }}>
            {fmtLevel(data.zone.from)} – {fmtLevel(data.zone.to)}
          </div>
          <div style={{ fontFamily: inter, fontWeight: 700, fontSize: 23, color: C.dim }}>{data.zone.note}</div>
        </div>
        {data.footnote ? (
          <div style={{ textAlign: "center", opacity: z, fontFamily: inter, fontWeight: 600, fontSize: 19, color: C.faint }}>{data.footnote}</div>
        ) : null}
      </div>
    </Stage>
  );
};

export const SCENES: Record<string, React.FC<SceneProps>> = {
  tradePlan: TradePlan,
  chart: Chart,
  hook: Hook,
  indexCards: IndexCards,
  candles: Candles,
  movers: Movers,
  reasons: Reasons,
  ladder: Ladder,
  globalGrid: GlobalGrid,
  outro: Outro,
};
