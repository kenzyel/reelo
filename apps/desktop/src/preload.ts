import { contextBridge, ipcRenderer } from "electron";

function resolveApiBaseUrlFromArgs(): string {
  const prefix = "--reelo-api-url=";
  const arg = process.argv.find((item) => item.startsWith(prefix));
  if (arg) {
    const value = arg.slice(prefix.length).trim();
    if (value.length > 0) {
      return value;
    }
  }
  return process.env.REELO_API_BASE_URL?.trim() || "http://127.0.0.1:8765";
}

const apiBaseUrl = resolveApiBaseUrlFromArgs();

contextBridge.exposeInMainWorld("reelo", {
  apiBaseUrl,
  openMediaFile: (): Promise<string | null> => ipcRenderer.invoke("reelo:open-media-file"),
  openFolder: (): Promise<string | null> => ipcRenderer.invoke("reelo:open-folder"),
});
