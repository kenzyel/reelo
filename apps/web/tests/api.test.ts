import { afterEach, describe, expect, it } from "vitest";
import {
  api,
  buildApiUrl,
  buildAssetsListPath,
  buildBatchExportPayload,
  buildStockBrollPath,
  deleteAsset,
  deleteProject,
  formatSceneCopyText,
  listAllStudioClips,
  mediaStreamUrl,
  resolveApiBaseUrl,
  revealInFolder,
  type SceneBlueprint,
} from "../src/lib/api";
import {
  getMotionTemplate,
  getTemplatesByNiche,
  MOTION_TEMPLATE_NICHES,
  MOTION_TEMPLATES,
} from "../src/lib/templates";
import {
  buildActivePlaybackSegments,
  findNextActiveTime,
  isPastActiveSegments,
} from "../src/lib/studio-playback";

const originalEnvBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL;
const originalWindow = (globalThis as { window?: unknown }).window;

afterEach(() => {
  if (originalEnvBaseUrl === undefined) {
    delete process.env.NEXT_PUBLIC_API_BASE_URL;
  } else {
    process.env.NEXT_PUBLIC_API_BASE_URL = originalEnvBaseUrl;
  }

  if (originalWindow === undefined) {
    delete (globalThis as { window?: unknown }).window;
  } else {
    (globalThis as { window?: unknown }).window = originalWindow;
  }
});

describe("resolveApiBaseUrl", () => {
  it("falls back to http://127.0.0.1:8765 when neither window.reelo nor env is set", () => {
    delete process.env.NEXT_PUBLIC_API_BASE_URL;
    delete (globalThis as { window?: unknown }).window;

    expect(resolveApiBaseUrl()).toBe("http://127.0.0.1:8765");
  });

  it("uses NEXT_PUBLIC_API_BASE_URL when window.reelo is absent", () => {
    delete (globalThis as { window?: unknown }).window;
    process.env.NEXT_PUBLIC_API_BASE_URL = "http://127.0.0.1:9999/";

    expect(resolveApiBaseUrl()).toBe("http://127.0.0.1:9999");
  });

  it("prefers window.reelo.apiBaseUrl over NEXT_PUBLIC_API_BASE_URL", () => {
    process.env.NEXT_PUBLIC_API_BASE_URL = "http://127.0.0.1:9999";
    (globalThis as { window?: unknown }).window = {
      reelo: { apiBaseUrl: "http://127.0.0.1:45678/" },
    };

    expect(resolveApiBaseUrl()).toBe("http://127.0.0.1:45678");
  });
});

describe("buildApiUrl", () => {
  it("joins base URL and relative API path without duplicate slashes", () => {
    delete process.env.NEXT_PUBLIC_API_BASE_URL;
    (globalThis as { window?: unknown }).window = {
      reelo: { apiBaseUrl: "http://127.0.0.1:8765/" },
    };

    expect(buildApiUrl("/api/projects")).toBe("http://127.0.0.1:8765/api/projects");
    expect(buildApiUrl("api/jobs/job-123")).toBe("http://127.0.0.1:8765/api/jobs/job-123");
  });
});

describe("formatSceneCopyText", () => {
  it("formats a scene blueprint with EN prompt, Foto #N reference, guardrails, negative prompt, VO ID, and CTA", () => {
    const scene: SceneBlueprint = {
      scene_number: 2,
      timing: "00:03 - 00:07",
      reference_image_index: 2,
      master_visual_prompt_en:
        "Close-up handheld shot of matte sage ceramic tumbler on sunlit wooden desk, natural steam rising.",
      physics_guardrails: "Keep lid alignment solid and preserve exact logo placement.",
      negative_prompt: "blurry text, extra fingers, warped logo, plastic sheen",
      audio_sfx_vo_id:
        "SFX: clink lembut. VO: Lihat finishing matte-nya, nggak licin sama sekali pas digenggam!",
      text_overlay_cta: "Anti bocor 12 jam • Cek keranjang kuning!",
    };

    const formatted = formatSceneCopyText(scene);

    expect(formatted).toContain("Scene 2 (00:03 - 00:07)");
    expect(formatted).toContain("Foto #2");
    expect(formatted).toContain(scene.master_visual_prompt_en);
    expect(formatted).toContain(scene.physics_guardrails);
    expect(formatted).toContain(scene.negative_prompt);
    expect(formatted).toContain(scene.audio_sfx_vo_id);
    expect(formatted).toContain(scene.text_overlay_cta);
  });
});

describe("MOTION_TEMPLATES catalog (Phase 2)", () => {
  it("contains exactly 32 unique motion graphics templates with 8 per niche", () => {
    expect(MOTION_TEMPLATES).toHaveLength(32);

    const ids = new Set(MOTION_TEMPLATES.map((t) => t.id));
    expect(ids.size).toBe(32);

    expect(MOTION_TEMPLATE_NICHES.map((n) => n.id)).toEqual([
      "trading",
      "edukasi",
      "berita",
      "review",
    ]);

    for (const niche of ["trading", "edukasi", "berita", "review"] as const) {
      expect(getTemplatesByNiche(niche)).toHaveLength(8);
    }
  });

  it("includes both legacy Phase 1 and Phase 2 template IDs with valid metadata", () => {
    expect(getMotionTemplate("CandlestickChart")?.niche).toBe("trading");
    expect(getMotionTemplate("RiskRewardMeter")?.niche).toBe("trading");
    expect(getMotionTemplate("StepChecklist")?.niche).toBe("edukasi");
    expect(getMotionTemplate("BreakingNewsTicker")?.niche).toBe("berita");
    expect(getMotionTemplate("AffiliateCtaBanner")?.niche).toBe("review");
  });
});

describe("Phase 2 API URL & payload builders", () => {
  it("builds assets list path with optional category query param", () => {
    expect(buildAssetsListPath()).toBe("/api/assets");
    expect(buildAssetsListPath("watermark")).toBe("/api/assets?category=watermark");
  });

  it("builds stock B-roll search path with encoded query and provider", () => {
    expect(buildStockBrollPath("coffee shop morning", "pexels")).toBe(
      "/api/assets/stock-broll?query=coffee%20shop%20morning&provider=pexels",
    );
    expect(buildStockBrollPath("jakarta", "pixabay")).toBe(
      "/api/assets/stock-broll?query=jakarta&provider=pixabay",
    );
  });

  it("builds batch export payload matching backend BatchExportRequest schema", () => {
    const payload = buildBatchExportPayload({
      clip_ids: ["clip-1", "clip-2"],
      brief_text: "Wajib watermark, 30-60 detik",
      watermark_path: "C:/assets/wm.png",
      enable_auto_sfx: true,
      enable_bgm_ducking: true,
      enable_auto_bleep: true,
    });

    expect(payload).toEqual({
      clip_ids: ["clip-1", "clip-2"],
      brief_text: "Wajib watermark, 30-60 detik",
      watermark_path: "C:/assets/wm.png",
      enable_auto_sfx: true,
      enable_bgm_ducking: true,
      enable_auto_bleep: true,
    });
  });

  it("exposes all Phase 2 API client methods", () => {
    expect(typeof api.clipperStartReframe).toBe("function");
    expect(typeof api.clipperGetReframe).toBe("function");
    expect(typeof api.clipperStartBatchExport).toBe("function");
    expect(typeof api.getBatchExport).toBe("function");
    expect(typeof api.studioCheckCompliance).toBe("function");
    expect(typeof api.listAssets).toBe("function");
    expect(typeof api.initStarterPack).toBe("function");
    expect(typeof api.importAsset).toBe("function");
    expect(typeof api.searchStockBroll).toBe("function");
    expect(typeof api.listCharacters).toBe("function");
    expect(typeof api.createCharacter).toBe("function");
    expect(typeof api.deleteCharacter).toBe("function");
    expect(typeof api.affiliateReviewMining).toBe("function");
    expect(typeof api.affiliateComplianceCheck).toBe("function");
    expect(typeof api.affiliateGenerateVoiceover).toBe("function");
    expect(typeof api.affiliateSendToStudio).toBe("function");
  });
});

describe("mediaStreamUrl & Wave 3 API helpers", () => {
  it("encodes Windows file paths with backslashes and spaces for /api/media/stream", () => {
    delete process.env.NEXT_PUBLIC_API_BASE_URL;
    (globalThis as { window?: unknown }).window = {
      reelo: { apiBaseUrl: "http://127.0.0.1:8765/" },
    };

    const winPath = "C:\\Users\\demo-user\\AppData\\Local\\Reelo\\renders\\klip viral 01.mp4";
    const url = mediaStreamUrl(winPath);

    expect(url).toBe(
      `http://127.0.0.1:8765/api/media/stream?path=${encodeURIComponent(winPath)}`,
    );
    expect(url).toContain("%5C");
    expect(url).toContain("%20");
    expect(url).not.toContain(" ");
  });

  it("exposes Wave 3 API client methods and named helpers", () => {
    expect(typeof api.revealInFolder).toBe("function");
    expect(typeof api.listAllStudioClips).toBe("function");
    expect(typeof api.deleteProject).toBe("function");
    expect(typeof api.deleteAsset).toBe("function");
    expect(typeof revealInFolder).toBe("function");
    expect(typeof listAllStudioClips).toBe("function");
    expect(typeof deleteProject).toBe("function");
    expect(typeof deleteAsset).toBe("function");
  });

  it("exposes v1.0 Pro Wave 1/3 API client methods", () => {
    expect(typeof api.cancelJob).toBe("function");
    expect(typeof api.listBriefPresets).toBe("function");
    expect(typeof api.createBriefPreset).toBe("function");
    expect(typeof api.deleteBriefPreset).toBe("function");
    expect(typeof api.listBrandProfiles).toBe("function");
    expect(typeof api.createBrandProfile).toBe("function");
    expect(typeof api.deleteBrandProfile).toBe("function");
    expect(typeof api.downloadStockBroll).toBe("function");
    expect(typeof api.getStorageSummary).toBe("function");
    expect(typeof api.cleanupStorage).toBe("function");
    expect(typeof api.affiliateGenerateSceneVideo).toBe("function");
  });
});

describe("studio-playback jump-cut helpers", () => {
  it("merges adjacent non-deleted words and leaves gaps for deleted words", () => {
    const words = [
      { word: "Halo", start: 10.0, end: 10.4, deleted: false },
      { word: "semua", start: 10.5, end: 11.0, deleted: false },
      { word: "umm", start: 11.1, end: 13.0, deleted: true },
      { word: "lanjut", start: 13.2, end: 14.0, deleted: false },
    ];
    const segments = buildActivePlaybackSegments(words, 10, 15);
    expect(segments).toEqual([
      { start: 10.0, end: 11.0 },
      { start: 13.2, end: 14.0 },
    ]);
  });

  it("jumps forward to next active segment when currentTime enters a deleted gap", () => {
    const segments = [
      { start: 10.0, end: 11.0 },
      { start: 13.2, end: 14.0 },
    ];

    expect(findNextActiveTime(9.5, segments)).toBe(10.0);
    expect(findNextActiveTime(10.4, segments)).toBeNull();
    expect(findNextActiveTime(11.1, segments)).toBe(13.2);
    expect(findNextActiveTime(13.5, segments)).toBeNull();
    expect(findNextActiveTime(14.1, segments)).toBeNull();
    expect(isPastActiveSegments(13.5, segments)).toBe(false);
    expect(isPastActiveSegments(14.0, segments)).toBe(true);
  });
});
