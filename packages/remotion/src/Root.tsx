import React from "react";
import { Composition, registerRoot } from "remotion";
import { calculateTotalDurationFrames, ReeloClip } from "./compositions/ReeloClip";
import type { ClipRenderProps } from "./types";

const DEFAULT_PROPS: ClipRenderProps = {
  videoSrc: "",
  fps: 30,
  width: 1080,
  height: 1920,
  segments: [{ startSec: 0, endSec: 5 }],
  words: [],
  subtitlePreset: "hormozi",
  overlays: [],
};

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="ReeloClip"
      component={ReeloClip as unknown as React.FC<Record<string, unknown>>}
      width={1080}
      height={1920}
      fps={30}
      durationInFrames={150}
      defaultProps={DEFAULT_PROPS as unknown as Record<string, unknown>}
      calculateMetadata={({ props }) => {
        const typed = props as unknown as ClipRenderProps;
        const fps = typed.fps || 30;
        return {
          fps,
          width: typed.width || 1080,
          height: typed.height || 1920,
          durationInFrames: calculateTotalDurationFrames(typed),
        };
      }}
    />
  );
};

registerRoot(RemotionRoot);
