import type { OverlayNiche, OverlayTemplate } from "../../types";

export type OverlayArchetype =
  | "bespoke"
  | "metric_badge"
  | "chart_card"
  | "step_card"
  | "alert_banner"
  | "price_tag"
  | "pros_cons"
  | "rating_stars"
  | "quote_card"
  | "timeline_steps";

export interface MotionTemplateMeta {
  id: OverlayTemplate;
  niche: OverlayNiche;
  label: string;
  description: string;
  defaultAccent: string;
  badgeLabel: string;
  archetype: OverlayArchetype;
}

export const MOTION_TEMPLATE_CATALOG: readonly MotionTemplateMeta[] = [
  // =========================================================================
  // 1. Trading / Finansial (8)
  // =========================================================================
  {
    id: "CandlestickChart",
    niche: "trading",
    label: "Candlestick Chart",
    description: "Animated candlestick price action card for breakout & support/resistance calls.",
    defaultAccent: "#22c55e",
    badgeLabel: "MARKET MOMENTUM",
    archetype: "bespoke",
  },
  {
    id: "StatCounter",
    niche: "trading",
    label: "Stat Counter",
    description: "Animated numeric KPI / ROI counter with spring reveal.",
    defaultAccent: "#22c55e",
    badgeLabel: "KEY METRIC",
    archetype: "bespoke",
  },
  {
    id: "PriceTargetCard",
    niche: "trading",
    label: "Price Target Card",
    description: "Entry, take-profit, and stop-loss level badge for trading setups.",
    defaultAccent: "#10b981",
    badgeLabel: "PRICE TARGET",
    archetype: "metric_badge",
  },
  {
    id: "PortfolioPieChart",
    niche: "trading",
    label: "Portfolio Allocation",
    description: "Visual asset allocation breakdown across portfolio buckets.",
    defaultAccent: "#38bdf8",
    badgeLabel: "PORTFOLIO MIX",
    archetype: "chart_card",
  },
  {
    id: "RiskRewardMeter",
    niche: "trading",
    label: "Risk / Reward Meter",
    description: "Risk-to-reward ratio bar highlighting asymmetric trade setups.",
    defaultAccent: "#f59e0b",
    badgeLabel: "RISK : REWARD",
    archetype: "chart_card",
  },
  {
    id: "TickerTape",
    niche: "trading",
    label: "Market Ticker Tape",
    description: "Live-style ticker strip for stock, forex, or crypto price moves.",
    defaultAccent: "#22c55e",
    badgeLabel: "LIVE TICKER",
    archetype: "alert_banner",
  },
  {
    id: "ProfitLossBadge",
    niche: "trading",
    label: "Profit & Loss Badge",
    description: "High-contrast PnL gain or drawdown callout badge.",
    defaultAccent: "#22c55e",
    badgeLabel: "PNL RESULT",
    archetype: "metric_badge",
  },
  {
    id: "MarketSentimentGauge",
    niche: "trading",
    label: "Market Sentiment Gauge",
    description: "Fear & Greed / Bullish-Bearish sentiment meter.",
    defaultAccent: "#a855f7",
    badgeLabel: "SENTIMENT",
    archetype: "chart_card",
  },

  // =========================================================================
  // 2. Edukasi / Sains / Bisnis (8)
  // =========================================================================
  {
    id: "PointCard",
    niche: "edukasi",
    label: "Point Card",
    description: "Clean takeaway card with accent bar and key point pill.",
    defaultAccent: "#38bdf8",
    badgeLabel: "KEY POINT",
    archetype: "bespoke",
  },
  {
    id: "StepChecklist",
    niche: "edukasi",
    label: "Step Checklist",
    description: "Numbered actionable step card for tutorials and playbooks.",
    defaultAccent: "#3b82f6",
    badgeLabel: "STEP CHECKLIST",
    archetype: "step_card",
  },
  {
    id: "TimelineMilestone",
    niche: "edukasi",
    label: "Timeline Milestone",
    description: "Connected milestone progression for historical or project stages.",
    defaultAccent: "#6366f1",
    badgeLabel: "MILESTONE",
    archetype: "timeline_steps",
  },
  {
    id: "FormulaCallout",
    niche: "edukasi",
    label: "Formula Callout",
    description: "Prominent equation or business framework callout box.",
    defaultAccent: "#06b6d4",
    badgeLabel: "FORMULA",
    archetype: "metric_badge",
  },
  {
    id: "QuoteHighlight",
    niche: "edukasi",
    label: "Quote Highlight",
    description: "Editorial quotation card for book passages and expert insights.",
    defaultAccent: "#eab308",
    badgeLabel: "EXPERT QUOTE",
    archetype: "quote_card",
  },
  {
    id: "DefinitionCard",
    niche: "edukasi",
    label: "Definition Card",
    description: "Glossary card defining technical terms clearly.",
    defaultAccent: "#14b8a6",
    badgeLabel: "DEFINITION",
    archetype: "step_card",
  },
  {
    id: "FunnelBreakdown",
    niche: "edukasi",
    label: "Funnel Breakdown",
    description: "Layered conversion or business funnel chart card.",
    defaultAccent: "#8b5cf6",
    badgeLabel: "FUNNEL",
    archetype: "chart_card",
  },
  {
    id: "MythVsFactCard",
    niche: "edukasi",
    label: "Myth vs Fact",
    description: "Two-column myth-busting comparison card.",
    defaultAccent: "#22c55e",
    badgeLabel: "MYTH VS FACT",
    archetype: "pros_cons",
  },

  // =========================================================================
  // 3. Berita / Kontroversi (8)
  // =========================================================================
  {
    id: "HeadlineCallout",
    niche: "berita",
    label: "Headline Callout",
    description: "Bold headline banner with top highlight tab.",
    defaultAccent: "#f59e0b",
    badgeLabel: "HIGHLIGHT",
    archetype: "bespoke",
  },
  {
    id: "BreakingNewsTicker",
    niche: "berita",
    label: "Breaking News Ticker",
    description: "Urgent red breaking-news bar for hot updates and viral stories.",
    defaultAccent: "#ef4444",
    badgeLabel: "BREAKING NEWS",
    archetype: "alert_banner",
  },
  {
    id: "FactCheckStamp",
    niche: "berita",
    label: "Fact Check Stamp",
    description: "Verification banner for Fact, Hoax, or Clarification verdicts.",
    defaultAccent: "#f97316",
    badgeLabel: "FACT CHECK",
    archetype: "alert_banner",
  },
  {
    id: "SourceCitationBadge",
    niche: "berita",
    label: "Source Citation",
    description: "Attribution card citing news outlets, reports, or official statements.",
    defaultAccent: "#94a3b8",
    badgeLabel: "SOURCE",
    archetype: "quote_card",
  },
  {
    id: "TimelineEventCard",
    niche: "berita",
    label: "Timeline Event",
    description: "Chronological incident card for multi-day news stories.",
    defaultAccent: "#f59e0b",
    badgeLabel: "KRONOLOGI",
    archetype: "timeline_steps",
  },
  {
    id: "PollResultBar",
    niche: "berita",
    label: "Poll Result Bar",
    description: "Survey and public opinion percentage bar visualization.",
    defaultAccent: "#ec4899",
    badgeLabel: "POLL RESULT",
    archetype: "chart_card",
  },
  {
    id: "LocationDateline",
    niche: "berita",
    label: "Location Dateline",
    description: "Broadcast-style location pin and timestamp dateline.",
    defaultAccent: "#ef4444",
    badgeLabel: "LOCATION",
    archetype: "alert_banner",
  },
  {
    id: "ControversyDebateSplit",
    niche: "berita",
    label: "Debate Pro vs Contra",
    description: "Balanced split card contrasting opposing sides of a debate.",
    defaultAccent: "#38bdf8",
    badgeLabel: "PRO VS KONTRA",
    archetype: "pros_cons",
  },

  // =========================================================================
  // 4. Review / Affiliate (8)
  // =========================================================================
  {
    id: "ComparisonSplit",
    niche: "review",
    label: "Comparison Split",
    description: "Side-by-side Option A vs Option B comparison card.",
    defaultAccent: "#22c55e",
    badgeLabel: "COMPARISON",
    archetype: "bespoke",
  },
  {
    id: "StarRatingCard",
    niche: "review",
    label: "Star Rating Card",
    description: "Animated 5-star product rating and summary badge.",
    defaultAccent: "#facc15",
    badgeLabel: "RATING",
    archetype: "rating_stars",
  },
  {
    id: "ProsConsList",
    niche: "review",
    label: "Pros & Cons List",
    description: "Structured strengths vs drawbacks card for product reviews.",
    defaultAccent: "#22c55e",
    badgeLabel: "PROS & CONS",
    archetype: "pros_cons",
  },
  {
    id: "PriceDiscountTag",
    niche: "review",
    label: "Price & Discount Tag",
    description: "Eye-catching promo price and discount percentage badge.",
    defaultAccent: "#f43f5e",
    badgeLabel: "PROMO DEAL",
    archetype: "price_tag",
  },
  {
    id: "SpecsHighlightCard",
    niche: "review",
    label: "Specs Highlight",
    description: "Clean technical specification callout for gadget & gear reviews.",
    defaultAccent: "#0ea5e9",
    badgeLabel: "KEY SPECS",
    archetype: "step_card",
  },
  {
    id: "AffiliateCtaBanner",
    niche: "review",
    label: "Affiliate CTA Banner",
    description: "High-converting call-to-action pill for yellow basket / link in bio.",
    defaultAccent: "#f97316",
    badgeLabel: "CHECK LINK",
    archetype: "price_tag",
  },
  {
    id: "VerdictScoreBadge",
    niche: "review",
    label: "Verdict Score Badge",
    description: "Final review score and buy/skip recommendation card.",
    defaultAccent: "#10b981",
    badgeLabel: "FINAL VERDICT",
    archetype: "rating_stars",
  },
  {
    id: "UnboxingFeatureTag",
    niche: "review",
    label: "Unboxing Feature Tag",
    description: "Standout feature callout tag during product unboxing or demo.",
    defaultAccent: "#a855f7",
    badgeLabel: "FEATURE",
    archetype: "metric_badge",
  },
] as const;

const CATALOG_MAP = new Map<string, MotionTemplateMeta>(
  MOTION_TEMPLATE_CATALOG.map((item) => [item.id, item])
);

const FALLBACK_TEMPLATE: OverlayTemplate = "PointCard";

export function resolveOverlayTemplate(name: string): OverlayTemplate {
  if (typeof name === "string" && CATALOG_MAP.has(name)) {
    return name as OverlayTemplate;
  }
  return FALLBACK_TEMPLATE;
}

export function getMotionTemplateMeta(name: string): MotionTemplateMeta {
  const resolved = resolveOverlayTemplate(name);
  return CATALOG_MAP.get(resolved)!;
}
