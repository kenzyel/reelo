"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  Ban,
  CheckCircle2,
  Cpu,
  DownloadCloud,
  HardDrive,
  KeyRound,
  Layers,
  Loader2,
  RefreshCw,
  Trash2,
  XCircle,
} from "lucide-react";
import {
  api,
  type CleanupTarget,
  type EngineModes,
  type EnvironmentHealth,
  type JobRecord,
  type ProviderName,
  type StorageSummary,
} from "@/lib/api";

type SettingsTab = "queue" | "engine" | "system";

const PROVIDERS: { id: ProviderName; label: string; hint: string }[] = [
  { id: "gemini", label: "Google Gemini", hint: "LLM, Vision & Veo Video AI BYOK" },
  { id: "groq", label: "Groq", hint: "Cloud Whisper STT super cepat" },
  { id: "deepgram", label: "Deepgram", hint: "Cloud STT akurasi tinggi" },
  { id: "openai", label: "OpenAI", hint: "LLM & Vision alternatif (gpt-4o-mini)" },
  { id: "elevenlabs", label: "ElevenLabs", hint: "Voiceover AI BYOK (opsional)" },
  { id: "fal", label: "Fal.ai", hint: "Generator video Kling/AI cloud (opsional)" },
  { id: "pexels", label: "Pexels", hint: "Stock B-roll gratis (opsional)" },
  { id: "pixabay", label: "Pixabay", hint: "Stock B-roll gratis alternatif (opsional)" },
];

const OLLAMA_REQUIRED_MODELS = ["qwen2.5:7b", "qwen2.5vl:7b"] as const;

const CLEANUP_OPTIONS: { id: CleanupTarget; label: string; desc: string }[] = [
  {
    id: "temp",
    label: "Cache & File Sementara",
    desc: "Aman dibersihkan kapan saja untuk membebaskan ruang sementara.",
  },
  {
    id: "media_raw",
    label: "Media VOD Mentah",
    desc: "Video sumber yang diunduh atau diunggah untuk proyek Clipper.",
  },
  {
    id: "exports_old",
    label: "Output Render & Export Lama",
    desc: "Hasil render MP4 sebelumnya. Database & vault tetap aman.",
  },
];

const STORAGE_SEGMENTS: {
  key: keyof StorageSummary["breakdown"];
  label: string;
  barClass: string;
  dotClass: string;
}[] = [
  { key: "media", label: "Media Mentah", barClass: "bg-violet-500", dotClass: "bg-violet-400" },
  { key: "exports", label: "Exports", barClass: "bg-emerald-500", dotClass: "bg-emerald-400" },
  { key: "assets", label: "Library Aset", barClass: "bg-amber-500", dotClass: "bg-amber-400" },
  { key: "voiceovers", label: "Voiceovers", barClass: "bg-zinc-400", dotClass: "bg-zinc-400" },
  { key: "generated_videos", label: "Video AI", barClass: "bg-rose-500", dotClass: "bg-rose-400" },
  { key: "other", label: "Lainnya", barClass: "bg-zinc-600", dotClass: "bg-zinc-500" },
];

const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/40";
const SURFACE = "rounded-xl border border-white/[0.07] bg-[#111114]";
const SUB_SURFACE = "rounded-lg border border-white/[0.06] bg-zinc-900/70";
const INPUT_CLS = `rounded-lg border border-white/[0.08] bg-[#09090B] text-xs text-zinc-100 placeholder-zinc-500 ${FOCUS_RING}`;
const PRIMARY_BTN = `inline-flex cursor-pointer items-center justify-center gap-1.5 rounded-lg bg-white text-xs font-semibold text-zinc-950 transition-colors hover:bg-zinc-200 disabled:cursor-not-allowed disabled:opacity-50 ${FOCUS_RING}`;
const SECONDARY_BTN = `inline-flex cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-white/[0.1] bg-zinc-900 text-xs font-medium text-zinc-200 transition-colors hover:bg-zinc-800 hover:text-white disabled:cursor-not-allowed disabled:opacity-50 ${FOCUS_RING}`;

export default function SettingsPage() {
  const [activeTab, setActiveTab] = useState<SettingsTab>("queue");

  const [jobs, setJobs] = useState<JobRecord[]>([]);
  const [storage, setStorage] = useState<StorageSummary | null>(null);
  const [selectedTargets, setSelectedTargets] = useState<CleanupTarget[]>(["temp"]);
  const [cleaningStorage, setCleaningStorage] = useState(false);
  const [cancellingJobId, setCancellingJobId] = useState<string | null>(null);

  const [modes, setModes] = useState<EngineModes>({
    stt: "local",
    llm: "local",
    vision: "local",
    tts: "local",
  });
  const [configuredProviders, setConfiguredProviders] = useState<
    Record<ProviderName, boolean>
  >({
    gemini: false,
    groq: false,
    deepgram: false,
    openai: false,
    elevenlabs: false,
    fal: false,
    pexels: false,
    pixabay: false,
  });
  const [keyDrafts, setKeyDrafts] = useState<Record<ProviderName, string>>({
    gemini: "",
    groq: "",
    deepgram: "",
    openai: "",
    elevenlabs: "",
    fal: "",
    pexels: "",
    pixabay: "",
  });
  const [health, setHealth] = useState<EnvironmentHealth | null>(null);

  const [loading, setLoading] = useState(true);
  const [pullingModel, setPullingModel] = useState<string | null>(null);
  const [savingKey, setSavingKey] = useState<ProviderName | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [jobList, settings, envHealth, storageRes] = await Promise.all([
        api.listJobs(),
        api.getSettings(),
        api.getEnvironmentHealth(),
        api.getStorageSummary().catch(() => null),
      ]);
      setJobs(jobList);
      setModes(settings.modes);
      setConfiguredProviders(settings.configured_providers);
      setHealth(envHealth);
      setStorage(storageRes);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Gagal memuat antrean GPU dan pengaturan dari engine lokal.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const activeJobsCount = jobs.filter(
    (job) => job.status === "queued" || job.status === "running",
  ).length;
  const hasActiveJobs = activeJobsCount > 0;

  // Auto-polling every 2.5s while any job is active
  useEffect(() => {
    if (!hasActiveJobs) return;
    let cancelled = false;
    const timer = setInterval(() => {
      void api
        .listJobs()
        .then((freshJobs) => {
          if (!cancelled) {
            setJobs(freshJobs);
          }
        })
        .catch(() => {
          // Keep current queue state on transient polling error
        });
    }, 2500);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [hasActiveJobs]);

  async function handleCancelJob(jobId: string) {
    setCancellingJobId(jobId);
    setError(null);
    setNotice(null);
    try {
      const updated = await api.cancelJob(jobId);
      setJobs((prev) => prev.map((j) => (j.id === jobId ? updated : j)));
      setNotice(`Job ${jobId.slice(0, 8)} dibatalkan.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal membatalkan job.");
    } finally {
      setCancellingJobId(null);
    }
  }

  function toggleCleanupTarget(target: CleanupTarget) {
    setSelectedTargets((prev) =>
      prev.includes(target) ? prev.filter((t) => t !== target) : [...prev, target],
    );
  }

  async function handleCleanupStorage() {
    if (selectedTargets.length === 0) return;
    setCleaningStorage(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.cleanupStorage(selectedTargets);
      const freshStorage = await api.getStorageSummary().catch(() => null);
      setStorage(freshStorage);
      setNotice(
        `Berhasil membersihkan ${res.deleted_files} file dan membebaskan ${res.freed_human}.`,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal membersihkan storage lokal.");
    } finally {
      setCleaningStorage(false);
    }
  }

  async function handleModeChange<K extends keyof EngineModes>(
    key: K,
    value: EngineModes[K],
  ) {
    setError(null);
    setNotice(null);
    try {
      const updated = await api.updateEngineModes({ [key]: value });
      setModes(updated.modes);
      setConfiguredProviders(updated.configured_providers);
      setNotice(`Mode engine ${key.toUpperCase()} diubah ke ${value}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memperbarui mode engine.");
    }
  }

  async function handleSaveApiKey(provider: ProviderName, clear = false) {
    setSavingKey(provider);
    setError(null);
    setNotice(null);
    try {
      const res = await api.updateApiKey(provider, clear ? "" : keyDrafts[provider].trim());
      setConfiguredProviders(res.configured_providers);
      setKeyDrafts((prev) => ({ ...prev, [provider]: "" }));
      setNotice(
        clear
          ? `API key ${provider} dihapus dari vault lokal.`
          : `API key ${provider} terenkripsi dan disimpan di vault lokal.`,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : `Gagal menyimpan API key ${provider}.`);
    } finally {
      setSavingKey(null);
    }
  }

  async function handlePullModel(model: string) {
    setPullingModel(model);
    setError(null);
    setNotice(null);
    try {
      await api.pullOllamaModel(model);
      setNotice(`Model Ollama ${model} berhasil diunduh.`);
      const envHealth = await api.getEnvironmentHealth();
      setHealth(envHealth);
    } catch (err) {
      setError(err instanceof Error ? err.message : `Gagal mengunduh model ${model}.`);
    } finally {
      setPullingModel(null);
    }
  }

  const configuredCount = Object.values(configuredProviders).filter(Boolean).length;
  const totalStorageBytes = storage?.total_bytes ?? 0;

  return (
    <div className="space-y-6">
      {/* Header */}
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-white">
            Pengaturan &amp; Sistem
          </h1>
          <p className="mt-1 text-xs text-zinc-400">
            Pantau antrean GPU real-time, kelola routing Local vs BYOK Vault, serta kesehatan sistem &amp; storage.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void loadAll()}
          className={`${SECONDARY_BTN} px-3.5 py-2`}
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Status
        </button>
      </header>

      {/* Segmented 3-Tab Switcher */}
      <nav
        aria-label="Tab Pengaturan"
        className="grid grid-cols-1 gap-1 rounded-xl border border-white/[0.07] bg-[#111114] p-1 sm:grid-cols-3"
      >
        {(
          [
            {
              id: "queue" as const,
              label: "Antrean GPU & Render",
              icon: Layers,
              badge: hasActiveJobs ? `${activeJobsCount} aktif` : `${jobs.length}`,
              badgeActive: hasActiveJobs,
            },
            {
              id: "engine" as const,
              label: "Engine & BYOK Vault",
              icon: Cpu,
              badge: `${configuredCount}/${PROVIDERS.length} key`,
              badgeActive: false,
            },
            {
              id: "system" as const,
              label: "Kesehatan Sistem & Storage",
              icon: HardDrive,
              badge: storage?.total_human ?? "—",
              badgeActive: false,
            },
          ] as const
        ).map((tab) => {
          const Icon = tab.icon;
          const isSelected = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`flex cursor-pointer items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-xs font-medium transition-colors ${FOCUS_RING} ${
                isSelected
                  ? "bg-white text-zinc-950 font-semibold"
                  : "text-zinc-400 hover:bg-zinc-900 hover:text-zinc-100"
              }`}
            >
              <Icon className="h-3.5 w-3.5 shrink-0" />
              <span className="truncate">{tab.label}</span>
              <span
                className={`rounded-md px-1.5 py-0.5 text-[10px] font-medium tabular-nums ${
                  isSelected
                    ? "bg-zinc-950/10 text-zinc-900"
                    : tab.badgeActive
                      ? "bg-amber-500/15 text-amber-400"
                      : "bg-zinc-800 text-zinc-400"
                }`}
              >
                {tab.badge}
              </span>
            </button>
          );
        })}
      </nav>

      {error && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-xs text-rose-300">
          {error}
        </div>
      )}

      {notice && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-xs text-emerald-300">
          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
          <span>{notice}</span>
        </div>
      )}

      {/* TAB 1: ANTREAN GPU & RENDER */}
      {activeTab === "queue" && (
        <section className={`${SURFACE} p-5`}>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <h2 className="text-sm font-semibold text-white">
                Antrean GPU &amp; Render ({jobs.length})
              </h2>
              {hasActiveJobs && (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-500/15 px-2.5 py-0.5 text-[10px] font-medium text-amber-400 ring-1 ring-amber-500/25">
                  <Loader2 className="h-3 w-3 animate-spin" />
                  Auto-polling 2.5d
                </span>
              )}
            </div>
            <span className="text-[11px] text-zinc-500">
              GPU Concurrency Limit: 1 (Aman untuk VRAM 6GB)
            </span>
          </div>

          {jobs.length === 0 ? (
            <div className="rounded-lg border border-dashed border-white/[0.08] bg-zinc-900/40 py-10 text-center text-xs text-zinc-500">
              Belum ada riwayat job render atau AI.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-white/[0.06] text-[11px] font-medium text-zinc-500">
                    <th className="py-2.5 pr-4">Job ID</th>
                    <th className="py-2.5 pr-4">Tipe</th>
                    <th className="py-2.5 pr-4">Worker</th>
                    <th className="py-2.5 pr-4">Status</th>
                    <th className="py-2.5 pr-4">Progress</th>
                    <th className="py-2.5 pr-4">Catatan / Error</th>
                    <th className="py-2.5 text-right">Aksi</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/[0.05]">
                  {jobs.map((job) => {
                    const pct = Math.min(100, Math.max(0, Math.round((job.progress ?? 0) * 100)));
                    const isActive = job.status === "queued" || job.status === "running";
                    return (
                      <tr key={job.id} className="text-zinc-200 transition-colors hover:bg-white/[0.02]">
                        <td className="py-3 pr-4 font-mono text-[11px] text-zinc-400">
                          {job.id.slice(0, 8)}
                        </td>
                        <td className="py-3 pr-4 font-medium text-white">{job.job_type}</td>
                        <td className="py-3 pr-4">
                          <span
                            className={`rounded-md px-2 py-0.5 text-[10px] font-semibold ${
                              job.requires_gpu
                                ? "bg-amber-500/15 text-amber-400 ring-1 ring-amber-500/20"
                                : "bg-zinc-800 text-zinc-300"
                            }`}
                          >
                            {job.requires_gpu ? "GPU" : "CPU"}
                          </span>
                        </td>
                        <td className="py-3 pr-4">
                          <span
                            className={`rounded-md px-2 py-0.5 text-[10px] font-semibold uppercase ${
                              job.status === "completed"
                                ? "bg-emerald-500/15 text-emerald-400"
                                : job.status === "failed"
                                  ? "bg-rose-500/15 text-rose-400"
                                  : job.status === "cancelled"
                                    ? "bg-amber-500/15 text-amber-400"
                                    : job.status === "running"
                                      ? "bg-violet-500/15 text-violet-400"
                                      : "bg-zinc-800 text-zinc-400"
                            }`}
                          >
                            {job.status}
                          </span>
                        </td>
                        <td className="py-3 pr-4">
                          <div className="flex min-w-[130px] items-center gap-2.5">
                            <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-zinc-800">
                              <div
                                className={`h-full rounded-full transition-all duration-300 ${
                                  job.status === "failed"
                                    ? "bg-rose-400"
                                    : job.status === "cancelled"
                                      ? "bg-amber-400"
                                      : job.status === "completed"
                                        ? "bg-emerald-400"
                                        : "bg-violet-400"
                                }`}
                                style={{ width: `${pct}%` }}
                              />
                            </div>
                            <span className="w-9 text-right font-mono text-[11px] tabular-nums text-zinc-300">
                              {pct}%
                            </span>
                          </div>
                        </td>
                        <td className="max-w-xs truncate py-3 pr-4 text-[11px] text-rose-400">
                          {job.error || "—"}
                        </td>
                        <td className="py-3 text-right">
                          {isActive ? (
                            <button
                              type="button"
                              disabled={cancellingJobId === job.id}
                              onClick={() => void handleCancelJob(job.id)}
                              className={`inline-flex cursor-pointer items-center gap-1 rounded-lg border border-rose-500/30 bg-rose-500/10 px-2.5 py-1 text-[11px] font-medium text-rose-400 transition-colors hover:bg-rose-500/20 disabled:opacity-50 ${FOCUS_RING}`}
                            >
                              {cancellingJobId === job.id ? (
                                <Loader2 className="h-3 w-3 animate-spin" />
                              ) : (
                                <Ban className="h-3 w-3" />
                              )}
                              Batalkan
                            </button>
                          ) : (
                            <span className="text-[11px] text-zinc-600">—</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {/* TAB 2: ENGINE & BYOK VAULT */}
      {activeTab === "engine" && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          <section className={`${SURFACE} space-y-4 p-5 lg:col-span-5`}>
            <div className="flex items-center gap-2">
              <Cpu className="h-4 w-4 text-violet-400" />
              <h2 className="text-sm font-semibold text-white">
                Routing Engine (Local vs BYOK)
              </h2>
            </div>

            <div className="space-y-3.5">
              <label className="block text-xs text-zinc-400">
                STT (Speech-to-Text)
                <select
                  value={modes.stt}
                  onChange={(e) =>
                    void handleModeChange("stt", e.target.value as EngineModes["stt"])
                  }
                  className={`mt-1.5 w-full cursor-pointer px-3 py-2 ${INPUT_CLS}`}
                >
                  <option value="local">Local (Faster-Whisper CUDA/CPU)</option>
                  <option value="groq">BYOK: Groq Whisper API</option>
                  <option value="deepgram">BYOK: Deepgram Nova</option>
                </select>
              </label>

              <label className="block text-xs text-zinc-400">
                LLM (Clipper Brief &amp; Affiliate Blueprint)
                <select
                  value={modes.llm}
                  onChange={(e) =>
                    void handleModeChange("llm", e.target.value as EngineModes["llm"])
                  }
                  className={`mt-1.5 w-full cursor-pointer px-3 py-2 ${INPUT_CLS}`}
                >
                  <option value="local">Local (Ollama qwen2.5:7b)</option>
                  <option value="gemini">BYOK: Google Gemini</option>
                  <option value="openai">BYOK: OpenAI</option>
                </select>
              </label>

              <label className="block text-xs text-zinc-400">
                Vision (Affiliate Visual Grounding)
                <select
                  value={modes.vision}
                  onChange={(e) =>
                    void handleModeChange("vision", e.target.value as EngineModes["vision"])
                  }
                  className={`mt-1.5 w-full cursor-pointer px-3 py-2 ${INPUT_CLS}`}
                >
                  <option value="local">Local (Ollama qwen2.5vl:7b)</option>
                  <option value="gemini">BYOK: Google Gemini Vision</option>
                  <option value="openai">BYOK: OpenAI Vision</option>
                </select>
              </label>

              <label className="block text-xs text-zinc-400">
                TTS (Voiceover Affiliate &amp; Narasi)
                <select
                  value={modes.tts}
                  onChange={(e) =>
                    void handleModeChange("tts", e.target.value as EngineModes["tts"])
                  }
                  className={`mt-1.5 w-full cursor-pointer px-3 py-2 ${INPUT_CLS}`}
                >
                  <option value="local">Edge-TTS (Gratis Lokal)</option>
                  <option value="elevenlabs">ElevenLabs (BYOK)</option>
                </select>
              </label>
            </div>
          </section>

          <section className={`${SURFACE} p-5 lg:col-span-7`}>
            <div className="mb-4 flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <KeyRound className="h-4 w-4 text-emerald-400" />
                <h2 className="text-sm font-semibold text-white">
                  BYOK API Key Vault
                </h2>
              </div>
              <span className="text-[11px] text-zinc-500">Terenkripsi Fernet Lokal</span>
            </div>

            <div className="space-y-2.5">
              {PROVIDERS.map((provider) => {
                const isConfigured = Boolean(configuredProviders[provider.id]);
                return (
                  <div
                    key={provider.id}
                    className={`${SUB_SURFACE} flex flex-wrap items-center gap-2.5 p-3`}
                  >
                    <div className="min-w-[160px] flex-1">
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-semibold text-white">
                          {provider.label}
                        </span>
                        <span
                          className={`rounded-md px-1.5 py-0.5 text-[10px] font-medium ${
                            isConfigured
                              ? "bg-emerald-500/15 text-emerald-400"
                              : "bg-zinc-800 text-zinc-400"
                          }`}
                        >
                          {isConfigured ? "Tersimpan" : "Kosong"}
                        </span>
                      </div>
                      <div className="mt-0.5 text-[11px] text-zinc-500">{provider.hint}</div>
                    </div>

                    <input
                      type="password"
                      value={keyDrafts[provider.id]}
                      onChange={(e) =>
                        setKeyDrafts((prev) => ({ ...prev, [provider.id]: e.target.value }))
                      }
                      placeholder={
                        isConfigured ? "•••••••• (isi untuk ganti)" : "Tempel API key..."
                      }
                      className={`w-44 px-2.5 py-1.5 ${INPUT_CLS}`}
                    />

                    <button
                      type="button"
                      disabled={savingKey === provider.id || !keyDrafts[provider.id].trim()}
                      onClick={() => void handleSaveApiKey(provider.id, false)}
                      className={`${PRIMARY_BTN} px-3 py-1.5`}
                    >
                      Simpan
                    </button>

                    {isConfigured && (
                      <button
                        type="button"
                        disabled={savingKey === provider.id}
                        onClick={() => void handleSaveApiKey(provider.id, true)}
                        className={`cursor-pointer rounded-lg border border-rose-500/30 bg-rose-500/10 px-2.5 py-1.5 text-xs font-medium text-rose-400 transition-colors hover:bg-rose-500/20 disabled:opacity-50 ${FOCUS_RING}`}
                      >
                        Hapus
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          </section>
        </div>
      )}

      {/* TAB 3: KESEHATAN SISTEM & STORAGE */}
      {activeTab === "system" && (
        <div className="space-y-5">
          {/* System Health & Ollama Models */}
          <section className={`${SURFACE} p-5`}>
            <div className="mb-4 flex items-center gap-2">
              <Activity className="h-4 w-4 text-emerald-400" />
              <h2 className="text-sm font-semibold text-white">
                Kesehatan Sistem &amp; Model Ollama Lokal
              </h2>
            </div>

            {health ? (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
                  {[
                    { label: "FFmpeg", ok: health.ffmpeg },
                    { label: "NVENC GPU", ok: health.nvenc },
                    { label: "CUDA", ok: health.cuda_available },
                    { label: "yt-dlp", ok: health.yt_dlp },
                    { label: "Faster-Whisper", ok: health.faster_whisper },
                    { label: "Ollama Server", ok: health.ollama_running },
                  ].map((item) => (
                    <div
                      key={item.label}
                      className={`${SUB_SURFACE} flex items-center justify-between px-3 py-2.5 text-xs`}
                    >
                      <span className="font-medium text-zinc-300">{item.label}</span>
                      {item.ok ? (
                        <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
                      ) : (
                        <XCircle className="h-4 w-4 shrink-0 text-rose-400" />
                      )}
                    </div>
                  ))}
                </div>

                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  {OLLAMA_REQUIRED_MODELS.map((model) => {
                    const ready = Boolean(health.required_models_ready?.[model]);
                    const isPulling = pullingModel === model;
                    return (
                      <div
                        key={model}
                        className={`${SUB_SURFACE} flex items-center justify-between gap-3 px-4 py-3`}
                      >
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="font-mono text-xs font-semibold text-white">
                              {model}
                            </span>
                            <span
                              className={`rounded-md px-1.5 py-0.5 text-[10px] font-medium ${
                                ready
                                  ? "bg-emerald-500/15 text-emerald-400"
                                  : "bg-amber-500/15 text-amber-400"
                              }`}
                            >
                              {ready ? "Siap" : "Belum Terpasang"}
                            </span>
                          </div>
                          <div className="mt-0.5 text-[11px] text-zinc-500">
                            {ready
                              ? "Terpasang dan siap digunakan offline"
                              : "Unduh model ke Ollama lokal"}
                          </div>
                        </div>

                        <button
                          type="button"
                          disabled={isPulling}
                          onClick={() => void handlePullModel(model)}
                          className={`${SECONDARY_BTN} px-3 py-1.5`}
                        >
                          {isPulling ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin text-amber-400" />
                          ) : (
                            <DownloadCloud className="h-3.5 w-3.5 text-zinc-300" />
                          )}
                          {isPulling
                            ? "Mengunduh..."
                            : ready
                              ? "Pull Ulang"
                              : `ollama pull ${model}`}
                        </button>
                      </div>
                    );
                  })}
                </div>
              </div>
            ) : (
              <div className="text-xs text-zinc-500">Memeriksa dependensi lokal...</div>
            )}
          </section>

          {/* Visual Storage Bar & Cache Cleaner */}
          <section className={`${SURFACE} p-5`}>
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <HardDrive className="h-4 w-4 text-zinc-300" />
                <h2 className="text-sm font-semibold text-white">
                  Storage &amp; Cache Lokal
                </h2>
              </div>
              {storage && (
                <span className="rounded-md border border-white/[0.08] bg-zinc-900 px-2.5 py-1 font-mono text-xs font-semibold tabular-nums text-white">
                  Total Terpakai: {storage.total_human}
                </span>
              )}
            </div>

            {storage ? (
              <div className="space-y-4">
                {/* Visual Proportional Storage Bar */}
                <div className="space-y-2">
                  <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-zinc-900">
                    {totalStorageBytes > 0 ? (
                      STORAGE_SEGMENTS.map((seg) => {
                        const bytes = storage.breakdown[seg.key]?.bytes ?? 0;
                        const pct = (bytes / totalStorageBytes) * 100;
                        if (pct <= 0) return null;
                        return (
                          <div
                            key={seg.key}
                            style={{ width: `${Math.max(pct, 1.5)}%` }}
                            className={`${seg.barClass} transition-all duration-300`}
                            title={`${seg.label}: ${storage.breakdown[seg.key]?.human ?? "0 MB"}`}
                          />
                        );
                      })
                    ) : (
                      <div className="h-full w-full bg-zinc-800" />
                    )}
                  </div>

                  <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
                    {STORAGE_SEGMENTS.map((seg) => {
                      const info = storage.breakdown[seg.key];
                      return (
                        <div key={seg.key} className={`${SUB_SURFACE} p-3`}>
                          <div className="flex items-center gap-1.5 text-[11px] text-zinc-400">
                            <span className={`h-2 w-2 rounded-full ${seg.dotClass}`} />
                            <span className="truncate">{seg.label}</span>
                          </div>
                          <div className="mt-1 font-mono text-xs font-semibold tabular-nums text-white">
                            {info?.human ?? "0.00 MB"}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>

                {/* Cache Cleaner */}
                <div className={`${SUB_SURFACE} p-4`}>
                  <div className="mb-3 text-xs font-medium text-zinc-200">
                    Pilih Target Pembersihan (Database &amp; API Key Vault selalu terlindungi)
                  </div>
                  <div className="grid grid-cols-1 gap-2.5 md:grid-cols-3">
                    {CLEANUP_OPTIONS.map((opt) => {
                      const checked = selectedTargets.includes(opt.id);
                      return (
                        <label
                          key={opt.id}
                          className={`flex cursor-pointer items-start gap-2.5 rounded-lg border p-3 transition-colors ${
                            checked
                              ? "border-white/25 bg-zinc-800/80"
                              : "border-white/[0.06] bg-[#111114] hover:border-white/[0.12]"
                          }`}
                        >
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() => toggleCleanupTarget(opt.id)}
                            className={`mt-0.5 h-4 w-4 cursor-pointer accent-white ${FOCUS_RING}`}
                          />
                          <div>
                            <div className="text-xs font-medium text-white">{opt.label}</div>
                            <div className="mt-0.5 text-[11px] text-zinc-400">{opt.desc}</div>
                          </div>
                        </label>
                      );
                    })}
                  </div>

                  <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                    <span className="truncate font-mono text-[11px] text-zinc-500">
                      Lokasi: {storage.appdata_dir}
                    </span>
                    <button
                      type="button"
                      disabled={cleaningStorage || selectedTargets.length === 0}
                      onClick={() => void handleCleanupStorage()}
                      className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2 text-xs font-medium text-rose-400 transition-colors hover:bg-rose-500/20 disabled:cursor-not-allowed disabled:opacity-50 ${FOCUS_RING}`}
                    >
                      {cleaningStorage ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Trash2 className="h-3.5 w-3.5" />
                      )}
                      Bersihkan Cache / Media Mentah
                    </button>
                  </div>
                </div>
              </div>
            ) : (
              <div className="text-xs text-zinc-500">Memuat ringkasan storage lokal...</div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
