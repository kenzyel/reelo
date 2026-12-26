import fs from "node:fs";
import http from "node:http";
import type { AddressInfo } from "node:net";
import path from "node:path";

export interface StaticServerHandle {
  url: string;
  port: number;
  close: () => Promise<void>;
}

const MIME_TYPES: Record<string, string> = {
  ".html": "text/html; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".mjs": "application/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".webp": "image/webp",
  ".ico": "image/x-icon",
  ".woff": "font/woff",
  ".woff2": "font/woff2",
  ".ttf": "font/ttf",
  ".txt": "text/plain; charset=utf-8",
  ".map": "application/json; charset=utf-8",
  ".mp4": "video/mp4",
  ".webm": "video/webm",
};

function getContentType(filePath: string): string {
  const ext = path.extname(filePath).toLowerCase();
  return MIME_TYPES[ext] ?? "application/octet-stream";
}

function isWithinRoot(rootDir: string, candidatePath: string): boolean {
  const normalizedRoot = path.resolve(rootDir);
  const normalizedCandidate = path.resolve(candidatePath);
  if (normalizedCandidate === normalizedRoot) {
    return true;
  }
  const rootWithSep = normalizedRoot.endsWith(path.sep)
    ? normalizedRoot
    : `${normalizedRoot}${path.sep}`;
  return normalizedCandidate.startsWith(rootWithSep);
}

function isExistingFile(filePath: string): boolean {
  try {
    return fs.statSync(filePath).isFile();
  } catch {
    return false;
  }
}

function hasTraversalSegment(rawPath: string): boolean {
  const segments = rawPath.split(/[\\/]/);
  return segments.some((seg) => seg === "..");
}

function resolveRequestedFile(rootDir: string, rawPathname: string): { status: number; filePath: string | null } {
  if (rawPathname.includes("\0") || hasTraversalSegment(rawPathname)) {
    return { status: 403, filePath: null };
  }

  let decoded: string;
  try {
    decoded = decodeURIComponent(rawPathname);
  } catch {
    return { status: 400, filePath: null };
  }

  if (decoded.includes("\0") || hasTraversalSegment(decoded)) {
    return { status: 403, filePath: null };
  }

  const trimmed = decoded.replace(/^\/+/, "").replace(/\/+$/, "");

  const candidates: string[] = [];
  if (trimmed === "") {
    candidates.push(path.join(rootDir, "index.html"));
  } else {
    candidates.push(path.join(rootDir, trimmed));
    if (!path.extname(trimmed)) {
      candidates.push(path.join(rootDir, `${trimmed}.html`));
      candidates.push(path.join(rootDir, trimmed, "index.html"));
    }
  }

  for (const candidate of candidates) {
    if (!isWithinRoot(rootDir, candidate)) {
      return { status: 403, filePath: null };
    }
    if (isExistingFile(candidate)) {
      return { status: 200, filePath: candidate };
    }
  }

  const notFoundPage = path.join(rootDir, "404.html");
  if (isExistingFile(notFoundPage)) {
    return { status: 404, filePath: notFoundPage };
  }
  return { status: 404, filePath: null };
}

export async function startStaticServer(outDir: string): Promise<StaticServerHandle> {
  const rootDir = path.resolve(outDir);
  if (!isExistingFile(path.join(rootDir, "index.html"))) {
    throw new Error(
      `Static web build not found at ${rootDir}. Run 'npm run build:web' first or set REELO_DEV_WEB_URL.`,
    );
  }

  const server = http.createServer((req, res) => {
    const method = (req.method ?? "GET").toUpperCase();
    if (method !== "GET" && method !== "HEAD") {
      res.writeHead(405, { "Content-Type": "text/plain; charset=utf-8" });
      res.end("Method Not Allowed");
      return;
    }

    const rawUrl = req.url ?? "/";
    const rawPathname = rawUrl.split("?")[0] ?? "/";
    const resolved = resolveRequestedFile(rootDir, rawPathname);

    if (!resolved.filePath) {
      res.writeHead(resolved.status, { "Content-Type": "text/plain; charset=utf-8" });
      res.end(resolved.status === 403 ? "Forbidden" : resolved.status === 400 ? "Bad Request" : "Not Found");
      return;
    }

    const contentType = getContentType(resolved.filePath);
    res.writeHead(resolved.status, {
      "Content-Type": contentType,
      "Cache-Control": resolved.filePath.includes(`${path.sep}_next${path.sep}`)
        ? "public, max-age=31536000, immutable"
        : "no-cache",
    });

    if (method === "HEAD") {
      res.end();
      return;
    }

    const stream = fs.createReadStream(resolved.filePath);
    stream.on("error", () => {
      if (!res.headersSent) {
        res.writeHead(500, { "Content-Type": "text/plain; charset=utf-8" });
      }
      res.end("Internal Server Error");
    });
    stream.pipe(res);
  });

  await new Promise<void>((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => {
      server.off("error", reject);
      resolve();
    });
  });

  const address = server.address() as AddressInfo | null;
  if (!address || typeof address.port !== "number") {
    throw new Error("Failed to bind local static server port.");
  }

  const port = address.port;
  const url = `http://127.0.0.1:${port}`;

  return {
    url,
    port,
    close: () =>
      new Promise<void>((resolve, reject) => {
        server.close((err) => {
          if (err) {
            reject(err);
          } else {
            resolve();
          }
        });
        server.closeAllConnections?.();
      }),
  };
}
