import React from "react";
import {
  AbsoluteFill,
  Easing,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import type { KineticBeat, KineticSubBeat } from "../../types";
import {
  computeBeatExitOpacity,
  computeSmoothBounce,
  computeTransitionStyle,
  KINETIC_FONT_FAMILY,
  resolveKineticAccent,
  SLAM_SPRING,
  SMOOTH_BOUNCE_SPRING,
  type KineticThemePalette,
} from "./themes";

export interface FaceBoxRect {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface KineticSceneRendererProps {
  beat: KineticBeat;
  theme: KineticThemePalette;
  durationInFrames: number;
  faceBox?: FaceBoxRect;
}

const BOKEH_SEEDS = [
  { x: 140, y: 240, r: 130, speedX: 0.45, speedY: 0.32, amp: 28, phase: 0.2 },
  { x: 920, y: 310, r: 170, speedX: 0.36, speedY: 0.41, amp: 34, phase: 1.4 },
  { x: 220, y: 880, r: 190, speedX: 0.29, speedY: 0.38, amp: 30, phase: 2.3 },
  { x: 860, y: 1020, r: 150, speedX: 0.42, speedY: 0.28, amp: 26, phase: 3.1 },
  { x: 520, y: 540, r: 210, speedX: 0.24, speedY: 0.35, amp: 22, phase: 4.0 },
  { x: 170, y: 1540, r: 160, speedX: 0.39, speedY: 0.27, amp: 32, phase: 4.9 },
  { x: 890, y: 1620, r: 185, speedX: 0.31, speedY: 0.44, amp: 28, phase: 5.7 },
] as const;

const GradientBokehBackdrop: React.FC<{
  theme: KineticThemePalette;
  frame: number;
  fps: number;
}> = ({ theme, frame, fps }) => {
  const t = frame / Math.max(1, fps);
  return (
    <AbsoluteFill
      style={{
        background: `linear-gradient(180deg, ${theme.gradientTop} 0%, ${theme.gradientMid} 48%, ${theme.gradientBottom} 100%)`,
        overflow: "hidden",
      }}
    >
      {/* Top atmospheric spotlight */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background: `radial-gradient(circle at 50% 24%, ${theme.primaryGlow} 0%, rgba(0, 0, 0, 0) 62%)`,
          opacity: 0.45,
        }}
      />
      {/* Drifting bokeh orbs */}
      <svg
        width={1080}
        height={1920}
        viewBox="0 0 1080 1920"
        style={{ position: "absolute", inset: 0 }}
      >
        <defs>
          <radialGradient id={`bokehGrad-${theme.id}`} cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor={theme.primary} stopOpacity="0.28" />
            <stop offset="65%" stopColor={theme.primary} stopOpacity="0.09" />
            <stop offset="100%" stopColor={theme.primary} stopOpacity="0" />
          </radialGradient>
        </defs>
        {BOKEH_SEEDS.map((orb, idx) => {
          const cx = orb.x + Math.sin(t * orb.speedX + orb.phase) * orb.amp;
          const cy = orb.y + Math.cos(t * orb.speedY + orb.phase) * orb.amp;
          return (
            <circle
              key={idx}
              cx={cx}
              cy={cy}
              r={orb.r}
              fill={`url(#bokehGrad-${theme.id})`}
            />
          );
        })}
      </svg>
      {/* Subtle cinema edge vignette */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background:
            "radial-gradient(ellipse at center, rgba(0,0,0,0) 46%, rgba(4,10,18,0.62) 100%)",
        }}
      />
    </AbsoluteFill>
  );
};

const SparkleSvg: React.FC<{
  color: string;
  size?: number;
  rotationDeg?: number;
  scale?: number;
}> = ({ color, size = 56, rotationDeg = 0, scale = 1 }) => (
  <svg
    width={size}
    height={size}
    viewBox="0 0 64 64"
    style={{
      transform: `rotate(${rotationDeg}deg) scale(${scale})`,
      filter: `drop-shadow(0 0 14px ${color})`,
      flexShrink: 0,
    }}
  >
    <path
      d="M32 2 C34 20 44 30 62 32 C44 34 34 44 32 62 C30 44 20 34 2 32 C20 30 30 20 32 2 Z"
      fill={color}
    />
    <circle cx="32" cy="32" r="5" fill="#ffffff" opacity="0.9" />
  </svg>
);

const KineticVectorIcon: React.FC<{
  name?: string;
  color: string;
  size?: number;
}> = ({ name, color, size = 52 }) => {
  const normalized = (name ?? "zap").toLowerCase().trim();
  const commonProps = {
    width: size,
    height: size,
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: color,
    strokeWidth: 2.2,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
  };

  if (normalized.includes("thumb") || normalized.includes("like")) {
    return (
      <svg {...commonProps}>
        <path d="M7 10v12" />
        <path d="M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2a3.13 3.13 0 0 1 3 3.88Z" />
      </svg>
    );
  }
  if (normalized.includes("wallet") || normalized.includes("money") || normalized.includes("cash")) {
    return (
      <svg {...commonProps}>
        <path d="M19 7V4a1 1 0 0 0-1-1H5a2 2 0 0 0 0 4h15a1 1 0 0 1 1 1v4h-3a2 2 0 0 0 0 4h3a1 1 0 0 0 1-1v-2a1 1 0 0 0-1-1" />
        <path d="M3 5v14a2 2 0 0 0 2 2h15a1 1 0 0 0 1-1v-4" />
      </svg>
    );
  }
  if (normalized.includes("rocket") || normalized.includes("launch")) {
    return (
      <svg {...commonProps}>
        <path d="M4.5 16.5c-1.5 1.26-2 5-2 5s3.74-.5 5-2c.71-.84.7-2.13-.09-2.91a2.18 2.18 0 0 0-2.91-.09Z" />
        <path d="m12 15-3-3a22 22 0 0 1 2-3.95A12.88 12.88 0 0 1 22 2c0 2.72-.78 7.5-6 11a22.35 22.35 0 0 1-4 2Z" />
        <path d="M9 12H4s.55-3.03 2-4c1.62-1.08 5 0 5 0" />
        <path d="M12 15v5s3.03-.55 4-2c1.08-1.62 0-5 0-5" />
      </svg>
    );
  }
  if (normalized.includes("shield") || normalized.includes("safe")) {
    return (
      <svg {...commonProps}>
        <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z" />
        <path d="m9 12 2 2 4-4" />
      </svg>
    );
  }
  if (normalized.includes("flame") || normalized.includes("fire")) {
    return (
      <svg {...commonProps}>
        <path d="M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.38-.5-2-1-3-1.072-2.143-.224-4.054 2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.153.433-2.294 1-3a2.5 2.5 0 0 0 2.5 2.5Z" />
      </svg>
    );
  }
  if (normalized.includes("trophy") || normalized.includes("win")) {
    return (
      <svg {...commonProps}>
        <path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6" />
        <path d="M18 9h1.5a2.5 2.5 0 0 0 0-5H18" />
        <path d="M4 22h16" />
        <path d="M10 14.66V17c0 .55-.47.98-.97 1.21C7.85 18.75 7 20.24 7 22" />
        <path d="M14 14.66V17c0 .55.47.98.97 1.21C16.15 18.75 17 20.24 17 22" />
        <path d="M18 2H6v7a6 6 0 0 0 12 0V2Z" />
      </svg>
    );
  }
  if (normalized.includes("chart") || normalized.includes("trend") || normalized.includes("growth")) {
    return (
      <svg {...commonProps}>
        <path d="M3 3v18h18" />
        <path d="m19 9-5 5-4-4-3 3" />
      </svg>
    );
  }
  // Default: zap / lightning
  return (
    <svg {...commonProps}>
      <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" />
    </svg>
  );
};

const TopBadgePill: React.FC<{
  text: string;
  accentColor: string;
  accentGlow: string;
  pillBg: string;
  starPrefix?: boolean;
  scale?: number;
  opacity?: number;
}> = ({
  text,
  accentColor,
  accentGlow,
  pillBg,
  starPrefix = false,
  scale = 1,
  opacity = 1,
}) => (
  <div
    style={{
      display: "inline-flex",
      alignItems: "center",
      gap: 14,
      padding: "16px 34px",
      borderRadius: 999,
      backgroundColor: pillBg,
      border: `2px solid ${accentColor}`,
      boxShadow: `0 0 28px ${accentGlow}, 0 12px 30px rgba(0, 0, 0, 0.45)`,
      transform: `scale(${scale})`,
      opacity,
    }}
  >
    {starPrefix ? (
      <span
        style={{
          color: accentColor,
          fontSize: 28,
          lineHeight: 1,
          textShadow: `0 0 16px ${accentGlow}`,
        }}
      >
        ★
      </span>
    ) : (
      <span
        style={{
          width: 12,
          height: 12,
          borderRadius: "50%",
          backgroundColor: accentColor,
          boxShadow: `0 0 14px ${accentColor}`,
        }}
      />
    )}
    <span
      style={{
        fontFamily: KINETIC_FONT_FAMILY,
        fontSize: 28,
        fontWeight: 800,
        letterSpacing: "0.14em",
        textTransform: "uppercase",
        color: "#ffffff",
      }}
    >
      {text}
    </span>
  </div>
);

const BottomTakeawayPill: React.FC<{
  text: string;
  accentColor: string;
  accentGlow: string;
  pillBg: string;
  translateY?: number;
  opacity?: number;
}> = ({
  text,
  accentColor,
  accentGlow,
  pillBg,
  translateY = 0,
  opacity = 1,
}) => (
  <div
    style={{
      display: "inline-flex",
      alignItems: "center",
      gap: 18,
      maxWidth: 920,
      padding: "24px 40px",
      borderRadius: 28,
      backgroundColor: pillBg,
      border: `2px solid ${accentColor}`,
      boxShadow: `0 18px 46px rgba(0, 0, 0, 0.55), 0 0 32px ${accentGlow}`,
      transform: `translateY(${translateY}px)`,
      opacity,
    }}
  >
    <div
      style={{
        width: 10,
        height: 44,
        borderRadius: 999,
        backgroundColor: accentColor,
        boxShadow: `0 0 18px ${accentColor}`,
        flexShrink: 0,
      }}
    />
    <span
      style={{
        fontFamily: KINETIC_FONT_FAMILY,
        fontSize: 36,
        fontWeight: 800,
        lineHeight: 1.2,
        letterSpacing: "-0.01em",
        color: "#ffffff",
        textAlign: "left",
      }}
    >
      {text}
    </span>
  </div>
);

/* -------------------------------------------------------------------------- */
/* Scene 1: semantic_pill                                                     */
/* -------------------------------------------------------------------------- */
const SemanticPillScene: React.FC<{
  beat: KineticBeat;
  theme: KineticThemePalette;
  frame: number;
  fps: number;
  durationInFrames: number;
}> = ({ beat, theme, frame, fps, durationInFrames }) => {
  const accent = resolveKineticAccent(theme, beat.accentVariant);
  const exitOpacity = computeBeatExitOpacity(frame, durationInFrames);
  const badgeSpring = computeSmoothBounce(frame, fps, 0);
  const heroSpring = computeSmoothBounce(frame, fps, 4);
  const bottomSpring = computeSmoothBounce(frame, fps, 9);

  return (
    <AbsoluteFill
      style={{
        pointerEvents: "none",
        opacity: exitOpacity,
        fontFamily: KINETIC_FONT_FAMILY,
      }}
    >
      {/* Subtle readability gradient at top & bottom keeping face crisp */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background:
            "linear-gradient(180deg, rgba(6,16,32,0.52) 0%, rgba(6,16,32,0) 28%, rgba(6,16,32,0) 68%, rgba(6,16,32,0.72) 100%)",
        }}
      />

      {/* Top badge */}
      {beat.topBadge ? (
        <div
          style={{
            position: "absolute",
            top: 155,
            left: 0,
            right: 0,
            display: "flex",
            justifyContent: "center",
          }}
        >
          <TopBadgePill
            text={beat.topBadge}
            accentColor={accent.color}
            accentGlow={accent.glow}
            pillBg={theme.pillBg}
            scale={interpolate(badgeSpring, [0, 1], [0.78, 1])}
            opacity={Math.min(1, badgeSpring * 1.4)}
          />
        </div>
      ) : null}

      {/* Hero display word */}
      {beat.heroWord ? (
        <div
          style={{
            position: "absolute",
            top: 285,
            left: 54,
            right: 54,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 14,
            transform: `translateY(${interpolate(heroSpring, [0, 1], [44, 0])}px) scale(${interpolate(heroSpring, [0, 1], [0.86, 1])})`,
            opacity: Math.min(1, heroSpring * 1.35),
          }}
        >
          {beat.subHeadline ? (
            <div
              style={{
                fontSize: 34,
                fontWeight: 700,
                letterSpacing: "0.08em",
                textTransform: "uppercase",
                color: theme.textMuted,
                textShadow: "0 4px 18px rgba(0, 0, 0, 0.7)",
              }}
            >
              {beat.subHeadline}
            </div>
          ) : null}
          <div
            style={{
              fontSize: 108,
              fontWeight: 900,
              lineHeight: 1.02,
              letterSpacing: "-0.03em",
              textTransform: "uppercase",
              color: "#ffffff",
              textAlign: "center",
              textShadow: `0 0 38px ${accent.glow}, 0 8px 30px rgba(0, 0, 0, 0.75)`,
            }}
          >
            {beat.heroWord}
          </div>
        </div>
      ) : null}

      {/* Bottom dark takeaway pill */}
      {beat.bottomPill ? (
        <div
          style={{
            position: "absolute",
            bottom: 245,
            left: 60,
            right: 60,
            display: "flex",
            justifyContent: "center",
          }}
        >
          <BottomTakeawayPill
            text={beat.bottomPill}
            accentColor={accent.color}
            accentGlow={accent.glow}
            pillBg={theme.pillBg}
            translateY={interpolate(bottomSpring, [0, 1], [56, 0])}
            opacity={Math.min(1, bottomSpring * 1.4)}
          />
        </div>
      ) : null}
    </AbsoluteFill>
  );
};

/* -------------------------------------------------------------------------- */
/* Scene 2: behind_subject                                                    */
/* -------------------------------------------------------------------------- */
const BehindSubjectScene: React.FC<{
  beat: KineticBeat;
  theme: KineticThemePalette;
  frame: number;
  fps: number;
  durationInFrames: number;
}> = ({ beat, theme, frame, fps, durationInFrames }) => {
  const accent = resolveKineticAccent(theme, beat.accentVariant);
  const exitOpacity = computeBeatExitOpacity(frame, durationInFrames);
  const heroSpring = computeSmoothBounce(frame, fps, 2);
  const badgeSpring = computeSmoothBounce(frame, fps, 0);
  const stripSpring = computeSmoothBounce(frame, fps, 8);
  const progress = Math.min(1, frame / Math.max(1, durationInFrames - 1));
  const activeStep = progress < 0.34 ? 0 : progress < 0.68 ? 1 : 2;

  return (
    <AbsoluteFill
      style={{
        pointerEvents: "none",
        opacity: exitOpacity,
        fontFamily: KINETIC_FONT_FAMILY,
      }}
    >
      {/* Dramatic darkened top/side radial vignette */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background:
            "radial-gradient(ellipse 72% 58% at 50% 56%, rgba(6,16,32,0.06) 0%, rgba(6,16,32,0.78) 72%, rgba(4,10,20,0.92) 100%)",
        }}
      />

      {/* Top ★ badge pill */}
      {beat.topBadge ? (
        <div
          style={{
            position: "absolute",
            top: 138,
            left: 0,
            right: 0,
            display: "flex",
            justifyContent: "center",
          }}
        >
          <TopBadgePill
            text={beat.topBadge}
            accentColor={accent.color}
            accentGlow={accent.glow}
            pillBg={theme.pillBg}
            starPrefix
            scale={interpolate(badgeSpring, [0, 1], [0.8, 1])}
            opacity={Math.min(1, badgeSpring * 1.4)}
          />
        </div>
      ) : null}

      {/* Giant bold glowing heroWord spanning upper-center framing speaker */}
      <div
        style={{
          position: "absolute",
          top: 255,
          left: 32,
          right: 32,
          display: "flex",
          justifyContent: "center",
          transform: `scale(${interpolate(heroSpring, [0, 1], [0.82, 1])}) translateY(${interpolate(heroSpring, [0, 1], [48, 0])}px)`,
          opacity: Math.min(1, heroSpring * 1.3),
        }}
      >
        <div
          style={{
            fontSize: 156,
            fontWeight: 900,
            lineHeight: 0.94,
            letterSpacing: "-0.04em",
            textTransform: "uppercase",
            color: accent.color,
            textAlign: "center",
            textShadow: `0 0 42px ${accent.glow}, 0 0 92px ${accent.glow}, 0 12px 34px rgba(0, 0, 0, 0.85)`,
            WebkitTextStroke: "2px rgba(255, 255, 255, 0.25)",
          }}
        >
          {beat.heroWord ?? "FOCUS"}
        </div>
      </div>

      {/* Bottom animated progress strip: 01 · 02 · 03 · {bottomPill} */}
      <div
        style={{
          position: "absolute",
          bottom: 225,
          left: 56,
          right: 56,
          display: "flex",
          justifyContent: "center",
          transform: `translateY(${interpolate(stripSpring, [0, 1], [48, 0])}px)`,
          opacity: Math.min(1, stripSpring * 1.4),
        }}
      >
        <div
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 20,
            padding: "20px 34px",
            borderRadius: 999,
            backgroundColor: theme.pillBg,
            border: `2px solid ${accent.color}`,
            boxShadow: `0 16px 40px rgba(0, 0, 0, 0.55), 0 0 28px ${accent.glow}`,
          }}
        >
          {["01", "02", "03"].map((num, idx) => {
            const isActive = idx === activeStep;
            return (
              <React.Fragment key={num}>
                <span
                  style={{
                    fontSize: 28,
                    fontWeight: 900,
                    padding: "6px 14px",
                    borderRadius: 999,
                    backgroundColor: isActive ? accent.color : "rgba(255,255,255,0.08)",
                    color: isActive ? theme.bgDark : "rgba(255,255,255,0.55)",
                    boxShadow: isActive ? `0 0 18px ${accent.glow}` : "none",
                  }}
                >
                  {num}
                </span>
                <span style={{ color: "rgba(255,255,255,0.35)", fontSize: 26 }}>·</span>
              </React.Fragment>
            );
          })}
          <span
            style={{
              fontSize: 30,
              fontWeight: 800,
              color: "#ffffff",
              letterSpacing: "0.02em",
              paddingRight: 6,
            }}
          >
            {beat.bottomPill ?? beat.subHeadline ?? "LOCK IN"}
          </span>
        </div>
      </div>
    </AbsoluteFill>
  );
};

/* -------------------------------------------------------------------------- */
/* Scene 3: ar_reticle                                                        */
/* -------------------------------------------------------------------------- */
const ArReticleScene: React.FC<{
  beat: KineticBeat;
  theme: KineticThemePalette;
  frame: number;
  fps: number;
  durationInFrames: number;
  faceBox?: FaceBoxRect;
}> = ({ beat, theme, frame, fps, durationInFrames, faceBox }) => {
  const accent = resolveKineticAccent(theme, beat.accentVariant);
  const exitOpacity = computeBeatExitOpacity(frame, durationInFrames);
  const lockSpring = computeSmoothBounce(frame, fps, 0);
  const pillSpring = computeSmoothBounce(frame, fps, 6);
  const t = frame / Math.max(1, fps);

  const box = faceBox ?? { x: 0.3, y: 0.18, w: 0.4, h: 0.28 };
  const px = box.x * 1080;
  const py = box.y * 1920;
  const pw = Math.max(180, box.w * 1080);
  const ph = Math.max(180, box.h * 1920);
  const pulse = 1 + Math.sin(t * 7.5) * 0.035;
  const bracketLen = Math.min(pw, ph) * 0.22;
  const scanY = ((t * 0.85) % 1) * ph;

  return (
    <AbsoluteFill
      style={{
        pointerEvents: "none",
        opacity: exitOpacity,
        fontFamily: KINETIC_FONT_FAMILY,
      }}
    >
      {/* Live 2D face-tracked neon 4-corner targeting reticle */}
      <div
        style={{
          position: "absolute",
          left: px,
          top: py,
          width: pw,
          height: ph,
          transform: `scale(${interpolate(lockSpring, [0, 1], [1.28, 1]) * pulse})`,
          transformOrigin: "center center",
          opacity: Math.min(1, lockSpring * 1.4),
        }}
      >
        <svg
          width={pw}
          height={ph}
          viewBox={`0 0 ${pw} ${ph}`}
          style={{
            overflow: "visible",
            filter: `drop-shadow(0 0 14px ${accent.color})`,
          }}
        >
          {/* Top-left bracket */}
          <path
            d={`M 0 ${bracketLen} L 0 0 L ${bracketLen} 0`}
            fill="none"
            stroke={accent.color}
            strokeWidth={7}
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          {/* Top-right bracket */}
          <path
            d={`M ${pw - bracketLen} 0 L ${pw} 0 L ${pw} ${bracketLen}`}
            fill="none"
            stroke={accent.color}
            strokeWidth={7}
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          {/* Bottom-left bracket */}
          <path
            d={`M 0 ${ph - bracketLen} L 0 ${ph} L ${bracketLen} ${ph}`}
            fill="none"
            stroke={accent.color}
            strokeWidth={7}
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          {/* Bottom-right bracket */}
          <path
            d={`M ${pw - bracketLen} ${ph} L ${pw} ${ph} L ${pw} ${ph - bracketLen}`}
            fill="none"
            stroke={accent.color}
            strokeWidth={7}
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          {/* Subtle animated scanning line */}
          <line
            x1={14}
            y1={scanY}
            x2={pw - 14}
            y2={scanY}
            stroke={accent.color}
            strokeWidth={2}
            strokeOpacity={0.45}
            strokeDasharray="10 8"
          />
          {/* Small HUD label above top-right corner */}
          <text
            x={pw}
            y={-14}
            textAnchor="end"
            fill={accent.color}
            fontSize={22}
            fontWeight={800}
            fontFamily={KINETIC_FONT_FAMILY}
            letterSpacing="0.14em"
          >
            TRACK · LOCK
          </text>
        </svg>
      </div>

      {/* Expanding lower-left pill (topBadge + giant heroWord e.g. 17 - 24) */}
      <div
        style={{
          position: "absolute",
          left: 64,
          bottom: 320,
          transform: `translateX(${interpolate(pillSpring, [0, 1], [-120, 0])}px) scale(${interpolate(pillSpring, [0, 1], [0.85, 1])})`,
          transformOrigin: "left bottom",
          opacity: Math.min(1, pillSpring * 1.4),
        }}
      >
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            gap: 8,
            padding: "28px 44px",
            borderRadius: 32,
            backgroundColor: theme.pillBg,
            border: `3px solid ${accent.color}`,
            boxShadow: `0 22px 50px rgba(0, 0, 0, 0.6), 0 0 36px ${accent.glow}`,
          }}
        >
          {beat.topBadge ? (
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: 10,
                fontSize: 26,
                fontWeight: 800,
                letterSpacing: "0.14em",
                textTransform: "uppercase",
                color: accent.color,
              }}
            >
              <span
                style={{
                  width: 10,
                  height: 10,
                  borderRadius: "50%",
                  backgroundColor: accent.color,
                  boxShadow: `0 0 12px ${accent.color}`,
                }}
              />
              {beat.topBadge}
            </div>
          ) : null}
          <div
            style={{
              fontSize: 104,
              fontWeight: 900,
              lineHeight: 0.98,
              letterSpacing: "-0.03em",
              color: "#ffffff",
              textShadow: `0 0 28px ${accent.glow}`,
            }}
          >
            {beat.heroWord ?? "17 - 24"}
          </div>
          {beat.bottomPill ? (
            <div
              style={{
                fontSize: 30,
                fontWeight: 700,
                color: theme.textMuted,
                marginTop: 4,
              }}
            >
              {beat.bottomPill}
            </div>
          ) : null}
        </div>
      </div>
    </AbsoluteFill>
  );
};

/* -------------------------------------------------------------------------- */
/* Scene 4: fullscreen_race                                                   */
/* -------------------------------------------------------------------------- */
const StickRunnerSvg: React.FC<{
  x: number;
  y: number;
  phase: number;
  color: string;
  scale?: number;
}> = ({ x, y, phase, color, scale = 1 }) => {
  const stride = Math.sin(phase);
  const legFrontX = stride * 26;
  const legBackX = -stride * 26;
  const armFrontX = -stride * 22;
  const armBackX = stride * 22;
  const bobY = Math.abs(Math.cos(phase)) * -9;

  return (
    <g
      transform={`translate(${x}, ${y + bobY}) scale(${scale})`}
      stroke={color}
      strokeWidth={7}
      strokeLinecap="round"
      strokeLinejoin="round"
      fill="none"
    >
      {/* Head */}
      <circle cx={10} cy={-56} r={14} fill={color} stroke="none" />
      {/* Torso leaning forward */}
      <line x1={6} y1={-40} x2={-6} y2={-4} />
      {/* Front & back arms */}
      <polyline points={`4,-34 ${10 + armFrontX},-16 ${22 + armFrontX},-22`} />
      <polyline points={`2,-32 ${-6 + armBackX},-14 ${-18 + armBackX},-8`} opacity={0.75} />
      {/* Front & back legs */}
      <polyline points={`-6,-4 ${4 + legFrontX},22 ${-2 + legFrontX},46`} />
      <polyline points={`-6,-4 ${-8 + legBackX},20 ${-22 + legBackX},38`} opacity={0.75} />
    </g>
  );
};

const FullscreenRaceScene: React.FC<{
  beat: KineticBeat;
  theme: KineticThemePalette;
  frame: number;
  fps: number;
  durationInFrames: number;
}> = ({ beat, theme, frame, fps, durationInFrames }) => {
  const accent = resolveKineticAccent(theme, beat.accentVariant);
  const trans = computeTransitionStyle(frame, fps, durationInFrames, beat.transitionIn);
  const t = frame / Math.max(1, fps);
  const progress = Math.min(1, frame / Math.max(1, durationInFrames - 1));
  const heroSpring = computeSmoothBounce(frame, fps, 3);
  const skipSpring = computeSmoothBounce(frame, fps, 10);
  const bottomSpring = computeSmoothBounce(frame, fps, 14);

  const runner1X = interpolate(progress, [0, 1], [140, 620], {
    easing: Easing.out(Easing.quad),
  });
  const runner2X = interpolate(progress, [0, 1], [70, 500], {
    easing: Easing.out(Easing.quad),
  });
  const trophyPulse = 1 + Math.sin(t * 5) * 0.04;
  const skipLabel =
    beat.subBeats?.find((s) => s.danger)?.label ??
    beat.subBeats?.[0]?.label ??
    "SKIP PROSES";

  return (
    <AbsoluteFill style={{ opacity: trans.opacity, fontFamily: KINETIC_FONT_FAMILY }}>
      <GradientBokehBackdrop theme={theme} frame={frame} fps={fps} />

      <AbsoluteFill
        style={{
          transform: trans.transform,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          paddingTop: 150,
          paddingLeft: 56,
          paddingRight: 56,
        }}
      >
        {/* Top badge */}
        {beat.topBadge ? (
          <TopBadgePill
            text={beat.topBadge}
            accentColor={accent.color}
            accentGlow={accent.glow}
            pillBg={theme.pillBg}
          />
        ) : null}

        {/* SubHeadline + Giant HeroWord + Sparkle */}
        <div
          style={{
            marginTop: 54,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 14,
            transform: `scale(${interpolate(heroSpring, [0, 1], [0.82, 1])})`,
          }}
        >
          {beat.subHeadline ? (
            <div
              style={{
                fontSize: 40,
                fontWeight: 700,
                color: theme.textMuted,
                letterSpacing: "0.04em",
                textAlign: "center",
              }}
            >
              {beat.subHeadline}
            </div>
          ) : null}
          <div style={{ display: "flex", alignItems: "center", gap: 20 }}>
            <span
              style={{
                fontSize: 132,
                fontWeight: 900,
                letterSpacing: "-0.03em",
                textTransform: "uppercase",
                color: "#ffffff",
                textShadow: `0 0 42px ${accent.glow}, 0 12px 30px rgba(0,0,0,0.6)`,
              }}
            >
              {beat.heroWord ?? "RESULT"}
            </span>
            <SparkleSvg
              color={theme.gold}
              size={72}
              rotationDeg={t * 36}
              scale={0.92 + Math.sin(t * 6) * 0.12}
            />
          </div>
        </div>

        {/* Animated SVG Race Stage: Sprinting runners -> Golden Trophy on Pedestal */}
        <div style={{ marginTop: 95, width: 960, height: 520, position: "relative" }}>
          <svg width={960} height={520} viewBox="0 0 960 520">
            <defs>
              <linearGradient id="trackGrad" x1="0" y1="0" x2="1" y2="0">
                <stop offset="0%" stopColor={accent.color} stopOpacity="0.15" />
                <stop offset="60%" stopColor={accent.color} stopOpacity="0.85" />
                <stop offset="100%" stopColor={theme.gold} stopOpacity="1" />
              </linearGradient>
              <radialGradient id="trophyHalo" cx="50%" cy="50%" r="50%">
                <stop offset="0%" stopColor={theme.gold} stopOpacity="0.6" />
                <stop offset="100%" stopColor={theme.gold} stopOpacity="0" />
              </radialGradient>
            </defs>

            {/* Speed streaks behind runners */}
            {[0, 1, 2].map((i) => (
              <line
                key={i}
                x1={runner1X - 135 - i * 34}
                y1={285 + i * 24}
                x2={runner1X - 45 - i * 18}
                y2={285 + i * 24}
                stroke={accent.color}
                strokeWidth={5 - i}
                strokeLinecap="round"
                strokeOpacity={0.55 - i * 0.14}
              />
            ))}

            {/* Glowing track surface */}
            <rect
              x={36}
              y={390}
              width={888}
              height={12}
              rx={6}
              fill="url(#trackGrad)"
            />
            <line
              x1={56}
              y1={422}
              x2={700}
              y2={422}
              stroke="rgba(255,255,255,0.22)"
              strokeWidth={4}
              strokeDasharray="24 20"
            />

            {/* Two animated sprinting stick figures */}
            <StickRunnerSvg
              x={runner2X}
              y={338}
              phase={t * 14 + 1.8}
              color="rgba(255, 255, 255, 0.72)"
              scale={0.95}
            />
            <StickRunnerSvg
              x={runner1X}
              y={336}
              phase={t * 16}
              color={accent.color}
              scale={1.18}
            />

            {/* Glowing Golden Trophy on Pedestal */}
            <g transform={`translate(790, 290) scale(${trophyPulse})`}>
              <circle cx={0} cy={-36} r={120} fill="url(#trophyHalo)" />
              {/* Pedestal */}
              <rect
                x={-64}
                y={58}
                width={128}
                height={42}
                rx={10}
                fill={theme.pillBg}
                stroke={theme.gold}
                strokeWidth={3}
              />
              <rect
                x={-48}
                y={40}
                width={96}
                height={20}
                rx={6}
                fill={theme.gold}
                opacity={0.9}
              />
              {/* Trophy Cup */}
              <path
                d="M-38 -74 H38 V-32 C38 -4 20 14 0 14 C-20 14 -38 -4 -38 -32 Z"
                fill={theme.gold}
                stroke="#fef08a"
                strokeWidth={4}
              />
              {/* Trophy Handles */}
              <path
                d="M-38 -64 C-66 -64 -68 -24 -36 -20"
                fill="none"
                stroke="#fde047"
                strokeWidth={7}
                strokeLinecap="round"
              />
              <path
                d="M38 -64 C66 -64 68 -24 36 -20"
                fill="none"
                stroke="#fde047"
                strokeWidth={7}
                strokeLinecap="round"
              />
              {/* Trophy Stem */}
              <rect x={-10} y={14} width={20} height={26} fill="#fde047" />
              {/* Star on cup */}
              <polygon
                points="0,-54 6,-38 22,-38 9,-28 14,-12 0,-22 -14,-12 -9,-28 -22,-38 -6,-38"
                fill="#ffffff"
                opacity={0.92}
              />
            </g>
          </svg>

          {/* Coral × SKIP PROSES badge */}
          <div
            style={{
              position: "absolute",
              top: 28,
              left: 34,
              display: "inline-flex",
              alignItems: "center",
              gap: 12,
              padding: "16px 30px",
              borderRadius: 999,
              backgroundColor: "rgba(239, 68, 68, 0.2)",
              border: `3px solid ${theme.danger}`,
              boxShadow: `0 0 28px ${theme.dangerGlow}`,
              transform: `scale(${interpolate(skipSpring, [0, 1], [0.65, 1])}) rotate(-4deg)`,
              opacity: Math.min(1, skipSpring * 1.4),
            }}
          >
            <span
              style={{
                fontSize: 32,
                fontWeight: 900,
                color: theme.danger,
                lineHeight: 1,
              }}
            >
              ×
            </span>
            <span
              style={{
                fontSize: 28,
                fontWeight: 900,
                letterSpacing: "0.08em",
                textTransform: "uppercase",
                color: "#ffffff",
              }}
            >
              {skipLabel}
            </span>
          </div>
        </div>

        {/* Bottom takeaway pill */}
        {beat.bottomPill ? (
          <div style={{ position: "absolute", bottom: 210 }}>
            <BottomTakeawayPill
              text={beat.bottomPill}
              accentColor={accent.color}
              accentGlow={accent.glow}
              pillBg={theme.pillBg}
              translateY={interpolate(bottomSpring, [0, 1], [54, 0])}
              opacity={Math.min(1, bottomSpring * 1.4)}
            />
          </div>
        ) : null}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/* -------------------------------------------------------------------------- */
/* Scene 5: fullscreen_clock_cards                                            */
/* -------------------------------------------------------------------------- */
const FullscreenClockCardsScene: React.FC<{
  beat: KineticBeat;
  theme: KineticThemePalette;
  frame: number;
  fps: number;
  durationInFrames: number;
}> = ({ beat, theme, frame, fps, durationInFrames }) => {
  const accent = resolveKineticAccent(theme, beat.accentVariant);
  const trans = computeTransitionStyle(frame, fps, durationInFrames, beat.transitionIn);
  const t = frame / Math.max(1, fps);
  const clockSpring = computeSmoothBounce(frame, fps, 2);
  const bottomSpring = computeSmoothBounce(frame, fps, 14);

  const cards: KineticSubBeat[] =
    beat.subBeats && beat.subBeats.length > 0
      ? beat.subBeats.slice(0, 2)
      : [
          { atSec: beat.startSec + 0.35, label: "Fast Execution", icon: "zap" },
          { atSec: beat.startSec + 0.85, label: "Compound Value", icon: "trophy" },
        ];

  const minuteDeg = (t * 420) % 360;
  const hourDeg = (t * 60) % 360;

  return (
    <AbsoluteFill style={{ opacity: trans.opacity, fontFamily: KINETIC_FONT_FAMILY }}>
      <GradientBokehBackdrop theme={theme} frame={frame} fps={fps} />

      <AbsoluteFill
        style={{
          transform: trans.transform,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          paddingTop: 150,
          paddingLeft: 64,
          paddingRight: 64,
        }}
      >
        {beat.topBadge ? (
          <TopBadgePill
            text={beat.topBadge}
            accentColor={accent.color}
            accentGlow={accent.glow}
            pillBg={theme.pillBg}
          />
        ) : null}

        {/* Header */}
        <div
          style={{
            marginTop: 42,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 10,
          }}
        >
          {beat.subHeadline ? (
            <div
              style={{
                fontSize: 38,
                fontWeight: 700,
                color: theme.textMuted,
                textAlign: "center",
              }}
            >
              {beat.subHeadline}
            </div>
          ) : null}
          <div
            style={{
              fontSize: 98,
              fontWeight: 900,
              letterSpacing: "-0.03em",
              textTransform: "uppercase",
              color: "#ffffff",
              textAlign: "center",
              textShadow: `0 0 36px ${accent.glow}`,
            }}
          >
            {beat.heroWord ?? "WAKTU"}
          </div>
        </div>

        {/* Mint-glow circular analog clock SVG with fast-spinning hand */}
        <div
          style={{
            marginTop: 56,
            transform: `scale(${interpolate(clockSpring, [0, 1], [0.72, 1])})`,
          }}
        >
          <svg
            width={340}
            height={340}
            viewBox="0 0 340 340"
            style={{ filter: `drop-shadow(0 0 34px ${accent.glow})` }}
          >
            <circle
              cx={170}
              cy={170}
              r={146}
              fill={theme.cardBg}
              stroke={accent.color}
              strokeWidth={8}
            />
            <circle
              cx={170}
              cy={170}
              r={126}
              fill="none"
              stroke="rgba(255,255,255,0.14)"
              strokeWidth={2}
              strokeDasharray="6 10"
            />
            {/* 12 hour tick marks */}
            {Array.from({ length: 12 }).map((_, idx) => {
              const angle = (idx * 30 * Math.PI) / 180;
              const isMajor = idx % 3 === 0;
              const r1 = isMajor ? 104 : 114;
              const r2 = 128;
              return (
                <line
                  key={idx}
                  x1={170 + Math.sin(angle) * r1}
                  y1={170 - Math.cos(angle) * r1}
                  x2={170 + Math.sin(angle) * r2}
                  y2={170 - Math.cos(angle) * r2}
                  stroke={isMajor ? accent.color : "rgba(255,255,255,0.5)"}
                  strokeWidth={isMajor ? 6 : 3}
                  strokeLinecap="round"
                />
              );
            })}
            {/* Hour hand */}
            <line
              x1={170}
              y1={170}
              x2={170}
              y2={106}
              stroke="#ffffff"
              strokeWidth={10}
              strokeLinecap="round"
              transform={`rotate(${hourDeg} 170 170)`}
            />
            {/* Fast-spinning minute hand */}
            <line
              x1={170}
              y1={170}
              x2={170}
              y2={64}
              stroke={accent.color}
              strokeWidth={7}
              strokeLinecap="round"
              transform={`rotate(${minuteDeg} 170 170)`}
            />
            <circle cx={170} cy={170} r={12} fill={accent.color} />
            <circle cx={170} cy={170} r={5} fill={theme.bgDark} />
          </svg>
        </div>

        {/* 2 morphing sub-cards popping in at subBeats timestamps */}
        <div
          style={{
            marginTop: 64,
            width: "100%",
            display: "flex",
            flexDirection: "column",
            gap: 28,
          }}
        >
          {cards.map((card, idx) => {
            const triggerFrame = Math.max(
              0,
              Math.round((card.atSec - beat.startSec) * fps)
            );
            const cardSpring = spring({
              frame: Math.max(0, frame - triggerFrame),
              fps,
              config: SMOOTH_BOUNCE_SPRING,
            });
            const isVisible = frame >= triggerFrame;
            const cardColor = card.danger ? theme.danger : accent.color;
            const cardGlow = card.danger ? theme.dangerGlow : accent.glow;

            return (
              <div
                key={`${card.label}-${idx}`}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 28,
                  padding: "30px 36px",
                  borderRadius: 32,
                  backgroundColor: theme.cardBg,
                  border: `2.5px solid ${cardColor}`,
                  boxShadow: `0 18px 44px rgba(0, 0, 0, 0.5), 0 0 28px ${cardGlow}`,
                  opacity: isVisible ? Math.min(1, cardSpring * 1.4) : 0,
                  transform: `translateY(${interpolate(cardSpring, [0, 1], [60, 0])}px) scale(${interpolate(cardSpring, [0, 1], [0.88, 1])})`,
                }}
              >
                <div
                  style={{
                    width: 94,
                    height: 94,
                    borderRadius: 24,
                    backgroundColor: "rgba(255, 255, 255, 0.06)",
                    border: `2px solid ${cardColor}`,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    flexShrink: 0,
                    boxShadow: `0 0 22px ${cardGlow}`,
                  }}
                >
                  <KineticVectorIcon name={card.icon} color={cardColor} size={50} />
                </div>
                <div
                  style={{
                    fontSize: 44,
                    fontWeight: 800,
                    color: "#ffffff",
                    lineHeight: 1.15,
                    letterSpacing: "-0.01em",
                  }}
                >
                  {card.label}
                </div>
              </div>
            );
          })}
        </div>

        {/* Bottom takeaway pill */}
        {beat.bottomPill ? (
          <div style={{ position: "absolute", bottom: 185 }}>
            <BottomTakeawayPill
              text={beat.bottomPill}
              accentColor={accent.color}
              accentGlow={accent.glow}
              pillBg={theme.pillBg}
              translateY={interpolate(bottomSpring, [0, 1], [48, 0])}
              opacity={Math.min(1, bottomSpring * 1.4)}
            />
          </div>
        ) : null}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/* -------------------------------------------------------------------------- */
/* Scene 6: fullscreen_curve_slam                                             */
/* -------------------------------------------------------------------------- */
const FullscreenCurveSlamScene: React.FC<{
  beat: KineticBeat;
  theme: KineticThemePalette;
  frame: number;
  fps: number;
  durationInFrames: number;
}> = ({ beat, theme, frame, fps, durationInFrames }) => {
  const accent = resolveKineticAccent(theme, beat.accentVariant);
  const trans = computeTransitionStyle(frame, fps, durationInFrames, beat.transitionIn);
  const t = frame / Math.max(1, fps);

  const dangerSub = beat.subBeats?.find((s) => s.danger || s.slamWord);
  const slamTriggerFrame = dangerSub
    ? Math.max(8, Math.round((dangerSub.atSec - beat.startSec) * fps))
    : Math.max(10, Math.floor(durationInFrames * 0.56));
  const slamWord = dangerSub?.slamWord ?? beat.heroWord ?? "NYERAH";

  const curveProgress = interpolate(
    frame,
    [0, Math.max(12, Math.floor(durationInFrames * 0.72))],
    [0, 1],
    {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
      easing: Easing.out(Easing.cubic),
    }
  );
  const counterVal = Math.round(curveProgress * 100);
  const pathLen = 1040;
  const dashOffset = pathLen * (1 - curveProgress);

  const isSlamActive = frame >= slamTriggerFrame;
  const slamElapsed = Math.max(0, frame - slamTriggerFrame);
  const slamSpring = isSlamActive
    ? spring({ frame: slamElapsed, fps, config: SLAM_SPRING })
    : 0;

  // Micro screen-shake decaying over ~18 frames after slam
  const shakeDecay = isSlamActive
    ? Math.max(0, 1 - slamElapsed / Math.max(1, Math.round(fps * 0.3)))
    : 0;
  const shakeX = Math.sin(slamElapsed * 2.9) * 14 * shakeDecay;
  const shakeY = Math.cos(slamElapsed * 3.7) * 10 * shakeDecay;

  const milestones = [
    { x: 130, y: 465, label: "01" },
    { x: 350, y: 420, label: "02" },
    { x: 580, y: 315, label: "03", danger: true },
    { x: 830, y: 120, label: "04" },
  ];

  const flameFlicker = 1 + Math.sin(t * 24) * 0.08;

  return (
    <AbsoluteFill style={{ opacity: trans.opacity, fontFamily: KINETIC_FONT_FAMILY }}>
      <GradientBokehBackdrop theme={theme} frame={frame} fps={fps} />

      <AbsoluteFill
        style={{
          transform: `${trans.transform} translate(${shakeX}px, ${shakeY}px)`,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          paddingTop: 150,
          paddingLeft: 56,
          paddingRight: 56,
        }}
      >
        {beat.topBadge ? (
          <TopBadgePill
            text={beat.topBadge}
            accentColor={accent.color}
            accentGlow={accent.glow}
            pillBg={theme.pillBg}
          />
        ) : null}

        {/* Rolling milestone counter */}
        <div
          style={{
            marginTop: 46,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 8,
          }}
        >
          <div
            style={{
              fontSize: 32,
              fontWeight: 700,
              letterSpacing: "0.14em",
              textTransform: "uppercase",
              color: theme.textMuted,
            }}
          >
            {beat.subHeadline ?? "PROGRES PERTUMBUHAN"}
          </div>
          <div
            style={{
              fontSize: 124,
              fontWeight: 900,
              lineHeight: 1,
              fontVariantNumeric: "tabular-nums",
              color: accent.color,
              textShadow: `0 0 36px ${accent.glow}`,
            }}
          >
            {counterVal}%
          </div>
        </div>

        {/* Animated SVG Growth Curve + Milestone Dots + Danger Flame Candle */}
        <div style={{ marginTop: 42, width: 940, height: 560, position: "relative" }}>
          <svg width={940} height={560} viewBox="0 0 940 560">
            <defs>
              <linearGradient id="curveStroke" x1="0" y1="1" x2="1" y2="0">
                <stop offset="0%" stopColor={accent.color} />
                <stop offset="70%" stopColor={accent.color} />
                <stop offset="100%" stopColor={theme.gold} />
              </linearGradient>
              <linearGradient id="flameOuter" x1="0" y1="1" x2="0" y2="0">
                <stop offset="0%" stopColor="#ef4444" />
                <stop offset="55%" stopColor="#f97316" />
                <stop offset="100%" stopColor="#fde047" />
              </linearGradient>
            </defs>

            {/* Subtle horizontal gridlines */}
            {[140, 260, 380, 490].map((yPos) => (
              <line
                key={yPos}
                x1={60}
                y1={yPos}
                x2={890}
                y2={yPos}
                stroke="rgba(255,255,255,0.12)"
                strokeWidth={2}
                strokeDasharray="8 12"
              />
            ))}

            {/* Exponential Growth Curve */}
            <path
              d="M 100 475 C 240 468 380 432 540 335 C 680 250 765 185 845 105"
              fill="none"
              stroke="url(#curveStroke)"
              strokeWidth={12}
              strokeLinecap="round"
              strokeDasharray={pathLen}
              strokeDashoffset={dashOffset}
              style={{ filter: `drop-shadow(0 0 18px ${accent.glow})` }}
            />

            {/* Milestone dots */}
            {milestones.map((pt, idx) => {
              const threshold = (idx + 1) * 0.22;
              const reached = curveProgress >= threshold;
              return (
                <g key={pt.label} opacity={reached ? 1 : 0.2}>
                  <circle
                    cx={pt.x}
                    cy={pt.y}
                    r={pt.danger ? 20 : 14}
                    fill={pt.danger ? theme.danger : accent.color}
                    stroke="#ffffff"
                    strokeWidth={4}
                  />
                  <text
                    x={pt.x}
                    y={pt.y + 48}
                    textAnchor="middle"
                    fill={theme.textMuted}
                    fontSize={24}
                    fontWeight={800}
                    fontFamily={KINETIC_FONT_FAMILY}
                  >
                    {pt.label}
                  </text>
                </g>
              );
            })}

            {/* Glowing animated flame candle SVG on danger milestone (580, 315) */}
            <g
              transform={`translate(580, 275) scale(${flameFlicker})`}
              opacity={curveProgress >= 0.5 ? 1 : 0}
            >
              {/* Candle wick & body */}
              <rect
                x={-10}
                y={-8}
                width={20}
                height={34}
                rx={5}
                fill="#fef2f2"
                stroke={theme.danger}
                strokeWidth={2.5}
              />
              {/* Outer flame */}
              <path
                d="M0 -76 C22 -48 26 -24 0 -10 C-26 -24 -22 -48 0 -76 Z"
                fill="url(#flameOuter)"
                style={{ filter: `drop-shadow(0 0 22px ${theme.dangerGlow})` }}
              />
              {/* Inner bright core */}
              <path
                d="M0 -50 C10 -34 10 -20 0 -14 C-10 -20 -10 -34 0 -50 Z"
                fill="#fef9c3"
              />
            </g>
          </svg>

          {/* Giant red impact slam (NYERAH / slamWord) */}
          {isSlamActive ? (
            <div
              style={{
                position: "absolute",
                inset: 0,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                pointerEvents: "none",
              }}
            >
              <div
                style={{
                  padding: "24px 54px",
                  borderRadius: 28,
                  backgroundColor: "rgba(24, 6, 10, 0.88)",
                  border: `5px solid ${theme.danger}`,
                  boxShadow: `0 0 64px ${theme.dangerGlow}, 0 22px 54px rgba(0, 0, 0, 0.72)`,
                  transform: `scale(${interpolate(slamSpring, [0, 1], [2.25, 1])}) rotate(-6deg)`,
                  opacity: Math.min(1, slamSpring * 1.6),
                }}
              >
                <span
                  style={{
                    fontSize: 138,
                    fontWeight: 900,
                    letterSpacing: "0.02em",
                    textTransform: "uppercase",
                    color: theme.danger,
                    textShadow: `0 0 36px ${theme.dangerGlow}`,
                  }}
                >
                  {slamWord}
                </span>
              </div>
            </div>
          ) : null}
        </div>

        {beat.bottomPill ? (
          <div style={{ position: "absolute", bottom: 205 }}>
            <BottomTakeawayPill
              text={beat.bottomPill}
              accentColor={isSlamActive ? theme.danger : accent.color}
              accentGlow={isSlamActive ? theme.dangerGlow : accent.glow}
              pillBg={theme.pillBg}
            />
          </div>
        ) : null}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/* -------------------------------------------------------------------------- */
/* Scene 7: fullscreen_staircase                                              */
/* -------------------------------------------------------------------------- */
const FullscreenStaircaseScene: React.FC<{
  beat: KineticBeat;
  theme: KineticThemePalette;
  frame: number;
  fps: number;
  durationInFrames: number;
}> = ({ beat, theme, frame, fps, durationInFrames }) => {
  const accent = resolveKineticAccent(theme, beat.accentVariant);
  const trans = computeTransitionStyle(frame, fps, durationInFrames, beat.transitionIn);
  const t = frame / Math.max(1, fps);
  const bottomSpring = computeSmoothBounce(frame, fps, 16);

  const steps = [
    { label: "01", height: 120 },
    { label: "02", height: 205 },
    { label: "03", height: 295 },
    { label: "04", height: 390 },
    { label: "05", height: 495 },
  ];

  // Leaping runner arcing up the 5 steps
  const climbProgress = interpolate(
    frame,
    [6, Math.max(20, Math.floor(durationInFrames * 0.78))],
    [0, 4],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );
  const stepIdx = Math.min(3.999, climbProgress);
  const frac = stepIdx - Math.floor(stepIdx);
  const baseX = 148 + stepIdx * 168;
  const baseStepTopY = 580 - (120 + stepIdx * 93);
  const jumpArcY = Math.sin(frac * Math.PI) * 62;

  return (
    <AbsoluteFill style={{ opacity: trans.opacity, fontFamily: KINETIC_FONT_FAMILY }}>
      <GradientBokehBackdrop theme={theme} frame={frame} fps={fps} />

      <AbsoluteFill
        style={{
          transform: trans.transform,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          paddingTop: 150,
          paddingLeft: 56,
          paddingRight: 56,
        }}
      >
        {beat.topBadge ? (
          <TopBadgePill
            text={beat.topBadge}
            accentColor={accent.color}
            accentGlow={accent.glow}
            pillBg={theme.pillBg}
          />
        ) : null}

        {/* Header */}
        <div
          style={{
            marginTop: 42,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 10,
          }}
        >
          {beat.subHeadline ? (
            <div
              style={{
                fontSize: 38,
                fontWeight: 700,
                color: theme.textMuted,
                textAlign: "center",
              }}
            >
              {beat.subHeadline}
            </div>
          ) : null}
          <div
            style={{
              fontSize: 108,
              fontWeight: 900,
              letterSpacing: "-0.03em",
              textTransform: "uppercase",
              color: "#ffffff",
              textAlign: "center",
              textShadow: `0 0 38px ${accent.glow}`,
            }}
          >
            {beat.heroWord ?? "NAIK LEVEL"}
          </div>
        </div>

        {/* 5-step ascending 3D-shaded white/emerald staircase bars + leaping runner */}
        <div style={{ marginTop: 72, width: 960, height: 640 }}>
          <svg width={960} height={640} viewBox="0 0 960 640">
            <defs>
              <linearGradient id="stepFrontLight" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#ffffff" />
                <stop offset="100%" stopColor="#d1fae5" />
              </linearGradient>
              <linearGradient id="stepFrontAccent" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={accent.color} />
                <stop offset="100%" stopColor={theme.gradientMid} />
              </linearGradient>
            </defs>

            {/* Ground baseline */}
            <line
              x1={48}
              y1={586}
              x2={912}
              y2={586}
              stroke="rgba(255,255,255,0.28)"
              strokeWidth={4}
              strokeLinecap="round"
            />

            {steps.map((step, idx) => {
              const s = computeSmoothBounce(frame, fps, idx * 4);
              const barH = step.height * Math.max(0.01, s);
              const x = 82 + idx * 168;
              const y = 584 - barH;
              const w = 132;
              const depthX = 22;
              const depthY = 18;
              const isTop = idx === steps.length - 1;

              return (
                <g key={step.label} opacity={Math.min(1, s * 1.4)}>
                  {/* 3D Side shadow face */}
                  <polygon
                    points={`${x + w},${y} ${x + w + depthX},${y - depthY} ${x + w + depthX},${584 - depthY} ${x + w},584`}
                    fill={isTop ? "#15803d" : "rgba(6, 16, 32, 0.55)"}
                  />
                  {/* 3D Top bevel face */}
                  <polygon
                    points={`${x},${y} ${x + depthX},${y - depthY} ${x + w + depthX},${y - depthY} ${x + w},${y}`}
                    fill={isTop ? "#bbf7d0" : accent.color}
                  />
                  {/* Front face */}
                  <rect
                    x={x}
                    y={y}
                    width={w}
                    height={barH}
                    rx={6}
                    fill={isTop ? "url(#stepFrontAccent)" : "url(#stepFrontLight)"}
                    stroke="rgba(255,255,255,0.45)"
                    strokeWidth={2}
                  />
                  {/* Step number */}
                  <text
                    x={x + w / 2}
                    y={y + 44}
                    textAnchor="middle"
                    fill={isTop ? "#ffffff" : theme.bgDark}
                    fontSize={30}
                    fontWeight={900}
                    fontFamily={KINETIC_FONT_FAMILY}
                  >
                    {step.label}
                  </text>
                </g>
              );
            })}

            {/* Leaping green runner silhouette arcing up the steps */}
            <StickRunnerSvg
              x={baseX}
              y={baseStepTopY - 46 - jumpArcY}
              phase={t * 15}
              color={accent.color}
              scale={1.08}
            />
          </svg>
        </div>

        {/* Bottom takeaway bar */}
        {beat.bottomPill ? (
          <div style={{ position: "absolute", bottom: 195 }}>
            <BottomTakeawayPill
              text={beat.bottomPill}
              accentColor={accent.color}
              accentGlow={accent.glow}
              pillBg={theme.pillBg}
              translateY={interpolate(bottomSpring, [0, 1], [50, 0])}
              opacity={Math.min(1, bottomSpring * 1.4)}
            />
          </div>
        ) : null}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/* -------------------------------------------------------------------------- */
/* Scene 8: punchline_kinetic                                                 */
/* -------------------------------------------------------------------------- */
const PunchlineKineticScene: React.FC<{
  beat: KineticBeat;
  theme: KineticThemePalette;
  frame: number;
  fps: number;
  durationInFrames: number;
}> = ({ beat, theme, frame, fps, durationInFrames }) => {
  const accent = resolveKineticAccent(theme, beat.accentVariant);
  const exitOpacity = computeBeatExitOpacity(frame, durationInFrames);
  const subSpring = computeSmoothBounce(frame, fps, 0);
  const heroSpring = computeSmoothBounce(frame, fps, 4);
  const bottomSpring = computeSmoothBounce(frame, fps, 10);

  const rawHero = (beat.heroWord ?? "LEVEL UP").trim();
  const tokens = rawHero.split(/\s+/);
  const leadWords = tokens.length > 1 ? tokens.slice(0, -1).join(" ") : "";
  const highlightWord = tokens[tokens.length - 1] ?? rawHero;

  return (
    <AbsoluteFill
      style={{
        pointerEvents: "none",
        opacity: exitOpacity,
        fontFamily: KINETIC_FONT_FAMILY,
      }}
    >
      {/* Darkened talking-head radial backdrop */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background:
            "radial-gradient(ellipse at center, rgba(6,16,32,0.52) 0%, rgba(4,10,20,0.82) 100%)",
        }}
      />

      {beat.topBadge ? (
        <div
          style={{
            position: "absolute",
            top: 155,
            left: 0,
            right: 0,
            display: "flex",
            justifyContent: "center",
          }}
        >
          <TopBadgePill
            text={beat.topBadge}
            accentColor={accent.color}
            accentGlow={accent.glow}
            pillBg={theme.pillBg}
          />
        </div>
      ) : null}

      {/* Centered high-impact 2-line punchline */}
      <AbsoluteFill
        style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          gap: 32,
          paddingLeft: 56,
          paddingRight: 56,
        }}
      >
        {beat.subHeadline ? (
          <div
            style={{
              padding: "18px 38px",
              borderRadius: 999,
              backgroundColor: theme.pillBg,
              border: `2px solid rgba(255, 255, 255, 0.24)`,
              boxShadow: "0 14px 36px rgba(0, 0, 0, 0.55)",
              transform: `translateY(${interpolate(subSpring, [0, 1], [34, 0])}px) scale(${interpolate(subSpring, [0, 1], [0.85, 1])})`,
              opacity: Math.min(1, subSpring * 1.4),
            }}
          >
            <span
              style={{
                fontSize: 38,
                fontWeight: 800,
                letterSpacing: "0.04em",
                textTransform: "uppercase",
                color: "#ffffff",
              }}
            >
              {beat.subHeadline}
            </span>
          </div>
        ) : null}

        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "center",
            gap: 22,
            transform: `scale(${interpolate(heroSpring, [0, 1], [0.76, 1])})`,
            opacity: Math.min(1, heroSpring * 1.4),
          }}
        >
          {leadWords ? (
            <span
              style={{
                fontSize: 112,
                fontWeight: 900,
                lineHeight: 1.04,
                letterSpacing: "-0.03em",
                textTransform: "uppercase",
                color: "#ffffff",
                textShadow: "0 10px 34px rgba(0, 0, 0, 0.85)",
              }}
            >
              {leadWords}
            </span>
          ) : null}
          <span
            style={{
              display: "inline-block",
              padding: "12px 34px",
              borderRadius: 28,
              backgroundColor: accent.color,
              color: theme.bgDark,
              fontSize: 112,
              fontWeight: 900,
              lineHeight: 1.04,
              letterSpacing: "-0.03em",
              textTransform: "uppercase",
              boxShadow: `0 0 46px ${accent.glow}, 0 14px 36px rgba(0, 0, 0, 0.55)`,
            }}
          >
            {highlightWord}
          </span>
        </div>
      </AbsoluteFill>

      {beat.bottomPill ? (
        <div
          style={{
            position: "absolute",
            bottom: 220,
            left: 56,
            right: 56,
            display: "flex",
            justifyContent: "center",
          }}
        >
          <BottomTakeawayPill
            text={beat.bottomPill}
            accentColor={accent.color}
            accentGlow={accent.glow}
            pillBg={theme.pillBg}
            translateY={interpolate(bottomSpring, [0, 1], [48, 0])}
            opacity={Math.min(1, bottomSpring * 1.4)}
          />
        </div>
      ) : null}
    </AbsoluteFill>
  );
};

/* -------------------------------------------------------------------------- */
/* Main Dispatcher                                                            */
/* -------------------------------------------------------------------------- */
export const KineticSceneRenderer: React.FC<KineticSceneRendererProps> = ({
  beat,
  theme,
  durationInFrames,
  faceBox,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  switch (beat.mode) {
    case "semantic_pill":
      return (
        <SemanticPillScene
          beat={beat}
          theme={theme}
          frame={frame}
          fps={fps}
          durationInFrames={durationInFrames}
        />
      );
    case "behind_subject":
      return (
        <BehindSubjectScene
          beat={beat}
          theme={theme}
          frame={frame}
          fps={fps}
          durationInFrames={durationInFrames}
        />
      );
    case "ar_reticle":
      return (
        <ArReticleScene
          beat={beat}
          theme={theme}
          frame={frame}
          fps={fps}
          durationInFrames={durationInFrames}
          faceBox={faceBox}
        />
      );
    case "fullscreen_race":
      return (
        <FullscreenRaceScene
          beat={beat}
          theme={theme}
          frame={frame}
          fps={fps}
          durationInFrames={durationInFrames}
        />
      );
    case "fullscreen_clock_cards":
      return (
        <FullscreenClockCardsScene
          beat={beat}
          theme={theme}
          frame={frame}
          fps={fps}
          durationInFrames={durationInFrames}
        />
      );
    case "fullscreen_curve_slam":
      return (
        <FullscreenCurveSlamScene
          beat={beat}
          theme={theme}
          frame={frame}
          fps={fps}
          durationInFrames={durationInFrames}
        />
      );
    case "fullscreen_staircase":
      return (
        <FullscreenStaircaseScene
          beat={beat}
          theme={theme}
          frame={frame}
          fps={fps}
          durationInFrames={durationInFrames}
        />
      );
    case "punchline_kinetic":
      return (
        <PunchlineKineticScene
          beat={beat}
          theme={theme}
          frame={frame}
          fps={fps}
          durationInFrames={durationInFrames}
        />
      );
    default: {
      const _exhaustive: never = beat.mode;
      return _exhaustive;
    }
  }
};
