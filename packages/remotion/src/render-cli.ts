import { createReadStream } from "node:fs";
import { readFile, stat } from "node:fs/promises";
import http from "node:http";
import type { AddressInfo } from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { bundle } from "@remotion/bundler";
import { renderMedia, selectComposition } from "@remotion/renderer";
import { OVERLAY_TEMPLATES } from "./types";
import type { ClipRenderProps } from "./types";

export { OVERLAY_TEMPLATES };

export type RenderCodec = "h264_nvenc" | "libx264";

export interface RenderCommandOptions {
  propsPath: string;
  outputPath: string;
  codec: RenderCodec;
}

export interface RenderExecutionResult {
  outputPath: string;
  codec: RenderCodec;
  fallbackUsed: boolean;
}

export interface LocalMediaServerHandle {
  url: string;
  close: () => Promise<void>;
}

export interface LocalAssetsServerHandle {
  urls: Record<string, string>;
  close: () => Promise<void>;
}

interface ServedAssetEntry {
  filePath: string;
  fileSize: number;
  contentType: string;
}

const MIME_TYPES: Record<string, string> = {
  ".mp4": "video/mp4",
  ".mov": "video/quicktime",
  ".mkv": "video/x-matroska",
  ".webm": "video/webm",
  ".m4v": "video/x-m4v",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".webp": "image/webp",
  ".svg": "image/svg+xml",
  ".gif": "image/gif",
  ".json": "application/json",
};

export function isLocalFilePath(src?: string): src is string {
  if (!src || !src.trim()) return false;
  const trimmed = src.trim();
  return (
    !/^https?:\/\//i.test(trimmed) &&
    !/^data:/i.test(trimmed) &&
    !trimmed.startsWith("{") &&
    !trimmed.startsWith("[")
  );
}

export function buildRenderCommandArgs(options: RenderCommandOptions): string[] {
  const baseArgs = [
    "--props",
    options.propsPath,
    "--output",
    options.outputPath,
    "-c:v",
    options.codec,
  ];
  if (options.codec === "h264_nvenc") {
    return [...baseArgs, "-preset", "p4", "-cq", "20", "-pix_fmt", "yuv420p"];
  }
  return [...baseArgs, "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p"];
}

export function applyNvencFfmpegOverride(
  args: string[],
  codec: RenderCodec
): string[] {
  if (codec !== "h264_nvenc") {
    return [...args];
  }
  const next = [...args];
  const codecIdx = next.indexOf("libx264");
  if (codecIdx !== -1) {
    next[codecIdx] = "h264_nvenc";
  }
  const crfIdx = next.indexOf("-crf");
  if (crfIdx !== -1) {
    next[crfIdx] = "-cq";
  }
  return next;
}

function serveFileWithRange(
  entry: ServedAssetEntry,
  req: http.IncomingMessage,
  res: http.ServerResponse
): void {
  const method = (req.method || "GET").toUpperCase();
  if (method !== "GET" && method !== "HEAD") {
    res.writeHead(405);
    res.end("Method Not Allowed");
    return;
  }

  const { filePath, fileSize, contentType } = entry;
  const rangeHeader = req.headers.range;
  if (rangeHeader) {
    const match = /^bytes=(\d*)-(\d*)$/.exec(rangeHeader.trim());
    if (!match) {
      res.writeHead(416, { "Content-Range": `bytes */${fileSize}` });
      res.end();
      return;
    }

    const start = match[1] ? Number.parseInt(match[1], 10) : 0;
    const end = match[2] ? Number.parseInt(match[2], 10) : fileSize - 1;

    if (
      Number.isNaN(start) ||
      Number.isNaN(end) ||
      start < 0 ||
      end >= fileSize ||
      start > end
    ) {
      res.writeHead(416, { "Content-Range": `bytes */${fileSize}` });
      res.end();
      return;
    }

    const chunkSize = end - start + 1;
    res.writeHead(206, {
      "Content-Range": `bytes ${start}-${end}/${fileSize}`,
      "Accept-Ranges": "bytes",
      "Content-Length": String(chunkSize),
      "Content-Type": contentType,
    });

    if (method === "HEAD") {
      res.end();
      return;
    }

    createReadStream(filePath, { start, end }).pipe(res);
    return;
  }

  res.writeHead(200, {
    "Accept-Ranges": "bytes",
    "Content-Length": String(fileSize),
    "Content-Type": contentType,
  });

  if (method === "HEAD") {
    res.end();
    return;
  }

  createReadStream(filePath).pipe(res);
}

export async function startLocalAssetsServer(
  assets: Record<string, string | undefined>
): Promise<LocalAssetsServerHandle> {
  const routes = new Map<string, ServedAssetEntry>();
  const keyToRoute = new Map<string, string>();

  for (const [key, rawPath] of Object.entries(assets)) {
    if (!isLocalFilePath(rawPath)) continue;
    const resolvedPath = path.resolve(rawPath);
    const fileStat = await stat(resolvedPath);
    const ext = path.extname(resolvedPath).toLowerCase() || ".bin";
    const contentType = MIME_TYPES[ext] || "application/octet-stream";
    const routePath = `/assets/${encodeURIComponent(key)}${ext}`;
    routes.set(routePath, {
      filePath: resolvedPath,
      fileSize: fileStat.size,
      contentType,
    });
    keyToRoute.set(key, routePath);
  }

  const server = http.createServer((req, res) => {
    const pathname = req.url ? req.url.split("?")[0] : "";
    const entry = routes.get(pathname);
    if (!entry) {
      res.writeHead(404);
      res.end("Not Found");
      return;
    }
    serveFileWithRange(entry, req, res);
  });

  await new Promise<void>((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => {
      server.off("error", reject);
      resolve();
    });
  });

  const addr = server.address() as AddressInfo;
  const urls: Record<string, string> = {};
  for (const [key, routePath] of keyToRoute.entries()) {
    urls[key] = `http://127.0.0.1:${addr.port}${routePath}`;
  }

  const close = () =>
    new Promise<void>((resolve, reject) => {
      server.close((err) => {
        if (err) reject(err);
        else resolve();
      });
    });

  return { urls, close };
}

export async function startLocalMediaServer(
  filePath: string
): Promise<LocalMediaServerHandle> {
  const resolvedPath = path.resolve(filePath);
  const fileStat = await stat(resolvedPath);
  const ext = path.extname(resolvedPath).toLowerCase() || ".mp4";
  const contentType = MIME_TYPES[ext] || "video/mp4";
  const routePath = `/video${ext}`;
  const entry: ServedAssetEntry = {
    filePath: resolvedPath,
    fileSize: fileStat.size,
    contentType,
  };

  const server = http.createServer((req, res) => {
    if (!req.url || req.url.split("?")[0] !== routePath) {
      res.writeHead(404);
      res.end("Not Found");
      return;
    }
    serveFileWithRange(entry, req, res);
  });

  await new Promise<void>((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => {
      server.off("error", reject);
      resolve();
    });
  });

  const addr = server.address() as AddressInfo;
  const url = `http://127.0.0.1:${addr.port}${routePath}`;
  const close = () =>
    new Promise<void>((resolve, reject) => {
      server.close((err) => {
        if (err) reject(err);
        else resolve();
      });
    });

  return { url, close };
}

export async function executeWithNvencFallback(
  preferredCodec: RenderCodec,
  runner: (codec: RenderCodec) => Promise<{ outputPath: string; codec: RenderCodec }>
): Promise<RenderExecutionResult> {
  try {
    const res = await runner(preferredCodec);
    return {
      outputPath: res.outputPath,
      codec: res.codec,
      fallbackUsed: false,
    };
  } catch (err) {
    if (preferredCodec !== "h264_nvenc") {
      throw err;
    }
    const fallbackRes = await runner("libx264");
    return {
      outputPath: fallbackRes.outputPath,
      codec: "libx264",
      fallbackUsed: true,
    };
  }
}

function parseCliArgs(argv: string[]): RenderCommandOptions {
  let propsPath = "";
  let outputPath = "";
  let codec: RenderCodec = "libx264";

  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === "--props" && argv[i + 1]) {
      propsPath = argv[++i];
    } else if (arg === "--output" && argv[i + 1]) {
      outputPath = argv[++i];
    } else if (arg === "--codec" && argv[i + 1]) {
      const value = argv[++i];
      codec = value === "h264_nvenc" ? "h264_nvenc" : "libx264";
    }
  }

  if (!propsPath || !outputPath) {
    throw new Error(
      "Usage: render-cli.ts --props <file.json> --output <out.mp4> [--codec h264_nvenc|libx264]"
    );
  }

  return { propsPath, outputPath, codec };
}

export function collectPropsLocalAssets(
  inputProps: ClipRenderProps
): Record<string, string | undefined> {
  const localAssets: Record<string, string | undefined> = {
    videoSrc: isLocalFilePath(inputProps.videoSrc) ? inputProps.videoSrc : undefined,
    watermarkSrc: isLocalFilePath(inputProps.watermarkSrc)
      ? inputProps.watermarkSrc
      : undefined,
    brollSrc: isLocalFilePath(inputProps.brollSrc) ? inputProps.brollSrc : undefined,
  };

  if (Array.isArray(inputProps.lottieOverlays)) {
    inputProps.lottieOverlays.forEach((overlay, idx) => {
      if (isLocalFilePath(overlay?.src)) {
        localAssets[`lottieOverlay_${idx}`] = overlay.src;
      }
    });
  }

  if (Array.isArray(inputProps.brollCutaways)) {
    inputProps.brollCutaways.forEach((cutaway, idx) => {
      if (isLocalFilePath(cutaway?.src)) {
        localAssets[`brollCutaway_${idx}`] = cutaway.src;
      }
    });
  }

  return localAssets;
}

export function applyServedAssetUrls(
  inputProps: ClipRenderProps,
  urls: Record<string, string>
): ClipRenderProps {
  const effectiveProps: ClipRenderProps = { ...inputProps };

  if (urls.videoSrc) {
    effectiveProps.videoSrc = urls.videoSrc;
  }
  if (urls.watermarkSrc) {
    effectiveProps.watermarkSrc = urls.watermarkSrc;
  }
  if (urls.brollSrc) {
    effectiveProps.brollSrc = urls.brollSrc;
  }
  if (Array.isArray(inputProps.lottieOverlays)) {
    effectiveProps.lottieOverlays = inputProps.lottieOverlays.map((overlay, idx) => {
      const servedUrl = urls[`lottieOverlay_${idx}`];
      return servedUrl ? { ...overlay, src: servedUrl } : overlay;
    });
  }
  if (Array.isArray(inputProps.brollCutaways)) {
    effectiveProps.brollCutaways = inputProps.brollCutaways.map((cutaway, idx) => {
      const servedUrl = urls[`brollCutaway_${idx}`];
      return servedUrl ? { ...cutaway, src: servedUrl } : cutaway;
    });
  }

  return effectiveProps;
}

export async function runRenderCli(argv: string[]): Promise<RenderExecutionResult> {
  const options = parseCliArgs(argv);
  const rawJson = await readFile(options.propsPath, "utf-8");
  const inputProps = JSON.parse(rawJson) as ClipRenderProps;

  if (!inputProps.segments || inputProps.segments.length === 0) {
    throw new Error("Timeline has no active words");
  }

  const localAssets = collectPropsLocalAssets(inputProps);

  let assetsServer: LocalAssetsServerHandle | null = null;
  let effectiveProps: ClipRenderProps = { ...inputProps };

  if (Object.values(localAssets).some(Boolean)) {
    assetsServer = await startLocalAssetsServer(localAssets);
    effectiveProps = applyServedAssetUrls(inputProps, assetsServer.urls);
  }

  try {
    const currentDir = path.dirname(fileURLToPath(import.meta.url));
    const entryPoint = path.join(currentDir, "Root.tsx");
    const serveUrl = await bundle({ entryPoint });

    const composition = await selectComposition({
      serveUrl,
      id: "ReeloClip",
      inputProps: effectiveProps as unknown as Record<string, unknown>,
    });

    return await executeWithNvencFallback(options.codec, async (codec) => {
      await renderMedia({
        composition,
        serveUrl,
        codec: "h264",
        outputLocation: options.outputPath,
        inputProps: effectiveProps as unknown as Record<string, unknown>,
        ffmpegOverride: ({ args }) => applyNvencFfmpegOverride(args, codec),
      });

      return { outputPath: options.outputPath, codec };
    });
  } finally {
    if (assetsServer) {
      await assetsServer.close();
    }
  }
}

const isMainModule = (() => {
  if (!process.argv[1]) return false;
  try {
    return path.resolve(process.argv[1]) === path.resolve(fileURLToPath(import.meta.url));
  } catch {
    return false;
  }
})();

if (isMainModule) {
  runRenderCli(process.argv.slice(2))
    .then((result) => {
      process.stdout.write(`${JSON.stringify(result)}\n`);
    })
    .catch((err: unknown) => {
      const message = err instanceof Error ? err.message : String(err);
      process.stderr.write(`${message}\n`);
      process.exitCode = 1;
    });
}
