import { describe, expect, it } from "vitest";
import {
  computeBeatExitOpacity,
  getKineticTheme,
  KINETIC_THEMES,
  resolveKineticAccent,
} from "../src/components/kinetic/themes";
import {
  buildTimelineMap,
  DEFAULT_FACE_BOX,
  interpolateFaceBox,
  resolveOverlayFrameWindow,
} from "../src/compositions/ReeloClip";
import type {
  FaceBoxKeyframe,
  KineticBeat,
  KineticBeatMode,
} from "../src/types";

describe("Kinetic Themes Palette Lookup & Fallback", () => {
  it("exposes all 3 themes with exact green_smooth_bounce visual tokens", () => {
    expect(Object.keys(KINETIC_THEMES).sort()).toEqual([
      "amber_cinema",
      "green_smooth_bounce",
      "obsidian_violet",
    ]);

    const green = getKineticTheme("green_smooth_bounce");
    expect(green.bgDark).toBe("#061020");
    expect(green.gradientTop).toBe("#1a280d");
    expect(green.gradientMid).toBe("#2d4116");
    expect(green.gradientBottom).toBe("#4d6e2a");
    expect(green.primary).toBe("#58ee8a");
    expect(green.primaryGlow).toBe("rgba(88, 238, 138, 0.45)");
    expect(green.gold).toBe("#d59522");
    expect(green.danger).toBe("#ef4444");
    expect(green.text).toBe("#ffffff");
    expect(green.pillBg).toBe("rgba(6, 16, 32, 0.84)");

    expect(getKineticTheme("obsidian_violet").id).toBe("obsidian_violet");
    expect(getKineticTheme("amber_cinema").id).toBe("amber_cinema");
  });

  it("falls back cleanly to green_smooth_bounce for unknown or undefined theme IDs", () => {
    expect(getKineticTheme(undefined).id).toBe("green_smooth_bounce");
    expect(getKineticTheme("nonexistent_theme").id).toBe("green_smooth_bounce");
    expect(getKineticTheme("").id).toBe("green_smooth_bounce");
  });

  it("resolves accent variants and smooth exit opacity in the tail frames", () => {
    const theme = getKineticTheme("green_smooth_bounce");
    expect(resolveKineticAccent(theme, "primary").color).toBe(theme.primary);
    expect(resolveKineticAccent(theme, "gold").color).toBe(theme.gold);
    expect(resolveKineticAccent(theme, "danger").color).toBe(theme.danger);

    // For a 120-frame beat (2s @ 60fps), exitFrames = min(12, floor(120 * 0.18)) = 12
    expect(computeBeatExitOpacity(0, 120)).toBe(1);
    expect(computeBeatExitOpacity(108, 120)).toBe(1);
    const midExit = computeBeatExitOpacity(114, 120);
    expect(midExit).toBeGreaterThan(0);
    expect(midExit).toBeLessThan(1);
    expect(computeBeatExitOpacity(120, 120)).toBe(0);
  });
});

describe("interpolateFaceBox", () => {
  it("returns centered upper portrait default when faceBoxes is undefined or empty", () => {
    expect(interpolateFaceBox(1.5, undefined)).toEqual(DEFAULT_FACE_BOX);
    expect(interpolateFaceBox(1.5, [])).toEqual({
      x: 0.3,
      y: 0.18,
      w: 0.4,
      h: 0.28,
    });
  });

  it("linearly interpolates midpoint between two face boxes and clamps out-of-range coordinates", () => {
    const keyframes: FaceBoxKeyframe[] = [
      { timeSec: 4, x: 0.6, y: 0.3, w: 0.5, h: 0.4 },
      { timeSec: 2, x: 0.2, y: 0.1, w: 0.3, h: 0.2 },
    ];

    // Before first keyframe
    expect(interpolateFaceBox(0.5, keyframes)).toEqual({
      x: 0.2,
      y: 0.1,
      w: 0.3,
      h: 0.2,
    });

    // Exact midpoint at t = 3
    const mid = interpolateFaceBox(3, keyframes);
    expect(mid.x).toBeCloseTo(0.4, 6);
    expect(mid.y).toBeCloseTo(0.2, 6);
    expect(mid.w).toBeCloseTo(0.4, 6);
    expect(mid.h).toBeCloseTo(0.3, 6);

    // After last keyframe
    expect(interpolateFaceBox(6, keyframes)).toEqual({
      x: 0.6,
      y: 0.3,
      w: 0.5,
      h: 0.4,
    });

    // Clamping to [0, 1]
    const clamped = interpolateFaceBox(1, [
      { timeSec: 1, x: -0.25, y: 1.4, w: 1.2, h: -0.1 },
    ]);
    expect(clamped).toEqual({ x: 0, y: 1, w: 1, h: 0 });
  });
});

describe("resolveOverlayFrameWindow with all 8 KineticBeatMode values", () => {
  it("maps every KineticBeatMode beat cleanly to 60fps frame windows", () => {
    const allModes: KineticBeatMode[] = [
      "semantic_pill",
      "behind_subject",
      "ar_reticle",
      "fullscreen_race",
      "fullscreen_clock_cards",
      "fullscreen_curve_slam",
      "fullscreen_staircase",
      "punchline_kinetic",
    ];

    const timeline = buildTimelineMap([{ startSec: 0, endSec: 24 }], 60);

    allModes.forEach((mode, idx) => {
      const startSec = idx * 2.5;
      const endSec = startSec + 2.5;
      const beat: KineticBeat = {
        id: `beat-${idx}-${mode}`,
        startSec,
        endSec,
        mode,
        topBadge: "STEP",
        heroWord: mode.toUpperCase(),
        subHeadline: "KINETIC",
        bottomPill: "SMOOTH BOUNCE",
        transitionIn: idx % 2 === 0 ? "whip_zoom" : "bounce_pop",
      };

      const window = resolveOverlayFrameWindow(beat, timeline, 60);
      expect(window).toEqual({
        fromFrame: Math.round(startSec * 60),
        durationInFrames: 150,
      });
    });
  });
});
