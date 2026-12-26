import type { OverlayTemplate } from "./templates";
export type { OverlayTemplate };

export type ProjectType = "clipper" | "affiliate";

export type SubtitlePreset = "hormozi" | "ali_abdaal" | "minimalis" | "karaoke";

export type MarketingAngle =
  | "Pain-Point / Relatable Problem"
  | "Visual Curiosity / Pattern Interrupt"
  | "Social Proof & Skeptic Flip"
  | "Direct Comparison";

export type ProviderName =
  | "gemini"
  | "groq"
  | "deepgram"
  | "openai"
  | "elevenlabs"
  | "fal"
  | "pexels"
  | "pixabay";

export interface EngineModes {
  stt: "local" | "groq" | "deepgram";
  llm: "local" | "gemini" | "openai";
  vision: "local" | "gemini" | "openai";
  tts: "local" | "elevenlabs";
}

export interface SettingsResponse {
  modes: EngineModes;
  configured_providers: Record<ProviderName, boolean>;
}

export interface EnvironmentHealth {
  ffmpeg: boolean;
  nvenc: boolean;
  ollama_running: boolean;
  ollama_models: string[];
  required_models_ready: Record<string, boolean>;
  yt_dlp: boolean;
  faster_whisper: boolean;
  cuda_available: boolean;
}

export interface Project {
  id: string;
  name: string;
  type: ProjectType;
  source_url: string | null;
  source_path: string | null;
  status: string;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface JobRecord {
  id: string;
  job_type: string;
  status: "queued" | "running" | "completed" | "failed" | string;
  requires_gpu: boolean;
  payload: Record<string, unknown>;
  result: Record<string, unknown> | null;
  error: string | null;
  progress: number;
  created_at: string;
  updated_at: string;
}

export interface WordTimestamp {
  word: string;
  start: number;
  end: number;
  speaker?: string | null;
}

export interface TranscriptResult {
  language: string;
  duration: number;
  words: WordTimestamp[];
  full_text: string;
}

export interface BriefRequest {
  brief_text: string;
  clip_count: number;
  min_sec: number;
  max_sec: number;
  hook_style: string;
  allow_hook_reorder: boolean;
}

export interface AnimationCue {
  template: OverlayTemplate;
  at_sec: number;
  duration_sec: number;
  title: string;
  value?: string | null;
  accent_color?: string;
}

export interface Clip {
  id: string;
  project_id: string;
  title: string;
  start_sec: number;
  end_sec: number;
  teaser_start_sec: number | null;
  teaser_end_sec: number | null;
  brief_match_score: number;
  viral_score: number;
  reasoning: string;
  animation_cues: AnimationCue[];
  edit_state: Record<string, unknown>;
  output_path: string | null;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface StudioWordItem {
  word: string;
  start: number;
  end: number;
  deleted: boolean;
  speaker?: string | null;
}

export interface StudioOverlayItem {
  id?: string;
  template: OverlayTemplate;
  startSec: number;
  durationSec: number;
  title: string;
  value?: string | null;
  subtitle?: string | null;
  accentColor: string;
}

export interface StudioLottieOverlayItem {
  id?: string;
  src: string;
  startSec: number;
  durationSec: number;
  position: string;
}

export interface StudioBrollCutawayItem {
  id?: string;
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

export type CookieFileStatus =
  | "empty"
  | "invalid"
  | "no_youtube_login"
  | "expired"
  | "ready";

export interface CookiesStatus {
  configured: boolean;
  status: CookieFileStatus;
  has_youtube_auth: boolean;
  expired: boolean;
  path: string | null;
}

export interface SoundDesignOptions {
  enable_auto_sfx: boolean;
  enable_bgm_ducking: boolean;
  enable_auto_bleep: boolean;
  enable_normalize?: boolean;
  enable_denoise?: boolean;
  bgm_path?: string | null;
}

export interface StudioClipState {
  id: string;
  clip_id: string;
  project_id: string;
  title: string;
  start_sec: number;
  end_sec: number;
  words: StudioWordItem[];
  subtitle_preset: SubtitlePreset;
  overlays: StudioOverlayItem[];
  lottie_overlays?: StudioLottieOverlayItem[];
  broll_cutaways?: StudioBrollCutawayItem[];
  watermark_path?: string | null;
  sound_design_options?: SoundDesignOptions | null;
  kinetic_theme?: KineticThemeId;
  kinetic_beats?: KineticBeat[];
  enable_color_grade?: boolean;
  render_fps?: number;
  voiceover_path?: string | null;
  media_path: string | null;
  render_output_path: string | null;
  status: string;
  updated_at: string;
}

export interface StudioClipSummary {
  clip_id: string;
  project_id: string;
  project_title: string;
  title: string;
  start_sec: number;
  end_sec: number;
  brief_match_score: number;
  render_output_path: string | null;
  status: string;
  updated_at: string;
}

export type ReframeMode = "single" | "split_screen" | "center";

export interface ReframeKeyframe {
  time_sec: number;
  mode: ReframeMode;
  crop_x_ratio: number;
  secondary_crop_x_ratio: number | null;
}

export interface ReframePlan {
  source_width: number;
  source_height: number;
  dominant_mode: ReframeMode;
  crop_x_ratio: number;
  secondary_crop_x_ratio: number | null;
  keyframes: ReframeKeyframe[];
}

export interface ComplianceCheckItem {
  id: string;
  passed: boolean;
  message: string;
}

export interface ComplianceBleepRange {
  word: string;
  start_sec: number;
  end_sec: number;
}

export interface StudioComplianceResult {
  passed: boolean;
  checks: ComplianceCheckItem[];
  bleep_ranges: ComplianceBleepRange[];
}

export interface BatchExportRequest {
  clip_ids?: string[] | null;
  brief_text?: string;
  watermark_path?: string | null;
  enable_auto_sfx?: boolean;
  enable_bgm_ducking?: boolean;
  enable_auto_bleep?: boolean;
  enable_normalize?: boolean;
  enable_denoise?: boolean;
  bgm_path?: string | null;
}

export interface PlatformPostMetadata {
  title: string;
  caption: string;
  hashtags: string[];
}

export interface AutoPostMetadata {
  tiktok: PlatformPostMetadata;
  reels: PlatformPostMetadata;
  shorts: PlatformPostMetadata;
}

export interface BatchExportClipResult {
  clip_id: string;
  mp4_path: string;
  metadata_json_path: string;
  metadata_txt_path: string;
  metadata: AutoPostMetadata;
}

export interface BatchExportRecord {
  id: string;
  batch_id: string;
  project_id: string;
  status: "queued" | "running" | "completed" | "failed" | string;
  total_clips: number;
  completed_clips: number;
  results: BatchExportClipResult[];
  created_at: string;
  updated_at: string;
}

export type AssetCategory = "sfx" | "bgm" | "lottie" | "broll" | "watermark";

export interface AssetItem {
  id: string;
  name: string;
  category: AssetCategory;
  file_path: string;
  is_starter: boolean;
  tags: string[];
  created_at: string;
}

export type StockBrollProvider = "pexels" | "pixabay";

export interface StockBrollResult {
  id: string;
  title: string;
  preview_url: string;
  download_url: string;
  duration: number;
  provider: StockBrollProvider;
}

export interface CharacterProfile {
  id: string;
  name: string;
  persona_description: string;
  setting_description: string;
  lighting_style: string;
  wardrobe_notes: string;
  created_at: string;
  updated_at: string;
}

export interface CharacterProfileCreate {
  name: string;
  persona_description: string;
  setting_description: string;
  lighting_style?: string;
  wardrobe_notes?: string;
}

export interface ReviewMiningResult {
  status: "ok" | "manual_required";
  complaints: string[];
  praises: string[];
  raw_reviews: string[];
  message: string | null;
}

export interface AffiliateComplianceViolation {
  matched_phrase: string;
  reason: string;
  suggested_replacement: string;
}

export interface AffiliateComplianceResult {
  passed: boolean;
  violations: AffiliateComplianceViolation[];
  safe_script: string;
}

export interface AffiliateVoiceoverResult {
  audio_path: string;
  mode: string;
  voice: string;
}

export interface AffiliateSendToStudioResult {
  clip_id: string;
  studio_url: string;
}

export interface ProductMetadata {
  status: "ok" | "manual_required";
  title: string;
  price: string;
  description: string;
  reviews_text: string;
  source_url: string;
  message: string | null;
}

export interface VisualProfile {
  accurate_colors: string[];
  materials: string[];
  hand_proportion: string;
  logo_placement: string;
  key_details: string;
}

export interface HookOption {
  angle: MarketingAngle;
  hook_text: string;
  why_it_works: string;
}

export interface SceneBlueprint {
  scene_number: number;
  timing: string;
  reference_image_index: number;
  master_visual_prompt_en: string;
  physics_guardrails: string;
  negative_prompt: string;
  audio_sfx_vo_id: string;
  text_overlay_cta: string;
}

export interface AffiliateItem {
  id: string;
  project_id: string;
  source_url: string | null;
  title: string;
  description: string;
  price: string;
  reviews: string[];
  reviews_text: string;
  photos: string[];
  visual_profile: VisualProfile | null;
  hooks: HookOption[];
  status: string;
  created_at: string;
  updated_at: string;
}

export interface AffiliateBlueprint {
  id: string;
  item_id: string;
  hooks: HookOption[];
  selected_hook: string | null;
  scenes: SceneBlueprint[];
  metadata: {
    video_style?: string;
    target_generator?: string;
    [key: string]: unknown;
  };
  created_at: string;
  updated_at: string;
}

export interface AffiliateProjectResponse {
  project_id: string;
  item: AffiliateItem | null;
  blueprints: AffiliateBlueprint[];
}

export interface BriefPreset {
  id: string;
  name: string;
  brief_text: string;
  clip_count: number;
  min_sec: number;
  max_sec: number;
  hook_style: string;
  allow_hook_reorder: boolean;
  banned_words: string[];
  watermark_path: string | null;
  created_at: string;
}

export interface BriefPresetCreate {
  name: string;
  brief_text: string;
  clip_count?: number;
  min_sec?: number;
  max_sec?: number;
  hook_style?: string;
  allow_hook_reorder?: boolean;
  banned_words?: string[];
  watermark_path?: string | null;
}

export interface BrandProfile {
  id: string;
  name: string;
  watermark_path: string | null;
  subtitle_preset: SubtitlePreset;
  default_hashtags: string;
  default_cta: string;
  bgm_path: string | null;
  created_at: string;
}

export interface BrandProfileCreate {
  name: string;
  watermark_path?: string | null;
  subtitle_preset?: SubtitlePreset;
  default_hashtags?: string;
  default_cta?: string;
  bgm_path?: string | null;
}

export type CleanupTarget = "media_raw" | "temp" | "exports_old";

export interface StorageBreakdownItem {
  bytes: number;
  human: string;
}

export interface StorageSummary {
  appdata_dir: string;
  total_bytes: number;
  total_human: string;
  breakdown: Record<
    "media" | "exports" | "assets" | "voiceovers" | "generated_videos" | "other",
    StorageBreakdownItem
  >;
}

export interface StorageCleanupResult {
  freed_bytes: number;
  freed_human: string;
  deleted_files: number;
}

export type VideoGenProvider = "fal" | "veo" | "local_kenburns";

export interface AffiliateGenerateVideoRequest {
  scene_number: number;
  prompt_en: string;
  negative_prompt?: string;
  provider: VideoGenProvider;
  reference_image_index?: number | null;
  duration_sec?: number;
}

export interface AffiliateGenerateVideoResult {
  project_id: string;
  scene_number: number;
  video_path: string;
  provider: VideoGenProvider;
  duration_sec: number;
}

declare global {
  interface Window {
    reelo?: {
      apiBaseUrl?: string;
    };
  }
}

const DEFAULT_API_BASE_URL = "http://127.0.0.1:8765";

function stripTrailingSlash(url: string): string {
  return url.trim().replace(/\/+$/, "");
}

export function resolveApiBaseUrl(): string {
  if (typeof window !== "undefined" && window.reelo?.apiBaseUrl) {
    return stripTrailingSlash(window.reelo.apiBaseUrl);
  }
  const envUrl = process.env.NEXT_PUBLIC_API_BASE_URL;
  if (envUrl && envUrl.trim().length > 0) {
    return stripTrailingSlash(envUrl);
  }
  return DEFAULT_API_BASE_URL;
}

export function buildApiUrl(path: string): string {
  const base = resolveApiBaseUrl();
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${base}${normalizedPath}`;
}

export function mediaStreamUrl(filePath: string): string {
  return `${resolveApiBaseUrl()}/api/media/stream?path=${encodeURIComponent(filePath)}`;
}

export function buildAssetsListPath(category?: AssetCategory): string {
  if (!category) return "/api/assets";
  return `/api/assets?category=${encodeURIComponent(category)}`;
}

export function buildStockBrollPath(
  query: string,
  provider: StockBrollProvider,
): string {
  return `/api/assets/stock-broll?query=${encodeURIComponent(query)}&provider=${encodeURIComponent(provider)}`;
}

export function buildBatchExportPayload(payload: BatchExportRequest): {
  clip_ids: string[] | null;
  brief_text: string;
  watermark_path: string | null;
  enable_auto_sfx: boolean;
  enable_bgm_ducking: boolean;
  enable_auto_bleep: boolean;
  enable_normalize?: boolean;
  enable_denoise?: boolean;
  bgm_path?: string | null;
} {
  const base: {
    clip_ids: string[] | null;
    brief_text: string;
    watermark_path: string | null;
    enable_auto_sfx: boolean;
    enable_bgm_ducking: boolean;
    enable_auto_bleep: boolean;
    enable_normalize?: boolean;
    enable_denoise?: boolean;
    bgm_path?: string | null;
  } = {
    clip_ids: payload.clip_ids ?? null,
    brief_text: payload.brief_text ?? "",
    watermark_path: payload.watermark_path ?? null,
    enable_auto_sfx: Boolean(payload.enable_auto_sfx),
    enable_bgm_ducking: Boolean(payload.enable_bgm_ducking),
    enable_auto_bleep: Boolean(payload.enable_auto_bleep),
  };
  if (payload.enable_normalize !== undefined) {
    base.enable_normalize = Boolean(payload.enable_normalize);
  }
  if (payload.enable_denoise !== undefined) {
    base.enable_denoise = Boolean(payload.enable_denoise);
  }
  if (payload.bgm_path !== undefined) {
    base.bgm_path = payload.bgm_path;
  }
  return base;
}

export function formatSceneCopyText(scene: SceneBlueprint): string {
  return [
    `=== Scene ${scene.scene_number} (${scene.timing}) ===`,
    `Reference Image: Foto #${scene.reference_image_index}`,
    "",
    `[Master Visual Prompt (EN)]`,
    scene.master_visual_prompt_en,
    "",
    `[Physics & Consistency Guardrails]`,
    scene.physics_guardrails,
    "",
    `[Negative Prompt]`,
    scene.negative_prompt,
    "",
    `[Audio / SFX / VO (ID)]`,
    scene.audio_sfx_vo_id,
    "",
    `[Text Overlay & CTA]`,
    scene.text_overlay_cta,
  ].join("\n");
}

export function formatBlueprintCopyText(
  scenes: SceneBlueprint[],
  meta?: { chosenHook?: string | null; videoStyle?: string; targetGenerator?: string },
): string {
  const headerLines: string[] = ["REELO AFFILIATE — PRODUCTION BLUEPRINT"];
  if (meta?.chosenHook) {
    headerLines.push(`Hook Terpilih: ${meta.chosenHook}`);
  }
  if (meta?.videoStyle) {
    headerLines.push(`Gaya Video: ${meta.videoStyle}`);
  }
  if (meta?.targetGenerator) {
    headerLines.push(`Target Generator: ${meta.targetGenerator}`);
  }
  return [headerLines.join("\n"), "", ...scenes.map((s) => formatSceneCopyText(s))].join("\n\n");
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(buildApiUrl(path), {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers ?? {}),
    },
  });

  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const payload = (await response.json()) as { detail?: unknown };
      if (typeof payload.detail === "string") {
        detail = payload.detail;
      } else if (payload.detail !== undefined) {
        detail = JSON.stringify(payload.detail);
      }
    } catch {
      const text = await response.text().catch(() => "");
      if (text) detail = text;
    }
    throw new Error(detail);
  }

  return (await response.json()) as T;
}

export const api = {
  ping(): Promise<{ status: string; service: string }> {
    return requestJson("/api/health/ping");
  },

  getEnvironmentHealth(): Promise<EnvironmentHealth> {
    return requestJson("/api/health/environment");
  },

  pullOllamaModel(model: string): Promise<{ model: string; status: string; ok: boolean }> {
    return requestJson("/api/health/ollama/pull", {
      method: "POST",
      body: JSON.stringify({ model }),
    });
  },

  getSettings(): Promise<SettingsResponse> {
    return requestJson("/api/settings");
  },

  updateEngineModes(modes: Partial<EngineModes>): Promise<SettingsResponse> {
    return requestJson("/api/settings/modes", {
      method: "PUT",
      body: JSON.stringify(modes),
    });
  },

  updateApiKey(
    provider: ProviderName,
    apiKey: string,
  ): Promise<{
    provider: string;
    configured: boolean;
    configured_providers: Record<ProviderName, boolean>;
  }> {
    return requestJson("/api/settings/keys", {
      method: "PUT",
      body: JSON.stringify({ provider, api_key: apiKey }),
    });
  },

  listProjects(): Promise<Project[]> {
    return requestJson("/api/projects");
  },

  createProject(payload: {
    name: string;
    type: ProjectType;
    source_url?: string | null;
    source_path?: string | null;
    metadata?: Record<string, unknown>;
  }): Promise<Project> {
    return requestJson("/api/projects", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  deleteProject(projectId: string): Promise<{ deleted: boolean; id: string }> {
    return requestJson(`/api/projects/${encodeURIComponent(projectId)}`, {
      method: "DELETE",
    });
  },

  listJobs(): Promise<JobRecord[]> {
    return requestJson("/api/jobs");
  },

  getJob(jobId: string): Promise<JobRecord> {
    return requestJson(`/api/jobs/${encodeURIComponent(jobId)}`);
  },

  cancelJob(jobId: string): Promise<JobRecord> {
    return requestJson(`/api/jobs/${encodeURIComponent(jobId)}/cancel`, {
      method: "POST",
    });
  },

  listBriefPresets(): Promise<{ presets: BriefPreset[] }> {
    return requestJson("/api/brief-presets");
  },

  createBriefPreset(payload: BriefPresetCreate): Promise<BriefPreset> {
    return requestJson("/api/brief-presets", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  deleteBriefPreset(presetId: string): Promise<{ deleted: boolean; id: string }> {
    return requestJson(`/api/brief-presets/${encodeURIComponent(presetId)}`, {
      method: "DELETE",
    });
  },

  listBrandProfiles(): Promise<{ profiles: BrandProfile[] }> {
    return requestJson("/api/brand-profiles");
  },

  createBrandProfile(payload: BrandProfileCreate): Promise<BrandProfile> {
    return requestJson("/api/brand-profiles", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  deleteBrandProfile(profileId: string): Promise<{ deleted: boolean; id: string }> {
    return requestJson(`/api/brand-profiles/${encodeURIComponent(profileId)}`, {
      method: "DELETE",
    });
  },

  clipperIngestUrl(
    projectId: string,
    url: string,
    cookiesFromBrowser?: string | null,
  ): Promise<{ job_id: string }> {
    return requestJson("/api/clipper/ingest/url", {
      method: "POST",
      body: JSON.stringify({
        project_id: projectId,
        url,
        cookies_from_browser: cookiesFromBrowser || null,
      }),
    });
  },

  getCookiesStatus(): Promise<CookiesStatus> {
    return requestJson("/api/clipper/cookies");
  },

  uploadCookiesFile(file: File): Promise<CookiesStatus> {
    const form = new FormData();
    form.append("file", file);
    return requestJson("/api/clipper/cookies", {
      method: "POST",
      body: form,
    });
  },

  deleteCookiesFile(): Promise<CookiesStatus> {
    return requestJson("/api/clipper/cookies", {
      method: "DELETE",
    });
  },

  clipperIngestUpload(
    projectId: string,
    file: File,
  ): Promise<{
    project_id: string;
    media_path: string;
    filename: string;
    duration: number;
    width: number;
    height: number;
    fps: number;
  }> {
    const form = new FormData();
    form.append("project_id", projectId);
    form.append("file", file);
    return requestJson("/api/clipper/ingest/upload", {
      method: "POST",
      body: form,
    });
  },

  clipperTranscribe(
    projectId: string,
    options?: { mode?: string; model_size?: string },
  ): Promise<{ job_id: string }> {
    return requestJson(`/api/clipper/projects/${encodeURIComponent(projectId)}/transcribe`, {
      method: "POST",
      body: JSON.stringify(options ?? {}),
    });
  },

  clipperGetTranscript(projectId: string): Promise<TranscriptResult> {
    return requestJson(`/api/clipper/projects/${encodeURIComponent(projectId)}/transcript`);
  },

  clipperAnalyze(projectId: string, brief: BriefRequest): Promise<{ job_id: string }> {
    return requestJson(`/api/clipper/projects/${encodeURIComponent(projectId)}/analyze`, {
      method: "POST",
      body: JSON.stringify(brief),
    });
  },

  clipperListClips(projectId: string): Promise<Clip[]> {
    return requestJson(`/api/clipper/projects/${encodeURIComponent(projectId)}/clips`);
  },

  clipperStartReframe(
    projectId: string,
    sampleFps = 2.0,
  ): Promise<{ job_id: string }> {
    return requestJson(`/api/clipper/projects/${encodeURIComponent(projectId)}/reframe`, {
      method: "POST",
      body: JSON.stringify({ sample_fps: sampleFps }),
    });
  },

  clipperGetReframe(projectId: string): Promise<ReframePlan> {
    return requestJson(`/api/clipper/projects/${encodeURIComponent(projectId)}/reframe`);
  },

  clipperStartBatchExport(
    projectId: string,
    payload: BatchExportRequest,
  ): Promise<{ batch_id: string; job_id: string }> {
    return requestJson(
      `/api/clipper/projects/${encodeURIComponent(projectId)}/batch-export`,
      {
        method: "POST",
        body: JSON.stringify(buildBatchExportPayload(payload)),
      },
    );
  },

  getBatchExport(batchId: string): Promise<BatchExportRecord> {
    return requestJson(`/api/batch-exports/${encodeURIComponent(batchId)}`);
  },

  affiliateFetchUrl(url: string, usePlaywright = false): Promise<ProductMetadata> {
    return requestJson("/api/affiliate/fetch-url", {
      method: "POST",
      body: JSON.stringify({ url, use_playwright: usePlaywright }),
    });
  },

  affiliateReviewMining(
    projectId: string,
    payload: { reviews_text?: string | null; use_playwright?: boolean },
  ): Promise<ReviewMiningResult> {
    return requestJson(
      `/api/affiliate/projects/${encodeURIComponent(projectId)}/review-mining`,
      {
        method: "POST",
        body: JSON.stringify({
          reviews_text: payload.reviews_text ?? null,
          use_playwright: Boolean(payload.use_playwright),
        }),
      },
    );
  },

  affiliateComplianceCheck(scriptText: string): Promise<AffiliateComplianceResult> {
    return requestJson("/api/affiliate/compliance-check", {
      method: "POST",
      body: JSON.stringify({ script_text: scriptText }),
    });
  },

  affiliateUpsertItem(
    projectId: string,
    payload: {
      source_url?: string | null;
      title: string;
      description: string;
      price: string;
      reviews_text: string;
    },
  ): Promise<AffiliateItem> {
    return requestJson(`/api/affiliate/projects/${encodeURIComponent(projectId)}/item`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  affiliateUploadPhotos(
    projectId: string,
    files: File[],
    autoGround = false,
  ): Promise<{
    project_id: string;
    photos: string[];
    item: AffiliateItem;
    job_id: string | null;
  }> {
    const form = new FormData();
    for (const file of files) {
      form.append("files", file);
    }
    form.append("auto_ground", String(autoGround));
    return requestJson(`/api/affiliate/projects/${encodeURIComponent(projectId)}/photos`, {
      method: "POST",
      body: form,
    });
  },

  affiliateRunGrounding(projectId: string): Promise<{ job_id: string }> {
    return requestJson(`/api/affiliate/projects/${encodeURIComponent(projectId)}/grounding`, {
      method: "POST",
    });
  },

  affiliateGenerateHooks(projectId: string): Promise<{ job_id: string }> {
    return requestJson(`/api/affiliate/projects/${encodeURIComponent(projectId)}/hooks`, {
      method: "POST",
    });
  },

  affiliateGenerateBlueprint(
    projectId: string,
    payload: {
      chosen_hook: string;
      video_style: string;
      target_generator: string;
      character_id?: string | null;
    },
  ): Promise<{ job_id: string }> {
    return requestJson(`/api/affiliate/projects/${encodeURIComponent(projectId)}/blueprint`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  affiliateGenerateVoiceover(
    projectId: string,
    payload: { text: string; voice?: string | null },
  ): Promise<AffiliateVoiceoverResult> {
    return requestJson(`/api/affiliate/projects/${encodeURIComponent(projectId)}/voiceover`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  affiliateGenerateSceneVideo(
    projectId: string,
    payload: AffiliateGenerateVideoRequest,
  ): Promise<{ job_id: string }> {
    return requestJson(
      `/api/affiliate/projects/${encodeURIComponent(projectId)}/generate-scene-video`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
    );
  },

  affiliateSendToStudio(
    projectId: string,
    payload: {
      files?: File[];
      media_path?: string | null;
      media_paths?: string[] | null;
      voiceover_path?: string | null;
      title?: string | null;
      script_text?: string;
      price_badge?: string | null;
    },
  ): Promise<AffiliateSendToStudioResult> {
    const path = `/api/affiliate/projects/${encodeURIComponent(projectId)}/send-to-studio`;
    if (payload.files && payload.files.length > 0) {
      const form = new FormData();
      for (const file of payload.files) {
        form.append("files", file);
      }
      if (payload.voiceover_path) form.append("voiceover_path", payload.voiceover_path);
      if (payload.title) form.append("title", payload.title);
      if (payload.script_text) form.append("script_text", payload.script_text);
      if (payload.price_badge) form.append("price_badge", payload.price_badge);
      return requestJson(path, {
        method: "POST",
        body: form,
      });
    }
    return requestJson(path, {
      method: "POST",
      body: JSON.stringify({
        media_path: payload.media_path ?? null,
        ...(payload.media_paths && payload.media_paths.length > 0
          ? { media_paths: payload.media_paths }
          : {}),
        voiceover_path: payload.voiceover_path ?? null,
        title: payload.title ?? null,
        script_text: payload.script_text ?? "",
        price_badge: payload.price_badge ?? null,
      }),
    });
  },

  affiliateGetProject(projectId: string): Promise<AffiliateProjectResponse> {
    return requestJson(`/api/affiliate/projects/${encodeURIComponent(projectId)}`);
  },

  listAllStudioClips(): Promise<{ clips: StudioClipSummary[] }> {
    return requestJson("/api/studio/clips");
  },

  studioGetClip(clipId: string): Promise<StudioClipState> {
    return requestJson(`/api/studio/clips/${encodeURIComponent(clipId)}`);
  },

  studioUpdateClip(
    clipId: string,
    payload: {
      words?: StudioWordItem[];
      subtitle_preset?: SubtitlePreset;
      overlays?: StudioOverlayItem[];
      lottie_overlays?: StudioLottieOverlayItem[];
      broll_cutaways?: StudioBrollCutawayItem[];
      watermark_path?: string | null;
      sound_design_options?: SoundDesignOptions | null;
      kinetic_theme?: KineticThemeId;
      kinetic_beats?: KineticBeat[];
      enable_color_grade?: boolean;
      render_fps?: number;
    },
  ): Promise<StudioClipState> {
    return requestJson(`/api/studio/clips/${encodeURIComponent(clipId)}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  },

  studioKineticDirect(
    clipId: string,
    payload?: {
      theme?: KineticThemeId;
      brief_text?: string;
    },
  ): Promise<{
    kinetic_theme: KineticThemeId;
    kinetic_beats: KineticBeat[];
    render_fps: number;
    enable_color_grade: boolean;
  }> {
    return requestJson(
      `/api/studio/clips/${encodeURIComponent(clipId)}/kinetic-direct`,
      {
        method: "POST",
        body: JSON.stringify(payload ?? {}),
      },
    );
  },

  studioRenderClip(clipId: string): Promise<{ job_id: string }> {
    return requestJson(`/api/studio/clips/${encodeURIComponent(clipId)}/render`, {
      method: "POST",
    });
  },

  studioCheckCompliance(
    clipId: string,
    payload: {
      brief_text?: string;
      watermark_path?: string | null;
      min_sec?: number | null;
      max_sec?: number | null;
      banned_words?: string[] | null;
    },
  ): Promise<StudioComplianceResult> {
    return requestJson(`/api/studio/clips/${encodeURIComponent(clipId)}/compliance`, {
      method: "POST",
      body: JSON.stringify({
        brief_text: payload.brief_text ?? "",
        watermark_path: payload.watermark_path ?? null,
        min_sec: payload.min_sec ?? null,
        max_sec: payload.max_sec ?? null,
        banned_words: payload.banned_words ?? null,
      }),
    });
  },

  listAssets(category?: AssetCategory): Promise<{ assets: AssetItem[] }> {
    return requestJson(buildAssetsListPath(category));
  },

  initStarterPack(): Promise<{ assets: AssetItem[] }> {
    return requestJson("/api/assets/starter-pack", {
      method: "POST",
    });
  },

  importAsset(
    category: AssetCategory,
    file: File,
    name?: string,
  ): Promise<AssetItem> {
    const form = new FormData();
    form.append("category", category);
    form.append("file", file);
    if (name && name.trim()) {
      form.append("name", name.trim());
    }
    return requestJson("/api/assets/import", {
      method: "POST",
      body: form,
    });
  },

  deleteAsset(assetId: string): Promise<{ deleted: boolean; id: string }> {
    return requestJson(`/api/assets/${encodeURIComponent(assetId)}`, {
      method: "DELETE",
    });
  },

  revealInFolder(filePath: string): Promise<{ ok: boolean; path: string }> {
    return requestJson("/api/system/reveal", {
      method: "POST",
      body: JSON.stringify({ path: filePath }),
    });
  },

  getStorageSummary(): Promise<StorageSummary> {
    return requestJson("/api/system/storage");
  },

  cleanupStorage(targets: CleanupTarget[]): Promise<StorageCleanupResult> {
    return requestJson("/api/system/cleanup", {
      method: "POST",
      body: JSON.stringify({ targets }),
    });
  },

  searchStockBroll(
    query: string,
    provider: StockBrollProvider,
  ): Promise<{ results: StockBrollResult[] }> {
    return requestJson(buildStockBrollPath(query, provider));
  },

  downloadStockBroll(downloadUrl: string, title: string): Promise<AssetItem> {
    return requestJson("/api/assets/stock-broll/download", {
      method: "POST",
      body: JSON.stringify({ download_url: downloadUrl, title }),
    });
  },

  listCharacters(): Promise<{ characters: CharacterProfile[] }> {
    return requestJson("/api/characters");
  },

  createCharacter(payload: CharacterProfileCreate): Promise<CharacterProfile> {
    return requestJson("/api/characters", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  deleteCharacter(characterId: string): Promise<{ deleted: boolean; id: string }> {
    return requestJson(`/api/characters/${encodeURIComponent(characterId)}`, {
      method: "DELETE",
    });
  },
};

export function revealInFolder(filePath: string): Promise<{ ok: boolean; path: string }> {
  return api.revealInFolder(filePath);
}

export function listAllStudioClips(): Promise<{ clips: StudioClipSummary[] }> {
  return api.listAllStudioClips();
}

export function deleteProject(projectId: string): Promise<{ deleted: boolean; id: string }> {
  return api.deleteProject(projectId);
}

export function deleteAsset(assetId: string): Promise<{ deleted: boolean; id: string }> {
  return api.deleteAsset(assetId);
}

export async function pollJobUntilDone(
  jobId: string,
  options?: {
    intervalMs?: number;
    timeoutMs?: number;
    onUpdate?: (job: JobRecord) => void;
  },
): Promise<JobRecord> {
  const intervalMs = options?.intervalMs ?? 1200;
  const timeoutMs = options?.timeoutMs ?? 3_600_000;
  let lastActivityAt = Date.now();
  let lastProgress = -1;

  while (true) {
    const job = await api.getJob(jobId);
    options?.onUpdate?.(job);
    if (
      job.status === "completed" ||
      job.status === "failed" ||
      job.status === "cancelled"
    ) {
      return job;
    }
    if (typeof job.progress === "number" && job.progress > lastProgress) {
      lastProgress = job.progress;
      lastActivityAt = Date.now();
    }
    if (Date.now() - lastActivityAt > timeoutMs) {
      throw new Error(`Timeout menunggu job ${jobId} selesai.`);
    }
    await new Promise((resolve) => setTimeout(resolve, intervalMs));
  }
}
