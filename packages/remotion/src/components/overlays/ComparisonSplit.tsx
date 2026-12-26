import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { ClipOverlay } from "../../types";

function parseComparisonSides(value?: string, subtitle?: string): [string, string] {
  const source = value || subtitle || "Before vs After";
  const parts = source.split(/\s+vs\.?\s+|\s*\|\s*/i).map((p) => p.trim());
  if (parts.length >= 2 && parts[0] && parts[1]) {
    return [parts[0], parts[1]];
  }
  return [source, "Upgrade"];
}

export const ComparisonSplit: React.FC<{ overlay: ClipOverlay }> = ({ overlay }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const enter = spring({
    frame,
    fps,
    config: { damping: 16, stiffness: 160 },
  });
  const accent = overlay.accentColor || "#22c55e";
  const [leftLabel, rightLabel] = parseComparisonSides(overlay.value, overlay.subtitle);

  return (
    <div
      style={{
        position: "absolute",
        top: 140,
        left: 64,
        right: 64,
        opacity: enter,
        transform: `scale(${interpolate(enter, [0, 1], [0.92, 1])})`,
        backgroundColor: "rgba(15, 23, 42, 0.92)",
        borderRadius: 28,
        padding: "24px 28px",
        border: "1px solid rgba(255, 255, 255, 0.14)",
        boxShadow: "0 20px 50px rgba(0, 0, 0, 0.5)",
        fontFamily: "'Inter', system-ui, sans-serif",
        zIndex: 20,
      }}
    >
      <div
        style={{
          color: "#F8FAFC",
          fontSize: 32,
          fontWeight: 800,
          textAlign: "center",
          marginBottom: 18,
        }}
      >
        {overlay.title}
      </div>
      <div style={{ display: "flex", gap: 18, alignItems: "stretch" }}>
        <div
          style={{
            flex: 1,
            backgroundColor: "rgba(239, 68, 68, 0.16)",
            border: "2px solid rgba(239, 68, 68, 0.7)",
            borderRadius: 20,
            padding: "22px 18px",
            textAlign: "center",
          }}
        >
          <div style={{ color: "#FCA5A5", fontSize: 20, fontWeight: 700, marginBottom: 6 }}>
            OPTION A
          </div>
          <div style={{ color: "#FFFFFF", fontSize: 32, fontWeight: 800 }}>{leftLabel}</div>
        </div>

        <div
          style={{
            alignSelf: "center",
            color: "#F8FAFC",
            fontSize: 26,
            fontWeight: 900,
            backgroundColor: "rgba(255,255,255,0.12)",
            borderRadius: 999,
            padding: "10px 16px",
          }}
        >
          VS
        </div>

        <div
          style={{
            flex: 1,
            backgroundColor: "rgba(34, 197, 94, 0.16)",
            border: `2px solid ${accent}`,
            borderRadius: 20,
            padding: "22px 18px",
            textAlign: "center",
          }}
        >
          <div style={{ color: accent, fontSize: 20, fontWeight: 700, marginBottom: 6 }}>
            OPTION B
          </div>
          <div style={{ color: "#FFFFFF", fontSize: 32, fontWeight: 800 }}>{rightLabel}</div>
        </div>
      </div>
    </div>
  );
};
