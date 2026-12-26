import { app, BrowserWindow, dialog, ipcMain } from "electron";
import fs from "node:fs";
import net from "node:net";
import path from "node:path";
import { SidecarManager } from "./sidecar";
import { startStaticServer, StaticServerHandle } from "./static-server";

let mainWindow: BrowserWindow | null = null;
let sidecar: SidecarManager | null = null;
let staticServer: StaticServerHandle | null = null;
let cleanupPromise: Promise<void> | null = null;
let isCleanedUp = false;

function findFreePort(): Promise<number> {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.unref();
    srv.on("error", reject);
    srv.listen(0, "127.0.0.1", () => {
      const addr = srv.address();
      if (!addr || typeof addr === "string") {
        srv.close(() => reject(new Error("Could not determine free port.")));
        return;
      }
      const { port } = addr;
      srv.close((err) => {
        if (err) {
          reject(err);
        } else {
          resolve(port);
        }
      });
    });
  });
}

function getRepoRoot(): string {
  // Compiled main.js lives at apps/desktop/dist/main.js -> repo root is 3 levels up.
  return path.resolve(__dirname, "..", "..", "..");
}

function resolveRemotionDir(): string {
  if (app.isPackaged) {
    return path.join(process.resourcesPath, "remotion");
  }
  return path.join(getRepoRoot(), "packages", "remotion");
}

function buildEngineEnv(engineDir: string): NodeJS.ProcessEnv {
  const existing = process.env.PYTHONPATH?.trim();
  const pythonPath = existing ? `${engineDir}${path.delimiter}${existing}` : engineDir;
  const remotionDir = resolveRemotionDir();
  const env: NodeJS.ProcessEnv = {
    ...process.env,
    PYTHONPATH: pythonPath,
    REELO_REMOTION_DIR: remotionDir,
  };

  const remotionNodeModules = path.join(remotionDir, "node_modules");
  if (fs.existsSync(remotionNodeModules)) {
    const existingNodePath = process.env.NODE_PATH?.trim();
    env.NODE_PATH = existingNodePath
      ? `${remotionNodeModules}${path.delimiter}${existingNodePath}`
      : remotionNodeModules;
  }

  return env;
}

function resolvePythonConfig(): { pythonBin: string; engineDir: string; env: NodeJS.ProcessEnv } {
  const overrideBin = process.env.REELO_PYTHON_BIN?.trim();
  if (app.isPackaged) {
    const engineDir = path.join(process.resourcesPath, "engine");
    const bundledVenvPython = path.join(engineDir, ".venv", "Scripts", "python.exe");
    const pythonBin =
      overrideBin || (fs.existsSync(bundledVenvPython) ? bundledVenvPython : "python");
    return { pythonBin, engineDir, env: buildEngineEnv(engineDir) };
  }

  const repoRoot = getRepoRoot();
  const engineDir = path.join(repoRoot, "services", "engine");
  const devVenvPython = path.join(engineDir, ".venv", "Scripts", "python.exe");
  const pythonBin =
    overrideBin || (fs.existsSync(devVenvPython) ? devVenvPython : "python");
  return { pythonBin, engineDir, env: buildEngineEnv(engineDir) };
}

function resolveWebOutDir(): string {
  if (app.isPackaged) {
    return path.join(process.resourcesPath, "web-out");
  }
  return path.join(getRepoRoot(), "apps", "web", "out");
}

async function cleanupResources(): Promise<void> {
  if (cleanupPromise) {
    return cleanupPromise;
  }

  cleanupPromise = (async () => {
    const tasks: Promise<unknown>[] = [];

    if (sidecar) {
      const activeSidecar = sidecar;
      sidecar = null;
      tasks.push(
        activeSidecar.stop().catch((err) => {
          console.error("[reelo-desktop] Failed to stop sidecar:", err);
        }),
      );
    }

    if (staticServer) {
      const activeServer = staticServer;
      staticServer = null;
      tasks.push(
        activeServer.close().catch((err) => {
          console.error("[reelo-desktop] Failed to close static server:", err);
        }),
      );
    }

    await Promise.all(tasks);
    isCleanedUp = true;
  })();

  return cleanupPromise;
}

function registerIpcHandlers(): void {
  ipcMain.handle("reelo:open-media-file", async () => {
    const result = await dialog.showOpenDialog({
      properties: ["openFile"],
      filters: [
        {
          name: "Media Files",
          extensions: ["mp4", "mov", "mkv", "webm", "avi", "mp3", "wav", "m4a", "png", "jpg", "jpeg", "webp"],
        },
        { name: "All Files", extensions: ["*"] },
      ],
    });
    if (result.canceled || result.filePaths.length === 0) {
      return null;
    }
    return result.filePaths[0];
  });

  ipcMain.handle("reelo:open-folder", async () => {
    const result = await dialog.showOpenDialog({
      properties: ["openDirectory"],
    });
    if (result.canceled || result.filePaths.length === 0) {
      return null;
    }
    return result.filePaths[0];
  });
}

async function createMainWindow(uiUrl: string, apiBaseUrl: string): Promise<void> {
  const win = new BrowserWindow({
    width: 1400,
    height: 900,
    minWidth: 1100,
    minHeight: 720,
    title: "Reelo Desktop",
    backgroundColor: "#0a0a0f",
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      additionalArguments: [`--reelo-api-url=${apiBaseUrl}`],
    },
  });

  mainWindow = win;
  win.on("closed", () => {
    if (mainWindow === win) {
      mainWindow = null;
    }
  });

  await win.loadURL(uiUrl);
}

async function bootstrap(): Promise<void> {
  registerIpcHandlers();

  let apiBaseUrl = process.env.REELO_API_BASE_URL?.trim() || "";
  if (process.env.REELO_SKIP_SIDECAR !== "1") {
    const apiPort = await findFreePort();
    apiBaseUrl = `http://127.0.0.1:${apiPort}`;
    const { pythonBin, engineDir, env } = resolvePythonConfig();

    sidecar = new SidecarManager({
      command: pythonBin,
      args: [
        "-m",
        "uvicorn",
        "reelo_engine.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        String(apiPort),
      ],
      cwd: engineDir,
      env,
      healthUrl: `${apiBaseUrl}/api/health/ping`,
      healthTimeoutMs: 30_000,
    });

    await sidecar.start();
  } else if (!apiBaseUrl) {
    apiBaseUrl = "http://127.0.0.1:8765";
  }

  let uiUrl = process.env.REELO_DEV_WEB_URL?.trim() || "";
  if (!uiUrl) {
    const outDir = resolveWebOutDir();
    staticServer = await startStaticServer(outDir);
    uiUrl = staticServer.url;
  }

  await createMainWindow(uiUrl, apiBaseUrl);
}

app.on("before-quit", (event) => {
  if (!isCleanedUp) {
    event.preventDefault();
    void cleanupResources().finally(() => {
      app.quit();
    });
  }
});

app.on("window-all-closed", () => {
  void cleanupResources().finally(() => {
    app.quit();
  });
});

for (const signal of ["SIGINT", "SIGTERM"] as const) {
  process.on(signal, () => {
    void cleanupResources().finally(() => {
      process.exit(0);
    });
  });
}

app
  .whenReady()
  .then(() => bootstrap())
  .catch((err) => {
    console.error("[reelo-desktop] Fatal startup error:", err);
    void cleanupResources().finally(() => {
      app.exit(1);
    });
  });
