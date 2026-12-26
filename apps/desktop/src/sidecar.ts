import { ChildProcess, execFile, spawn } from "node:child_process";

export interface SidecarOptions {
  command: string;
  args: string[];
  cwd?: string;
  env?: NodeJS.ProcessEnv;
  healthUrl: string | null;
  healthTimeoutMs?: number;
}

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function execTaskkill(pid: number, timeoutMs = 2500): Promise<void> {
  return new Promise((resolve) => {
    let settled = false;
    const finish = () => {
      if (!settled) {
        settled = true;
        resolve();
      }
    };

    const timer = setTimeout(finish, timeoutMs);
    execFile(
      "taskkill",
      ["/PID", String(pid), "/T", "/F"],
      { windowsHide: true, timeout: timeoutMs },
      () => {
        clearTimeout(timer);
        finish();
      },
    );
  });
}

export class SidecarManager {
  private readonly opts: SidecarOptions;
  private child: ChildProcess | null = null;
  private running = false;
  private stdoutTail = "";
  private stderrTail = "";
  private exitPromise: Promise<void> | null = null;

  constructor(opts: SidecarOptions) {
    this.opts = opts;
  }

  async start(): Promise<number> {
    if (this.isRunning() && this.child?.pid) {
      return this.child.pid;
    }

    this.stdoutTail = "";
    this.stderrTail = "";

    const child = spawn(this.opts.command, this.opts.args, {
      cwd: this.opts.cwd,
      env: this.opts.env ?? process.env,
      stdio: ["ignore", "pipe", "pipe"],
      windowsHide: true,
    });

    this.child = child;
    this.running = true;

    child.stdout?.on("data", (chunk: Buffer) => {
      this.stdoutTail = (this.stdoutTail + chunk.toString("utf8")).slice(-2000);
    });

    child.stderr?.on("data", (chunk: Buffer) => {
      this.stderrTail = (this.stderrTail + chunk.toString("utf8")).slice(-2000);
    });

    this.exitPromise = new Promise<void>((resolve) => {
      child.once("exit", () => {
        this.running = false;
        resolve();
      });
      child.once("error", () => {
        this.running = false;
        resolve();
      });
    });

    const pid = await new Promise<number>((resolve, reject) => {
      if (child.pid && child.pid > 0) {
        resolve(child.pid);
        return;
      }
      child.once("spawn", () => {
        if (child.pid && child.pid > 0) {
          resolve(child.pid);
        } else {
          reject(new Error(`Failed to obtain PID for sidecar: ${this.opts.command}`));
        }
      });
      child.once("error", (err) => {
        this.running = false;
        this.child = null;
        reject(err);
      });
    });

    if (this.opts.healthUrl) {
      await this.waitForHealth(this.opts.healthUrl, this.opts.healthTimeoutMs ?? 30_000);
    }

    return pid;
  }

  private async waitForHealth(healthUrl: string, timeoutMs: number): Promise<void> {
    const deadline = Date.now() + timeoutMs;

    while (Date.now() < deadline) {
      if (!this.isRunning()) {
        const detail = this.stderrTail.trim();
        throw new Error(
          `Sidecar exited before becoming healthy at ${healthUrl}${detail ? `: ${detail}` : ""}`,
        );
      }

      try {
        const res = await fetch(healthUrl, { signal: AbortSignal.timeout(1500) });
        if (res.status === 200) {
          return;
        }
      } catch {
        // Sidecar still starting up; retry until deadline.
      }

      await delay(200);
    }

    await this.stop();
    throw new Error(`Timed out after ${timeoutMs}ms waiting for sidecar health at ${healthUrl}`);
  }

  isRunning(): boolean {
    return (
      this.running &&
      this.child !== null &&
      this.child.exitCode === null &&
      this.child.signalCode === null
    );
  }

  async stop(): Promise<void> {
    const child = this.child;
    if (!child) {
      this.running = false;
      return;
    }

    const pid = child.pid;
    const exitWait = this.exitPromise ?? Promise.resolve();

    if (child.exitCode === null && child.signalCode === null) {
      try {
        child.kill();
      } catch {
        // Process may already be terminated.
      }

      await Promise.race([exitWait, delay(800)]);

      if (child.exitCode === null && child.signalCode === null) {
        if (process.platform === "win32" && pid && pid > 0) {
          // Force-terminate the entire Windows process tree if kill() did not exit promptly.
          await execTaskkill(pid, 2500);
        } else {
          try {
            child.kill("SIGKILL");
          } catch {
            // Process may already be terminated.
          }
        }
        await Promise.race([exitWait, delay(2000)]);
      }
    }

    this.running = false;
    this.child = null;
    this.exitPromise = null;
  }
}
