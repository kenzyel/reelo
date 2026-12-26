import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { ClipOverlay } from "../../types";

export const HeadlineCallout: React.FC<{ overlay: ClipOverlay }> = ({ overlay }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const enter = spring({
    frame,
    fps,
    config: { damping: 14, stiffness: 190 },
  });
  const translateY = interpolate(enter, [0, 1], [-50, 0]);
  const accent = overlay.accentColor || "#f59e0b";

  return (
    <div
      style={{
        position: "absolute",
        top: 130,
        left: 64,
        right: 64,
        opacity: enter,
        transform: `translateY(${translateY}px)`,
        fontFamily: "'Inter', system-ui, sans-serif",
        zIndex: 20,
      }}
    >
      <div
        style={{
          display: "inline-block",
          backgroundColor: accent,
          color: "#09090B",
          fontSize: 22,
          fontWeight: 900,
          textTransform: "uppercase",
          letterSpacing: "0.08em",
          padding: "8px 20px",
          borderTopLeftRadius: 16,
          borderTopRightRadius: 16,
        }}
      >
        {overlay.value || "HIGHLIGHT"}
      </div>
      <div
        style={{
          backgroundColor: "rgba(9, 9, 11, 0.92)",
          border: `3px solid ${accent}`,
          borderRadius: "0 24px 24px 24px",
          padding: "26px 32px",
          boxShadow: "0 18px 46px rgba(0, 0, 0, 0.55)",
        }}
      >
        <div style={{ color: "#FFFFFF", fontSize: 46, fontWeight: 900, lineHeight: 1.15 }}>
          {overlay.title}
        </div>
        {overlay.subtitle ? (
          <div style={{ color: "#E2E8F0", fontSize: 28, fontWeight: 500, marginTop: 10 }}>
            {overlay.subtitle}
          </div>
        ) : null}
      </div>
    </div>
  );
};
