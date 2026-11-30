import React from "react";
import { Composition } from "remotion";
import { Short } from "./Short";
import { ShortProps } from "./types";
import { W, H } from "./theme";

const defaultProps: ShortProps = {
  brand: { name: "MARKET PULSE", handle: "@marketpulse" },
  video: { id: "closing", kicker: "CLOSING BELL", accent: "closing", dateLabel: "25 NOV 2026" },
  fps: 30,
  scenes: [
    {
      type: "outro",
      durationInFrames: 90,
      words: [],
      data: { headline: "Preview", sub: "Pass --props to render a real video", cta: "" },
    },
  ],
};

export const RemotionRoot: React.FC = () => (
  <Composition
    id="Short"
    component={Short as any}
    width={W}
    height={H}
    fps={30}
    durationInFrames={90}
    defaultProps={defaultProps}
    calculateMetadata={({ props }) => {
      const p = props as unknown as ShortProps;
      return {
        fps: p.fps,
        durationInFrames: p.scenes.reduce((a, s) => a + s.durationInFrames, 0),
      };
    }}
  />
);
