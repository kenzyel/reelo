export type OverlayNiche = "trading" | "edukasi" | "berita" | "review";

export type OverlayTemplate =
  // 1. Trading / Finansial (8)
  | "CandlestickChart"
  | "StatCounter"
  | "PriceTargetCard"
  | "PortfolioPieChart"
  | "RiskRewardMeter"
  | "TickerTape"
  | "ProfitLossBadge"
  | "MarketSentimentGauge"
  // 2. Edukasi / Sains / Bisnis (8)
  | "PointCard"
  | "StepChecklist"
  | "TimelineMilestone"
  | "FormulaCallout"
  | "QuoteHighlight"
  | "DefinitionCard"
  | "FunnelBreakdown"
  | "MythVsFactCard"
  // 3. Berita / Kontroversi (8)
  | "HeadlineCallout"
  | "BreakingNewsTicker"
  | "FactCheckStamp"
  | "SourceCitationBadge"
  | "TimelineEventCard"
  | "PollResultBar"
  | "LocationDateline"
  | "ControversyDebateSplit"
  // 4. Review / Affiliate (8)
  | "ComparisonSplit"
  | "StarRatingCard"
  | "ProsConsList"
  | "PriceDiscountTag"
  | "SpecsHighlightCard"
  | "AffiliateCtaBanner"
  | "VerdictScoreBadge"
  | "UnboxingFeatureTag";

export interface MotionTemplateItem {
  id: OverlayTemplate;
  niche: OverlayNiche;
  label: string;
  description: string;
  badgeLabel: string;
  defaultTitle: string;
  defaultValue: string;
  defaultAccent: string;
}

export const MOTION_TEMPLATE_NICHES: readonly {
  id: OverlayNiche;
  label: string;
  description: string;
}[] = [
  { id: "trading", label: "Trading", description: "Finansial, Saham, Kripto & KPI" },
  { id: "edukasi", label: "Edukasi", description: "Sains, Bisnis, Tutorial & Framework" },
  { id: "berita", label: "Berita", description: "Breaking News, Fakta & Kontroversi" },
  { id: "review", label: "Review", description: "Affiliate, Rating, Promo & CTA" },
] as const;

export const MOTION_TEMPLATES: readonly MotionTemplateItem[] = [
  // =========================================================================
  // 1. Trading / Finansial (8)
  // =========================================================================
  {
    id: "CandlestickChart",
    niche: "trading",
    label: "Candlestick Chart",
    description: "Animated candlestick price action card for breakout & support/resistance calls.",
    badgeLabel: "MARKET MOMENTUM",
    defaultTitle: "Tren IHSG / BTC",
    defaultValue: "+18.4%",
    defaultAccent: "#22c55e",
  },
  {
    id: "StatCounter",
    niche: "trading",
    label: "Stat Counter",
    description: "Animated numeric KPI / ROI counter with spring reveal.",
    badgeLabel: "KEY METRIC",
    defaultTitle: "Konversi Naik",
    defaultValue: "3.4x",
    defaultAccent: "#22c55e",
  },
  {
    id: "PriceTargetCard",
    niche: "trading",
    label: "Price Target Card",
    description: "Entry, take-profit, and stop-loss level badge for trading setups.",
    badgeLabel: "PRICE TARGET",
    defaultTitle: "Target TP1 BBCA",
    defaultValue: "Rp 10.850",
    defaultAccent: "#10b981",
  },
  {
    id: "PortfolioPieChart",
    niche: "trading",
    label: "Portfolio Allocation",
    description: "Visual asset allocation breakdown across portfolio buckets.",
    badgeLabel: "PORTFOLIO MIX",
    defaultTitle: "Alokasi Aset 2026",
    defaultValue: "60% Saham • 40% Kas",
    defaultAccent: "#38bdf8",
  },
  {
    id: "RiskRewardMeter",
    niche: "trading",
    label: "Risk / Reward Meter",
    description: "Risk-to-reward ratio bar highlighting asymmetric trade setups.",
    badgeLabel: "RISK : REWARD",
    defaultTitle: "Setup Swing Trade",
    defaultValue: "1 : 3.5",
    defaultAccent: "#f59e0b",
  },
  {
    id: "TickerTape",
    niche: "trading",
    label: "Market Ticker Tape",
    description: "Live-style ticker strip for stock, forex, or crypto price moves.",
    badgeLabel: "LIVE TICKER",
    defaultTitle: "BTC/USDT • XAUUSD",
    defaultValue: "+4.2% Hari Ini",
    defaultAccent: "#22c55e",
  },
  {
    id: "ProfitLossBadge",
    niche: "trading",
    label: "Profit & Loss Badge",
    description: "High-contrast PnL gain or drawdown callout badge.",
    badgeLabel: "PNL RESULT",
    defaultTitle: "Realized Profit",
    defaultValue: "+Rp 12.500.000",
    defaultAccent: "#22c55e",
  },
  {
    id: "MarketSentimentGauge",
    niche: "trading",
    label: "Market Sentiment Gauge",
    description: "Fear & Greed / Bullish-Bearish sentiment meter.",
    badgeLabel: "SENTIMENT",
    defaultTitle: "Indeks Fear & Greed",
    defaultValue: "74 / Greed",
    defaultAccent: "#a855f7",
  },

  // =========================================================================
  // 2. Edukasi / Sains / Bisnis (8)
  // =========================================================================
  {
    id: "PointCard",
    niche: "edukasi",
    label: "Point Card",
    description: "Clean takeaway card with accent bar and key point pill.",
    badgeLabel: "KEY POINT",
    defaultTitle: "Poin #1: Kunci Retensi",
    defaultValue: "3 Detik Pertama",
    defaultAccent: "#38bdf8",
  },
  {
    id: "StepChecklist",
    niche: "edukasi",
    label: "Step Checklist",
    description: "Numbered actionable step card for tutorials and playbooks.",
    badgeLabel: "STEP CHECKLIST",
    defaultTitle: "Langkah 1 dari 3",
    defaultValue: "Validasi Masalah",
    defaultAccent: "#3b82f6",
  },
  {
    id: "TimelineMilestone",
    niche: "edukasi",
    label: "Timeline Milestone",
    description: "Connected milestone progression for historical or project stages.",
    badgeLabel: "MILESTONE",
    defaultTitle: "Roadmap 90 Hari",
    defaultValue: "Minggu 1 → Bulan 3",
    defaultAccent: "#6366f1",
  },
  {
    id: "FormulaCallout",
    niche: "edukasi",
    label: "Formula Callout",
    description: "Prominent equation or business framework callout box.",
    badgeLabel: "FORMULA",
    defaultTitle: "Rumus Viral Hook",
    defaultValue: "Pain + Proof + CTA",
    defaultAccent: "#06b6d4",
  },
  {
    id: "QuoteHighlight",
    niche: "edukasi",
    label: "Quote Highlight",
    description: "Editorial quotation card for book passages and expert insights.",
    badgeLabel: "EXPERT QUOTE",
    defaultTitle: "Kutipan Kunci",
    defaultValue: "Konsistensi mengalahkan intensitas",
    defaultAccent: "#eab308",
  },
  {
    id: "DefinitionCard",
    niche: "edukasi",
    label: "Definition Card",
    description: "Glossary card defining technical terms clearly.",
    badgeLabel: "DEFINITION",
    defaultTitle: "Apa itu CAC?",
    defaultValue: "Biaya akuisisi 1 pelanggan",
    defaultAccent: "#14b8a6",
  },
  {
    id: "FunnelBreakdown",
    niche: "edukasi",
    label: "Funnel Breakdown",
    description: "Layered conversion or business funnel chart card.",
    badgeLabel: "FUNNEL",
    defaultTitle: "Funnel Konversi",
    defaultValue: "100K Views → 4% Klik",
    defaultAccent: "#8b5cf6",
  },
  {
    id: "MythVsFactCard",
    niche: "edukasi",
    label: "Myth vs Fact",
    description: "Two-column myth-busting comparison card.",
    badgeLabel: "MYTH VS FACT",
    defaultTitle: "Mitos vs Fakta",
    defaultValue: "Bukan soal durasi, tapi retensi",
    defaultAccent: "#22c55e",
  },

  // =========================================================================
  // 3. Berita / Kontroversi (8)
  // =========================================================================
  {
    id: "HeadlineCallout",
    niche: "berita",
    label: "Headline Callout",
    description: "Bold headline banner with top highlight tab.",
    badgeLabel: "HIGHLIGHT",
    defaultTitle: "Fakta Penting",
    defaultValue: "Data Terbaru 2026",
    defaultAccent: "#f59e0b",
  },
  {
    id: "BreakingNewsTicker",
    niche: "berita",
    label: "Breaking News Ticker",
    description: "Urgent red breaking-news bar for hot updates and viral stories.",
    badgeLabel: "BREAKING NEWS",
    defaultTitle: "Kebijakan Baru Diumumkan",
    defaultValue: "Berlaku Bulan Ini",
    defaultAccent: "#ef4444",
  },
  {
    id: "FactCheckStamp",
    niche: "berita",
    label: "Fact Check Stamp",
    description: "Verification banner for Fact, Hoax, or Clarification verdicts.",
    badgeLabel: "FACT CHECK",
    defaultTitle: "Status Verifikasi",
    defaultValue: "FAKTA TERKONFIRMASI",
    defaultAccent: "#f97316",
  },
  {
    id: "SourceCitationBadge",
    niche: "berita",
    label: "Source Citation",
    description: "Attribution card citing news outlets, reports, or official statements.",
    badgeLabel: "SOURCE",
    defaultTitle: "Sumber Resmi",
    defaultValue: "Laporan BPS & BI 2026",
    defaultAccent: "#94a3b8",
  },
  {
    id: "TimelineEventCard",
    niche: "berita",
    label: "Timeline Event",
    description: "Chronological incident card for multi-day news stories.",
    badgeLabel: "KRONOLOGI",
    defaultTitle: "Kronologi Kejadian",
    defaultValue: "Hari 1 → Klarifikasi",
    defaultAccent: "#f59e0b",
  },
  {
    id: "PollResultBar",
    niche: "berita",
    label: "Poll Result Bar",
    description: "Survey and public opinion percentage bar visualization.",
    badgeLabel: "POLL RESULT",
    defaultTitle: "Survei Publik",
    defaultValue: "78% Setuju • 22% Menolak",
    defaultAccent: "#ec4899",
  },
  {
    id: "LocationDateline",
    niche: "berita",
    label: "Location Dateline",
    description: "Broadcast-style location pin and timestamp dateline.",
    badgeLabel: "LOCATION",
    defaultTitle: "Jakarta, Indonesia",
    defaultValue: "Update Terkini",
    defaultAccent: "#ef4444",
  },
  {
    id: "ControversyDebateSplit",
    niche: "berita",
    label: "Debate Pro vs Contra",
    description: "Balanced split card contrasting opposing sides of a debate.",
    badgeLabel: "PRO VS KONTRA",
    defaultTitle: "Pro vs Kontra",
    defaultValue: "Efisiensi vs Risiko",
    defaultAccent: "#38bdf8",
  },

  // =========================================================================
  // 4. Review / Affiliate (8)
  // =========================================================================
  {
    id: "ComparisonSplit",
    niche: "review",
    label: "Comparison Split",
    description: "Side-by-side Option A vs Option B comparison card.",
    badgeLabel: "COMPARISON",
    defaultTitle: "Lokal vs Cloud",
    defaultValue: "Rp 0 vs Berbayar",
    defaultAccent: "#22c55e",
  },
  {
    id: "StarRatingCard",
    niche: "review",
    label: "Star Rating Card",
    description: "Animated 5-star product rating and summary badge.",
    badgeLabel: "RATING",
    defaultTitle: "Rating Pembeli",
    defaultValue: "4.9 / 5.0 (2.4rb ulasan)",
    defaultAccent: "#facc15",
  },
  {
    id: "ProsConsList",
    niche: "review",
    label: "Pros & Cons List",
    description: "Structured strengths vs drawbacks card for product reviews.",
    badgeLabel: "PROS & CONS",
    defaultTitle: "Plus & Minus",
    defaultValue: "Awet 12 Jam | Agak Berat",
    defaultAccent: "#22c55e",
  },
  {
    id: "PriceDiscountTag",
    niche: "review",
    label: "Price & Discount Tag",
    description: "Eye-catching promo price and discount percentage badge.",
    badgeLabel: "PROMO DEAL",
    defaultTitle: "Harga Flash Sale",
    defaultValue: "Rp 149.000 (-40%)",
    defaultAccent: "#f43f5e",
  },
  {
    id: "SpecsHighlightCard",
    niche: "review",
    label: "Specs Highlight",
    description: "Clean technical specification callout for gadget & gear reviews.",
    badgeLabel: "KEY SPECS",
    defaultTitle: "Spesifikasi Utama",
    defaultValue: "SUS 304 • 500ml • BPA-Free",
    defaultAccent: "#0ea5e9",
  },
  {
    id: "AffiliateCtaBanner",
    niche: "review",
    label: "Affiliate CTA Banner",
    description: "High-converting call-to-action pill for yellow basket / link in bio.",
    badgeLabel: "CHECK LINK",
    defaultTitle: "Cek Keranjang Kuning",
    defaultValue: "Promo Terbatas Hari Ini",
    defaultAccent: "#f97316",
  },
  {
    id: "VerdictScoreBadge",
    niche: "review",
    label: "Verdict Score Badge",
    description: "Final review score and buy/skip recommendation card.",
    badgeLabel: "FINAL VERDICT",
    defaultTitle: "Worth It Dibeli?",
    defaultValue: "9.2 / 10 — Recommended",
    defaultAccent: "#10b981",
  },
  {
    id: "UnboxingFeatureTag",
    niche: "review",
    label: "Unboxing Feature Tag",
    description: "Standout feature callout tag during product unboxing or demo.",
    badgeLabel: "FEATURE",
    defaultTitle: "Detail Finishing Matte",
    defaultValue: "Anti Slip & Anti Bocor",
    defaultAccent: "#a855f7",
  },
] as const;

const TEMPLATE_MAP = new Map<OverlayTemplate, MotionTemplateItem>(
  MOTION_TEMPLATES.map((item) => [item.id, item]),
);

export function getTemplatesByNiche(niche: OverlayNiche): MotionTemplateItem[] {
  return MOTION_TEMPLATES.filter((item) => item.niche === niche);
}

export function getMotionTemplate(id: string): MotionTemplateItem | undefined {
  return TEMPLATE_MAP.get(id as OverlayTemplate);
}
