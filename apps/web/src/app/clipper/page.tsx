"use client";

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  Bookmark,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clapperboard,
  Copy,
  Crop,
  Film,
  FolderOpen,
  Layers,
  Link2,
  Loader2,
  Play,
  Save,
  Scissors,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import {
  api,
  mediaStreamUrl,
  pollJobUntilDone,
  revealInFolder,
  type AssetItem,
  type BatchExportRecord,
  type BriefPreset,
  type Clip,
  type CookiesStatus,
  type Project,
  type ReframePlan,
  type SubtitlePreset,
  type TranscriptResult,
} from "@/lib/api";

type DurationPreset = "micro" | "standard" | "deep";

const DURATION_PRESETS: Record<
  DurationPreset,
  { label: string; min: number; max: number }
> = {
  micro: { label: "15–30s", min: 15, max: 30 },
  standard: { label: "30–60s", min: 30, max: 60 },
  deep: { label: "60–90s", min: 60, max: 90 },
};

const CLIP_COUNT_OPTIONS = [3, 5, 10, 15, 20] as const;

const SUBTITLE_OPTIONS: { value: SubtitlePreset; label: string }[] = [
  { value: "hormozi", label: "Sub: Hormozi" },
  { value: "ali_abdaal", label: "Sub: Ali Abdaal" },
  { value: "minimalis", label: "Sub: Minimalis" },
  { value: "karaoke", label: "Sub: Karaoke" },
];

const HOOK_STYLE_OPTIONS: { value: string; label: string }[] = [
  { value: "Edukatif/Fakta Mengejutkan", label: "Hook: Edukatif" },
  { value: "Kontroversi/Opini Tegas", label: "Hook: Kontroversi" },
  { value: "Storytelling/Emosional", label: "Hook: Storytelling" },
  { value: "Problem-Solution", label: "Hook: Problem-Solution" },
  { value: "Listicle/Tips Cepat", label: "Hook: Tips Cepat" },
];

const BROWSER_COOKIE_OPTIONS: { value: string; label: string }[] = [
  { value: "", label: "Tanpa Cookies" },
  { value: "firefox", label: "Firefox" },
  { value: "edge", label: "Edge" },
  { value: "chrome", label: "Chrome" },
  { value: "brave", label: "Brave" },
];

const PIPELINE_STEPS = [
  { step: 1, label: "1. Media" },
  { step: 2, label: "2. Transkrip GPU" },
  { step: 3, label: "3. Auto-Reframe" },
  { step: 4, label: "4. Skor Brief AI" },
] as const;

const PLATFORM_LABELS: Record<"tiktok" | "reels" | "shorts", string> = {
  tiktok: "TikTok",
  reels: "IG Reels",
  shorts: "YouTube Shorts",
};

const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/40";
const PILL_SELECT =
  "cursor-pointer rounded-lg border border-white/[0.08] bg-zinc-900 px-2.5 py-1.5 text-xs text-zinc-200 transition-colors hover:border-white/[0.16] hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/40";

function getFileBasename(filePath: string): string {
  const parts = filePath.split(/[/\\]/);
  return parts[parts.length - 1] || filePath;
}

function ClipperWorkspaceInner() {
  const searchParams = useSearchParams();
  const initialProjectId = searchParams.get("projectId") ?? "";

  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState(initialProjectId);

  // Ingest input state
  const [vodUrl, setVodUrl] = useState("");
  const [pickedFile, setPickedFile] = useState<File | null>(null);
  const [showOptions, setShowOptions] = useState(false);
  const [showBatchPanel, setShowBatchPanel] = useState(false);

  // Control pills state
  const [clipCount, setClipCount] = useState<number>(5);
  const [durationPreset, setDurationPreset] = useState<DurationPreset>("standard");
  const [autoReframeEnabled, setAutoReframeEnabled] = useState(true);
  const [subtitlePreset, setSubtitlePreset] = useState<SubtitlePreset>("hormozi");
  const [hookStyle, setHookStyle] = useState(HOOK_STYLE_OPTIONS[0].value);
  const [allowHookReorder, setAllowHookReorder] = useState(true);

  // Options popover/drawer state
  const [briefPresets, setBriefPresets] = useState<BriefPreset[]>([]);
  const [selectedPresetId, setSelectedPresetId] = useState("");
  const [newPresetName, setNewPresetName] = useState("");
  const [savingPreset, setSavingPreset] = useState(false);
  const [briefText, setBriefText] = useState(
    "Cari momen paling punchy dengan data konkret, insight praktis, dan hook kuat di 3 detik pertama.",
  );
  const [cookiesFromBrowser, setCookiesFromBrowser] = useState("");
  const [cookiesStatus, setCookiesStatus] = useState<CookiesStatus | null>(null);

  // Loaded project artifacts
  const [transcript, setTranscript] = useState<TranscriptResult | null>(null);
  const [clips, setClips] = useState<Clip[]>([]);
  const [reframePlan, setReframePlan] = useState<ReframePlan | null>(null);

  // Batch Export state
  const [watermarks, setWatermarks] = useState<AssetItem[]>([]);
  const [bgms, setBgms] = useState<AssetItem[]>([]);
  const [selectedClipIds, setSelectedClipIds] = useState<string[]>([]);
  const [batchWatermarkPath, setBatchWatermarkPath] = useState("");
  const [batchBgmPath, setBatchBgmPath] = useState("");
  const [enableAutoSfx, setEnableAutoSfx] = useState(true);
  const [enableBgmDucking, setEnableBgmDucking] = useState(false);
  const [enableAutoBleep, setEnableAutoBleep] = useState(true);
  const [enableNormalize, setEnableNormalize] = useState(false);
  const [enableDenoise, setEnableDenoise] = useState(false);
  const [batchRecord, setBatchRecord] = useState<BatchExportRecord | null>(null);
  const [batchRunning, setBatchRunning] = useState(false);
  const [expandedPreviewIds, setExpandedPreviewIds] = useState<Record<string, boolean>>({});
  const [copiedMetaKey, setCopiedMetaKey] = useState<string | null>(null);

  // Pipeline 4-step status
  const [pipelineStep, setPipelineStep] = useState<0 | 1 | 2 | 3 | 4>(0);
  const [pipelineMessage, setPipelineMessage] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const hasAutoSelectedRef = useRef(Boolean(initialProjectId));

  const loadProjects = useCallback(async (): Promise<Project[]> => {
    try {
      const [list, wmRes, bgmRes, presetRes] = await Promise.all([
        api.listProjects(),
        api.listAssets("watermark").catch(() => ({ assets: [] })),
        api.listAssets("bgm").catch(() => ({ assets: [] })),
        api.listBriefPresets().catch(() => ({ presets: [] })),
      ]);
      const clipperProjects = list.filter((p) => p.type === "clipper");
      setProjects(clipperProjects);
      setWatermarks(wmRes.assets);
      setBgms(bgmRes.assets);
      setBriefPresets(presetRes.presets);
      if (!hasAutoSelectedRef.current && clipperProjects.length > 0) {
        hasAutoSelectedRef.current = true;
        setSelectedProjectId((prev) => prev || clipperProjects[0].id);
      }
      return clipperProjects;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memuat daftar proyek Clipper.");
      return [];
    }
  }, []);

  const loadProjectArtifacts = useCallback(async (projectId: string) => {
    if (!projectId) return;
    try {
      const [trResult, clipList, reframeResult] = await Promise.allSettled([
        api.clipperGetTranscript(projectId),
        api.clipperListClips(projectId),
        api.clipperGetReframe(projectId),
      ]);
      if (trResult.status === "fulfilled") {
        setTranscript(trResult.value);
      } else {
        setTranscript(null);
      }
      if (clipList.status === "fulfilled") {
        setClips(clipList.value);
        setSelectedClipIds((prev) =>
          prev.filter((id) => clipList.value.some((c) => c.id === id)),
        );
      } else {
        setClips([]);
        setSelectedClipIds([]);
      }
      if (reframeResult.status === "fulfilled") {
        setReframePlan(reframeResult.value);
      } else {
        setReframePlan(null);
      }
    } catch {
      // Handled per settled promise
    }
  }, []);

  useEffect(() => {
    void loadProjects();
    void api
      .getCookiesStatus()
      .then((res) => setCookiesStatus(res))
      .catch(() => {});
  }, [loadProjects]);

  useEffect(() => {
    if (selectedProjectId) {
      setBatchRecord(null);
      setSelectedClipIds([]);
      void loadProjectArtifacts(selectedProjectId);
    } else {
      setTranscript(null);
      setClips([]);
      setSelectedClipIds([]);
      setReframePlan(null);
      setBatchRecord(null);
    }
  }, [selectedProjectId, loadProjectArtifacts]);

  const activeProject = projects.find((p) => p.id === selectedProjectId) ?? null;

  function handleSelectBriefPreset(presetId: string) {
    setSelectedPresetId(presetId);
    const found = briefPresets.find((p) => p.id === presetId);
    if (!found) return;
    setBriefText(found.brief_text);
    const nearestCount = CLIP_COUNT_OPTIONS.reduce((prev, curr) =>
      Math.abs(curr - found.clip_count) < Math.abs(prev - found.clip_count) ? curr : prev,
    );
    setClipCount(nearestCount);
    if (found.max_sec <= 35) {
      setDurationPreset("micro");
    } else if (found.max_sec <= 65) {
      setDurationPreset("standard");
    } else {
      setDurationPreset("deep");
    }
    if (HOOK_STYLE_OPTIONS.some((o) => o.value === found.hook_style)) {
      setHookStyle(found.hook_style);
    }
    setAllowHookReorder(found.allow_hook_reorder);
    if (found.watermark_path) {
      setBatchWatermarkPath(found.watermark_path);
    }
    setNotice(`Preset "${found.name}" diterapkan.`);
  }

  async function handleSaveBriefPreset() {
    const trimmedName = newPresetName.trim();
    if (!trimmedName || !briefText.trim()) return;
    setSavingPreset(true);
    setError(null);
    setNotice(null);
    try {
      const { min, max } = DURATION_PRESETS[durationPreset];
      const created = await api.createBriefPreset({
        name: trimmedName,
        brief_text: briefText.trim(),
        clip_count: clipCount,
        min_sec: min,
        max_sec: max,
        hook_style: hookStyle,
        allow_hook_reorder: allowHookReorder,
        watermark_path: batchWatermarkPath || null,
      });
      setBriefPresets((prev) => [created, ...prev]);
      setSelectedPresetId(created.id);
      setNewPresetName("");
      setNotice(`Preset "${created.name}" tersimpan.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menyimpan preset brief.");
    } finally {
      setSavingPreset(false);
    }
  }

  async function handleDeleteBriefPreset(presetId: string) {
    setError(null);
    try {
      await api.deleteBriefPreset(presetId);
      setBriefPresets((prev) => prev.filter((p) => p.id !== presetId));
      if (selectedPresetId === presetId) {
        setSelectedPresetId("");
      }
      setNotice("Preset brief dihapus.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menghapus preset brief.");
    }
  }

  async function handleCookiesUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    setNotice(null);
    try {
      const res = await api.uploadCookiesFile(file);
      setCookiesStatus(res);
      if (res.status === "ready") {
        setNotice("Cookies YouTube (cookies.txt) aktif dan valid.");
      } else if (res.status === "expired") {
        setError("Cookies YouTube kadaluarsa — silakan ekspor ulang dari browser.");
      } else if (res.status === "no_youtube_login") {
        setError("File cookies terbaca, tetapi belum ada sesi login YouTube di dalamnya.");
      } else if (res.status === "invalid") {
        setError("Format cookies.txt tidak valid (gunakan format Netscape cookies.txt).");
      } else {
        setNotice("File cookies.txt tersimpan, namun masih kosong.");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal mengunggah cookies.txt.");
    } finally {
      e.target.value = "";
    }
  }

  async function handleDeleteCookies() {
    setError(null);
    setNotice(null);
    try {
      const res = await api.deleteCookiesFile();
      setCookiesStatus(res);
      setNotice("Cookies YouTube dihapus.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menghapus cookies.txt.");
    }
  }

  function handleLocalFileSelect(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setPickedFile(file);
    setVodUrl("");
    setError(null);
    e.target.value = "";
  }

  async function handleGenerate(e?: React.FormEvent) {
    e?.preventDefault();
    const trimmedUrl = vodUrl.trim();
    const hasNewInput = Boolean(trimmedUrl || pickedFile);
    const hasExistingMedia = Boolean(activeProject?.source_path);

    if (!hasNewInput && !hasExistingMedia) {
      setError("Tempel link YouTube/Reels/TikTok atau pilih file video lokal terlebih dahulu.");
      return;
    }

    setError(null);
    setNotice(null);

    try {
      let projectId = selectedProjectId;
      let freshlyIngested = false;

      if (!projectId) {
        const autoName = pickedFile
          ? pickedFile.name.replace(/\.[^/.]+$/, "").slice(0, 48)
          : `Clipper ${new Date().toLocaleDateString("id-ID", {
              day: "2-digit",
              month: "short",
            })} ${new Date().toLocaleTimeString("id-ID", {
              hour: "2-digit",
              minute: "2-digit",
            })}`;
        const created = await api.createProject({
          name: autoName || "Clipper Project",
          type: "clipper",
        });
        projectId = created.id;
        hasAutoSelectedRef.current = true;
        setProjects((prev) => [created, ...prev]);
        setSelectedProjectId(created.id);
      }

      // Step 1: Media ingest
      if (pickedFile) {
        setPipelineStep(1);
        setPipelineMessage("Mengunggah file video lokal...");
        await api.clipperIngestUpload(projectId, pickedFile);
        setPickedFile(null);
        freshlyIngested = true;
        await loadProjects();
      } else if (trimmedUrl) {
        setPipelineStep(1);
        setPipelineMessage("Mengunduh media dari URL...");
        const { job_id } = await api.clipperIngestUrl(
          projectId,
          trimmedUrl,
          cookiesFromBrowser || null,
        );
        const ingestJob = await pollJobUntilDone(job_id);
        if (ingestJob.status === "failed") {
          throw new Error(ingestJob.error || "Gagal mengunduh media dari URL.");
        }
        setVodUrl("");
        freshlyIngested = true;
        await loadProjects();
      }

      // Step 2: GPU Transcription
      const needsTranscribe = freshlyIngested || !transcript;
      if (needsTranscribe) {
        setPipelineStep(2);
        setPipelineMessage("Menjalankan transkripsi GPU...");
        const { job_id } = await api.clipperTranscribe(projectId);
        const trJob = await pollJobUntilDone(job_id, {
          onUpdate: (j) => {
            const pct = Math.round((j.progress ?? 0) * 100);
            if (pct > 0 && pct < 100) {
              setPipelineMessage(`Menjalankan transkripsi GPU... (${pct}%)`);
            }
          },
        });
        if (trJob.status === "failed" || trJob.status === "cancelled") {
          throw new Error(trJob.error || "Transkripsi audio gagal atau dibatalkan.");
        }
        const trData = await api.clipperGetTranscript(projectId).catch(() => null);
        if (trData) setTranscript(trData);
      }

      // Step 3: Auto-Reframe
      if (autoReframeEnabled && (freshlyIngested || !reframePlan)) {
        setPipelineStep(3);
        setPipelineMessage("Menghitung Auto-Reframe 9:16...");
        const { job_id } = await api.clipperStartReframe(projectId, 2.0);
        const rfJob = await pollJobUntilDone(job_id);
        if (rfJob.status === "failed") {
          throw new Error(rfJob.error || "AI Auto-Reframe gagal.");
        }
        const plan = await api.clipperGetReframe(projectId).catch(() => null);
        if (plan) setReframePlan(plan);
      }

      // Step 4: Brief Scoring & Clip Discovery
      setPipelineStep(4);
      setPipelineMessage("Menilai momen viral sesuai Campaign Brief...");
      const { min, max } = DURATION_PRESETS[durationPreset];
      const { job_id: analyzeJobId } = await api.clipperAnalyze(projectId, {
        brief_text: briefText,
        clip_count: clipCount,
        min_sec: min,
        max_sec: max,
        hook_style: hookStyle,
        allow_hook_reorder: allowHookReorder,
      });
      const analyzeJob = await pollJobUntilDone(analyzeJobId);
      if (analyzeJob.status === "failed") {
        throw new Error(analyzeJob.error || "Analisis klip viral gagal.");
      }

      const generatedClips = await api.clipperListClips(projectId);
      if (generatedClips.length > 0) {
        await Promise.allSettled(
          generatedClips.map((c) =>
            api.studioUpdateClip(c.id, { subtitle_preset: subtitlePreset }),
          ),
        );
      }

      await Promise.all([loadProjects(), loadProjectArtifacts(projectId)]);
      setNotice(
        `${generatedClips.length} klip siap ditinjau dengan preset subtitle ${
          SUBTITLE_OPTIONS.find((s) => s.value === subtitlePreset)?.label.replace("Sub: ", "") ??
          subtitlePreset
        }.`,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Pipeline otomatis gagal dijalankan.");
    } finally {
      setPipelineStep(0);
      setPipelineMessage(null);
    }
  }

  function toggleClipSelection(clipId: string) {
    setSelectedClipIds((prev) =>
      prev.includes(clipId) ? prev.filter((id) => id !== clipId) : [...prev, clipId],
    );
  }

  async function handleBatchExport() {
    if (!selectedProjectId || selectedClipIds.length === 0) return;
    setError(null);
    setBatchRunning(true);
    try {
      const { batch_id, job_id } = await api.clipperStartBatchExport(selectedProjectId, {
        clip_ids: selectedClipIds,
        brief_text: briefText,
        watermark_path: batchWatermarkPath || null,
        enable_auto_sfx: enableAutoSfx,
        enable_bgm_ducking: enableBgmDucking,
        enable_auto_bleep: enableAutoBleep,
        enable_normalize: enableNormalize,
        enable_denoise: enableDenoise,
        bgm_path: batchBgmPath || null,
      });

      const initialBatch = await api.getBatchExport(batch_id);
      setBatchRecord(initialBatch);

      const finalJob = await pollJobUntilDone(job_id, {
        intervalMs: 1200,
        onUpdate: () => {
          void api
            .getBatchExport(batch_id)
            .then((rec) => setBatchRecord(rec))
            .catch(() => {});
        },
      });
      const finalBatch = await api.getBatchExport(batch_id);
      setBatchRecord(finalBatch);

      if (finalJob.status === "failed") {
        throw new Error(finalJob.error || "Batch Export gagal.");
      }
      await loadProjectArtifacts(selectedProjectId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menjalankan Batch Export.");
    } finally {
      setBatchRunning(false);
    }
  }

  async function handleRevealBatchFile(filePath: string) {
    setError(null);
    try {
      await revealInFolder(filePath);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal membuka folder output.");
    }
  }

  async function handleCopyPlatformMetadata(
    clipId: string,
    platform: "tiktok" | "reels" | "shorts",
    meta: { title: string; caption: string; hashtags: string[] },
  ) {
    const text = [meta.title, meta.caption, meta.hashtags.join(" ")].filter(Boolean).join("\n\n");
    try {
      await navigator.clipboard.writeText(text);
      const key = `${clipId}-${platform}`;
      setCopiedMetaKey(key);
      setTimeout(() => {
        setCopiedMetaKey((prev) => (prev === key ? null : prev));
      }, 1800);
    } catch {
      // Clipboard unavailable
    }
  }

  const batchProgressPct =
    batchRecord && batchRecord.total_clips > 0
      ? Math.round((batchRecord.completed_clips / batchRecord.total_clips) * 100)
      : 0;

  const isBusy = pipelineStep > 0;
  const batchBarExpanded =
    selectedClipIds.length > 0 || showBatchPanel || Boolean(batchRecord);

  const cookiesConfigured = Boolean(cookiesStatus?.configured);
  const cookiesStatusMeta = (() => {
    const st = cookiesStatus?.status ?? "empty";
    if (st === "ready") {
      return {
        label: "Aktif & Valid",
        dotClass: "bg-emerald-400",
        badgeClass: "border-emerald-400/25 bg-emerald-500/10 text-emerald-400",
      };
    }
    if (st === "expired") {
      return {
        label: "Kadaluarsa",
        dotClass: "bg-rose-400",
        badgeClass: "border-rose-400/25 bg-rose-500/10 text-rose-400",
      };
    }
    if (st === "no_youtube_login") {
      return {
        label: "Belum login YT",
        dotClass: "bg-amber-400",
        badgeClass: "border-amber-400/25 bg-amber-500/10 text-amber-400",
      };
    }
    if (st === "invalid") {
      return {
        label: "Format invalid",
        dotClass: "bg-rose-400",
        badgeClass: "border-rose-400/25 bg-rose-500/10 text-rose-400",
      };
    }
    if (cookiesFromBrowser) {
      return {
        label: `Browser (${cookiesFromBrowser})`,
        dotClass: "bg-emerald-400",
        badgeClass: "border-emerald-400/25 bg-emerald-500/10 text-emerald-400",
      };
    }
    return {
      label: "Belum ada",
      dotClass: "bg-zinc-600",
      badgeClass: "border-white/[0.08] bg-zinc-900 text-zinc-400",
    };
  })();

  return (
    <div className="mx-auto max-w-6xl space-y-6 pb-12">
      {/* Header Bar */}
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.06] pb-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-white">AI Clipper</h1>
          <p className="mt-0.5 text-xs text-zinc-400">
            Ubah video panjang menjadi klip pendek 9:16 lengkap dengan transkrip GPU, Auto-Reframe, dan skor Campaign Brief.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {activeProject?.source_path && (
            <span className="hidden items-center gap-1.5 rounded-lg border border-white/[0.07] bg-[#111114] px-2.5 py-1.5 text-[11px] text-zinc-300 sm:inline-flex">
              <Film className="h-3.5 w-3.5 text-zinc-400" />
              <span className="max-w-[180px] truncate">
                {getFileBasename(activeProject.source_path)}
              </span>
            </span>
          )}

          <select
            aria-label="Pilih proyek Clipper"
            value={selectedProjectId}
            onChange={(e) => setSelectedProjectId(e.target.value)}
            disabled={isBusy}
            className={`max-w-[220px] cursor-pointer rounded-lg border border-white/[0.08] bg-[#111114] px-3 py-1.5 text-xs text-zinc-200 transition-colors hover:border-white/[0.16] hover:text-white disabled:opacity-50 ${FOCUS_RING}`}
          >
            <option value="">+ Proyek Baru Otomatis</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>

          {clips.length > 0 && (
            <button
              type="button"
              onClick={() => setShowBatchPanel((v) => !v)}
              className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${FOCUS_RING} ${
                batchBarExpanded
                  ? "border-violet-400/35 bg-violet-500/15 text-violet-300"
                  : "border-white/[0.1] bg-zinc-900 text-zinc-300 hover:bg-zinc-800 hover:text-white"
              }`}
            >
              <Layers className="h-3.5 w-3.5" />
              Batch Export
              {selectedClipIds.length > 0 && (
                <span className="rounded bg-white/15 px-1.5 py-0.2 text-[10px] tabular-nums text-white">
                  {selectedClipIds.length}
                </span>
              )}
            </button>
          )}
        </div>
      </header>

      {/* Clean Top Ingest Card */}
      <section>
        <form
          onSubmit={handleGenerate}
          className="rounded-xl border border-white/[0.07] bg-[#111114] p-4"
        >
          {/* Single Horizontal URL Input + Inline Local File Picker + Crisp White Generate CTA */}
          <div className="flex flex-col gap-2.5 md:flex-row md:items-center">
            <div className="flex min-w-0 flex-1 items-center gap-2 rounded-lg border border-white/[0.08] bg-[#09090B] px-3 py-2 transition-colors focus-within:border-white/[0.22]">
              <Link2 className="h-4 w-4 shrink-0 text-zinc-500" />

              {pickedFile ? (
                <div className="flex min-w-0 flex-1 items-center">
                  <span className="inline-flex max-w-full items-center gap-1.5 rounded-md border border-violet-400/30 bg-violet-500/10 px-2.5 py-0.5 text-xs font-medium text-violet-300">
                    <Film className="h-3.5 w-3.5 shrink-0" />
                    <span className="truncate">{pickedFile.name}</span>
                    <button
                      type="button"
                      onClick={() => setPickedFile(null)}
                      disabled={isBusy}
                      aria-label="Hapus file lokal"
                      className={`ml-0.5 cursor-pointer rounded p-0.5 text-violet-300 transition-colors hover:bg-violet-500/20 hover:text-white ${FOCUS_RING}`}
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </span>
                </div>
              ) : (
                <input
                  type="url"
                  value={vodUrl}
                  onChange={(e) => setVodUrl(e.target.value)}
                  disabled={isBusy}
                  placeholder={
                    activeProject?.source_path
                      ? `Media siap (${getFileBasename(activeProject.source_path)}) — atau tempel link baru...`
                      : "Tempel link YouTube, Reels, atau TikTok..."
                  }
                  className="min-w-0 flex-1 bg-transparent text-sm text-white placeholder-zinc-500 focus:outline-none disabled:opacity-60"
                />
              )}

              <button
                type="button"
                disabled={isBusy}
                onClick={() => fileInputRef.current?.click()}
                className={`inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-md border border-white/[0.1] bg-zinc-900 px-2.5 py-1 text-xs font-medium text-zinc-200 transition-colors hover:bg-zinc-800 hover:text-white disabled:cursor-not-allowed disabled:opacity-50 ${FOCUS_RING}`}
              >
                <Upload className="h-3.5 w-3.5 text-zinc-400" />
                Local File
              </button>
              <input
                ref={fileInputRef}
                type="file"
                accept=".mp4,.mkv,.mov,.webm,.mp3,.wav,.m4a"
                onChange={handleLocalFileSelect}
                className="hidden"
              />
            </div>

            <button
              type="submit"
              disabled={isBusy}
              className={`inline-flex shrink-0 cursor-pointer items-center justify-center gap-1.5 rounded-lg bg-white px-5 py-2.5 text-xs font-semibold text-zinc-950 transition-colors hover:bg-zinc-200 disabled:cursor-not-allowed disabled:opacity-50 ${FOCUS_RING}`}
            >
              {isBusy ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Sparkles className="h-3.5 w-3.5" />
              )}
              {isBusy ? "Memproses..." : "Generate Clips"}
            </button>
          </div>

          {/* Compact Control Pills Row */}
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.06] pt-3">
            <div className="flex flex-wrap items-center gap-1.5">
              <select
                aria-label="Jumlah klip"
                value={clipCount}
                onChange={(e) => setClipCount(Number(e.target.value))}
                disabled={isBusy}
                className={PILL_SELECT}
              >
                {CLIP_COUNT_OPTIONS.map((count) => (
                  <option key={count} value={count}>
                    {count} Clips
                  </option>
                ))}
              </select>

              <select
                aria-label="Durasi klip"
                value={durationPreset}
                onChange={(e) => setDurationPreset(e.target.value as DurationPreset)}
                disabled={isBusy}
                className={PILL_SELECT}
              >
                {(Object.keys(DURATION_PRESETS) as DurationPreset[]).map((key) => (
                  <option key={key} value={key}>
                    Durasi: {DURATION_PRESETS[key].label}
                  </option>
                ))}
              </select>

              <button
                type="button"
                disabled={isBusy}
                onClick={() => setAutoReframeEnabled((prev) => !prev)}
                className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition-colors disabled:opacity-50 ${FOCUS_RING} ${
                  autoReframeEnabled
                    ? "border-violet-400/35 bg-violet-500/15 text-violet-300"
                    : "border-white/[0.08] bg-zinc-900 text-zinc-400 hover:border-white/[0.16] hover:text-zinc-200"
                }`}
              >
                <Crop className="h-3.5 w-3.5" />
                {autoReframeEnabled ? "Auto-Reframe" : "Center Crop"}
              </button>

              <select
                aria-label="Preset subtitle"
                value={subtitlePreset}
                onChange={(e) => setSubtitlePreset(e.target.value as SubtitlePreset)}
                disabled={isBusy}
                className={PILL_SELECT}
              >
                {SUBTITLE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>

              <select
                aria-label="Gaya hook"
                value={hookStyle}
                onChange={(e) => setHookStyle(e.target.value)}
                disabled={isBusy}
                className={PILL_SELECT}
              >
                {HOOK_STYLE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <button
              type="button"
              onClick={() => setShowOptions((prev) => !prev)}
              aria-expanded={showOptions}
              className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition-colors ${FOCUS_RING} ${
                showOptions
                  ? "border-white/[0.22] bg-white/[0.1] text-white"
                  : "border-white/[0.08] bg-zinc-900 text-zinc-300 hover:border-white/[0.16] hover:text-white"
              }`}
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
              Options
              <span className={`h-1.5 w-1.5 rounded-full ${cookiesStatusMeta.dotClass}`} />
            </button>
          </div>

          {/* Options Popover / Drawer (Campaign Brief, Presets, Hook Re-order, YouTube Cookies) */}
          {showOptions && (
            <div className="mt-4 space-y-4 rounded-xl border border-white/[0.06] bg-zinc-900/70 p-4">
              {/* Preset Brief Row */}
              <div className="grid grid-cols-1 gap-2.5 md:grid-cols-12">
                <div className="flex items-center gap-1.5 md:col-span-6">
                  <Bookmark className="h-3.5 w-3.5 shrink-0 text-violet-400" />
                  <select
                    aria-label="Pilih Preset Brief"
                    value={selectedPresetId}
                    onChange={(e) => handleSelectBriefPreset(e.target.value)}
                    className={`min-w-0 flex-1 cursor-pointer rounded-lg border border-white/[0.08] bg-[#09090B] px-2.5 py-1.5 text-xs text-zinc-200 ${FOCUS_RING}`}
                  >
                    <option value="">
                      {briefPresets.length === 0
                        ? "— Belum ada Preset Brief —"
                        : `— Pilih Preset Brief (${briefPresets.length}) —`}
                    </option>
                    {briefPresets.map((preset) => (
                      <option key={preset.id} value={preset.id}>
                        {preset.name} ({preset.clip_count} klip, {preset.min_sec}–{preset.max_sec}s)
                      </option>
                    ))}
                  </select>
                  {selectedPresetId && (
                    <button
                      type="button"
                      onClick={() => void handleDeleteBriefPreset(selectedPresetId)}
                      aria-label="Hapus preset terpilih"
                      title="Hapus preset"
                      className={`inline-flex h-8 w-8 shrink-0 cursor-pointer items-center justify-center rounded-lg border border-rose-500/25 bg-rose-500/10 text-rose-400 hover:bg-rose-500/20 ${FOCUS_RING}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>

                <div className="flex items-center gap-1.5 md:col-span-6">
                  <input
                    type="text"
                    value={newPresetName}
                    onChange={(e) => setNewPresetName(e.target.value)}
                    placeholder="Nama preset brief baru..."
                    className={`min-w-0 flex-1 rounded-lg border border-white/[0.08] bg-[#09090B] px-2.5 py-1.5 text-xs text-white placeholder-zinc-500 ${FOCUS_RING}`}
                  />
                  <button
                    type="button"
                    disabled={savingPreset || !newPresetName.trim() || !briefText.trim()}
                    onClick={() => void handleSaveBriefPreset()}
                    className={`inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg border border-white/[0.1] bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-200 transition-colors hover:bg-zinc-800 hover:text-white disabled:opacity-50 ${FOCUS_RING}`}
                  >
                    <Save className="h-3.5 w-3.5" />
                    Simpan Preset
                  </button>
                </div>
              </div>

              {/* Campaign Brief Textarea */}
              <label className="block text-xs text-zinc-300">
                <span className="font-medium text-zinc-200">Campaign Brief</span>
                <textarea
                  rows={2}
                  value={briefText}
                  onChange={(e) => setBriefText(e.target.value)}
                  placeholder="Jelaskan topik, sudut pandang, atau kriteria momen yang dicari..."
                  className={`mt-1.5 w-full rounded-lg border border-white/[0.08] bg-[#09090B] p-2.5 text-xs text-zinc-100 placeholder-zinc-500 ${FOCUS_RING}`}
                />
              </label>

              {/* Hook Re-ordering + Cookies YouTube */}
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                <label className="flex cursor-pointer items-center justify-between gap-3 rounded-lg border border-white/[0.07] bg-[#09090B] px-3 py-2.5">
                  <div>
                    <div className="text-xs font-medium text-white">Hook Re-ordering</div>
                    <div className="text-[11px] text-zinc-500">
                      Tarik klimaks 2–5 detik terbaik ke awal klip sebagai teaser
                    </div>
                  </div>
                  <input
                    type="checkbox"
                    checked={allowHookReorder}
                    onChange={(e) => setAllowHookReorder(e.target.checked)}
                    className={`h-4 w-4 shrink-0 cursor-pointer accent-violet-500 ${FOCUS_RING}`}
                  />
                </label>

                <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/[0.07] bg-[#09090B] px-3 py-2.5">
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span className={`h-2 w-2 rounded-full ${cookiesStatusMeta.dotClass}`} />
                    <span className="font-medium text-zinc-200">Cookies YouTube</span>
                    <span
                      className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${cookiesStatusMeta.badgeClass}`}
                    >
                      {cookiesStatusMeta.label}
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5">
                    <select
                      aria-label="Browser cookies YouTube"
                      value={cookiesFromBrowser}
                      onChange={(e) => setCookiesFromBrowser(e.target.value)}
                      className={`cursor-pointer rounded-md border border-white/[0.08] bg-zinc-900 px-2 py-1 text-[11px] text-zinc-200 ${FOCUS_RING}`}
                    >
                      {BROWSER_COOKIE_OPTIONS.map((opt) => (
                        <option key={opt.value || "none"} value={opt.value}>
                          {opt.label}
                        </option>
                      ))}
                    </select>

                    <label
                      className={`cursor-pointer rounded-md border border-white/[0.1] bg-zinc-900 px-2 py-1 text-[11px] font-medium text-zinc-200 transition-colors hover:bg-zinc-800 hover:text-white ${FOCUS_RING}`}
                    >
                      Upload cookies.txt
                      <input
                        type="file"
                        accept=".txt"
                        onChange={handleCookiesUpload}
                        className="hidden"
                      />
                    </label>

                    {cookiesConfigured && (
                      <button
                        type="button"
                        onClick={() => void handleDeleteCookies()}
                        aria-label="Hapus cookies.txt"
                        title="Hapus cookies.txt"
                        className={`cursor-pointer rounded-md border border-rose-500/25 bg-rose-500/10 p-1 text-rose-400 transition-colors hover:bg-rose-500/20 ${FOCUS_RING}`}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}
        </form>

        {/* Progressive 4-Step AI Loader */}
        {isBusy && (
          <div className="mt-3 rounded-xl border border-white/[0.07] bg-[#111114] p-4">
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {PIPELINE_STEPS.map((item) => {
                const isDone = pipelineStep > item.step;
                const isActive = pipelineStep === item.step;
                return (
                  <div
                    key={item.step}
                    className={`flex items-center gap-2 rounded-lg border px-3 py-2 text-xs font-medium transition-colors ${
                      isDone
                        ? "border-emerald-400/25 bg-emerald-500/10 text-emerald-400"
                        : isActive
                          ? "border-amber-400/35 bg-amber-500/10 text-amber-300"
                          : "border-white/[0.06] bg-zinc-900/50 text-zinc-500"
                    }`}
                  >
                    {isDone ? (
                      <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
                    ) : isActive ? (
                      <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-amber-400" />
                    ) : (
                      <span className="h-2 w-2 shrink-0 rounded-full bg-zinc-700" />
                    )}
                    <span className="truncate">{item.label}</span>
                  </div>
                );
              })}
            </div>
            {pipelineMessage && (
              <p className="mt-2.5 text-center text-xs text-zinc-400">{pipelineMessage}</p>
            )}
          </div>
        )}

        {error && (
          <div className="mt-3 rounded-xl border border-rose-500/25 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-300">
            {error}
          </div>
        )}

        {notice && !isBusy && (
          <div className="mt-3 flex items-center gap-2 rounded-xl border border-emerald-400/25 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-400">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{notice}</span>
          </div>
        )}
      </section>

      {/* Contextual Batch Export Bar (Expands only when 1+ clips selected or toggled or batch active) */}
      {batchBarExpanded && (
        <section className="rounded-xl border border-violet-400/25 bg-[#111114] p-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Layers className="h-4 w-4 text-violet-400" />
              <h2 className="text-sm font-semibold text-white">
                Batch Export &amp; Auto-Post Metadata
              </h2>
              <span className="rounded-md bg-white/[0.07] px-2 py-0.5 text-[11px] tabular-nums text-zinc-300">
                {selectedClipIds.length}/{clips.length} dipilih
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => setSelectedClipIds(clips.map((c) => c.id))}
                disabled={clips.length === 0}
                className="cursor-pointer text-xs text-zinc-300 hover:text-white hover:underline disabled:opacity-40"
              >
                Pilih Semua
              </button>
              <span className="text-zinc-600">·</span>
              <button
                type="button"
                onClick={() => {
                  setSelectedClipIds([]);
                  setShowBatchPanel(false);
                }}
                disabled={clips.length === 0 && !showBatchPanel}
                className="cursor-pointer text-xs text-zinc-400 hover:text-zinc-200 hover:underline disabled:opacity-40"
              >
                Tutup
              </button>
              <button
                type="button"
                disabled={batchRunning || isBusy || selectedClipIds.length === 0}
                onClick={() => void handleBatchExport()}
                className={`ml-2 inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-white px-4 py-1.5 text-xs font-semibold text-zinc-950 transition-colors hover:bg-zinc-200 disabled:cursor-not-allowed disabled:opacity-50 ${FOCUS_RING}`}
              >
                {batchRunning ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Layers className="h-3.5 w-3.5" />
                )}
                {batchRunning ? "Mengekspor..." : `Export ${selectedClipIds.length} Klip`}
              </button>
            </div>
          </div>

          {/* Batch Audio & Brand Controls */}
          <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-white/[0.06] pt-3">
            <select
              aria-label="Watermark Batch Export"
              value={batchWatermarkPath}
              onChange={(e) => setBatchWatermarkPath(e.target.value)}
              className={PILL_SELECT}
            >
              <option value="">Watermark: Tanpa</option>
              {watermarks.map((wm) => (
                <option key={wm.id} value={wm.file_path}>
                  Watermark: {wm.name}
                </option>
              ))}
            </select>

            <select
              aria-label="BGM Batch Export"
              value={batchBgmPath}
              onChange={(e) => setBatchBgmPath(e.target.value)}
              className={PILL_SELECT}
            >
              <option value="">BGM: Bawaan</option>
              {bgms.map((b) => (
                <option key={b.id} value={b.file_path}>
                  BGM: {b.name}
                </option>
              ))}
            </select>

            {(
              [
                { label: "Auto SFX", checked: enableAutoSfx, onChange: setEnableAutoSfx },
                { label: "BGM Ducking", checked: enableBgmDucking, onChange: setEnableBgmDucking },
                { label: "Auto-Bleep", checked: enableAutoBleep, onChange: setEnableAutoBleep },
                { label: "-14 LUFS", checked: enableNormalize, onChange: setEnableNormalize },
                { label: "Denoise", checked: enableDenoise, onChange: setEnableDenoise },
              ] as const
            ).map((opt) => (
              <label
                key={opt.label}
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-white/[0.08] bg-zinc-900 px-2.5 py-1.5 text-xs text-zinc-300"
              >
                <input
                  type="checkbox"
                  checked={opt.checked}
                  onChange={(e) => opt.onChange(e.target.checked)}
                  className="h-3.5 w-3.5 cursor-pointer accent-violet-500"
                />
                {opt.label}
              </label>
            ))}
          </div>

          {/* Live Batch Export Progress & Results */}
          {batchRecord && (
            <div className="mt-4 space-y-3 rounded-lg border border-white/[0.06] bg-[#09090B] p-3.5 text-xs">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  {batchRecord.status === "completed" ? (
                    <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                  ) : (
                    <Loader2 className="h-4 w-4 animate-spin text-amber-400" />
                  )}
                  <span className="font-medium text-white">
                    Batch {batchRecord.batch_id.slice(0, 8)} ·{" "}
                    <span className="uppercase text-zinc-300">{batchRecord.status}</span>
                  </span>
                </div>
                <span className="font-mono tabular-nums text-zinc-400">
                  {batchRecord.completed_clips}/{batchRecord.total_clips} klip ({batchProgressPct}%)
                </span>
              </div>

              <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/[0.08]">
                <div
                  className="h-full bg-white transition-all"
                  style={{ width: `${batchProgressPct}%` }}
                />
              </div>

              {batchRecord.results.length > 0 && (
                <div className="space-y-3 pt-1">
                  {batchRecord.results.map((res) => {
                    const isPreviewOpen = Boolean(expandedPreviewIds[res.clip_id]);
                    return (
                      <div
                        key={res.clip_id}
                        className="rounded-lg border border-white/[0.07] bg-[#111114] p-3 text-[11px]"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="min-w-0 flex-1">
                            <div className="truncate font-semibold text-white">
                              {res.metadata.tiktok.title}
                            </div>
                            <div className="mt-0.5 truncate font-mono text-[10px] text-zinc-500">
                              {res.mp4_path}
                            </div>
                          </div>

                          <div className="flex shrink-0 items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() =>
                                setExpandedPreviewIds((prev) => ({
                                  ...prev,
                                  [res.clip_id]: !prev[res.clip_id],
                                }))
                              }
                              className={`inline-flex cursor-pointer items-center gap-1 rounded-md border border-white/[0.1] bg-zinc-900 px-2.5 py-1 text-[11px] font-medium text-zinc-200 hover:bg-zinc-800 hover:text-white ${FOCUS_RING}`}
                            >
                              <Play className="h-3 w-3" />
                              {isPreviewOpen ? "Tutup" : "Preview"}
                              {isPreviewOpen ? (
                                <ChevronUp className="h-3 w-3" />
                              ) : (
                                <ChevronDown className="h-3 w-3" />
                              )}
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleRevealBatchFile(res.mp4_path)}
                              className={`inline-flex cursor-pointer items-center gap-1 rounded-md border border-white/[0.1] bg-zinc-900 px-2.5 py-1 text-[11px] font-medium text-zinc-200 hover:bg-zinc-800 hover:text-white ${FOCUS_RING}`}
                            >
                              <FolderOpen className="h-3 w-3" />
                              Buka Folder
                            </button>
                          </div>
                        </div>

                        {isPreviewOpen && (
                          <video
                            controls
                            preload="metadata"
                            src={mediaStreamUrl(res.mp4_path)}
                            className="mt-2.5 max-h-72 w-full rounded-lg border border-white/[0.08] bg-black"
                          />
                        )}

                        <div className="mt-2.5 grid grid-cols-1 gap-2 md:grid-cols-3">
                          {(["tiktok", "reels", "shorts"] as const).map((plat) => {
                            const copyKey = `${res.clip_id}-${plat}`;
                            const isCopied = copiedMetaKey === copyKey;
                            return (
                              <div
                                key={plat}
                                className="flex flex-col justify-between rounded-lg border border-white/[0.06] bg-[#09090B] p-2.5"
                              >
                                <div>
                                  <div className="flex items-center justify-between gap-1">
                                    <span className="font-semibold uppercase tracking-wide text-zinc-300">
                                      {PLATFORM_LABELS[plat]}
                                    </span>
                                    <button
                                      type="button"
                                      onClick={() =>
                                        void handleCopyPlatformMetadata(
                                          res.clip_id,
                                          plat,
                                          res.metadata[plat],
                                        )
                                      }
                                      className={`inline-flex cursor-pointer items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-medium transition-colors ${FOCUS_RING} ${
                                        isCopied
                                          ? "bg-emerald-500/15 text-emerald-400"
                                          : "bg-white/[0.06] text-zinc-300 hover:bg-white/[0.12] hover:text-white"
                                      }`}
                                    >
                                      {isCopied ? (
                                        <Check className="h-3 w-3" />
                                      ) : (
                                        <Copy className="h-3 w-3" />
                                      )}
                                      {isCopied ? "Disalin" : "Salin"}
                                    </button>
                                  </div>
                                  <p className="mt-1.5 line-clamp-3 text-zinc-400">
                                    {res.metadata[plat].caption}
                                  </p>
                                </div>
                                <div className="mt-1.5 text-[10px] text-zinc-500">
                                  {res.metadata[plat].hashtags.join(" ")}
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </section>
      )}

      {/* OpusClip Card-Grid Triage Layout */}
      <section className="space-y-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <h2 className="text-sm font-semibold text-white">
              Klip Terpilih AI ({clips.length})
            </h2>
            {reframePlan && (
              <span className="rounded-md border border-violet-400/25 bg-violet-500/10 px-2 py-0.5 text-[11px] font-medium text-violet-300">
                Auto-Reframe: {reframePlan.dominant_mode} ({reframePlan.keyframes.length} kf)
              </span>
            )}
          </div>

          {clips.length > 0 && (
            <button
              type="button"
              onClick={() =>
                setSelectedClipIds(
                  selectedClipIds.length === clips.length ? [] : clips.map((c) => c.id),
                )
              }
              className={`cursor-pointer text-xs font-medium text-zinc-400 transition-colors hover:text-white ${FOCUS_RING}`}
            >
              {selectedClipIds.length === clips.length
                ? "Batal Pilih Semua"
                : "Pilih Semua untuk Batch"}
            </button>
          )}
        </div>

        {clips.length === 0 ? (
          <div className="rounded-xl border border-dashed border-white/[0.1] bg-[#111114] px-6 py-14 text-center">
            <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-lg border border-white/[0.08] bg-zinc-900 text-zinc-400">
              <Scissors className="h-5 w-5" />
            </div>
            <p className="mt-3 text-sm font-medium text-zinc-200">
              Belum ada klip di proyek ini.
            </p>
            <p className="mt-1 text-xs text-zinc-500">
              Tempel link video atau pilih file lokal di atas lalu klik{" "}
              <strong className="text-white">Generate Clips</strong>.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2 xl:grid-cols-3">
            {clips.map((clip, idx) => {
              const duration = Math.max(0, clip.end_sec - clip.start_sec);
              const isChecked = selectedClipIds.includes(clip.id);
              const hasHookReorder =
                clip.teaser_start_sec !== null && clip.teaser_end_sec !== null;

              return (
                <article
                  key={clip.id}
                  className={`flex flex-col justify-between rounded-xl border bg-[#111114] p-4 transition-colors ${
                    isChecked
                      ? "border-violet-400/45"
                      : "border-white/[0.07] hover:border-white/[0.16]"
                  }`}
                >
                  <div>
                    {/* Top Score Pills */}
                    <div className="flex flex-wrap items-center justify-between gap-1.5">
                      <div className="flex flex-wrap items-center gap-1.5 text-[11px] tabular-nums">
                        <span className="rounded-md border border-emerald-400/25 bg-emerald-500/10 px-2 py-0.5 font-semibold text-emerald-400">
                          Brief {clip.brief_match_score}%
                        </span>
                        <span className="rounded-md border border-violet-400/25 bg-violet-500/10 px-2 py-0.5 font-semibold text-violet-400">
                          Viral {clip.viral_score}%
                        </span>
                      </div>
                      <span className="font-mono text-[11px] tabular-nums text-zinc-500">
                        #{idx + 1} · {duration.toFixed(0)}s
                      </span>
                    </div>

                    {hasHookReorder && (
                      <div className="mt-2">
                        <span className="inline-flex items-center gap-1 rounded border border-amber-400/25 bg-amber-500/10 px-2 py-0.5 text-[10px] font-medium tabular-nums text-amber-300">
                          <Sparkles className="h-2.5 w-2.5" />
                          Hook Re-order {clip.teaser_start_sec!.toFixed(1)}s–
                          {clip.teaser_end_sec!.toFixed(1)}s
                        </span>
                      </div>
                    )}

                    {/* Title & Timecode */}
                    <h3 className="mt-2.5 line-clamp-2 text-sm font-semibold leading-snug text-white">
                      {clip.title}
                    </h3>
                    <div className="mt-1 flex items-center gap-2 font-mono text-[10px] tabular-nums text-zinc-500">
                      <span>
                        {clip.start_sec.toFixed(1)}s – {clip.end_sec.toFixed(1)}s
                      </span>
                      <span>·</span>
                      <span>{clip.animation_cues.length} cue</span>
                    </div>

                    {/* Transparent AI Reasoning Quote */}
                    <blockquote className="mt-3 line-clamp-3 border-l-2 border-white/[0.1] pl-2.5 text-xs leading-relaxed text-zinc-400">
                      {clip.reasoning}
                    </blockquote>
                  </div>

                  {/* Card Footer: Batch Checkbox + Crisp White Edit di Studio CTA */}
                  <div className="mt-4 flex items-center justify-between gap-2 border-t border-white/[0.06] pt-3">
                    <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-zinc-400 hover:text-zinc-200">
                      <input
                        type="checkbox"
                        checked={isChecked}
                        onChange={() => toggleClipSelection(clip.id)}
                        className="h-3.5 w-3.5 cursor-pointer accent-violet-500"
                        aria-label={`Pilih klip ${clip.title} untuk Batch Export`}
                      />
                      <span>Batch</span>
                    </label>

                    <Link
                      href={`/studio?clipId=${encodeURIComponent(clip.id)}`}
                      className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-white px-3 py-1.5 text-xs font-semibold text-zinc-950 transition-colors hover:bg-zinc-200 ${FOCUS_RING}`}
                    >
                      <Clapperboard className="h-3.5 w-3.5" />
                      Edit di Studio
                    </Link>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}

export default function ClipperPage() {
  return (
    <Suspense
      fallback={
        <div className="py-12 text-center text-xs text-zinc-500">
          Memuat AI Clipper...
        </div>
      }
    >
      <ClipperWorkspaceInner />
    </Suspense>
  );
}
