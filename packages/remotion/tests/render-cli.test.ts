import { mkdtemp, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { describe, expect, it, vi } from "vitest";
import {
  applyNvencFfmpegOverride,
  applyServedAssetUrls,
  buildRenderCommandArgs,
  collectPropsLocalAssets,
  executeWithNvencFallback,
  OVERLAY_TEMPLATES,
  startLocalAssetsServer,
  startLocalMediaServer,
} from "../src/render-cli";
import {
  buildTimelineMap,
  resolveOverlayFrameWindow,
} from "../src/compositions/ReeloClip";
import type { BrollCutaway, ClipRenderProps, LottieOverlay } from "../src/types";

describe("Remotion render-cli and overlay registry", () => {
  it("registers all 32 context-aware overlay templates including all 5 Fase 1 IDs", () => {
    expect(OVERLAY_TEMPLATES).toHaveLength(32);
    expect(OVERLAY_TEMPLATES).toEqual(
      expect.arrayContaining([
        "CandlestickChart",
        "StatCounter",
        "PointCard",
        "HeadlineCallout",
        "ComparisonSplit",
      ])
    );
  });

  it("builds FFmpeg/render args with h264_nvenc when NVENC is enabled and libx264 otherwise", () => {
    const nvencArgs = buildRenderCommandArgs({
      propsPath: "props.json",
      outputPath: "out.mp4",
      codec: "h264_nvenc",
    });
    expect(nvencArgs).toContain("h264_nvenc");
    expect(nvencArgs).not.toContain("libx264");

    const cpuArgs = buildRenderCommandArgs({
      propsPath: "props.json",
      outputPath: "out.mp4",
      codec: "libx264",
    });
    expect(cpuArgs).toContain("libx264");
    expect(cpuArgs).not.toContain("h264_nvenc");
  });

  it("retries with libx264 when h264_nvenc render fails", async () => {
    const attempted: string[] = [];
    const runner = vi.fn(async (codec: "h264_nvenc" | "libx264") => {
      attempted.push(codec);
      if (codec === "h264_nvenc") {
        throw new Error("NVENC encoder initialization failed");
      }
      return { outputPath: "out.mp4", codec };
    });

    const result = await executeWithNvencFallback("h264_nvenc", runner);
    expect(attempted).toEqual(["h264_nvenc", "libx264"]);
    expect(result).toEqual({
      outputPath: "out.mp4",
      codec: "libx264",
      fallbackUsed: true,
    });
  });

  it("does not retry when libx264 is already selected and fails", async () => {
    const runner = vi.fn(async () => {
      throw new Error("Disk full");
    });

    await expect(executeWithNvencFallback("libx264", runner)).rejects.toThrow(
      "Disk full"
    );
    expect(runner).toHaveBeenCalledTimes(1);
  });

  it("translates libx264 -> h264_nvenc and -crf -> -cq via applyNvencFfmpegOverride", () => {
    const base = ["-i", "in.mp4", "-c:v", "libx264", "-crf", "18", "out.mp4"];
    const nvenc = applyNvencFfmpegOverride(base, "h264_nvenc");
    expect(nvenc).toEqual(["-i", "in.mp4", "-c:v", "h264_nvenc", "-cq", "18", "out.mp4"]);
    expect(base).toContain("libx264"); // original array not mutated

    const cpu = applyNvencFfmpegOverride(base, "libx264");
    expect(cpu).toEqual(base);
  });

  it("serves local media files over HTTP with Range support and closes cleanly", async () => {
    const tmpDir = await mkdtemp(path.join(os.tmpdir(), "reelo-media-test-"));
    const mediaPath = path.join(tmpDir, "sample.mp4");
    const payload = Buffer.from("0123456789ABCDEF");
    await writeFile(mediaPath, payload);

    const server = await startLocalMediaServer(mediaPath);
    try {
      expect(server.url).toMatch(/^http:\/\/127\.0\.0\.1:\d+\/video\.mp4$/);

      const fullResp = await fetch(server.url);
      expect(fullResp.status).toBe(200);
      expect(fullResp.headers.get("accept-ranges")).toBe("bytes");
      expect(Buffer.from(await fullResp.arrayBuffer()).toString()).toBe("0123456789ABCDEF");

      const rangeResp = await fetch(server.url, {
        headers: { Range: "bytes=2-5" },
      });
      expect(rangeResp.status).toBe(206);
      expect(rangeResp.headers.get("content-range")).toBe("bytes 2-5/16");
      expect(Buffer.from(await rangeResp.arrayBuffer()).toString()).toBe("2345");
    } finally {
      await server.close();
      await rm(tmpDir, { recursive: true, force: true });
    }

    await expect(fetch(server.url)).rejects.toThrow();
  });

  it("snaps overlay timing across deleted gaps and clamps duration to active frames", () => {
    const fps = 30;
    const timeline = buildTimelineMap(
      [
        { startSec: 10, endSec: 12 }, // frames 0..59 (60 frames)
        { startSec: 15, endSec: 17 }, // frames 60..119 (60 frames)
      ],
      fps
    );

    // Overlay starting inside deleted gap (13.0s) snaps to boundary at frame 60
    const gapWindow = resolveOverlayFrameWindow(
      {
        id: "ov-gap",
        template: "StatCounter",
        startSec: 13.0,
        durationSec: 1.5,
        title: "Gap Overlay",
        accentColor: "#22c55e",
      },
      timeline,
      fps
    );
    expect(gapWindow).toEqual({ fromFrame: 60, durationInFrames: 45 });

    // Overlay starting before first active segment (8.0s) snaps to frame 0
    const earlyWindow = resolveOverlayFrameWindow(
      {
        id: "ov-early",
        template: "HeadlineCallout",
        startSec: 8.0,
        durationSec: 10.0, // exceeds 120 total frames -> clamped to 120
        title: "Early Overlay",
        accentColor: "#f59e0b",
      },
      timeline,
      fps
    );
    expect(earlyWindow).toEqual({ fromFrame: 0, durationInFrames: 120 });
  });

  it("maps main-body overlays accurately when a Hook Re-ordering teaser is prepended", () => {
    const fps = 30;
    const timeline = buildTimelineMap(
      [
        { startSec: 25, endSec: 28 }, // prepended teaser: frames 0..89 (90 frames)
        { startSec: 10, endSec: 28 }, // main body: frames 90..629 (540 frames)
      ],
      fps
    );

    // Overlay at 12.0s in main body must land at frame 90 + 60 = 150 (NOT frame 0)
    const bodyWindow = resolveOverlayFrameWindow(
      {
        id: "ov-body",
        template: "CandlestickChart",
        startSec: 12.0,
        durationSec: 2.0,
        title: "Jebol Support",
        accentColor: "#22c55e",
      },
      timeline,
      fps
    );
    expect(bodyWindow).toEqual({ fromFrame: 150, durationInFrames: 60 });

    // Overlay at 26.0s must map to main body (frame 90 + 480 = 570), not the teaser
    const climaxWindow = resolveOverlayFrameWindow(
      {
        id: "ov-climax",
        template: "PointCard",
        startSec: 26.0,
        durationSec: 1.5,
        title: "Poin Utama",
        accentColor: "#3b82f6",
      },
      timeline,
      fps
    );
    expect(climaxWindow).toEqual({ fromFrame: 570, durationInFrames: 45 });
  });

  it("maps timed B-roll cutaways and Lottie overlays cleanly via resolveOverlayFrameWindow", () => {
    const fps = 30;
    const timeline = buildTimelineMap(
      [
        { startSec: 0, endSec: 3 }, // frames 0..89
        { startSec: 6, endSec: 10 }, // frames 90..209
      ],
      fps
    );

    const cutaway: BrollCutaway = {
      id: "broll-1",
      src: "/tmp/broll.mp4",
      startSec: 7.5,
      durationSec: 2.0,
    };
    expect(resolveOverlayFrameWindow(cutaway, timeline, fps)).toEqual({
      fromFrame: 135,
      durationInFrames: 60,
    });

    const gapCutaway: BrollCutaway = {
      id: "broll-gap",
      src: "/tmp/broll2.mp4",
      startSec: 4.5, // inside deleted gap 3..6 -> snaps to frame 90
      durationSec: 10.0, // clamped to remaining 120 frames
    };
    expect(resolveOverlayFrameWindow(gapCutaway, timeline, fps)).toEqual({
      fromFrame: 90,
      durationInFrames: 120,
    });

    const lottie: LottieOverlay = {
      id: "lottie-1",
      src: "/tmp/badge.json",
      startSec: 1.0,
      durationSec: 1.5,
      position: "top-right",
    };
    expect(resolveOverlayFrameWindow(lottie, timeline, fps)).toEqual({
      fromFrame: 30,
      durationInFrames: 45,
    });
  });

  it("collects and serves local lottieOverlays (.json) and brollCutaways (.mp4) while ignoring remote/inline srcs", async () => {
    const tmpDir = await mkdtemp(path.join(os.tmpdir(), "reelo-wave2-assets-"));
    const mainVideo = path.join(tmpDir, "main.mp4");
    const lottieFile = path.join(tmpDir, "sparkle.json");
    const cutawayFile = path.join(tmpDir, "cutaway1.mp4");

    const lottiePayload = JSON.stringify({
      v: "5.7.4",
      fr: 30,
      ip: 0,
      op: 60,
      w: 200,
      h: 200,
      layers: [],
    });

    await writeFile(mainVideo, Buffer.from("MAIN0123456789"));
    await writeFile(lottieFile, lottiePayload, "utf-8");
    await writeFile(cutawayFile, Buffer.from("CUTAWAY_MP4_BYTES"));

    const props: ClipRenderProps = {
      videoSrc: mainVideo,
      fps: 30,
      width: 1080,
      height: 1920,
      segments: [{ startSec: 0, endSec: 5 }],
      words: [],
      subtitlePreset: "hormozi",
      overlays: [],
      lottieOverlays: [
        {
          id: "l1",
          src: lottieFile,
          startSec: 0.5,
          durationSec: 2,
          position: "top-right",
        },
        {
          id: "l2",
          src: lottiePayload, // inline JSON must not be registered as local file
          startSec: 2.5,
          durationSec: 1,
          position: "center",
        },
      ],
      brollCutaways: [
        {
          id: "b1",
          src: cutawayFile,
          startSec: 1,
          durationSec: 2,
        },
        {
          id: "b2",
          src: "https://cdn.example.com/remote-broll.mp4",
          startSec: 3,
          durationSec: 1,
        },
      ],
    };

    const collected = collectPropsLocalAssets(props);
    expect(collected.videoSrc).toBe(mainVideo);
    expect(collected.lottieOverlay_0).toBe(lottieFile);
    expect(collected.lottieOverlay_1).toBeUndefined();
    expect(collected.brollCutaway_0).toBe(cutawayFile);
    expect(collected.brollCutaway_1).toBeUndefined();

    const server = await startLocalAssetsServer(collected);
    try {
      const effective = applyServedAssetUrls(props, server.urls);
      expect(effective.lottieOverlays?.[0].src).toMatch(
        /^http:\/\/127\.0\.0\.1:\d+\/assets\/lottieOverlay_0\.json$/
      );
      expect(effective.lottieOverlays?.[1].src).toBe(lottiePayload);
      expect(effective.brollCutaways?.[0].src).toMatch(
        /^http:\/\/127\.0\.0\.1:\d+\/assets\/brollCutaway_0\.mp4$/
      );
      expect(effective.brollCutaways?.[1].src).toBe(
        "https://cdn.example.com/remote-broll.mp4"
      );

      const lottieResp = await fetch(effective.lottieOverlays![0].src);
      expect(lottieResp.status).toBe(200);
      expect(lottieResp.headers.get("content-type")).toBe("application/json");
      expect(await lottieResp.json()).toEqual(JSON.parse(lottiePayload));

      const cutawayRange = await fetch(effective.brollCutaways![0].src, {
        headers: { Range: "bytes=0-6" },
      });
      expect(cutawayRange.status).toBe(206);
      expect(cutawayRange.headers.get("content-type")).toBe("video/mp4");
      expect(Buffer.from(await cutawayRange.arrayBuffer()).toString()).toBe("CUTAWAY");
    } finally {
      await server.close();
      await rm(tmpDir, { recursive: true, force: true });
    }
  });
});
