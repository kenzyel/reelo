import { Easing, interpolate, spring } from "remotion";
import type { KineticBeat, KineticThemeId } from "../../types";

export interface KineticThemePalette {
  id: KineticThemeId;
  bgDark: string;
  gradientTop: string;
  gradientMid: string;
  gradientBottom: string;
  primary: string;
  primaryGlow: string;
  gold: string;
  goldGlow: string;
  danger: string;
  dangerGlow: string;
  text: string;
  textMuted: string;
  pillBg: string;
  pillBorder: string;
  cardBg: string;
  bokehColor: string;
}

export const KINETIC_THEMES: Record<KineticThemeId, KineticThemePalette> = {
  green_smooth_bounce: {
    id: "green_smooth_bounce",
    bgDark: "#061020",
    gradientTop: "#1a280d",
    gradientMid: "#2d4116",
    gradientBottom: "#4d6e2a",
    primary: "#58ee8a",
    primaryGlow: "rgba(88, 238, 138, 0.45)",
    gold: "#d59522",
    goldGlow: "rgba(213, 149, 34, 0.45)",
    danger: "#ef4444",
    dangerGlow: "rgba(239, 68, 68, 0.5)",
    text: "#ffffff",
    textMuted: "rgba(255, 255, 255, 0.8)",
    pillBg: "rgba(6, 16, 32, 0.84)",
    pillBorder: "rgba(88, 238, 138, 0.4)",
    cardBg: "rgba(6, 16, 32, 0.8)",
    bokehColor: "rgba(134, 239, 172, 0.16)",
  },
  obsidian_violet: {
    id: "obsidian_violet",
    bgDark: "#090714",
    gradientTop: "#140d2b",
    gradientMid: "#24164d",
    gradientBottom: "#402380",
    primary: "#a78bfa",
    primaryGlow: "rgba(167, 139, 250, 0.48)",
    gold: "#fbbf24",
    goldGlow: "rgba(251, 191, 36, 0.45)",
    danger: "#f43f5e",
    dangerGlow: "rgba(244, 63, 94, 0.5)",
    text: "#ffffff",
    textMuted: "rgba(241, 245, 249, 0.8)",
    pillBg: "rgba(9, 7, 20, 0.86)",
    pillBorder: "rgba(167, 139, 250, 0.42)",
    cardBg: "rgba(15, 11, 34, 0.82)",
    bokehColor: "rgba(196, 181, 253, 0.16)",
  },
  amber_cinema: {
    id: "amber_cinema",
    bgDark: "#120c06",
    gradientTop: "#241608",
    gradientMid: "#43280d",
    gradientBottom: "#6f4112",
    primary: "#fbbf24",
    primaryGlow: "rgba(251, 191, 36, 0.48)",
    gold: "#f59e0b",
    goldGlow: "rgba(245, 158, 11, 0.48)",
    danger: "#ef4444",
    dangerGlow: "rgba(239, 68, 68, 0.5)",
    text: "#ffffff",
    textMuted: "rgba(254, 243, 199, 0.82)",
    pillBg: "rgba(18, 12, 6, 0.86)",
    pillBorder: "rgba(251, 191, 36, 0.44)",
    cardBg: "rgba(24, 15, 7, 0.82)",
    bokehColor: "rgba(253, 224, 71, 0.14)",
  },
};

export const SMOOTH_BOUNCE_SPRING = {
  damping: 12,
  stiffness: 190,
  mass: 0.85,
} as const;

export const SLAM_SPRING = {
  damping: 10,
  stiffness: 260,
  mass: 0.72,
} as const;

export const KINETIC_FONT_FAMILY =
  '"Inter", "Plus Jakarta Sans", "Montserrat", "Segoe UI", system-ui, sans-serif';

export function getKineticTheme(
  themeId?: KineticThemeId | string
): KineticThemePalette {
  if (themeId && themeId in KINETIC_THEMES) {
    return KINETIC_THEMES[themeId as KineticThemeId];
  }
  return KINETIC_THEMES.green_smooth_bounce;
}

export function resolveKineticAccent(
  theme: KineticThemePalette,
  variant?: KineticBeat["accentVariant"]
): { color: string; glow: string } {
  switch (variant) {
    case "gold":
      return { color: theme.gold, glow: theme.goldGlow };
    case "danger":
      return { color: theme.danger, glow: theme.dangerGlow };
    case "primary":
    default:
      return { color: theme.primary, glow: theme.primaryGlow };
  }
}

export function computeSmoothBounce(
  frame: number,
  fps: number,
  delayFrames = 0
): number {
  return spring({
    frame: Math.max(0, frame - delayFrames),
    fps,
    config: SMOOTH_BOUNCE_SPRING,
  });
}

export function computeBeatExitOpacity(
  frame: number,
  durationInFrames: number
): number {
  const exitFrames = Math.min(12, Math.floor(durationInFrames * 0.18));
  if (exitFrames <= 0 || durationInFrames <= 1) {
    return 1;
  }
  const exitStart = Math.max(0, durationInFrames - exitFrames);
  if (frame <= exitStart) {
    return 1;
  }
  return interpolate(frame, [exitStart, durationInFrames], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.out(Easing.cubic),
  });
}

export function computeTransitionStyle(
  frame: number,
  fps: number,
  durationInFrames: number,
  transitionIn: KineticBeat["transitionIn"] = "bounce_pop"
): { opacity: number; transform: string } {
  const exitOpacity = computeBeatExitOpacity(frame, durationInFrames);
  const exitLift = (1 - exitOpacity) * -18;

  if (transitionIn === "cut") {
    return {
      opacity: exitOpacity,
      transform: `translateY(${exitLift}px)`,
    };
  }

  const enter = computeSmoothBounce(frame, fps, 0);

  switch (transitionIn) {
    case "whip_zoom": {
      const scale = interpolate(enter, [0, 1], [1.22, 1]);
      return {
        opacity: Math.min(1, enter * 1.4) * exitOpacity,
        transform: `scale(${scale}) translateY(${exitLift}px)`,
      };
    }
    case "slide_up": {
      const y = interpolate(enter, [0, 1], [110, 0]) + exitLift;
      return {
        opacity: Math.min(1, enter * 1.35) * exitOpacity,
        transform: `translateY(${y}px)`,
      };
    }
    case "slide_left": {
      const x = interpolate(enter, [0, 1], [160, 0]);
      return {
        opacity: Math.min(1, enter * 1.35) * exitOpacity,
        transform: `translateX(${x}px) translateY(${exitLift}px)`,
      };
    }
    case "bounce_pop":
    default: {
      const scale = interpolate(enter, [0, 1], [0.84, 1]);
      const y = interpolate(enter, [0, 1], [32, 0]) + exitLift;
      return {
        opacity: Math.min(1, enter * 1.35) * exitOpacity,
        transform: `translateY(${y}px) scale(${scale})`,
      };
    }
  }
}
