import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { ClipOverlay } from "../../types";

interface Candle {
  open: number;
  close: number;
  high: number;
  low: number;
}

const DEFAULT_CANDLES: Candle[] = [
  { open: 32, close: 44, high: 50, low: 26 },
  { open: 44, close: 38, high: 48, low: 34 },
  { open: 38, close: 55, high: 60, low: 35 },
  { open: 55, close: 62, high: 68, low: 50 },
  { open: 62, close: 58, high: 66, low: 52 },
  { open: 58, close: 78, high: 84, low: 55 },
  { open: 78, close: 90, high: 95, low: 74 },
];

export const CandlestickChart: React.FC<{ overlay: ClipOverlay }> = ({ overlay }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const enter = spring({
    frame,
    fps,
    config: { damping: 16, stiffness: 160 },
  });

  const translateY = interpolate(enter, [0, 1], [-40, 0]);
  const accent = overlay.accentColor || "#22c55e";

  return (
    <div
      style={{
        position: "absolute",
        top: 130,
        left: 72,
        right: 72,
        opacity: enter,
        transform: `translateY(${translateY}px)`,
        backgroundColor: "rgba(10, 14, 24, 0.88)",
        border: `2px solid ${accent}`,
        borderRadius: 28,
        padding: "28px 32px",
        boxShadow: "0 20px 48px rgba(0, 0, 0, 0.55)",
        fontFamily: "'Inter', system-ui, sans-serif",
        zIndex: 20,
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: 20,
        }}
      >
        <div>
          <div style={{ color: "#94A3B8", fontSize: 22, fontWeight: 600 }}>
            {overlay.subtitle || "MARKET MOMENTUM"}
          </div>
          <div style={{ color: "#F8FAFC", fontSize: 36, fontWeight: 800 }}>
            {overlay.title}
          </div>
        </div>
        {overlay.value ? (
          <div
            style={{
              backgroundColor: accent,
              color: "#04120A",
              fontSize: 32,
              fontWeight: 900,
              padding: "8px 20px",
              borderRadius: 14,
            }}
          >
            {overlay.value}
          </div>
        ) : null}
      </div>

      <svg width="100%" height="210" viewBox="0 0 700 210">
        {[40, 95, 150].map((y) => (
          <line
            key={y}
            x1="0"
            y1={y}
            x2="700"
            y2={y}
            stroke="rgba(148, 163, 184, 0.2)"
            strokeDasharray="6 6"
          />
        ))}
        {DEFAULT_CANDLES.map((candle, idx) => {
          const progress = spring({
            frame: Math.max(0, frame - idx * 3),
            fps,
            config: { damping: 14, stiffness: 180 },
          });
          const bullish = candle.close >= candle.open;
          const color = bullish ? accent : "#EF4444";
          const x = 45 + idx * 96;
          const toY = (val: number) => 195 - (val / 100) * 175;
          const topBody = toY(Math.max(candle.open, candle.close));
          const botBody = toY(Math.min(candle.open, candle.close));
          const bodyHeight = Math.max(8, (botBody - topBody) * progress);

          return (
            <g key={idx}>
              <line
                x1={x}
                y1={toY(candle.high)}
                x2={x}
                y2={toY(candle.low)}
                stroke={color}
                strokeWidth="5"
                opacity={progress}
              />
              <rect
                x={x - 18}
                y={botBody - bodyHeight}
                width="36"
                height={bodyHeight}
                rx="6"
                fill={color}
              />
            </g>
          );
        })}
      </svg>
    </div>
  );
};
