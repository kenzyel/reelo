import { mkdtemp, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { describe, expect, it } from "vitest";
import {
  MOTION_TEMPLATE_CATALOG,
  resolveOverlayTemplate,
} from "../src/components/overlays/catalog";
import {
  buildTimelineMap,
  computeReframeLayout,
  computeReframeObjectPosition,
  resolveDynamicReframe,
  resolveOverlayFrameWindow,
} from "../src/compositions/ReeloClip";
import { startLocalAssetsServer } from "../src/render-cli";
import { OVERLAY_TEMPLATES, type ReframeKeyframe } from "../src/types";

describe("Motion Graphics Catalog (32 Context-Aware Templates)", () => {
  it("contains 32 unique templates with 8 per niche (trading, edukasi, berita, review)", () => {
    expect(MOTION_TEMPLATE_CATALOG.length).toBeGreaterThanOrEqual(30);
    expect(MOTION_TEMPLATE_CATALOG).toHaveLength(32);

    const uniqueIds = new Set(MOTION_TEMPLATE_CATALOG.map((item) => item.id));
    expect(uniqueIds.size).toBe(32);
    expect(OVERLAY_TEMPLATES).toHaveLength(32);

    const countsByNiche = MOTION_TEMPLATE_CATALOG.reduce<Record<string, number>>(
      (acc, item) => {
        acc[item.niche] = (acc[item.niche] ?? 0) + 1;
        return acc;
      },
      {}
    );

    expect(countsByNiche).toEqual({
      trading: 8,
      edukasi: 8,
      berita: 8,
      review: 8,
    });
  });

  it("retains all 5 Fase 1 overlay template IDs in the catalog", () => {
    const catalogIds = new Set(MOTION_TEMPLATE_CATALOG.map((item) => item.id));
    const fase1Ids = [
      "CandlestickChart",
      "StatCounter",
      "PointCard",
      "HeadlineCallout",
      "ComparisonSplit",
    ] as const;

    for (const id of fase1Ids) {
      expect(catalogIds.has(id)).toBe(true);
    }
  });

  it("falls back cleanly to PointCard for unknown template names (Review Focus #3)", () => {
    expect(resolveOverlayTemplate("UnknownWidgetXYZ")).toBe("PointCard");
    expect(resolveOverlayTemplate("")).toBe("PointCard");
    expect(resolveOverlayTemplate("   ")).toBe("PointCard");
    expect(resolveOverlayTemplate("CandlestickChart")).toBe("CandlestickChart");
    expect(resolveOverlayTemplate("StarRatingCard")).toBe("StarRatingCard");
  });
});

describe("ReeloClip reframe single-crop & split-screen helpers", () => {
  it("clamps CSS objectPosition ratios strictly within [0, 100]%", () => {
    expect(computeReframeObjectPosition(0.5)).toBe("50% 50%");
    expect(computeReframeObjectPosition(0.25)).toBe("25% 50%");
    expect(computeReframeObjectPosition(-0.4)).toBe("0% 50%");
    expect(computeReframeObjectPosition(1.8)).toBe("100% 50%");
    expect(computeReframeObjectPosition(Number.NaN)).toBe("50% 50%");
    expect(computeReframeObjectPosition(undefined, 0.75)).toBe("75% 50%");
  });

  it("computes layout for center, single, and split_screen reframe modes", () => {
    expect(computeReframeLayout("center", 0.2, 0.8)).toEqual({
      mode: "center",
      primaryObjectPosition: "50% 50%",
    });

    expect(computeReframeLayout("single", 0.35, undefined)).toEqual({
      mode: "single",
      primaryObjectPosition: "35% 50%",
    });

    expect(computeReframeLayout("split_screen", -0.2, 1.4)).toEqual({
      mode: "split_screen",
      primaryObjectPosition: "0% 50%",
      secondaryObjectPosition: "100% 50%",
    });
  });

  it("falls back to static reframe values when keyframes are empty or undefined", () => {
    expect(resolveDynamicReframe(1.5, undefined, "single", 0.35, 0.8)).toEqual({
      mode: "single",
      cropXRatio: 0.35,
      secondaryCropXRatio: 0.8,
    });

    expect(resolveDynamicReframe(0.5, [], "center", 0.5)).toEqual({
      mode: "center",
      cropXRatio: 0.5,
      secondaryCropXRatio: 0.75,
    });
  });

  it("linearly interpolates cropXRatio at midpoint between single keyframes", () => {
    const keyframes: ReframeKeyframe[] = [
      { timeSec: 2, mode: "single", cropXRatio: 0.8 },
      { timeSec: 0, mode: "single", cropXRatio: 0.2 },
    ];

    expect(resolveDynamicReframe(-0.5, keyframes, "center", 0.5)).toEqual({
      mode: "single",
      cropXRatio: 0.2,
      secondaryCropXRatio: 0.75,
    });

    const mid = resolveDynamicReframe(1, keyframes, "center", 0.5);
    expect(mid.mode).toBe("single");
    expect(mid.cropXRatio).toBeCloseTo(0.5, 6);

    expect(resolveDynamicReframe(3, keyframes, "center", 0.5)).toEqual({
      mode: "single",
      cropXRatio: 0.8,
      secondaryCropXRatio: 0.75,
    });
  });

  it("handles mode transition from single to split_screen at t=2", () => {
    const keyframes: ReframeKeyframe[] = [
      { timeSec: 0, mode: "single", cropXRatio: 0.3, secondaryCropXRatio: null },
      { timeSec: 2, mode: "split_screen", cropXRatio: 0.2, secondaryCropXRatio: 0.8 },
      { timeSec: 4, mode: "split_screen", cropXRatio: 0.4, secondaryCropXRatio: 0.6 },
    ];

    const beforeTransition = resolveDynamicReframe(1, keyframes, "center", 0.5);
    expect(beforeTransition.mode).toBe("single");
    expect(beforeTransition.cropXRatio).toBeCloseTo(0.25, 6);

    expect(resolveDynamicReframe(2, keyframes, "center", 0.5)).toEqual({
      mode: "split_screen",
      cropXRatio: 0.2,
      secondaryCropXRatio: 0.8,
    });

    const afterTransitionMid = resolveDynamicReframe(3, keyframes, "center", 0.5);
    expect(afterTransitionMid.mode).toBe("split_screen");
    expect(afterTransitionMid.cropXRatio).toBeCloseTo(0.3, 6);
    expect(afterTransitionMid.secondaryCropXRatio).toBeCloseTo(0.7, 6);
  });
});

describe("Local assets HTTP server for videoSrc, watermarkSrc, and brollSrc", () => {
  it("serves local video, watermark PNG, and B-roll through one ephemeral server and closes cleanly", async () => {
    const tmpDir = await mkdtemp(path.join(os.tmpdir(), "reelo-assets-test-"));
    const videoPath = path.join(tmpDir, "main.mp4");
    const watermarkPath = path.join(tmpDir, "brand.png");
    const brollPath = path.join(tmpDir, "cutaway.mp4");

    await writeFile(videoPath, Buffer.from("MAINVIDEO0123456"));
    await writeFile(watermarkPath, Buffer.from([0x89, 0x50, 0x4e, 0x47]));
    await writeFile(brollPath, Buffer.from("BROLLDATA9876543"));

    const server = await startLocalAssetsServer({
      videoSrc: videoPath,
      watermarkSrc: watermarkPath,
      brollSrc: brollPath,
    });

    try {
      expect(server.urls.videoSrc).toMatch(/^http:\/\/127\.0\.0\.1:\d+\/assets\/videoSrc\.mp4$/);
      expect(server.urls.watermarkSrc).toMatch(
        /^http:\/\/127\.0\.0\.1:\d+\/assets\/watermarkSrc\.png$/
      );
      expect(server.urls.brollSrc).toMatch(/^http:\/\/127\.0\.0\.1:\d+\/assets\/brollSrc\.mp4$/);

      const wmResp = await fetch(server.urls.watermarkSrc);
      expect(wmResp.status).toBe(200);
      expect(wmResp.headers.get("content-type")).toBe("image/png");
      expect(Buffer.from(await wmResp.arrayBuffer())).toEqual(
        Buffer.from([0x89, 0x50, 0x4e, 0x47])
      );

      const brollRange = await fetch(server.urls.brollSrc, {
        headers: { Range: "bytes=0-4" },
      });
      expect(brollRange.status).toBe(206);
      expect(brollRange.headers.get("content-type")).toBe("video/mp4");
      expect(Buffer.from(await brollRange.arrayBuffer()).toString()).toBe("BROLL");
    } finally {
      await server.close();
      await rm(tmpDir, { recursive: true, force: true });
    }

    await expect(fetch(server.urls.watermarkSrc)).rejects.toThrow();
  });

  it("serves .json Lottie overlays with application/json and .mp4 B-roll cutaways with Range support", async () => {
    const tmpDir = await mkdtemp(path.join(os.tmpdir(), "reelo-lottie-broll-test-"));
    const lottiePath = path.join(tmpDir, "badge.json");
    const cutawayPath = path.join(tmpDir, "cutaway-1.mp4");
    const lottieJson = { fr: 30, w: 120, h: 120, op: 45, layers: [] };

    await writeFile(lottiePath, JSON.stringify(lottieJson), "utf-8");
    await writeFile(cutawayPath, Buffer.from("BROLL_CUTAWAY_STREAM"));

    const server = await startLocalAssetsServer({
      lottieOverlay_0: lottiePath,
      brollCutaway_0: cutawayPath,
    });

    try {
      expect(server.urls.lottieOverlay_0).toMatch(
        /^http:\/\/127\.0\.0\.1:\d+\/assets\/lottieOverlay_0\.json$/
      );
      expect(server.urls.brollCutaway_0).toMatch(
        /^http:\/\/127\.0\.0\.1:\d+\/assets\/brollCutaway_0\.mp4$/
      );

      const lottieResp = await fetch(server.urls.lottieOverlay_0);
      expect(lottieResp.status).toBe(200);
      expect(lottieResp.headers.get("content-type")).toBe("application/json");
      expect(await lottieResp.json()).toEqual(lottieJson);

      const cutawayResp = await fetch(server.urls.brollCutaway_0, {
        headers: { Range: "bytes=6-12" },
      });
      expect(cutawayResp.status).toBe(206);
      expect(cutawayResp.headers.get("content-type")).toBe("video/mp4");
      expect(cutawayResp.headers.get("accept-ranges")).toBe("bytes");
      expect(Buffer.from(await cutawayResp.arrayBuffer()).toString()).toBe("CUTAWAY");

      const timeline = buildTimelineMap([{ startSec: 2, endSec: 8 }], 30);
      expect(
        resolveOverlayFrameWindow(
          { startSec: 3.5, durationSec: 2.0 },
          timeline,
          30
        )
      ).toEqual({ fromFrame: 45, durationInFrames: 60 });
    } finally {
      await server.close();
      await rm(tmpDir, { recursive: true, force: true });
    }
  });
});
