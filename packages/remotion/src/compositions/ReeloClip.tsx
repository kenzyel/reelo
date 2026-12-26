import React from "react";
import { Lottie, type LottieAnimationData } from "@remotion/lottie";
import {
  AbsoluteFill,
  continueRender,
  delayRender,
  Img,
  interpolate,
  OffthreadVideo,
  Sequence,
  spring,
  useCurrentFrame,
} from "remotion";
import { DynamicSubtitle } from "../components/DynamicSubtitle";
import { KineticSceneRenderer } from "../components/kinetic/KineticSceneRenderer";
import { getKineticTheme, SMOOTH_BOUNCE_SPRING } from "../components/kinetic/themes";
import { MotionGraphicRenderer } from "../components/overlays/MotionGraphicRenderer";
import type {
  ClipRenderProps,
  ClipSegment,
  FaceBoxKeyframe,
  LottieOverlay,
  ReframeKeyframe,
  ReframeMode,
} from "../types";

export interface MappedSegment {
  segment: ClipSegment;
  fromFrame: number;
  durationInFrames: number;
}

export interface ReframeLayout {
  mode: ReframeMode;
  primaryObjectPosition: string;
  secondaryObjectPosition?: string;
}

export function clampCropRatio(cropX: number | undefined, fallback = 0.5): number {
  if (typeof cropX !== "number" || !Number.isFinite(cropX)) {
    return fallback;
  }
  return Math.max(0, Math.min(1, cropX));
}

export function computeReframeObjectPosition(
  cropX: number | undefined,
  fallback = 0.5
): string {
  const clamped = clampCropRatio(cropX, fallback);
  const pct = Math.round(clamped * 10000) / 100;
  return `${pct}% 50%`;
}

export function computeReframeLayout(
  reframeMode: ReframeMode | undefined,
  reframeCropX: number | undefined,
  reframeSecondaryCropX: number | undefined
): ReframeLayout {
  const mode: ReframeMode = reframeMode ?? "center";
  if (mode === "split_screen") {
    return {
      mode,
      primaryObjectPosition: computeReframeObjectPosition(reframeCropX, 0.25),
      secondaryObjectPosition: computeReframeObjectPosition(reframeSecondaryCropX, 0.75),
    };
  }
  if (mode === "single") {
    return {
      mode,
      primaryObjectPosition: computeReframeObjectPosition(reframeCropX, 0.5),
    };
  }
  return {
    mode: "center",
    primaryObjectPosition: "50% 50%",
  };
}

export function resolveDynamicReframe(
  currentSourceSec: number,
  keyframes: ReframeKeyframe[] | undefined,
  fallbackMode: ReframeMode,
  fallbackCropX: number,
  fallbackSecondaryCropX?: number
): { mode: ReframeMode; cropXRatio: number; secondaryCropXRatio: number } {
  const defaultSecondary = fallbackSecondaryCropX ?? 0.75;
  if (!keyframes || keyframes.length === 0) {
    return {
      mode: fallbackMode,
      cropXRatio: fallbackCropX,
      secondaryCropXRatio: defaultSecondary,
    };
  }

  const sorted = [...keyframes].sort((a, b) => a.timeSec - b.timeSec);
  const first = sorted[0];
  if (currentSourceSec <= first.timeSec) {
    return {
      mode: first.mode,
      cropXRatio: first.cropXRatio,
      secondaryCropXRatio: first.secondaryCropXRatio ?? defaultSecondary,
    };
  }

  const last = sorted[sorted.length - 1];
  if (currentSourceSec >= last.timeSec) {
    return {
      mode: last.mode,
      cropXRatio: last.cropXRatio,
      secondaryCropXRatio: last.secondaryCropXRatio ?? defaultSecondary,
    };
  }

  let prev = first;
  let next = last;
  for (let i = 0; i < sorted.length - 1; i++) {
    if (sorted[i].timeSec <= currentSourceSec && currentSourceSec < sorted[i + 1].timeSec) {
      prev = sorted[i];
      next = sorted[i + 1];
      break;
    }
  }

  const span = next.timeSec - prev.timeSec;
  const t = span > 0 ? (currentSourceSec - prev.timeSec) / span : 0;
  const cropXRatio = prev.cropXRatio + (next.cropXRatio - prev.cropXRatio) * t;

  const hasPrevSecondary =
    typeof prev.secondaryCropXRatio === "number" && Number.isFinite(prev.secondaryCropXRatio);
  const hasNextSecondary =
    typeof next.secondaryCropXRatio === "number" && Number.isFinite(next.secondaryCropXRatio);
  const secondaryCropXRatio =
    hasPrevSecondary && hasNextSecondary
      ? prev.secondaryCropXRatio! + (next.secondaryCropXRatio! - prev.secondaryCropXRatio!) * t
      : prev.secondaryCropXRatio ?? next.secondaryCropXRatio ?? defaultSecondary;

  return {
    mode: prev.mode,
    cropXRatio,
    secondaryCropXRatio,
  };
}

export function buildTimelineMap(segments: ClipSegment[], fps: number): MappedSegment[] {
  let cursor = 0;
  return segments
    .filter((seg) => seg.endSec > seg.startSec)
    .map((segment) => {
      const durationInFrames = Math.max(
        1,
        Math.round((segment.endSec - segment.startSec) * fps)
      );
      const entry: MappedSegment = {
        segment,
        fromFrame: cursor,
        durationInFrames,
      };
      cursor += durationInFrames;
      return entry;
    });
}

export function calculateTotalDurationFrames(props: ClipRenderProps): number {
  const mapped = buildTimelineMap(props.segments, props.fps || 30);
  const total = mapped.reduce((acc, item) => acc + item.durationInFrames, 0);
  return Math.max(1, total);
}

function mapFrameToSourceSec(
  frame: number,
  timeline: MappedSegment[],
  fps: number
): number {
  for (const item of timeline) {
    if (frame >= item.fromFrame && frame < item.fromFrame + item.durationInFrames) {
      const localFrames = frame - item.fromFrame;
      return item.segment.startSec + localFrames / fps;
    }
  }
  const last = timeline[timeline.length - 1];
  return last ? last.segment.endSec : 0;
}

function mapSourceSecToOutputFrame(
  sourceSec: number,
  timeline: MappedSegment[],
  fps: number
): number | null {
  if (timeline.length === 0) return null;

  const hasPrependedTeaser =
    timeline.length > 1 && timeline[0].segment.startSec > timeline[1].segment.startSec;

  // 1. Exact containment check (prefer main body over prepended hook teaser).
  const searchOrder = hasPrependedTeaser
    ? [...timeline.slice(1), timeline[0]]
    : timeline;

  for (const item of searchOrder) {
    if (sourceSec >= item.segment.startSec && sourceSec <= item.segment.endSec) {
      return item.fromFrame + Math.round((sourceSec - item.segment.startSec) * fps);
    }
  }

  // 2. Fallback for deleted gaps / out-of-range timestamps using source-sorted segments.
  const sorted = [...timeline].sort((a, b) => a.segment.startSec - b.segment.startSec);

  if (sourceSec <= sorted[0].segment.startSec) {
    return sorted[0].fromFrame;
  }

  for (let i = 0; i < sorted.length - 1; i++) {
    const item = sorted[i];
    const next = sorted[i + 1];
    if (sourceSec > item.segment.endSec && sourceSec < next.segment.startSec) {
      // Snap overlay starting inside a deleted gap to the adjacent active boundary.
      return next.fromFrame;
    }
  }

  const last = sorted[sorted.length - 1];
  return Math.max(0, last.fromFrame + last.durationInFrames - 1);
}

export const DEFAULT_FACE_BOX = {
  x: 0.3,
  y: 0.18,
  w: 0.4,
  h: 0.28,
} as const;

function clampUnit(value: number, fallback: number): number {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return fallback;
  }
  return Math.max(0, Math.min(1, value));
}

export function interpolateFaceBox(
  currentSourceSec: number,
  faceBoxes?: FaceBoxKeyframe[]
): { x: number; y: number; w: number; h: number } {
  if (!faceBoxes || faceBoxes.length === 0) {
    return { ...DEFAULT_FACE_BOX };
  }

  const sorted = [...faceBoxes].sort((a, b) => a.timeSec - b.timeSec);
  const first = sorted[0];
  if (currentSourceSec <= first.timeSec) {
    return {
      x: clampUnit(first.x, DEFAULT_FACE_BOX.x),
      y: clampUnit(first.y, DEFAULT_FACE_BOX.y),
      w: clampUnit(first.w, DEFAULT_FACE_BOX.w),
      h: clampUnit(first.h, DEFAULT_FACE_BOX.h),
    };
  }

  const last = sorted[sorted.length - 1];
  if (currentSourceSec >= last.timeSec) {
    return {
      x: clampUnit(last.x, DEFAULT_FACE_BOX.x),
      y: clampUnit(last.y, DEFAULT_FACE_BOX.y),
      w: clampUnit(last.w, DEFAULT_FACE_BOX.w),
      h: clampUnit(last.h, DEFAULT_FACE_BOX.h),
    };
  }

  let prev = first;
  let next = last;
  for (let i = 0; i < sorted.length - 1; i++) {
    if (sorted[i].timeSec <= currentSourceSec && currentSourceSec < sorted[i + 1].timeSec) {
      prev = sorted[i];
      next = sorted[i + 1];
      break;
    }
  }

  const span = next.timeSec - prev.timeSec;
  const t = span > 0 ? (currentSourceSec - prev.timeSec) / span : 0;

  return {
    x: clampUnit(prev.x + (next.x - prev.x) * t, DEFAULT_FACE_BOX.x),
    y: clampUnit(prev.y + (next.y - prev.y) * t, DEFAULT_FACE_BOX.y),
    w: clampUnit(prev.w + (next.w - prev.w) * t, DEFAULT_FACE_BOX.w),
    h: clampUnit(prev.h + (next.h - prev.h) * t, DEFAULT_FACE_BOX.h),
  };
}

export function resolveOverlayFrameWindow<
  T extends
    | { startSec: number; durationSec: number }
    | { startSec: number; endSec: number },
>(
  overlay: T,
  timeline: MappedSegment[],
  fps: number
): { fromFrame: number; durationInFrames: number } | null {
  if (timeline.length === 0) return null;
  const totalFrames = timeline.reduce((acc, item) => acc + item.durationInFrames, 0);
  if (totalFrames <= 0) return null;

  const rawStart = mapSourceSecToOutputFrame(overlay.startSec, timeline, fps);
  if (rawStart === null) return null;

  const durationSec =
    "durationSec" in overlay
      ? overlay.durationSec
      : Math.max(0, overlay.endSec - overlay.startSec);

  const fromFrame = Math.max(0, Math.min(rawStart, totalFrames - 1));
  const desiredDuration = Math.max(1, Math.round(durationSec * fps));
  const remainingFrames = Math.max(1, totalFrames - fromFrame);
  const durationInFrames = Math.min(desiredDuration, remainingFrames);

  return { fromFrame, durationInFrames };
}

function isValidLottieData(data: unknown): data is LottieAnimationData {
  if (!data || typeof data !== "object" || Array.isArray(data)) {
    return false;
  }
  const candidate = data as Record<string, unknown>;
  return (
    typeof candidate.fr === "number" &&
    typeof candidate.w === "number" &&
    typeof candidate.h === "number" &&
    typeof candidate.op === "number" &&
    Array.isArray(candidate.layers)
  );
}

function parseInlineLottieData(
  src: string,
  inlineAnimationData?: LottieAnimationData
): LottieAnimationData | null {
  if (isValidLottieData(inlineAnimationData)) {
    return inlineAnimationData;
  }
  const trimmed = src.trim();
  if (!trimmed.startsWith("{")) {
    return null;
  }
  try {
    const parsed = JSON.parse(trimmed) as unknown;
    return isValidLottieData(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

function getLottiePositionStyle(
  position: LottieOverlay["position"]
): React.CSSProperties {
  switch (position) {
    case "top-left":
      return { top: 150, left: 48 };
    case "center":
      return {
        top: "50%",
        left: "50%",
        transform: "translate(-50%, -50%)",
      };
    case "bottom":
      return {
        bottom: 420,
        left: "50%",
        transform: "translateX(-50%)",
      };
    case "top-right":
    default:
      return { top: 150, right: 48 };
  }
}

const LottieOverlayLayer: React.FC<{ overlay: LottieOverlay }> = ({ overlay }) => {
  const inlineData = React.useMemo(
    () => parseInlineLottieData(overlay.src, overlay.animationData),
    [overlay.src, overlay.animationData]
  );
  const [fetchedData, setFetchedData] = React.useState<LottieAnimationData | null>(
    null
  );
  const [renderHandle] = React.useState<number | null>(() => {
    if (inlineData || !overlay.src.trim()) {
      return null;
    }
    return delayRender(`Loading Lottie overlay: ${overlay.id}`);
  });

  React.useEffect(() => {
    if (inlineData || !overlay.src.trim()) {
      return;
    }

    let settled = false;
    const controller = new AbortController();
    const finishDelay = () => {
      if (!settled && renderHandle !== null) {
        settled = true;
        continueRender(renderHandle);
      }
    };

    fetch(overlay.src, { signal: controller.signal })
      .then(async (res) => {
        if (!res.ok) {
          throw new Error(`Failed to fetch Lottie JSON: HTTP ${res.status}`);
        }
        const json = (await res.json()) as unknown;
        if (!controller.signal.aborted && isValidLottieData(json)) {
          setFetchedData(json);
        }
      })
      .catch(() => {
        // Graceful null fallback so a bad or unreachable Lottie never crashes render.
      })
      .finally(() => {
        finishDelay();
      });

    return () => {
      controller.abort();
      finishDelay();
    };
  }, [inlineData, overlay.src, renderHandle]);

  const animationData = inlineData ?? fetchedData;
  if (!animationData) {
    return null;
  }

  return (
    <div
      style={{
        position: "absolute",
        width: 260,
        height: 260,
        pointerEvents: "none",
        ...getLottiePositionStyle(overlay.position),
      }}
    >
      <Lottie
        animationData={animationData}
        loop
        style={{ width: "100%", height: "100%" }}
      />
    </div>
  );
};

export const ReeloClip: React.FC<ClipRenderProps> = ({
  videoSrc,
  fps,
  segments,
  words,
  subtitlePreset,
  overlays,
  watermarkSrc,
  reframeMode,
  reframeCropX,
  reframeSecondaryCropX,
  reframeKeyframes,
  brollSrc,
  lottieOverlays,
  brollCutaways,
  kineticTheme,
  kineticBeats,
  faceBoxes,
  enableColorGrade,
}) => {
  const frame = useCurrentFrame();
  const safeFps = fps || 30;
  const timeline = buildTimelineMap(segments, safeFps);
  const totalFrames = Math.max(
    1,
    timeline.reduce((acc, item) => acc + item.durationInFrames, 0)
  );
  const currentSourceSec = mapFrameToSourceSec(frame, timeline, safeFps);
  const dynamicReframe = resolveDynamicReframe(
    currentSourceSec,
    reframeKeyframes,
    reframeMode ?? "center",
    reframeCropX ?? 0.5,
    reframeSecondaryCropX
  );
  const reframeLayout = computeReframeLayout(
    dynamicReframe.mode,
    dynamicReframe.cropXRatio,
    dynamicReframe.secondaryCropXRatio
  );

  const hasKineticBeats = Array.isArray(kineticBeats) && kineticBeats.length > 0;
  const isKineticGraded = Boolean(enableColorGrade) || hasKineticBeats;
  const resolvedTheme = getKineticTheme(kineticTheme);
  const currentFaceBox = interpolateFaceBox(currentSourceSec, faceBoxes);

  const mappedBeats = React.useMemo(() => {
    if (!hasKineticBeats || !kineticBeats) return [];
    return kineticBeats
      .map((beat) => {
        const window = resolveOverlayFrameWindow(beat, timeline, safeFps);
        return window ? { beat, window } : null;
      })
      .filter(
        (
          entry
        ): entry is {
          beat: NonNullable<ClipRenderProps["kineticBeats"]>[number];
          window: { fromFrame: number; durationInFrames: number };
        } => entry !== null
      );
  }, [hasKineticBeats, kineticBeats, timeline, safeFps]);

  const activeBeatEntry = mappedBeats.find(
    (entry) =>
      frame >= entry.window.fromFrame &&
      frame < entry.window.fromFrame + entry.window.durationInFrames
  );

  let cameraScale = 1;
  if (isKineticGraded) {
    if (activeBeatEntry) {
      const localFrame = frame - activeBeatEntry.window.fromFrame;
      const pushIn = interpolate(
        localFrame,
        [0, Math.max(1, activeBeatEntry.window.durationInFrames - 1)],
        [1.0, 1.07],
        { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
      );
      let whipBurst = 0;
      if (activeBeatEntry.beat.transitionIn === "whip_zoom") {
        const whipSpring = spring({
          frame: localFrame,
          fps: safeFps,
          config: SMOOTH_BOUNCE_SPRING,
        });
        whipBurst = Math.max(0, 1 - whipSpring) * 0.14;
      }
      cameraScale = pushIn + whipBurst;
    } else {
      cameraScale = interpolate(frame, [0, Math.max(1, totalFrames - 1)], [1.0, 1.07], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      });
    }
  }

  return (
    <AbsoluteFill style={{ backgroundColor: "#000000", overflow: "hidden" }}>
      <AbsoluteFill
        style={
          isKineticGraded
            ? {
                filter: "contrast(1.12) saturate(1.14) brightness(0.95)",
                transform: `scale(${cameraScale})`,
                transformOrigin: "center center",
              }
            : undefined
        }
      >
        {timeline.map((item, idx) => {
          const startFrom = Math.round(item.segment.startSec * safeFps);
          const endAt = Math.round(item.segment.endSec * safeFps);

          return (
            <Sequence
              key={`${item.segment.startSec}-${idx}`}
              from={item.fromFrame}
              durationInFrames={item.durationInFrames}
            >
              {videoSrc ? (
                reframeLayout.mode === "split_screen" ? (
                  <div
                    style={{
                      width: "100%",
                      height: "100%",
                      display: "flex",
                      flexDirection: "column",
                    }}
                  >
                    <div
                      style={{
                        width: "100%",
                        height: "50%",
                        overflow: "hidden",
                        borderBottom: "4px solid rgba(15, 23, 42, 0.9)",
                      }}
                    >
                      <OffthreadVideo
                        src={videoSrc}
                        startFrom={startFrom}
                        endAt={endAt}
                        style={{
                          width: "100%",
                          height: "100%",
                          objectFit: "cover",
                          objectPosition: reframeLayout.primaryObjectPosition,
                        }}
                      />
                    </div>
                    <div
                      style={{
                        width: "100%",
                        height: "50%",
                        overflow: "hidden",
                      }}
                    >
                      <OffthreadVideo
                        src={videoSrc}
                        startFrom={startFrom}
                        endAt={endAt}
                        muted
                        style={{
                          width: "100%",
                          height: "100%",
                          objectFit: "cover",
                          objectPosition:
                            reframeLayout.secondaryObjectPosition ?? "75% 50%",
                        }}
                      />
                    </div>
                  </div>
                ) : (
                  <OffthreadVideo
                    src={videoSrc}
                    startFrom={startFrom}
                    endAt={endAt}
                    style={{
                      width: "100%",
                      height: "100%",
                      objectFit: "cover",
                      objectPosition: reframeLayout.primaryObjectPosition,
                    }}
                  />
                )
              ) : null}
            </Sequence>
          );
        })}
      </AbsoluteFill>

      {isKineticGraded ? (
        <div
          style={{
            position: "absolute",
            inset: 0,
            background:
              "radial-gradient(ellipse at center, rgba(0, 0, 0, 0) 48%, rgba(4, 10, 18, 0.65) 100%)",
            pointerEvents: "none",
            zIndex: 8,
          }}
        />
      ) : null}

      {brollSrc ? (
        <div
          style={{
            position: "absolute",
            top: 120,
            left: 56,
            right: 56,
            height: 520,
            borderRadius: 24,
            overflow: "hidden",
            border: "2px solid rgba(255, 255, 255, 0.22)",
            boxShadow: "0 20px 50px rgba(0, 0, 0, 0.55)",
            zIndex: 12,
          }}
        >
          <OffthreadVideo
            src={brollSrc}
            muted
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
            }}
          />
        </div>
      ) : null}

      {brollCutaways?.map((cutaway) => {
        const window = resolveOverlayFrameWindow(cutaway, timeline, safeFps);
        if (!window || !cutaway.src) return null;
        return (
          <Sequence
            key={cutaway.id}
            from={window.fromFrame}
            durationInFrames={window.durationInFrames}
            style={{ zIndex: 15 }}
          >
            <OffthreadVideo
              src={cutaway.src}
              muted
              style={{
                width: "100%",
                height: "100%",
                objectFit: "cover",
              }}
            />
          </Sequence>
        );
      })}

      {overlays.map((overlay) => {
        const window = resolveOverlayFrameWindow(overlay, timeline, safeFps);
        if (!window) return null;
        return (
          <Sequence
            key={overlay.id}
            from={window.fromFrame}
            durationInFrames={window.durationInFrames}
          >
            <MotionGraphicRenderer overlay={overlay} />
          </Sequence>
        );
      })}

      {lottieOverlays?.map((lottie) => {
        const window = resolveOverlayFrameWindow(lottie, timeline, safeFps);
        if (!window) return null;
        return (
          <Sequence
            key={lottie.id}
            from={window.fromFrame}
            durationInFrames={window.durationInFrames}
            style={{ zIndex: 25, pointerEvents: "none" }}
          >
            <LottieOverlayLayer
              key={`${lottie.id}-${lottie.src}`}
              overlay={lottie}
            />
          </Sequence>
        );
      })}

      {mappedBeats.map(({ beat, window }) => (
        <Sequence
          key={beat.id}
          from={window.fromFrame}
          durationInFrames={window.durationInFrames}
          style={{ zIndex: 22 }}
        >
          <KineticSceneRenderer
            beat={beat}
            theme={resolvedTheme}
            durationInFrames={window.durationInFrames}
            faceBox={currentFaceBox}
          />
        </Sequence>
      ))}

      {watermarkSrc ? (
        <div
          style={{
            position: "absolute",
            top: 56,
            right: 44,
            zIndex: 30,
            pointerEvents: "none",
            display: "flex",
            alignItems: "center",
            justifyContent: "flex-end",
          }}
        >
          <Img
            src={watermarkSrc}
            style={{
              maxWidth: 180,
              maxHeight: 80,
              objectFit: "contain",
              opacity: 0.85,
              filter: "drop-shadow(0 4px 12px rgba(0, 0, 0, 0.5))",
            }}
          />
        </div>
      ) : null}

      {!hasKineticBeats ? (
        <DynamicSubtitle
          words={words}
          currentSourceSec={currentSourceSec}
          preset={subtitlePreset}
        />
      ) : null}
    </AbsoluteFill>
  );
};
