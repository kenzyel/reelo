import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { ClipOverlay } from "../../types";
import { CandlestickChart } from "./CandlestickChart";
import { ComparisonSplit } from "./ComparisonSplit";
import { HeadlineCallout } from "./HeadlineCallout";
import { PointCard } from "./PointCard";
import { StatCounter } from "./StatCounter";
import {
  getMotionTemplateMeta,
  resolveOverlayTemplate,
  type MotionTemplateMeta,
} from "./catalog";

interface ArchetypeProps {
  overlay: ClipOverlay;
  meta: MotionTemplateMeta;
}

function parseSplitValues(value?: string, subtitle?: string): [string, string] {
  const source = value || subtitle || "Side A | Side B";
  const parts = source.split(/\s+vs\.?\s+|\s*\|\s*|\s*\/\s*/i).map((p) => p.trim());
  if (parts.length >= 2 && parts[0] && parts[1]) {
    return [parts[0], parts[1]];
  }
  return [source, "Key Insight"];
}

function parsePercentage(raw?: string, fallback = 72): number {
  if (!raw) return fallback;
  const match = raw.match(/(\d+(?:\.\d+)?)/);
  if (!match) return fallback;
  const parsed = Number.parseFloat(match[1]);
  if (!Number.isFinite(parsed)) return fallback;
  return Math.max(8, Math.min(100, parsed <= 10 && !raw.includes("%") ? parsed * 10 : parsed));
}

function parseStarScore(raw?: string): number {
  if (!raw) return 4.8;
  const match = raw.match(/(\d+(?:\.\d+)?)/);
  if (!match) return 4.8;
  const parsed = Number.parseFloat(match[1]);
  if (!Number.isFinite(parsed)) return 4.8;
  if (parsed > 5) {
    return Math.max(0.5, Math.min(5, parsed / 2));
  }
  return Math.max(0.5, Math.min(5, parsed));
}

const MetricBadgeTemplate: React.FC<ArchetypeProps> = ({ overlay, meta }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame, fps, config: { damping: 15, stiffness: 170 } });
  const accent = overlay.accentColor || meta.defaultAccent;

  return (
    <div
      style={{
        position: "absolute",
        top: 140,
        left: 72,
        right: 72,
        opacity: enter,
        transform: `translateY(${interpolate(enter, [0, 1], [-36, 0])}px) scale(${interpolate(enter, [0, 1], [0.94, 1])})`,
        backgroundColor: "rgba(10, 15, 28, 0.92)",
        border: `2px solid ${accent}`,
        borderRadius: 26,
        padding: "26px 32px",
        boxShadow: "0 20px 50px rgba(0, 0, 0, 0.52)",
        fontFamily: "'Inter', system-ui, sans-serif",
        zIndex: 20,
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16 }}>
        <div style={{ flex: 1 }}>
          <div
            style={{
              display: "inline-block",
              backgroundColor: "rgba(255,255,255,0.1)",
              color: accent,
              fontSize: 20,
              fontWeight: 800,
              letterSpacing: "0.08em",
              padding: "5px 14px",
              borderRadius: 999,
              marginBottom: 10,
            }}
          >
            {meta.badgeLabel}
          </div>
          <div style={{ color: "#FFFFFF", fontSize: 38, fontWeight: 800, lineHeight: 1.2 }}>
            {overlay.title}
          </div>
          {overlay.subtitle ? (
            <div style={{ color: "#CBD5E1", fontSize: 24, fontWeight: 500, marginTop: 8 }}>
              {overlay.subtitle}
            </div>
          ) : null}
        </div>
        {overlay.value ? (
          <div
            style={{
              backgroundColor: accent,
              color: "#09090B",
              fontSize: 40,
              fontWeight: 900,
              padding: "14px 24px",
              borderRadius: 18,
              whiteSpace: "nowrap",
            }}
          >
            {overlay.value}
          </div>
        ) : null}
      </div>
    </div>
  );
};

const ChartCardTemplate: React.FC<ArchetypeProps> = ({ overlay, meta }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame, fps, config: { damping: 16, stiffness: 160 } });
  const accent = overlay.accentColor || meta.defaultAccent;
  const pct = parsePercentage(overlay.value, 74);
  const bars = [
    { label: "PRIMARY", ratio: pct / 100, color: accent },
    { label: "BENCHMARK", ratio: Math.max(0.22, (100 - pct) / 100), color: "#64748B" },
    { label: "MOMENTUM", ratio: Math.min(0.95, (pct + 12) / 100), color: "#38BDF8" },
  ];

  return (
    <div
      style={{
        position: "absolute",
        top: 136,
        left: 68,
        right: 68,
        opacity: enter,
        transform: `translateY(${interpolate(enter, [0, 1], [-40, 0])}px)`,
        backgroundColor: "rgba(15, 23, 42, 0.92)",
        border: `2px solid ${accent}`,
        borderRadius: 28,
        padding: "26px 32px",
        boxShadow: "0 20px 50px rgba(0, 0, 0, 0.52)",
        fontFamily: "'Inter', system-ui, sans-serif",
        zIndex: 20,
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 18 }}>
        <div>
          <div style={{ color: accent, fontSize: 20, fontWeight: 800, letterSpacing: "0.08em" }}>
            {meta.badgeLabel}
          </div>
          <div style={{ color: "#F8FAFC", fontSize: 36, fontWeight: 800, marginTop: 4 }}>
            {overlay.title}
          </div>
        </div>
        {overlay.value ? (
          <div style={{ color: accent, fontSize: 42, fontWeight: 900 }}>{overlay.value}</div>
        ) : null}
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        {bars.map((bar, idx) => {
          const barSpring = spring({
            frame: Math.max(0, frame - idx * 4),
            fps,
            config: { damping: 16, stiffness: 150 },
          });
          const widthPct = Math.round(bar.ratio * 100 * barSpring);
          return (
            <div key={bar.label}>
              <div style={{ display: "flex", justifyContent: "space-between", color: "#CBD5E1", fontSize: 18, fontWeight: 700, marginBottom: 6 }}>
                <span>{bar.label}</span>
                <span>{widthPct}%</span>
              </div>
              <div style={{ height: 18, borderRadius: 999, backgroundColor: "rgba(255,255,255,0.1)", overflow: "hidden" }}>
                <div style={{ width: `${widthPct}%`, height: "100%", borderRadius: 999, backgroundColor: bar.color }} />
              </div>
            </div>
          );
        })}
      </div>

      {overlay.subtitle ? (
        <div style={{ color: "#94A3B8", fontSize: 23, fontWeight: 500, marginTop: 14 }}>
          {overlay.subtitle}
        </div>
      ) : null}
    </div>
  );
};

const StepCardTemplate: React.FC<ArchetypeProps> = ({ overlay, meta }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame, fps, config: { damping: 16, stiffness: 170 } });
  const accent = overlay.accentColor || meta.defaultAccent;

  return (
    <div
      style={{
        position: "absolute",
        top: 148,
        left: 68,
        right: 68,
        opacity: enter,
        transform: `translateX(${interpolate(enter, [0, 1], [-70, 0])}px)`,
        display: "flex",
        backgroundColor: "rgba(15, 23, 42, 0.94)",
        borderRadius: 26,
        overflow: "hidden",
        border: "1px solid rgba(255,255,255,0.12)",
        boxShadow: "0 18px 46px rgba(0, 0, 0, 0.5)",
        fontFamily: "'Inter', system-ui, sans-serif",
        zIndex: 20,
      }}
    >
      <div
        style={{
          width: 112,
          backgroundColor: accent,
          color: "#09090B",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          fontSize: 38,
          fontWeight: 900,
          padding: 12,
          textAlign: "center",
        }}
      >
        {overlay.value || "01"}
      </div>
      <div style={{ padding: "24px 30px", flex: 1 }}>
        <div style={{ color: accent, fontSize: 20, fontWeight: 800, letterSpacing: "0.08em", marginBottom: 6 }}>
          {meta.badgeLabel}
        </div>
        <div style={{ color: "#FFFFFF", fontSize: 38, fontWeight: 800, lineHeight: 1.2 }}>
          {overlay.title}
        </div>
        {overlay.subtitle ? (
          <div style={{ color: "#CBD5E1", fontSize: 25, fontWeight: 500, marginTop: 8 }}>
            {overlay.subtitle}
          </div>
        ) : null}
      </div>
    </div>
  );
};

const AlertBannerTemplate: React.FC<ArchetypeProps> = ({ overlay, meta }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame, fps, config: { damping: 14, stiffness: 200 } });
  const accent = overlay.accentColor || meta.defaultAccent;

  return (
    <div
      style={{
        position: "absolute",
        top: 128,
        left: 56,
        right: 56,
        opacity: enter,
        transform: `translateY(${interpolate(enter, [0, 1], [-48, 0])}px)`,
        fontFamily: "'Inter', system-ui, sans-serif",
        zIndex: 20,
      }}
    >
      <div
        style={{
          backgroundColor: accent,
          color: "#FFFFFF",
          padding: "10px 24px",
          borderTopLeftRadius: 20,
          borderTopRightRadius: 20,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          fontSize: 22,
          fontWeight: 900,
          letterSpacing: "0.08em",
        }}
      >
        <span>{meta.badgeLabel}</span>
        {overlay.value ? <span>{overlay.value}</span> : null}
      </div>
      <div
        style={{
          backgroundColor: "rgba(9, 9, 11, 0.94)",
          border: `3px solid ${accent}`,
          borderTop: "none",
          borderBottomLeftRadius: 20,
          borderBottomRightRadius: 20,
          padding: "24px 28px",
          boxShadow: "0 20px 46px rgba(0, 0, 0, 0.56)",
        }}
      >
        <div style={{ color: "#FFFFFF", fontSize: 42, fontWeight: 900, lineHeight: 1.16 }}>
          {overlay.title}
        </div>
        {overlay.subtitle ? (
          <div style={{ color: "#E2E8F0", fontSize: 26, fontWeight: 500, marginTop: 10 }}>
            {overlay.subtitle}
          </div>
        ) : null}
      </div>
    </div>
  );
};

const PriceTagTemplate: React.FC<ArchetypeProps> = ({ overlay, meta }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame, fps, config: { damping: 13, stiffness: 190 } });
  const accent = overlay.accentColor || meta.defaultAccent;

  return (
    <div
      style={{
        position: "absolute",
        top: 146,
        left: 72,
        right: 72,
        opacity: enter,
        transform: `scale(${interpolate(enter, [0, 1], [0.86, 1])})`,
        backgroundColor: "rgba(15, 23, 42, 0.94)",
        border: `3px solid ${accent}`,
        borderRadius: 28,
        padding: "26px 32px",
        textAlign: "center",
        boxShadow: "0 20px 50px rgba(0, 0, 0, 0.55)",
        fontFamily: "'Inter', system-ui, sans-serif",
        zIndex: 20,
      }}
    >
      <div
        style={{
          display: "inline-block",
          backgroundColor: accent,
          color: "#FFFFFF",
          fontSize: 22,
          fontWeight: 900,
          letterSpacing: "0.08em",
          padding: "6px 20px",
          borderRadius: 999,
          marginBottom: 14,
        }}
      >
        {meta.badgeLabel}
      </div>
      <div style={{ color: "#FFFFFF", fontSize: 40, fontWeight: 900, lineHeight: 1.18 }}>
        {overlay.title}
      </div>
      {overlay.value ? (
        <div style={{ color: accent, fontSize: 64, fontWeight: 900, marginTop: 10 }}>
          {overlay.value}
        </div>
      ) : null}
      {overlay.subtitle ? (
        <div style={{ color: "#CBD5E1", fontSize: 25, fontWeight: 600, marginTop: 10 }}>
          {overlay.subtitle}
        </div>
      ) : null}
    </div>
  );
};

const ProsConsTemplate: React.FC<ArchetypeProps> = ({ overlay, meta }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame, fps, config: { damping: 16, stiffness: 165 } });
  const accent = overlay.accentColor || meta.defaultAccent;
  const [leftText, rightText] = parseSplitValues(overlay.value, overlay.subtitle);

  return (
    <div
      style={{
        position: "absolute",
        top: 140,
        left: 64,
        right: 64,
        opacity: enter,
        transform: `scale(${interpolate(enter, [0, 1], [0.92, 1])})`,
        backgroundColor: "rgba(15, 23, 42, 0.94)",
        borderRadius: 28,
        padding: "24px 28px",
        border: "1px solid rgba(255,255,255,0.14)",
        boxShadow: "0 20px 50px rgba(0, 0, 0, 0.52)",
        fontFamily: "'Inter', system-ui, sans-serif",
        zIndex: 20,
      }}
    >
      <div style={{ color: accent, fontSize: 20, fontWeight: 800, textAlign: "center", letterSpacing: "0.08em", marginBottom: 6 }}>
        {meta.badgeLabel}
      </div>
      <div style={{ color: "#FFFFFF", fontSize: 34, fontWeight: 800, textAlign: "center", marginBottom: 18 }}>
        {overlay.title}
      </div>
      <div style={{ display: "flex", gap: 16 }}>
        <div
          style={{
            flex: 1,
            backgroundColor: "rgba(34, 197, 94, 0.16)",
            border: `2px solid ${accent}`,
            borderRadius: 20,
            padding: "20px 18px",
          }}
        >
          <div style={{ color: accent, fontSize: 20, fontWeight: 800, marginBottom: 6 }}>PRO / FACT</div>
          <div style={{ color: "#FFFFFF", fontSize: 28, fontWeight: 700, lineHeight: 1.25 }}>{leftText}</div>
        </div>
        <div
          style={{
            flex: 1,
            backgroundColor: "rgba(239, 68, 68, 0.16)",
            border: "2px solid rgba(239, 68, 68, 0.75)",
            borderRadius: 20,
            padding: "20px 18px",
          }}
        >
          <div style={{ color: "#FCA5A5", fontSize: 20, fontWeight: 800, marginBottom: 6 }}>CON / MYTH</div>
          <div style={{ color: "#FFFFFF", fontSize: 28, fontWeight: 700, lineHeight: 1.25 }}>{rightText}</div>
        </div>
      </div>
    </div>
  );
};

const RatingStarsTemplate: React.FC<ArchetypeProps> = ({ overlay, meta }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame, fps, config: { damping: 14, stiffness: 175 } });
  const accent = overlay.accentColor || meta.defaultAccent;
  const score = parseStarScore(overlay.value);
  const fullStars = Math.round(score);

  return (
    <div
      style={{
        position: "absolute",
        top: 144,
        left: 80,
        right: 80,
        opacity: enter,
        transform: `scale(${interpolate(enter, [0, 1], [0.9, 1])})`,
        backgroundColor: "rgba(15, 23, 42, 0.94)",
        border: `2px solid ${accent}`,
        borderRadius: 28,
        padding: "28px 32px",
        textAlign: "center",
        boxShadow: "0 20px 50px rgba(0, 0, 0, 0.52)",
        fontFamily: "'Inter', system-ui, sans-serif",
        zIndex: 20,
      }}
    >
      <div style={{ color: accent, fontSize: 20, fontWeight: 800, letterSpacing: "0.08em", marginBottom: 8 }}>
        {meta.badgeLabel}
      </div>
      <div style={{ color: "#FFFFFF", fontSize: 38, fontWeight: 800 }}>{overlay.title}</div>
      <div style={{ display: "flex", justifyContent: "center", gap: 10, marginTop: 16, marginBottom: 12 }}>
        {[1, 2, 3, 4, 5].map((star) => {
          const starPop = spring({
            frame: Math.max(0, frame - star * 2),
            fps,
            config: { damping: 12, stiffness: 200 },
          });
          return (
            <span
              key={star}
              style={{
                fontSize: 52,
                color: star <= fullStars ? accent : "rgba(148, 163, 184, 0.35)",
                transform: `scale(${starPop})`,
                display: "inline-block",
              }}
            >
              ★
            </span>
          );
        })}
      </div>
      <div style={{ color: accent, fontSize: 34, fontWeight: 900 }}>
        {overlay.value || `${score.toFixed(1)} / 5.0`}
      </div>
      {overlay.subtitle ? (
        <div style={{ color: "#CBD5E1", fontSize: 24, fontWeight: 500, marginTop: 8 }}>
          {overlay.subtitle}
        </div>
      ) : null}
    </div>
  );
};

const QuoteCardTemplate: React.FC<ArchetypeProps> = ({ overlay, meta }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame, fps, config: { damping: 16, stiffness: 155 } });
  const accent = overlay.accentColor || meta.defaultAccent;

  return (
    <div
      style={{
        position: "absolute",
        top: 146,
        left: 72,
        right: 72,
        opacity: enter,
        transform: `translateY(${interpolate(enter, [0, 1], [-30, 0])}px)`,
        backgroundColor: "rgba(15, 23, 42, 0.92)",
        borderLeft: `10px solid ${accent}`,
        borderRadius: 22,
        padding: "28px 34px",
        boxShadow: "0 20px 50px rgba(0, 0, 0, 0.5)",
        fontFamily: "'Inter', system-ui, sans-serif",
        zIndex: 20,
      }}
    >
      <div style={{ color: accent, fontSize: 20, fontWeight: 800, letterSpacing: "0.08em", marginBottom: 10 }}>
        {meta.badgeLabel}
      </div>
      <div style={{ color: "#FFFFFF", fontSize: 38, fontWeight: 700, fontStyle: "italic", lineHeight: 1.25 }}>
        “{overlay.title}”
      </div>
      <div style={{ color: "#94A3B8", fontSize: 24, fontWeight: 600, marginTop: 14 }}>
        — {overlay.value || overlay.subtitle || "Verified Source"}
      </div>
    </div>
  );
};

const TimelineStepsTemplate: React.FC<ArchetypeProps> = ({ overlay, meta }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame, fps, config: { damping: 16, stiffness: 165 } });
  const accent = overlay.accentColor || meta.defaultAccent;
  const steps = (overlay.subtitle || "Start | Turning Point | Outcome")
    .split(/\s*\|\s*|\s*->\s*|\s*→\s*/)
    .map((s) => s.trim())
    .filter(Boolean)
    .slice(0, 3);

  return (
    <div
      style={{
        position: "absolute",
        top: 140,
        left: 68,
        right: 68,
        opacity: enter,
        transform: `translateY(${interpolate(enter, [0, 1], [-36, 0])}px)`,
        backgroundColor: "rgba(15, 23, 42, 0.94)",
        border: `2px solid ${accent}`,
        borderRadius: 26,
        padding: "26px 32px",
        boxShadow: "0 20px 48px rgba(0, 0, 0, 0.52)",
        fontFamily: "'Inter', system-ui, sans-serif",
        zIndex: 20,
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
        <span style={{ color: accent, fontSize: 20, fontWeight: 800, letterSpacing: "0.08em" }}>
          {meta.badgeLabel}
        </span>
        {overlay.value ? (
          <span style={{ color: "#E2E8F0", fontSize: 22, fontWeight: 700 }}>{overlay.value}</span>
        ) : null}
      </div>
      <div style={{ color: "#FFFFFF", fontSize: 36, fontWeight: 800, marginBottom: 18 }}>
        {overlay.title}
      </div>
      <div style={{ display: "flex", gap: 14, alignItems: "center" }}>
        {steps.map((step, idx) => (
          <div
            key={`${step}-${idx}`}
            style={{
              flex: 1,
              backgroundColor: "rgba(255,255,255,0.08)",
              borderRadius: 16,
              padding: "14px 16px",
              borderTop: `4px solid ${accent}`,
            }}
          >
            <div style={{ color: accent, fontSize: 18, fontWeight: 900, marginBottom: 4 }}>
              0{idx + 1}
            </div>
            <div style={{ color: "#F8FAFC", fontSize: 22, fontWeight: 700 }}>{step}</div>
          </div>
        ))}
      </div>
    </div>
  );
};

export const MotionGraphicRenderer: React.FC<{ overlay: ClipOverlay }> = ({ overlay }) => {
  const resolved = resolveOverlayTemplate(overlay.template);

  switch (resolved) {
    case "CandlestickChart":
      return <CandlestickChart overlay={overlay} />;
    case "StatCounter":
      return <StatCounter overlay={overlay} />;
    case "PointCard":
      return <PointCard overlay={overlay} />;
    case "HeadlineCallout":
      return <HeadlineCallout overlay={overlay} />;
    case "ComparisonSplit":
      return <ComparisonSplit overlay={overlay} />;
    default: {
      const meta = getMotionTemplateMeta(resolved);
      switch (meta.archetype) {
        case "metric_badge":
          return <MetricBadgeTemplate overlay={overlay} meta={meta} />;
        case "chart_card":
          return <ChartCardTemplate overlay={overlay} meta={meta} />;
        case "step_card":
          return <StepCardTemplate overlay={overlay} meta={meta} />;
        case "alert_banner":
          return <AlertBannerTemplate overlay={overlay} meta={meta} />;
        case "price_tag":
          return <PriceTagTemplate overlay={overlay} meta={meta} />;
        case "pros_cons":
          return <ProsConsTemplate overlay={overlay} meta={meta} />;
        case "rating_stars":
          return <RatingStarsTemplate overlay={overlay} meta={meta} />;
        case "quote_card":
          return <QuoteCardTemplate overlay={overlay} meta={meta} />;
        case "timeline_steps":
          return <TimelineStepsTemplate overlay={overlay} meta={meta} />;
        default:
          return <PointCard overlay={overlay} />;
      }
    }
  }
};
