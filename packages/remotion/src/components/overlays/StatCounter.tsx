import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { ClipOverlay } from "../../types";

function formatAnimatedValue(rawValue: string | undefined, progress: number): string {
  if (!rawValue) return "";
  const match = rawValue.match(/^([^0-9-]*)(-?\d+(?:\.\d+)?)(.*)$/);
  if (!match) return rawValue;
  const [, prefix, numStr, suffix] = match;
  const target = Number(numStr);
  const decimals = numStr.includes(".") ? numStr.split(".")[1].length : 0;
  const current = target * progress;
  const formatted = decimals > 0 ? current.toFixed(decimals) : Math.round(current).toString();
  return `${prefix}${formatted}${suffix}`;
}

export const StatCounter: React.FC<{ overlay: ClipOverlay }> = ({ overlay }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const enter = spring({
    frame,
    fps,
    config: { damping: 16, stiffness: 150 },
  });
  const countProgress = interpolate(frame, [0, Math.max(12, Math.round(fps * 0.7))], [0, 1], {
    extrapolateRight: "clamp",
  });

  const accent = overlay.accentColor || "#22c55e";
  const displayValue = formatAnimatedValue(overlay.value || "100%", countProgress);

  return (
    <div
      style={{
        position: "absolute",
        top: 150,
        left: 96,
        right: 96,
        opacity: enter,
        transform: `scale(${interpolate(enter, [0, 1], [0.88, 1])})`,
        backgroundColor: "rgba(15, 23, 42, 0.9)",
        border: `2px solid ${accent}`,
        borderRadius: 30,
        padding: "32px 36px",
        textAlign: "center",
        boxShadow: "0 20px 50px rgba(0, 0, 0, 0.5)",
        fontFamily: "'Inter', system-ui, sans-serif",
        zIndex: 20,
      }}
    >
      <div
        style={{
          color: "#CBD5E1",
          fontSize: 28,
          fontWeight: 700,
          textTransform: "uppercase",
          letterSpacing: "0.08em",
          marginBottom: 10,
        }}
      >
        {overlay.title}
      </div>
      <div
        style={{
          color: accent,
          fontSize: 96,
          fontWeight: 900,
          lineHeight: 1.05,
        }}
      >
        {displayValue}
      </div>
      {overlay.subtitle ? (
        <div style={{ color: "#94A3B8", fontSize: 26, fontWeight: 500, marginTop: 10 }}>
          {overlay.subtitle}
        </div>
      ) : null}
    </div>
  );
};
