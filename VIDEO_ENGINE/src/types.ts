export type Word = { text: string; start: number; end: number };

export type Scene = {
  type: string;
  durationInFrames: number;
  audio?: string; // path relative to /public
  words: Word[];
  data: any;
};

export type ShortProps = {
  brand: { name: string; handle: string; logo?: string }; // logo: path under /public
  video: { id: string; kicker: string; accent: string; dateLabel: string };
  fps: number;
  scenes: Scene[];
};
