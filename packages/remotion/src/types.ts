import type { LottieAnimationData } from "@remotion/lottie";

export type SubtitlePreset = "hormozi" | "ali_abdaal" | "minimalis" | "karaoke";

export type OverlayNiche = "trading" | "edukasi" | "berita" | "review";

export type ReframeMode = "center" | "single" | "split_screen";

export interface ReframeKeyframe {
  timeSec: number;
  mode: ReframeMode;
  cropXRatio: number;
  secondaryCropXRatio?: number | null;
}

export const OVERLAY_TEMPLATES = [
  // Trading / Finansial (8)
  "CandlestickChart",
  "StatCounter",
  "PriceTargetCard",
  "PortfolioPieChart",
  "RiskRewardMeter",
  "TickerTape",
  "ProfitLossBadge",
  "MarketSentimentGauge",
  // Edukasi / Sains / Bisnis (8)
  "PointCard",
  "StepChecklist",
  "TimelineMilestone",
  "FormulaCallout",
  "QuoteHighlight",
  "DefinitionCard",
  "FunnelBreakdown",
  "MythVsFactCard",
  // Berita / Kontroversi (8)
  "HeadlineCallout",
  "BreakingNewsTicker",
  "FactCheckStamp",
  "SourceCitationBadge",
  "TimelineEventCard",
  "PollResultBar",
  "LocationDateline",
  "ControversyDebateSplit",
  // Review / Affiliate (8)
  "ComparisonSplit",
  "StarRatingCard",
  "ProsConsList",
  "PriceDiscountTag",
  "SpecsHighlightCard",
  "AffiliateCtaBanner",
  "VerdictScoreBadge",
  "UnboxingFeatureTag",
] as const;

export type OverlayTemplate = (typeof OVERLAY_TEMPLATES)[number];

export interface ClipSegment {
  startSec: number;
  endSec: number;
}

export interface ClipWord {
  word: string;
  startSec: number;
  endSec: number;
  deleted?: boolean;
}

export interface ClipOverlay {
  id: string;
  template: OverlayTemplate;
  startSec: number;
  durationSec: number;
  title: string;
  value?: string;
  subtitle?: string;
  accentColor: string;
}

export type LottieOverlayPosition = "top-right" | "top-left" | "center" | "bottom";

export interface LottieOverlay {
  id: string;
  src: string;
  startSec: number;
  durationSec: number;
  position?: LottieOverlayPosition;
  animationData?: LottieAnimationData;
}

export interface BrollCutaway {
  id: string;
  src: string;
  startSec: number;
  durationSec: number;
}

export type KineticThemeId =
  | "green_smooth_bounce"
  | "obsidian_violet"
  | "amber_cinema";

export type KineticBeatMode =
  | "semantic_pill"
  | "behind_subject"
  | "ar_reticle"
  | "fullscreen_race"
  | "fullscreen_clock_cards"
  | "fullscreen_curve_slam"
  | "fullscreen_staircase"
  | "punchline_kinetic";

export interface KineticSubBeat {
  atSec: number;
  label: string;
  icon?: string;
  sfx?: string;
  danger?: boolean;
  slamWord?: string;
}

export interface KineticBeat {
  id: string;
  startSec: number;
  endSec: number;
  mode: KineticBeatMode;
  topBadge?: string;
  heroWord?: string;
  subHeadline?: string;
  bottomPill?: string;
  accentVariant?: "primary" | "gold" | "danger";
  transitionIn?: "whip_zoom" | "slide_up" | "slide_left" | "bounce_pop" | "cut";
  sfxIn?: string;
  subBeats?: KineticSubBeat[];
}

export interface FaceBoxKeyframe {
  timeSec: number;
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface ClipRenderProps {
  videoSrc: string;
  fps: number;
  width: 1080;
  height: 1920;
  segments: ClipSegment[];
  words: ClipWord[];
  subtitlePreset: SubtitlePreset;
  overlays: ClipOverlay[];
  watermarkSrc?: string;
  reframeMode?: ReframeMode;
  reframeCropX?: number;
  reframeSecondaryCropX?: number;
  reframeKeyframes?: ReframeKeyframe[];
  brollSrc?: string;
  lottieOverlays?: LottieOverlay[];
  brollCutaways?: BrollCutaway[];
  kineticTheme?: KineticThemeId;
  kineticBeats?: KineticBeat[];
  faceBoxes?: FaceBoxKeyframe[];
  enableColorGrade?: boolean;
}
