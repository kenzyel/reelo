"use client";

import type { KineticBeat, KineticThemeId } from "@/lib/api";

interface KineticPreviewOverlayProps {
  beat: KineticBeat;
  theme: KineticThemeId;
  enableColorGrade: boolean;
}

const THEME_PALETTE: Record<
  KineticThemeId,
  {
    bgGradient: string;
    accent: string;
    accentSoft: string;
    glow: string;
    border: string;
  }
> = {
  green_smooth_bounce: {
    bgGradient: "linear-gradient(160deg, #062217 0%, #020A07 58%, #041810 100%)",
    accent: "#22FF88",
    accentSoft: "rgba(34,255,136,0.16)",
    glow: "0 0 18px rgba(34,255,136,0.55)",
    border: "rgba(34,255,136,0.45)",
  },
  obsidian_violet: {
    bgGradient: "linear-gradient(160deg, #170C2E 0%, #07050E 58%, #100822 100%)",
    accent: "#A78BFA",
    accentSoft: "rgba(167,139,250,0.18)",
    glow: "0 0 18px rgba(167,139,250,0.55)",
    border: "rgba(167,139,250,0.45)",
  },
  amber_cinema: {
    bgGradient: "linear-gradient(160deg, #271705 0%, #0B0805 58%, #1B1004 100%)",
    accent: "#FBBF24",
    accentSoft: "rgba(251,191,36,0.18)",
    glow: "0 0 18px rgba(251,191,36,0.55)",
    border: "rgba(251,191,36,0.45)",
  },
};

export function KineticPreviewOverlay({
  beat,
  theme,
  enableColorGrade,
}: KineticPreviewOverlayProps) {
  const palette = THEME_PALETTE[theme] ?? THEME_PALETTE.green_smooth_bounce;
  const accent =
    beat.accentVariant === "danger"
      ? "#FF3B5C"
      : beat.accentVariant === "gold"
        ? "#FACC15"
        : palette.accent;
  const isFullscreen = beat.mode.startsWith("fullscreen_");

  return (
    <>
      {enableColorGrade && !isFullscreen && (
        <div
          className="pointer-events-none absolute inset-0 z-[5]"
          style={{
            background:
              "radial-gradient(circle at center, transparent 48%, rgba(0,0,0,0.58) 100%)",
          }}
        />
      )}

      {isFullscreen && (
        <div
          className="pointer-events-none absolute inset-0 z-10 flex flex-col items-center justify-center p-5 text-center"
          style={{ background: palette.bgGradient }}
        >
          {beat.topBadge && (
            <span
              className="mb-2 rounded-full border px-2.5 py-0.5 text-[9px] font-bold uppercase tracking-widest"
              style={{
                borderColor: palette.border,
                backgroundColor: palette.accentSoft,
                color: accent,
              }}
            >
              {beat.topBadge}
            </span>
          )}

          {/* Compact Vector Emblem Preview */}
          <div className="my-2 flex h-24 w-full items-center justify-center">
            {beat.mode === "fullscreen_race" && (
              <svg viewBox="0 0 160 72" className="h-20 w-40">
                <line
                  x1="12"
                  y1="56"
                  x2="148"
                  y2="56"
                  stroke={accent}
                  strokeOpacity="0.35"
                  strokeWidth="2"
                />
                <circle cx="38" cy="40" r="8" fill="#ffffff" fillOpacity="0.65" />
                <circle cx="78" cy="36" r="10" fill={accent} />
                <path
                  d="M122 22 h20 v12 c0 7-4 12-10 12s-10-5-10-12z"
                  fill="#FACC15"
                />
              </svg>
            )}
            {beat.mode === "fullscreen_clock_cards" && (
              <svg viewBox="0 0 160 72" className="h-20 w-40">
                <circle
                  cx="46"
                  cy="36"
                  r="20"
                  fill="none"
                  stroke={accent}
                  strokeWidth="2.5"
                />
                <line
                  x1="46"
                  y1="36"
                  x2="46"
                  y2="24"
                  stroke="#ffffff"
                  strokeWidth="2.5"
                  strokeLinecap="round"
                />
                <line
                  x1="46"
                  y1="36"
                  x2="56"
                  y2="36"
                  stroke={accent}
                  strokeWidth="2"
                  strokeLinecap="round"
                />
                <rect
                  x="80"
                  y="14"
                  width="64"
                  height="20"
                  rx="6"
                  fill={palette.accentSoft}
                  stroke={palette.border}
                />
                <rect
                  x="80"
                  y="40"
                  width="64"
                  height="20"
                  rx="6"
                  fill="rgba(255,255,255,0.08)"
                  stroke="rgba(255,255,255,0.2)"
                />
              </svg>
            )}
            {beat.mode === "fullscreen_curve_slam" && (
              <svg viewBox="0 0 160 72" className="h-20 w-40">
                <path
                  d="M16 58 Q 62 52, 92 28 T 144 14"
                  fill="none"
                  stroke={accent}
                  strokeWidth="3"
                  strokeLinecap="round"
                />
                <circle cx="92" cy="28" r="5" fill="#FF3B5C" />
                <circle cx="144" cy="14" r="5" fill="#FACC15" />
              </svg>
            )}
            {beat.mode === "fullscreen_staircase" && (
              <svg viewBox="0 0 160 72" className="h-20 w-40">
                {[0, 1, 2, 3, 4].map((step) => (
                  <rect
                    key={step}
                    x={16 + step * 26}
                    y={52 - step * 9}
                    width="22"
                    height={12 + step * 9}
                    rx="3"
                    fill={step === 4 ? accent : "rgba(255,255,255,0.16)"}
                  />
                ))}
              </svg>
            )}
          </div>

          {beat.heroWord && (
            <div
              className="text-2xl font-black uppercase leading-none tracking-tight text-white"
              style={{ textShadow: palette.glow }}
            >
              {beat.heroWord}
            </div>
          )}

          {(beat.subHeadline || beat.bottomPill) && (
            <div className="mt-2 rounded-full border border-white/15 bg-black/55 px-3 py-1 text-[10px] font-medium text-zinc-200">
              {beat.subHeadline || beat.bottomPill}
            </div>
          )}
        </div>
      )}

      {beat.mode === "behind_subject" && (
        <div className="pointer-events-none absolute inset-0 z-10 flex flex-col items-center justify-between px-3 py-14 text-center">
          <div className="mt-4 w-full">
            {beat.topBadge && (
              <span
                className="mb-1 inline-block rounded-full px-2 py-0.5 text-[9px] font-bold uppercase tracking-widest"
                style={{ backgroundColor: palette.accentSoft, color: accent }}
              >
                {beat.topBadge}
              </span>
            )}
            {beat.heroWord && (
              <div
                className="break-words text-3xl font-black uppercase leading-none tracking-tighter text-white/95"
                style={{ textShadow: palette.glow }}
              >
                {beat.heroWord}
              </div>
            )}
          </div>
          {beat.bottomPill && (
            <div className="mb-6 rounded-full border border-white/15 bg-black/75 px-3 py-1 text-[10px] font-semibold text-white">
              {beat.bottomPill}
            </div>
          )}
        </div>
      )}

      {beat.mode === "ar_reticle" && (
        <div className="pointer-events-none absolute inset-0 z-10 flex flex-col items-center justify-between px-4 py-14 text-center">
          <div className="relative mt-6 h-28 w-28">
            <span
              className="absolute left-0 top-0 h-5 w-5 border-l-2 border-t-2"
              style={{ borderColor: accent }}
            />
            <span
              className="absolute right-0 top-0 h-5 w-5 border-r-2 border-t-2"
              style={{ borderColor: accent }}
            />
            <span
              className="absolute bottom-0 left-0 h-5 w-5 border-b-2 border-l-2"
              style={{ borderColor: accent }}
            />
            <span
              className="absolute bottom-0 right-0 h-5 w-5 border-b-2 border-r-2"
              style={{ borderColor: accent }}
            />
            {beat.topBadge && (
              <span
                className="absolute -top-5 left-1/2 -translate-x-1/2 whitespace-nowrap rounded px-1.5 py-0.5 font-mono text-[8px] font-bold uppercase"
                style={{ backgroundColor: palette.accentSoft, color: accent }}
              >
                {beat.topBadge}
              </span>
            )}
          </div>
          {(beat.heroWord || beat.bottomPill) && (
            <div className="mb-6 space-y-1">
              {beat.heroWord && (
                <div
                  className="text-lg font-black uppercase text-white"
                  style={{ textShadow: palette.glow }}
                >
                  {beat.heroWord}
                </div>
              )}
              {beat.bottomPill && (
                <div className="rounded-full border border-white/15 bg-black/75 px-3 py-1 text-[10px] text-zinc-100">
                  {beat.bottomPill}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {(beat.mode === "semantic_pill" || beat.mode === "punchline_kinetic") && (
        <div className="pointer-events-none absolute inset-x-3 bottom-16 z-10 flex flex-col items-center gap-1 text-center">
          {beat.topBadge && (
            <span
              className="rounded-full border px-2 py-0.5 text-[9px] font-bold uppercase tracking-wider"
              style={{
                borderColor: palette.border,
                backgroundColor: palette.accentSoft,
                color: accent,
              }}
            >
              {beat.topBadge}
            </span>
          )}
          {beat.heroWord && (
            <div
              className={
                beat.mode === "punchline_kinetic"
                  ? "text-2xl font-black uppercase leading-tight tracking-tight"
                  : "text-xl font-black uppercase leading-tight tracking-tight text-white"
              }
              style={{
                color: beat.mode === "punchline_kinetic" ? accent : "#ffffff",
                textShadow: palette.glow,
              }}
            >
              {beat.heroWord}
            </div>
          )}
          {beat.bottomPill && (
            <div className="rounded-full border border-white/15 bg-black/80 px-3 py-1 text-[10px] font-medium text-zinc-100 shadow-lg">
              {beat.bottomPill}
            </div>
          )}
        </div>
      )}
    </>
  );
}
