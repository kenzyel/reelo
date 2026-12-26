import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { SidecarManager } from "../src/sidecar";
import { startStaticServer } from "../src/static-server";

function isProcessAlive(pid: number): boolean {
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}

function rawHttpGet(baseUrl: string, rawPath: string): Promise<{ statusCode: number; body: string }> {
  const parsed = new URL(baseUrl);
  return new Promise((resolve, reject) => {
    const req = http.request(
      {
        hostname: parsed.hostname,
        port: Number(parsed.port),
        path: rawPath,
        method: "GET",
      },
      (res) => {
        let body = "";
        res.setEncoding("utf8");
        res.on("data", (chunk) => {
          body += chunk;
        });
        res.on("end", () => {
          resolve({ statusCode: res.statusCode ?? 0, body });
        });
      },
    );
    req.on("error", reject);
    req.end();
  });
}

describe("SidecarManager", () => {
  it("starts a child process and guarantees termination on stop()", async () => {
    const sidecar = new SidecarManager({
      command: process.execPath,
      args: ["-e", "setInterval(() => {}, 1000)"],
      healthUrl: null,
    });

    const pid = await sidecar.start();
    try {
      expect(pid).toBeGreaterThan(0);
      expect(sidecar.isRunning()).toBe(true);
      expect(isProcessAlive(pid)).toBe(true);
    } finally {
      await sidecar.stop();
    }

    expect(sidecar.isRunning()).toBe(false);
    expect(isProcessAlive(pid)).toBe(false);
  });

  it("drains large stdout (>100 KB) without deadlocking the child process", async () => {
    const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "reelo-stdout-test-"));
    const markerFile = path.join(tmpDir, "done.txt");
    const script = [
      "const fs = require('node:fs');",
      "const chunk = 'x'.repeat(1024);",
      "for (let i = 0; i < 160; i++) { process.stdout.write(chunk + '\\n'); }",
      "process.stdout.write('', () => {",
      `  fs.writeFileSync(${JSON.stringify(markerFile)}, 'ok', 'utf8');`,
      "});",
      "setInterval(() => {}, 1000);",
    ].join(" ");

    const sidecar = new SidecarManager({
      command: process.execPath,
      args: ["-e", script],
      healthUrl: null,
    });

    try {
      const pid = await sidecar.start();
      expect(pid).toBeGreaterThan(0);

      // Wait up to 3s for the child to finish writing >160 KB to stdout without blocking.
      const deadline = Date.now() + 3000;
      while (!fs.existsSync(markerFile) && Date.now() < deadline) {
        await new Promise((r) => setTimeout(r, 25));
      }
      expect(fs.existsSync(markerFile)).toBe(true);
      expect(fs.readFileSync(markerFile, "utf8")).toBe("ok");
    } finally {
      await sidecar.stop();
      fs.rmSync(tmpDir, { recursive: true, force: true });
    }
  });
});

describe("startStaticServer", () => {
  it("static server serves index.html, /clipper -> clipper.html, and blocks path traversal", async () => {
    const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "reelo-static-test-"));
    fs.writeFileSync(path.join(tmpDir, "index.html"), "<html><body>Reelo Home</body></html>", "utf8");
    fs.writeFileSync(path.join(tmpDir, "clipper.html"), "<html><body>Reelo Clipper</body></html>", "utf8");
    fs.mkdirSync(path.join(tmpDir, "_next", "static"), { recursive: true });
    fs.writeFileSync(path.join(tmpDir, "_next", "static", "app.js"), "console.log('reelo');", "utf8");

    const server = await startStaticServer(tmpDir);
    try {
      const homeRes = await fetch(`${server.url}/`);
      expect(homeRes.status).toBe(200);
      expect(await homeRes.text()).toContain("Reelo Home");

      const clipperRes = await fetch(`${server.url}/clipper`);
      expect(clipperRes.status).toBe(200);
      expect(await clipperRes.text()).toContain("Reelo Clipper");

      const clipperSlashRes = await fetch(`${server.url}/clipper/`);
      expect(clipperSlashRes.status).toBe(200);
      expect(await clipperSlashRes.text()).toContain("Reelo Clipper");

      const assetRes = await fetch(`${server.url}/_next/static/app.js`);
      expect(assetRes.status).toBe(200);
      expect(assetRes.headers.get("content-type")).toContain("javascript");

      const traversalRaw = await rawHttpGet(server.url, "/../../etc/passwd");
      expect([403, 404]).toContain(traversalRaw.statusCode);

      const traversalEncoded = await fetch(`${server.url}/%2e%2e/%2e%2e/etc/passwd`);
      expect([403, 404]).toContain(traversalEncoded.status);
    } finally {
      await server.close();
      fs.rmSync(tmpDir, { recursive: true, force: true });
    }
  });

  it("rejects a missing static web build directory with an actionable error", async () => {
    const missingDir = path.join(os.tmpdir(), `reelo-missing-out-${Date.now()}`);
    await expect(startStaticServer(missingDir)).rejects.toThrow(
      /Static web build not found.*npm run build:web.*REELO_DEV_WEB_URL/,
    );
  });
});
