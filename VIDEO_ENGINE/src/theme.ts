import { loadFont as loadInter } from "@remotion/google-fonts/Inter";
import { loadFont as loadMono } from "@remotion/google-fonts/JetBrainsMono";

export const inter = loadInter("normal", { weights: ["400", "600", "700", "800", "900"], subsets: ["latin"] }).fontFamily;
export const mono = loadMono("normal", { weights: ["500", "700", "800"], subsets: ["latin"] }).fontFamily;

export const C = {
  bg: "#070B18",
  bg2: "#0D1430",
  panel: "rgba(255,255,255,0.045)",
  panelBorder: "rgba(255,255,255,0.10)",
  text: "#F4F6FB",
  dim: "#9AA4BF",
  faint: "#5B6584",
  up: "#22C55E",
  down: "#F04848",
  gold: "#FACC15",
};

// One accent per daily slot keeps the brand consistent but each video recognisable
export const ACCENTS: Record<string, string> = {
  closing: "#3B82F6", // blue  - 4:30 PM closing bell
  levels: "#F59E0B", // amber - 8:00 PM levels to watch
  morning: "#14B8A6", // teal  - 8:00 AM global cues
  weekly: "#8B5CF6", // violet - Saturday: the week in review
  weekahead: "#EC4899", // pink - Sunday: what to watch next week
};

export const W = 1080;
export const H = 1920;

// V2 layout (one layout for Instagram Reels and YouTube Shorts).
// - header starts at y≈200, clear of the platforms' top icons (~130px)
// - the sentence being spoken is the big headline (captionTop..captionBottom)
// - all data sits in one fixed card (stageTop..stageBottom)
// - everything below stageBottom stays empty: that's where the platforms draw
//   the username, caption text and the like/share column
export const L = {
  side: 60,
  headerTop: 196,
  progressTop: 284,
  metaTop: 304,
  heroKickerTop: 392,
  heroTop: 466,
  captionTop: 372,
  captionBottom: 672,
  stageTop: 700,
  stageBottom: 1440,
  stagePad: 34,
};

export const fmt = (n: number, d = 2) =>
  n.toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d });

export const sign = (n: number) => (n > 0 ? "+" : n < 0 ? "−" : "");
export const pctStr = (n: number) => `${sign(n)}${Math.abs(n).toFixed(2)}%`;
export const chgStr = (n: number, d = 2) => `${sign(n)}${fmt(Math.abs(n), d)}`;
export const tone = (n: number) => (n > 0 ? C.up : n < 0 ? C.down : C.dim);
