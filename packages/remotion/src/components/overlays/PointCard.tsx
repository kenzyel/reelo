import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { ClipOverlay } from "../../types";

export const PointCard: React.FC<{ overlay: ClipOverlay }> = ({ overlay }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const enter = spring({
    frame,
    fps,
    config: { damping: 16, stiffness: 170 },
  });
  const translateX = interpolate(enter, [0, 1], [-80, 0]);
  const accent = overlay.accentColor || "#38bdf8";

  return (
    <div
      style={{
        position: "absolute",
        top: 150,
        left: 72,
        right: 72,
        opacity: enter,
        transform: `translateX(${translateX}px)`,
        display: "flex",
        alignItems: "stretch",
        backgroundColor: "rgba(17, 24, 39, 0.92)",
        borderRadius: 24,
        overflow: "hidden",
        boxShadow: "0 18px 42px rgba(0, 0, 0, 0.48)",
        fontFamily: "'Inter', system-ui, sans-serif",
        zIndex: 20,
      }}
    >
      <div style={{ width: 16, backgroundColor: accent }} />
      <div style={{ padding: "26px 32px", flex: 1 }}>
        <div
          style={{
            display: "inline-block",
            backgroundColor: "rgba(255, 255, 255, 0.1)",
            color: accent,
            fontSize: 22,
            fontWeight: 800,
            padding: "4px 14px",
            borderRadius: 999,
            marginBottom: 12,
          }}
        >
          {overlay.value || "KEY POINT"}
        </div>
        <div style={{ color: "#FFFFFF", fontSize: 40, fontWeight: 800, lineHeight: 1.2 }}>
          {overlay.title}
        </div>
        {overlay.subtitle ? (
          <div style={{ color: "#CBD5E1", fontSize: 26, fontWeight: 500, marginTop: 10 }}>
            {overlay.subtitle}
          </div>
        ) : null}
      </div>
    </div>
  );
};
