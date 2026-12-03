import React from "react";
import {
  AbsoluteFill,
  Audio,
  Img,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { ACCENTS, C, L, inter, mono } from "./theme";
import { Scene, ShortProps, Word } from "./types";
import { Logo, SCENES } from "./scenes";

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

const Background: React.FC<{ accent: string }> = ({ accent }) => {
  const f = useCurrentFrame();
  const drift = (f * 0.6) % 80;
  return (
    <AbsoluteFill style={{ background: `radial-gradient(120% 70% at 50% 0%, ${C.bg2} 0%, ${C.bg} 60%)` }}>
      {/* slow-moving grid */}
      <AbsoluteFill
        style={{
          backgroundImage:
            "linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px)",
          backgroundSize: "80px 80px",
          backgroundPosition: `0px ${drift}px`,
          maskImage: "linear-gradient(to bottom, transparent 0%, black 20%, black 70%, transparent 100%)",
        }}
      />
      {/* two soft glows (radial gradients, not CSS blur: same look, far cheaper to render) */}
      <div
        style={{
          position: "absolute",
          width: 900,
          height: 900,
          left: -120 + Math.sin(f / 70) * 60,
          top: 420 + Math.cos(f / 90) * 40,
          borderRadius: "50%",
          background: `radial-gradient(circle, ${accent}30 0%, ${accent}12 35%, transparent 70%)`,
        }}
      />
      <div
        style={{
          position: "absolute",
          width: 800,
          height: 800,
          left: 520 + Math.cos(f / 80) * 40,
          top: 1100 + Math.sin(f / 100) * 40,
          borderRadius: "50%",
          background: `radial-gradient(circle, ${C.up}14 0%, ${C.up}08 35%, transparent 70%)`,
        }}
      />
    </AbsoluteFill>
  );
};

/** Brand row + topic chip, a thin progress line under it, then date and disclaimer */
const Header: React.FC<{ props: ShortProps; accent: string; total: number }> = ({ props, accent, total }) => {
  const f = useCurrentFrame();
  const progress = Math.min(1, f / total);
  return (
    <>
      <div
        style={{
          position: "absolute",
          top: L.headerTop,
          left: L.side,
          right: L.side,
          height: 60,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          fontFamily: inter,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
          {props.brand.logo ? (
            <Img src={staticFile(props.brand.logo)} style={{ width: 72, height: 72, borderRadius: 36, boxShadow: `0 0 18px ${C.gold}55` }} />
          ) : (
            <Logo accent={accent} size={44} />
          )}
          <span style={{ color: C.text, fontWeight: 900, fontSize: 36, letterSpacing: 2 }}>{props.brand.name}</span>
        </div>
        <span
          style={{
            fontWeight: 800,
            fontSize: 24,
            letterSpacing: 3,
            color: C.text,
            background: `${accent}22`,
            border: `2px solid ${accent}77`,
            padding: "8px 22px",
            borderRadius: 40,
          }}
        >
          {props.video.kicker}
        </span>
      </div>
      <div style={{ position: "absolute", top: L.progressTop, left: L.side, right: L.side, height: 5, borderRadius: 3, background: "rgba(255,255,255,0.08)" }}>
        <div style={{ height: 5, borderRadius: 3, width: `${progress * 100}%`, background: accent, boxShadow: `0 0 14px ${accent}` }} />
      </div>
      <div
        style={{
          position: "absolute",
          top: L.metaTop,
          left: L.side,
          right: L.side,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
        }}
      >
        {/* date: big and bright with a "live" dot, so viewers see this is the latest update */}
        <span style={{ display: "flex", alignItems: "center", gap: 14 }}>
          <span style={{ width: 16, height: 16, borderRadius: 8, background: C.up, boxShadow: `0 0 ${8 + 10 * (0.5 + 0.5 * Math.sin(f / 6))}px ${C.up}` }} />
          <span style={{ fontFamily: mono, fontWeight: 800, fontSize: 36, color: C.text, letterSpacing: 1 }}>{props.video.dateLabel}</span>
        </span>
        <span style={{ fontFamily: inter, fontWeight: 600, fontSize: 22, color: C.faint }}>Educational · Not investment advice</span>
      </div>
    </>
  );
};

// ---------- spoken headline: the sentence being said, words appearing as they're spoken ----------

const STOP = new Set(["the", "a", "an", "to", "of", "and", "in", "on", "for", "is", "it", "at", "by", "with", "its", "our", "we", "you", "your", "this", "that", "just"]);
const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9]/g, "");

/** words to colour: the **accent** phrases of the scene's title/headline, plus any number */
const markAccent = (words: Word[], data: any) => {
  const src = [data?.title, data?.headline].filter(Boolean).join(" ");
  const phrases = src.split("**").filter((_: string, i: number) => i % 2).map((p: string) => p.split(/\s+/).map(norm).filter(Boolean));
  const toks = words.map((w) => norm(w.text));
  const hit = toks.map(() => false);
  phrases.forEach((ph: string[]) => {
    if (!ph.length) return;
    let matched = false;
    for (let i = 0; i + ph.length <= toks.length; i++) {
      if (ph.every((t, k) => toks[i + k] === t)) {
        ph.forEach((_, k) => (hit[i + k] = true));
        matched = true;
      }
    }
    if (!matched) ph.forEach((t) => t.length >= 4 && !STOP.has(t) && toks.forEach((x, i) => x === t && (hit[i] = true)));
  });
  toks.forEach((t, i) => /\d/.test(t) && (hit[i] = true));
  return hit;
};

/** split narration into sentences; long ones split at the comma nearest the middle */
const sentenceChunks = (words: Word[], maxWords: number) => {
  const sentences: number[][] = [];
  let cur: number[] = [];
  words.forEach((w, i) => {
    cur.push(i);
    if (/[.!?]["')]?$/.test(w.text)) {
      sentences.push(cur);
      cur = [];
    }
  });
  if (cur.length) sentences.push(cur);
  const out: number[][] = [];
  const split = (c: number[]) => {
    if (c.length <= maxWords) return void out.push(c);
    let best = -1;
    let bestD = 1e9;
    c.forEach((idx, k) => {
      if (k >= 1 && k < c.length - 2 && /[,;:]$/.test(words[idx].text)) {
        const d = Math.abs(k + 1 - c.length / 2);
        if (d < bestD) {
          bestD = d;
          best = k;
        }
      }
    });
    const cut = best >= 0 ? best + 1 : Math.ceil(c.length / 2);
    split(c.slice(0, cut));
    split(c.slice(cut));
  };
  sentences.forEach(split);
  return out;
};

const SpokenHeadline: React.FC<{ words: Word[]; data: any; accent: string; hero: boolean; kicker?: string }> = ({ words, data, accent, hero, kicker }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = f / fps;
  // hook scene: big left-aligned "hero" text under an accent bar + the topic label
  const kick = hero && kicker ? (
    <>
      <div style={{ position: "absolute", top: L.heroKickerTop, left: L.side, width: 140, height: 8, borderRadius: 4, background: accent, opacity: interpolate(f, [0, 8], [0, 1], clamp) }} />
      <div style={{ position: "absolute", top: L.heroKickerTop + 30, left: L.side, fontFamily: inter, fontWeight: 800, fontSize: 32, letterSpacing: 6, color: accent, opacity: interpolate(f, [2, 10], [0, 1], clamp) }}>
        {kicker}
      </div>
    </>
  ) : null;
  if (!words.length) return kick;
  const chunks = sentenceChunks(words, hero ? 9 : 14);
  const hit = markAccent(words, data);
  let idx = -1;
  chunks.forEach((c, i) => {
    if (t >= words[c[0]].start - 0.12) idx = i;
  });
  const chunk = idx >= 0 ? chunks[idx] : null;
  const n = chunk ? chunk.length : 0;
  const size = hero ? (n <= 4 ? 118 : n <= 7 ? 100 : 86) : n <= 6 ? 74 : n <= 10 ? 66 : 58;
  const box: React.CSSProperties = hero
    ? { position: "absolute", top: L.heroTop, left: L.side - size * 0.13, right: L.side, display: "flex", flexWrap: "wrap", alignContent: "flex-start" }
    : {
        position: "absolute",
        top: L.captionTop,
        height: L.captionBottom - L.captionTop,
        left: L.side,
        right: L.side,
        display: "flex",
        flexWrap: "wrap",
        justifyContent: "center",
        alignContent: "center",
      };
  // whole sentence shows at once; the word being spoken gets a filled accent box
  let active = -1;
  if (chunk) {
    chunk.forEach((wi) => {
      if (t >= words[wi].start - 0.03) active = wi;
    });
    const lastWi = chunk[chunk.length - 1];
    if (active === lastWi && t > words[lastWi].end + 0.25) active = -1;
  }
  const pop = chunk ? spring({ frame: f - Math.round((words[chunk[0]].start - 0.12) * fps), fps, config: { damping: 14, stiffness: 220 } }) : 0;
  return (
    <>
      {kick}
      {chunk ? (
        <div style={{ ...box, opacity: pop, transform: `scale(${0.92 + 0.08 * pop})`, transformOrigin: hero ? "left top" : "center center", rowGap: size * 0.08 }}>
          {chunk.map((wi) => {
            const on = wi === active;
            return (
              <span
                key={wi}
                style={{
                  fontFamily: inter,
                  fontWeight: 900,
                  fontSize: size,
                  lineHeight: 1.1,
                  letterSpacing: hero ? -2 : -1,
                  padding: `0 ${size * 0.13}px`,
                  borderRadius: size * 0.16,
                  color: on ? C.bg : hit[wi] ? accent : C.text,
                  background: on ? accent : "transparent",
                }}
              >
                {words[wi].text}
              </span>
            );
          })}
        </div>
      ) : null}
    </>
  );
};

// ---------- the fixed content card, persistent across consecutive data scenes ----------

const PANEL = new Set(["indexCards", "chart", "movers", "reasons", "globalGrid", "tradePlan"]);

const StageFrame: React.FC<{ scenes: Scene[]; accent: string }> = ({ scenes, accent }) => {
  const f = useCurrentFrame();
  let start = 0;
  let idx = scenes.length - 1;
  for (let i = 0; i < scenes.length; i++) {
    if (f < start + scenes[i].durationInFrames) {
      idx = i;
      break;
    }
    start += scenes[i].durationInFrames;
  }
  if (idx === scenes.length - 1 && f >= start + scenes[idx].durationInFrames) start -= scenes[idx].durationInFrames;
  const sc = scenes[idx];
  if (!PANEL.has(sc.type)) return null;
  const prevOn = idx > 0 && PANEL.has(scenes[idx - 1].type);
  const nextOn = idx < scenes.length - 1 && PANEL.has(scenes[idx + 1].type);
  const local = f - start;
  const o = Math.min(
    prevOn ? 1 : interpolate(local, [0, 10], [0, 1], clamp),
    nextOn ? 1 : interpolate(local, [sc.durationInFrames - 8, sc.durationInFrames], [1, 0], clamp)
  );
  return (
    <div
      style={{
        position: "absolute",
        top: L.stageTop + (1 - o) * 30,
        left: L.side,
        right: L.side,
        height: L.stageBottom - L.stageTop,
        boxSizing: "border-box",
        borderRadius: 32,
        border: "2px solid rgba(255,255,255,0.09)",
        background: "linear-gradient(180deg, rgba(255,255,255,0.055) 0%, rgba(255,255,255,0.025) 100%)",
        boxShadow: `0 0 80px ${accent}1A, inset 0 1px 0 rgba(255,255,255,0.06)`,
        opacity: o,
      }}
    />
  );
};

export const Short: React.FC<ShortProps> = (props) => {
  const accent = ACCENTS[props.video.accent] ?? props.video.accent;
  const total = props.scenes.reduce((a, s) => a + s.durationInFrames, 0);
  let from = 0;
  return (
    <AbsoluteFill style={{ backgroundColor: C.bg }}>
      <Background accent={accent} />
      <StageFrame scenes={props.scenes} accent={accent} />
      {props.scenes.map((s, i) => {
        const Comp = SCENES[s.type];
        const seqFrom = from;
        from += s.durationInFrames;
        const hero = s.type === "hook";
        return (
          <Sequence key={i} from={seqFrom} durationInFrames={s.durationInFrames} name={`${i + 1}-${s.type}`}>
            <SceneWrap frames={s.durationInFrames}>
              {Comp ? <Comp data={s.data} accent={accent} frames={s.durationInFrames} brand={props.brand} /> : null}
            </SceneWrap>
            <SceneWrap frames={s.durationInFrames} still>
              <SpokenHeadline words={s.words} data={s.data} accent={accent} hero={hero} kicker={hero ? props.video.kicker : undefined} />
            </SceneWrap>
            {s.audio ? <Audio src={staticFile(s.audio)} /> : null}
          </Sequence>
        );
      })}
      <Header props={props} accent={accent} total={total} />
    </AbsoluteFill>
  );
};

// Fade/slide scene transitions (the headline only fades, so the text never jumps)
const SceneWrap: React.FC<{ frames: number; still?: boolean; children: React.ReactNode }> = ({ frames, still, children }) => {
  const f = useCurrentFrame();
  const inO = interpolate(f, [0, 8], [0, 1], { extrapolateRight: "clamp" });
  const outO = interpolate(f, [frames - 6, frames], [1, 0], { extrapolateLeft: "clamp" });
  const y = still ? 0 : interpolate(f, [0, 10], [40, 0], { extrapolateRight: "clamp" });
  return <AbsoluteFill style={{ opacity: Math.min(inO, outO), transform: `translateY(${y}px)` }}>{children}</AbsoluteFill>;
};
