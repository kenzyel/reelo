"use client";

import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  CheckCircle2,
  Download,
  Film,
  FolderOpen,
  Image as ImageIcon,
  Layers,
  Loader2,
  Mic,
  Music,
  Palette,
  Pause,
  Play,
  Plus,
  Redo2,
  RotateCcw,
  Save,
  Shield,
  ShieldCheck,
  Sparkles,
  Trash2,
  Type,
  Undo2,
  Volume2,
  VolumeX,
  XCircle,
} from "lucide-react";
import {
  api,
  listAllStudioClips,
  mediaStreamUrl,
  pollJobUntilDone,
  revealInFolder,
  type AssetItem,
  type BrandProfile,
  type JobRecord,
  type KineticBeat,
  type KineticThemeId,
  type SoundDesignOptions,
  type StudioBrollCutawayItem,
  type StudioClipState,
  type StudioClipSummary,
  type StudioComplianceResult,
  type StudioLottieOverlayItem,
  type StudioOverlayItem,
  type StudioWordItem,
  type SubtitlePreset,
} from "@/lib/api";
import {
  buildActivePlaybackSegments,
  findNextActiveTime,
  isPastActiveSegments,
} from "@/lib/studio-playback";
import { StudioTextEditor } from "@/components/StudioTextEditor";
import { OverlayInspector } from "@/components/OverlayInspector";
import { KineticInspector } from "@/components/KineticInspector";
import { KineticPreviewOverlay } from "@/components/KineticPreviewOverlay";

type StudioInspectorTab = "caption" | "graphics" | "audio" | "export";
type SafeZoneMode = "off" | "tiktok" | "reels" | "shorts";

interface EditorSnapshot {
  words: StudioWordItem[];
  subtitlePreset: SubtitlePreset;
  overlays: StudioOverlayItem[];
  lottieOverlays: StudioLottieOverlayItem[];
  brollCutaways: StudioBrollCutawayItem[];
  kineticTheme: KineticThemeId;
  kineticBeats: KineticBeat[];
  enableColorGrade: boolean;
}

const SUBTITLE_PRESETS: {
  id: SubtitlePreset;
  label: string;
  desc: string;
  sample: string;
}[] = [
  {
    id: "hormozi",
    label: "Hormozi Bold",
    desc: "Tebal, kapital, kontras tinggi",
    sample: "VIRAL HOOK",
  },
  {
    id: "ali_abdaal",
    label: "Ali Abdaal Clean",
    desc: "Pill lembut, bersih, edukatif",
    sample: "Clean Pill",
  },
  {
    id: "minimalis",
    label: "Minimalis",
    desc: "Tipografi ramping tanpa distraksi",
    sample: "Minimalis",
  },
  {
    id: "karaoke",
    label: "Karaoke Highlight",
    desc: "Sorotan kata aktif dinamis",
    sample: "Karaoke Live",
  },
];

const SAFE_ZONE_OPTIONS: { id: SafeZoneMode; label: string }[] = [
  { id: "off", label: "Off" },
  { id: "tiktok", label: "TikTok" },
  { id: "reels", label: "Reels" },
  { id: "shorts", label: "Shorts" },
];

const LOTTIE_POSITIONS = [
  { id: "top-right", label: "Atas Kanan" },
  { id: "top-left", label: "Atas Kiri" },
  { id: "center", label: "Tengah" },
  { id: "bottom-right", label: "Bawah Kanan" },
  { id: "bottom-left", label: "Bawah Kiri" },
];

const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/40";

function formatTimecode(seconds: number): string {
  const safe = Math.max(0, Number.isFinite(seconds) ? seconds : 0);
  const mins = Math.floor(safe / 60);
  const secs = Math.floor(safe % 60);
  const tenths = Math.floor((safe % 1) * 10);
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}.${tenths}`;
}

function isEditableElement(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName.toLowerCase();
  return (
    tag === "input" ||
    tag === "textarea" ||
    tag === "select" ||
    target.isContentEditable
  );
}

function StudioWorkspaceInner() {
  const searchParams = useSearchParams();
  const queryClipId = searchParams.get("clipId") ?? "";

  const [activeTab, setActiveTab] = useState<StudioInspectorTab>("caption");
  const [allClips, setAllClips] = useState<StudioClipSummary[]>([]);
  const [loadingClipList, setLoadingClipList] = useState(true);
  const [selectedClipId, setSelectedClipId] = useState(queryClipId);
  const [clipState, setClipState] = useState<StudioClipState | null>(null);

  // Editable clip state
  const [words, setWords] = useState<StudioWordItem[]>([]);
  const [subtitlePreset, setSubtitlePreset] = useState<SubtitlePreset>("hormozi");
  const [overlays, setOverlays] = useState<StudioOverlayItem[]>([]);
  const [lottieOverlays, setLottieOverlays] = useState<StudioLottieOverlayItem[]>([]);
  const [brollCutaways, setBrollCutaways] = useState<StudioBrollCutawayItem[]>([]);
  const [kineticTheme, setKineticTheme] = useState<KineticThemeId>("green_smooth_bounce");
  const [kineticBeats, setKineticBeats] = useState<KineticBeat[]>([]);
  const [enableColorGrade, setEnableColorGrade] = useState(true);
  const [directingKinetic, setDirectingKinetic] = useState(false);
  const [safeZoneMode, setSafeZoneMode] = useState<SafeZoneMode>("tiktok");

  // Undo / Redo stacks
  const [undoStack, setUndoStack] = useState<EditorSnapshot[]>([]);
  const [redoStack, setRedoStack] = useState<EditorSnapshot[]>([]);

  // Live 9:16 Video Player & Scrubber state
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [isMuted, setIsMuted] = useState(false);
  const [currentSourceSec, setCurrentSourceSec] = useState(0);

  // Library Assets & Brand Profiles
  const [watermarks, setWatermarks] = useState<AssetItem[]>([]);
  const [lottieAssets, setLottieAssets] = useState<AssetItem[]>([]);
  const [brollAssets, setBrollAssets] = useState<AssetItem[]>([]);
  const [bgmAssets, setBgmAssets] = useState<AssetItem[]>([]);
  const [brandProfiles, setBrandProfiles] = useState<BrandProfile[]>([]);

  // Audio, Brand & Compliance
  const [selectedWatermarkPath, setSelectedWatermarkPath] = useState("");
  const [selectedBgmPath, setSelectedBgmPath] = useState("");
  const [soundDesign, setSoundDesign] = useState<SoundDesignOptions>({
    enable_auto_sfx: true,
    enable_bgm_ducking: false,
    enable_auto_bleep: true,
    enable_normalize: false,
    enable_denoise: false,
  });
  const [complianceBrief, setComplianceBrief] = useState(
    "Wajib watermark, durasi 15-60 detik, bebas kata kasar/shadowban.",
  );
  const [complianceResult, setComplianceResult] = useState<StudioComplianceResult | null>(null);
  const [checkingCompliance, setCheckingCompliance] = useState(false);

  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [rendering, setRendering] = useState(false);
  const [renderJob, setRenderJob] = useState<JobRecord | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const currentSnapshot = useCallback(
    (): EditorSnapshot => ({
      words,
      subtitlePreset,
      overlays,
      lottieOverlays,
      brollCutaways,
      kineticTheme,
      kineticBeats,
      enableColorGrade,
    }),
    [
      words,
      subtitlePreset,
      overlays,
      lottieOverlays,
      brollCutaways,
      kineticTheme,
      kineticBeats,
      enableColorGrade,
    ],
  );

  const pushUndoSnapshot = useCallback(() => {
    const snap = currentSnapshot();
    setUndoStack((prev) => [...prev.slice(-49), snap]);
    setRedoStack([]);
  }, [currentSnapshot]);

  const handleUndo = useCallback(() => {
    setUndoStack((prev) => {
      if (prev.length === 0) return prev;
      const previous = prev[prev.length - 1];
      setRedoStack((r) => [...r.slice(-49), currentSnapshot()]);
      setWords(previous.words);
      setSubtitlePreset(previous.subtitlePreset);
      setOverlays(previous.overlays);
      setLottieOverlays(previous.lottieOverlays);
      setBrollCutaways(previous.brollCutaways);
      setKineticTheme(previous.kineticTheme);
      setKineticBeats(previous.kineticBeats);
      setEnableColorGrade(previous.enableColorGrade);
      return prev.slice(0, -1);
    });
  }, [currentSnapshot]);

  const handleRedo = useCallback(() => {
    setRedoStack((prev) => {
      if (prev.length === 0) return prev;
      const next = prev[prev.length - 1];
      setUndoStack((u) => [...u.slice(-49), currentSnapshot()]);
      setWords(next.words);
      setSubtitlePreset(next.subtitlePreset);
      setOverlays(next.overlays);
      setLottieOverlays(next.lottieOverlays);
      setBrollCutaways(next.brollCutaways);
      setKineticTheme(next.kineticTheme);
      setKineticBeats(next.kineticBeats);
      setEnableColorGrade(next.enableColorGrade);
      return prev.slice(0, -1);
    });
  }, [currentSnapshot]);

  const updateWordsWithUndo = useCallback(
    (nextWords: StudioWordItem[]) => {
      pushUndoSnapshot();
      setWords(nextWords);
    },
    [pushUndoSnapshot],
  );

  const updateSubtitlePresetWithUndo = useCallback(
    (nextPreset: SubtitlePreset) => {
      if (nextPreset === subtitlePreset) return;
      pushUndoSnapshot();
      setSubtitlePreset(nextPreset);
    },
    [pushUndoSnapshot, subtitlePreset],
  );

  const updateOverlaysWithUndo = useCallback(
    (nextOverlays: StudioOverlayItem[]) => {
      pushUndoSnapshot();
      setOverlays(nextOverlays);
    },
    [pushUndoSnapshot],
  );

  const updateLottieWithUndo = useCallback(
    (next: StudioLottieOverlayItem[]) => {
      pushUndoSnapshot();
      setLottieOverlays(next);
    },
    [pushUndoSnapshot],
  );

  const updateBrollWithUndo = useCallback(
    (next: StudioBrollCutawayItem[]) => {
      pushUndoSnapshot();
      setBrollCutaways(next);
    },
    [pushUndoSnapshot],
  );

  const updateKineticBeatsWithUndo = useCallback(
    (next: KineticBeat[]) => {
      pushUndoSnapshot();
      setKineticBeats(next);
    },
    [pushUndoSnapshot],
  );

  const updateKineticThemeWithUndo = useCallback(
    (next: KineticThemeId) => {
      if (next === kineticTheme) return;
      pushUndoSnapshot();
      setKineticTheme(next);
    },
    [pushUndoSnapshot, kineticTheme],
  );

  const loadLibraryData = useCallback(async () => {
    try {
      const [assetsRes, brandsRes] = await Promise.all([
        api.listAssets().catch(() => ({ assets: [] })),
        api.listBrandProfiles().catch(() => ({ profiles: [] })),
      ]);
      setWatermarks(assetsRes.assets.filter((a) => a.category === "watermark"));
      setLottieAssets(assetsRes.assets.filter((a) => a.category === "lottie"));
      setBrollAssets(assetsRes.assets.filter((a) => a.category === "broll"));
      setBgmAssets(assetsRes.assets.filter((a) => a.category === "bgm"));
      setBrandProfiles(brandsRes.profiles);
    } catch {
      // Optional asset fetch
    }
  }, []);

  const loadClipList = useCallback(async () => {
    setLoadingClipList(true);
    try {
      const res = await listAllStudioClips();
      setAllClips(res.clips);
    } catch {
      // Handled gracefully
    } finally {
      setLoadingClipList(false);
    }
  }, []);

  const loadClip = useCallback(async (id: string) => {
    if (!id.trim()) return;
    setLoading(true);
    setError(null);
    setNotice(null);
    setRenderJob(null);
    setComplianceResult(null);
    setIsPlaying(false);
    setUndoStack([]);
    setRedoStack([]);
    try {
      const data = await api.studioGetClip(id.trim());
      setClipState(data);
      setSelectedClipId(data.clip_id);
      setWords(data.words);
      setSubtitlePreset(data.subtitle_preset);
      setOverlays(data.overlays);
      setLottieOverlays(data.lottie_overlays ?? []);
      setBrollCutaways(data.broll_cutaways ?? []);
      setKineticTheme(data.kinetic_theme ?? "green_smooth_bounce");
      setKineticBeats(data.kinetic_beats ?? []);
      setEnableColorGrade(
        data.enable_color_grade !== undefined ? Boolean(data.enable_color_grade) : true,
      );
      setSelectedWatermarkPath(data.watermark_path ?? "");
      setCurrentSourceSec(data.start_sec);
      if (data.sound_design_options) {
        setSoundDesign({
          enable_auto_sfx: Boolean(data.sound_design_options.enable_auto_sfx),
          enable_bgm_ducking: Boolean(data.sound_design_options.enable_bgm_ducking),
          enable_auto_bleep: Boolean(data.sound_design_options.enable_auto_bleep),
          enable_normalize: Boolean(data.sound_design_options.enable_normalize),
          enable_denoise: Boolean(data.sound_design_options.enable_denoise),
        });
        setSelectedBgmPath(data.sound_design_options.bgm_path ?? "");
      } else {
        setSoundDesign({
          enable_auto_sfx: true,
          enable_bgm_ducking: false,
          enable_auto_bleep: true,
          enable_normalize: false,
          enable_denoise: false,
        });
        setSelectedBgmPath("");
      }
    } catch (err) {
      setClipState(null);
      setWords([]);
      setOverlays([]);
      setLottieOverlays([]);
      setBrollCutaways([]);
      setKineticBeats([]);
      setSelectedWatermarkPath("");
      setSelectedBgmPath("");
      setError(err instanceof Error ? err.message : "Gagal memuat state klip Studio.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadLibraryData();
    void loadClipList();
  }, [loadLibraryData, loadClipList]);

  useEffect(() => {
    if (queryClipId) {
      setSelectedClipId(queryClipId);
      void loadClip(queryClipId);
    }
  }, [queryClipId, loadClip]);

  // Active non-deleted playback segments for real jump-cut playback
  const activePlaybackSegments = useMemo(() => {
    if (!clipState) return [];
    return buildActivePlaybackSegments(words, clipState.start_sec, clipState.end_sec);
  }, [words, clipState]);

  // Sync video position when clip changes
  useEffect(() => {
    const video = videoRef.current;
    if (!video || !clipState) return;
    video.pause();
    setIsPlaying(false);
    const targetStart = clipState.start_sec;
    setCurrentSourceSec(targetStart);
    if (video.readyState >= 1) {
      video.currentTime = targetStart;
    }
  }, [clipState?.clip_id, clipState?.media_path, clipState?.start_sec]);

  function handleVideoLoadedMetadata() {
    const video = videoRef.current;
    if (!video || !clipState) return;
    const firstStart = activePlaybackSegments[0]?.start ?? clipState.start_sec;
    video.currentTime = firstStart;
    setCurrentSourceSec(firstStart);
  }

  function handleVideoTimeUpdate() {
    const video = videoRef.current;
    if (!video || !clipState) return;
    const t = video.currentTime;

    if (t >= clipState.end_sec || isPastActiveSegments(t, activePlaybackSegments)) {
      const endTarget =
        activePlaybackSegments.length > 0
          ? activePlaybackSegments[activePlaybackSegments.length - 1].end
          : clipState.end_sec;
      video.pause();
      video.currentTime = endTarget;
      setIsPlaying(false);
      setCurrentSourceSec(endTarget);
      return;
    }

    if (t < clipState.start_sec) {
      const firstStart = activePlaybackSegments[0]?.start ?? clipState.start_sec;
      video.currentTime = firstStart;
      setCurrentSourceSec(firstStart);
      return;
    }

    // Real jump-cut playback: skip over deleted-word gaps immediately
    if (!video.paused && activePlaybackSegments.length > 0) {
      const jumpTo = findNextActiveTime(t, activePlaybackSegments);
      if (jumpTo !== null) {
        video.currentTime = jumpTo;
        setCurrentSourceSec(jumpTo);
        return;
      }
    }

    setCurrentSourceSec(t);
  }

  const handleTogglePlay = useCallback(() => {
    const video = videoRef.current;
    if (!video || !clipState) return;
    if (video.paused) {
      const firstStart = activePlaybackSegments[0]?.start ?? clipState.start_sec;
      const lastEnd =
        activePlaybackSegments.length > 0
          ? activePlaybackSegments[activePlaybackSegments.length - 1].end
          : clipState.end_sec;
      if (video.currentTime < firstStart || video.currentTime >= lastEnd - 0.05) {
        video.currentTime = firstStart;
        setCurrentSourceSec(firstStart);
      } else {
        const jumpTo = findNextActiveTime(video.currentTime, activePlaybackSegments);
        if (jumpTo !== null) {
          video.currentTime = jumpTo;
          setCurrentSourceSec(jumpTo);
        }
      }
      void video.play().catch(() => {
        setIsPlaying(false);
      });
    } else {
      video.pause();
    }
  }, [clipState, activePlaybackSegments]);

  const handleSkipToStart = useCallback(() => {
    const video = videoRef.current;
    if (!clipState) return;
    const firstStart = activePlaybackSegments[0]?.start ?? clipState.start_sec;
    setCurrentSourceSec(firstStart);
    if (video) {
      video.currentTime = firstStart;
    }
  }, [clipState, activePlaybackSegments]);

  const handleScrub = useCallback(
    (nextSec: number) => {
      if (!clipState) return;
      const clamped = Math.min(clipState.end_sec, Math.max(clipState.start_sec, nextSec));
      setCurrentSourceSec(clamped);
      if (videoRef.current) {
        videoRef.current.currentTime = clamped;
      }
    },
    [clipState],
  );

  const buildSoundDesignPayload = useCallback(
    (): SoundDesignOptions => ({
      ...soundDesign,
      bgm_path: selectedBgmPath || null,
    }),
    [soundDesign, selectedBgmPath],
  );

  const handleSaveEdits = useCallback(async () => {
    if (!clipState) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await api.studioUpdateClip(clipState.clip_id, {
        words,
        subtitle_preset: subtitlePreset,
        overlays,
        lottie_overlays: lottieOverlays,
        broll_cutaways: brollCutaways,
        kinetic_theme: kineticTheme,
        kinetic_beats: kineticBeats,
        enable_color_grade: enableColorGrade,
        render_fps: kineticBeats.length > 0 ? 60 : 30,
        watermark_path: selectedWatermarkPath,
        sound_design_options: buildSoundDesignPayload(),
      });
      setClipState(updated);
      setWords(updated.words);
      setSubtitlePreset(updated.subtitle_preset);
      setOverlays(updated.overlays);
      setLottieOverlays(updated.lottie_overlays ?? []);
      setBrollCutaways(updated.broll_cutaways ?? []);
      setKineticTheme(updated.kinetic_theme ?? kineticTheme);
      setKineticBeats(updated.kinetic_beats ?? []);
      setEnableColorGrade(
        updated.enable_color_grade !== undefined
          ? Boolean(updated.enable_color_grade)
          : enableColorGrade,
      );
      setSelectedWatermarkPath(updated.watermark_path ?? "");
      setSelectedBgmPath(updated.sound_design_options?.bgm_path ?? "");
      setNotice("Perubahan Studio tersimpan.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menyimpan edit Studio.");
    } finally {
      setSaving(false);
    }
  }, [
    clipState,
    words,
    subtitlePreset,
    overlays,
    lottieOverlays,
    brollCutaways,
    kineticTheme,
    kineticBeats,
    enableColorGrade,
    selectedWatermarkPath,
    buildSoundDesignPayload,
  ]);

  // Global Keyboard Shortcuts: Space, ArrowLeft/Right, Ctrl+S, Ctrl+Z, Ctrl+Y / Ctrl+Shift+Z
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      const mod = e.ctrlKey || e.metaKey;
      const key = e.key.toLowerCase();

      if (mod && key === "s") {
        e.preventDefault();
        if (clipState && !saving && !rendering) {
          void handleSaveEdits();
        }
        return;
      }

      if (isEditableElement(e.target)) return;

      if (mod && key === "z" && !e.shiftKey) {
        e.preventDefault();
        handleUndo();
        return;
      }
      if ((mod && key === "y") || (mod && e.shiftKey && key === "z")) {
        e.preventDefault();
        handleRedo();
        return;
      }
      if (e.code === "Space") {
        e.preventDefault();
        handleTogglePlay();
        return;
      }
      if (e.key === "ArrowLeft" && clipState) {
        e.preventDefault();
        handleScrub(currentSourceSec - 1);
        return;
      }
      if (e.key === "ArrowRight" && clipState) {
        e.preventDefault();
        handleScrub(currentSourceSec + 1);
      }
    }

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [
    clipState,
    saving,
    rendering,
    currentSourceSec,
    handleSaveEdits,
    handleUndo,
    handleRedo,
    handleTogglePlay,
    handleScrub,
  ]);

  function handleApplyBrandProfile(profileId: string) {
    const profile = brandProfiles.find((p) => p.id === profileId);
    if (!profile) return;
    pushUndoSnapshot();
    setSubtitlePreset(profile.subtitle_preset);
    setSelectedWatermarkPath(profile.watermark_path ?? "");
    setSelectedBgmPath(profile.bgm_path ?? "");
    if (profile.bgm_path) {
      setSoundDesign((prev) => ({ ...prev, enable_bgm_ducking: true }));
    }
    setNotice(`Brand Profile "${profile.name}" diterapkan.`);
  }

  function handleAddLottieOverlay(asset: AssetItem) {
    const startSec = clipState
      ? Number(
          Math.min(clipState.end_sec - 1, Math.max(clipState.start_sec, currentSourceSec)).toFixed(
            1,
          ),
        )
      : 0;
    updateLottieWithUndo([
      ...lottieOverlays,
      {
        id: `lottie-${Date.now()}-${lottieOverlays.length}`,
        src: asset.file_path,
        startSec,
        durationSec: 2.5,
        position: "top-right",
      },
    ]);
  }

  function handleAddBrollCutaway(asset: AssetItem) {
    const startSec = clipState
      ? Number(
          Math.min(clipState.end_sec - 1, Math.max(clipState.start_sec, currentSourceSec)).toFixed(
            1,
          ),
        )
      : 0;
    updateBrollWithUndo([
      ...brollCutaways,
      {
        id: `broll-${Date.now()}-${brollCutaways.length}`,
        src: asset.file_path,
        startSec,
        durationSec: 3.0,
      },
    ]);
  }

  async function handleRevealPath(filePath: string) {
    setError(null);
    try {
      await revealInFolder(filePath);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal membuka folder output.");
    }
  }

  async function handleCheckCompliance() {
    if (!clipState) return;
    setCheckingCompliance(true);
    setError(null);
    try {
      const result = await api.studioCheckCompliance(clipState.clip_id, {
        brief_text: complianceBrief,
        watermark_path: selectedWatermarkPath || null,
      });
      setComplianceResult(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menjalankan Brief Compliance check.");
    } finally {
      setCheckingCompliance(false);
    }
  }

  async function handleAutoDirectKinetic() {
    if (!clipState) return;
    setDirectingKinetic(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.studioKineticDirect(clipState.clip_id, {
        theme: kineticTheme,
      });
      pushUndoSnapshot();
      setKineticTheme(res.kinetic_theme);
      setKineticBeats(res.kinetic_beats);
      setEnableColorGrade(Boolean(res.enable_color_grade));
      setNotice(
        `Kinetic Director menyusun ${res.kinetic_beats.length} beat adegan (${res.render_fps}fps).`,
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Gagal menjalankan Kinetic Director.",
      );
    } finally {
      setDirectingKinetic(false);
    }
  }

  async function handleRender() {
    if (!clipState) return;
    setActiveTab("export");
    setRendering(true);
    setError(null);
    setNotice(null);
    try {
      await api.studioUpdateClip(clipState.clip_id, {
        words,
        subtitle_preset: subtitlePreset,
        overlays,
        lottie_overlays: lottieOverlays,
        broll_cutaways: brollCutaways,
        kinetic_theme: kineticTheme,
        kinetic_beats: kineticBeats,
        enable_color_grade: enableColorGrade,
        render_fps: kineticBeats.length > 0 ? 60 : 30,
        watermark_path: selectedWatermarkPath,
        sound_design_options: buildSoundDesignPayload(),
      });
      const { job_id } = await api.studioRenderClip(clipState.clip_id);
      const finalJob = await pollJobUntilDone(job_id, {
        onUpdate: (j) => setRenderJob(j),
      });
      setRenderJob(finalJob);
      if (finalJob.status === "failed" || finalJob.status === "cancelled") {
        throw new Error(finalJob.error || "Render MP4 gagal.");
      }
      await Promise.all([loadClip(clipState.clip_id), loadClipList()]);
      setNotice("Export MP4 selesai. Output tersimpan di folder renders lokal.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menjalankan render MP4.");
    } finally {
      setRendering(false);
    }
  }

  // Live Synchronized Subtitle Chunk
  const activeSubtitleChunk = useMemo(() => {
    const active = words.filter((w) => !w.deleted);
    if (active.length === 0) {
      return { words: [] as StudioWordItem[], spokenIndex: -1 };
    }
    let idx = active.findIndex(
      (w) => currentSourceSec >= w.start && currentSourceSec <= w.end,
    );
    if (idx === -1) {
      for (let i = active.length - 1; i >= 0; i -= 1) {
        if (currentSourceSec >= active[i].start) {
          idx = i;
          break;
        }
      }
    }
    if (idx === -1) idx = 0;
    const chunkSize = 4;
    const chunkStart = Math.floor(idx / chunkSize) * chunkSize;
    const chunk = active.slice(chunkStart, chunkStart + chunkSize);
    const spokenIndex = chunk.findIndex(
      (w) => currentSourceSec >= w.start && currentSourceSec <= w.end,
    );
    return {
      words: chunk,
      spokenIndex: spokenIndex !== -1 ? spokenIndex : idx - chunkStart,
    };
  }, [words, currentSourceSec]);

  const activeOverlays = useMemo(
    () =>
      overlays.filter(
        (ov) =>
          currentSourceSec >= ov.startSec &&
          currentSourceSec <= ov.startSec + ov.durationSec,
      ),
    [overlays, currentSourceSec],
  );

  const activeKineticBeat = useMemo(
    () =>
      kineticBeats.find(
        (beat) =>
          currentSourceSec >= beat.startSec && currentSourceSec <= beat.endSec,
      ) ?? null,
    [kineticBeats, currentSourceSec],
  );

  const clipStartSec = clipState ? clipState.start_sec : 0;
  const clipDurationSec = clipState
    ? Math.max(0.1, clipState.end_sec - clipState.start_sec)
    : 30;
  const elapsedClipSec = clipState
    ? Math.max(0, Math.min(clipDurationSec, currentSourceSec - clipState.start_sec))
    : 0;
  const playheadPct = Math.min(100, Math.max(0, (elapsedClipSec / clipDurationSec) * 100));

  const selectedWatermarkAsset = watermarks.find(
    (w) => w.file_path === selectedWatermarkPath,
  );

  function handleSelectClipChange(nextId: string) {
    setSelectedClipId(nextId);
    if (nextId) {
      void loadClip(nextId);
    } else {
      setClipState(null);
      setWords([]);
      setOverlays([]);
      setLottieOverlays([]);
      setBrollCutaways([]);
      setKineticBeats([]);
    }
  }

  function handleTimelineClick(e: React.MouseEvent<HTMLDivElement>) {
    if (!clipState) return;
    const rect = e.currentTarget.getBoundingClientRect();
    if (rect.width <= 0) return;
    const ratio = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
    handleScrub(clipState.start_sec + ratio * clipDurationSec);
  }

  const safeZoneBottomClass =
    safeZoneMode === "reels"
      ? "h-20"
      : safeZoneMode === "shorts"
        ? "h-16"
        : "h-16";
  const safeZoneRightClass =
    safeZoneMode === "shorts"
      ? "w-11"
      : safeZoneMode === "reels"
        ? "w-9"
        : "w-10";

  return (
    <div className="space-y-4">
      {/* Top Editor Header Bar */}
      <header className="flex min-h-[52px] flex-wrap items-center justify-between gap-3 border-b border-white/[0.07] pb-3.5">
        <div className="flex min-w-0 flex-wrap items-center gap-2.5">
          <h1 className="text-base font-semibold tracking-tight text-white">
            Reelo Studio
          </h1>
          <span className="text-zinc-700">/</span>
          <select
            aria-label="Pilih klip untuk diedit di Studio"
            value={selectedClipId}
            onChange={(e) => handleSelectClipChange(e.target.value)}
            disabled={loadingClipList && allClips.length === 0}
            className={`max-w-[300px] cursor-pointer rounded-lg border border-white/[0.08] bg-[#111114] px-3 py-1.5 text-xs text-zinc-100 transition-colors hover:border-white/[0.18] ${FOCUS_RING}`}
          >
            <option value="">
              {loadingClipList
                ? "Memuat daftar klip..."
                : allClips.length === 0
                  ? "— Belum ada klip tersedia —"
                  : "— Pilih Klip Studio —"}
            </option>
            {allClips.map((c) => (
              <option key={c.clip_id} value={c.clip_id}>
                {c.title} — {c.project_title} ({c.brief_match_score}%)
              </option>
            ))}
          </select>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {/* Undo / Redo */}
          <div className="flex items-center rounded-lg border border-white/[0.08] bg-[#111114] p-0.5">
            <button
              type="button"
              onClick={handleUndo}
              disabled={undoStack.length === 0}
              title="Undo (Ctrl+Z)"
              aria-label="Undo"
              className={`inline-flex h-7 w-7 cursor-pointer items-center justify-center rounded-md text-zinc-300 transition-colors hover:bg-white/[0.06] hover:text-white disabled:cursor-not-allowed disabled:opacity-30 ${FOCUS_RING}`}
            >
              <Undo2 className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={handleRedo}
              disabled={redoStack.length === 0}
              title="Redo (Ctrl+Y)"
              aria-label="Redo"
              className={`inline-flex h-7 w-7 cursor-pointer items-center justify-center rounded-md text-zinc-300 transition-colors hover:bg-white/[0.06] hover:text-white disabled:cursor-not-allowed disabled:opacity-30 ${FOCUS_RING}`}
            >
              <Redo2 className="h-3.5 w-3.5" />
            </button>
          </div>

          {/* Compliance Status Pill */}
          <button
            type="button"
            onClick={() => setActiveTab("export")}
            className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition-colors ${FOCUS_RING} ${
              complianceResult
                ? complianceResult.passed
                  ? "border-emerald-400/25 bg-emerald-500/10 text-emerald-400"
                  : "border-amber-400/25 bg-amber-500/10 text-amber-400"
                : "border-white/[0.08] bg-[#111114] text-zinc-400 hover:border-white/[0.16] hover:text-zinc-200"
            }`}
          >
            <ShieldCheck className="h-3.5 w-3.5" />
            <span>
              {complianceResult
                ? complianceResult.passed
                  ? "Compliance Lolos"
                  : "Perlu Cek"
                : "Compliance"}
            </span>
          </button>

          {/* Save */}
          <button
            type="button"
            onClick={() => void handleSaveEdits()}
            disabled={!clipState || saving || rendering}
            className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-white/[0.1] bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-200 transition-colors hover:bg-zinc-800 hover:text-white disabled:cursor-not-allowed disabled:opacity-45 ${FOCUS_RING}`}
          >
            <Save className="h-3.5 w-3.5" />
            {saving ? "Menyimpan..." : "Simpan"}
          </button>

          {/* Primary Export MP4 */}
          <button
            type="button"
            onClick={() => void handleRender()}
            disabled={!clipState || rendering}
            className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-white px-4 py-1.5 text-xs font-semibold text-zinc-950 transition-colors hover:bg-zinc-200 disabled:cursor-not-allowed disabled:opacity-45 ${FOCUS_RING}`}
          >
            {rendering ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Download className="h-3.5 w-3.5" />
            )}
            {rendering ? "Rendering..." : "Export MP4"}
          </button>
        </div>
      </header>

      {error && (
        <div className="rounded-xl border border-rose-500/25 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-300">
          {error}
        </div>
      )}

      {notice && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-400/25 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-400">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{notice}</span>
        </div>
      )}

      {/* 3-Pane Desktop NLE Editor Grid */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[320px_minmax(0,1fr)_340px]">
        {/* LEFT PANE: Descript Transcript Document */}
        <section className="min-w-0">
          <StudioTextEditor
            words={words}
            onChange={updateWordsWithUndo}
            currentSourceSec={currentSourceSec}
            onSeek={handleScrub}
          />
        </section>

        {/* CENTER STAGE: 9:16 Live Canvas + Transport + Visual Timeline Track */}
        <section className="flex min-w-0 flex-col rounded-xl border border-white/[0.07] bg-[#111114] p-4">
          {/* Canvas Top Bar: Safe-Zone Selector */}
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-medium text-zinc-300">
              <span className="h-2 w-2 rounded-full bg-emerald-400" />
              <span>Preview 9:16</span>
              {clipState && (
                <span className="max-w-[180px] truncate text-[11px] text-zinc-500">
                  · {clipState.title}
                </span>
              )}
            </div>

            <div className="flex items-center gap-1 rounded-lg border border-white/[0.07] bg-[#09090B] p-0.5">
              <Shield className="ml-1.5 mr-0.5 h-3 w-3 text-zinc-500" />
              {SAFE_ZONE_OPTIONS.map((opt) => {
                const active = safeZoneMode === opt.id;
                return (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setSafeZoneMode(opt.id)}
                    className={`cursor-pointer rounded-md px-2 py-0.5 text-[10px] font-medium transition-colors ${FOCUS_RING} ${
                      active
                        ? "bg-white/[0.12] text-white"
                        : "text-zinc-500 hover:text-zinc-300"
                    }`}
                  >
                    {opt.label}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Centered 9:16 Phone Frame */}
          <div className="flex flex-1 flex-col items-center justify-center">
            <div className="relative mx-auto aspect-[9/16] w-full max-w-[300px] overflow-hidden rounded-2xl border border-white/[0.1] bg-[#09090B]">
              {selectedWatermarkPath && (
                <div className="pointer-events-none absolute right-3 top-12 z-20 rounded bg-black/75 px-1.5 py-0.5 text-[9px] font-medium text-zinc-200 ring-1 ring-white/15">
                  WM: {selectedWatermarkAsset?.name ?? "Aktif"}
                </div>
              )}

              {clipState?.media_path ? (
                <video
                  ref={videoRef}
                  src={mediaStreamUrl(clipState.media_path)}
                  muted={isMuted}
                  playsInline
                  preload="metadata"
                  onLoadedMetadata={handleVideoLoadedMetadata}
                  onTimeUpdate={handleVideoTimeUpdate}
                  onPlay={() => setIsPlaying(true)}
                  onPause={() => setIsPlaying(false)}
                  onEnded={() => setIsPlaying(false)}
                  onClick={handleTogglePlay}
                  className="h-full w-full cursor-pointer object-cover"
                />
              ) : (
                <div className="flex h-full flex-col items-center justify-center p-6 text-center">
                  <Film className="h-8 w-8 text-zinc-700" />
                  <div className="mt-2.5 text-xs font-medium text-zinc-400">
                    {loading
                      ? "Memuat klip..."
                      : clipState
                        ? clipState.title
                        : "Pilih klip di header atas"}
                  </div>
                </div>
              )}

              {/* Live Kinetic Motion Preview (takes over subtitles when active) */}
              {activeKineticBeat && (
                <KineticPreviewOverlay
                  beat={activeKineticBeat}
                  theme={kineticTheme}
                  enableColorGrade={enableColorGrade}
                />
              )}

              {/* Live Synchronized Active Overlays */}
              {!activeKineticBeat && activeOverlays.length > 0 && (
                <div className="pointer-events-none absolute left-3 right-11 top-14 z-10 space-y-1.5">
                  {activeOverlays.slice(0, 2).map((ov, idx) => (
                    <div
                      key={ov.id ?? `${ov.template}-${idx}`}
                      className="rounded-xl border border-white/15 bg-[#09090B]/90 px-3 py-2 text-left shadow-lg backdrop-blur-sm"
                    >
                      <span
                        className="rounded px-1.5 py-0.5 font-mono text-[9px] font-semibold uppercase tracking-wide"
                        style={{
                          backgroundColor: `${ov.accentColor || "#a78bfa"}25`,
                          color: ov.accentColor || "#a78bfa",
                        }}
                      >
                        {ov.template}
                      </span>
                      <div className="mt-1 text-xs font-bold text-white">{ov.title}</div>
                      {ov.value && (
                        <div
                          className="text-sm font-extrabold"
                          style={{ color: ov.accentColor || "#a78bfa" }}
                        >
                          {ov.value}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}

              {/* Live Synchronized Subtitle Overlay (hidden when Kinetic Mode is active) */}
              {kineticBeats.length === 0 && (
              <div className="pointer-events-none absolute bottom-20 left-3 right-10 z-10 text-center">
                {activeSubtitleChunk.words.length > 0 ? (
                  <div
                    className={
                      subtitlePreset === "ali_abdaal"
                        ? "inline-flex flex-wrap items-center justify-center gap-1 rounded-lg bg-[#09090B]/85 px-2.5 py-1.5 shadow-md"
                        : "inline-flex flex-wrap items-center justify-center gap-1.5 px-1.5 py-1"
                    }
                  >
                    {activeSubtitleChunk.words.map((item, idx) => {
                      const isSpoken = idx === activeSubtitleChunk.spokenIndex;
                      let wordClass = "text-sm leading-snug transition-colors duration-100 ";
                      if (subtitlePreset === "hormozi") {
                        wordClass += isSpoken
                          ? "scale-105 font-black uppercase tracking-wide text-amber-300 drop-shadow-[0_2px_4px_rgba(0,0,0,0.95)]"
                          : "font-black uppercase tracking-wide text-white drop-shadow-[0_2px_4px_rgba(0,0,0,0.95)]";
                      } else if (subtitlePreset === "ali_abdaal") {
                        wordClass += isSpoken
                          ? "rounded bg-white px-1.5 py-0.5 font-semibold text-zinc-950"
                          : "font-semibold text-zinc-100";
                      } else if (subtitlePreset === "karaoke") {
                        wordClass += isSpoken
                          ? "font-extrabold text-emerald-400 underline decoration-emerald-400 decoration-2 underline-offset-4 drop-shadow-[0_2px_4px_rgba(0,0,0,0.9)]"
                          : "font-bold text-zinc-200 drop-shadow-[0_2px_4px_rgba(0,0,0,0.9)]";
                      } else {
                        wordClass += isSpoken
                          ? "font-semibold text-white drop-shadow-[0_1px_3px_rgba(0,0,0,0.9)]"
                          : "font-medium text-zinc-300 drop-shadow-[0_1px_3px_rgba(0,0,0,0.9)]";
                      }
                      return (
                        <span key={`${item.word}-${item.start}-${idx}`} className={wordClass}>
                          {item.word}
                        </span>
                      );
                    })}
                  </div>
                ) : (
                  <span className="inline-block rounded bg-black/60 px-2.5 py-1 text-[11px] text-zinc-400">
                    Subtitle aktif saat klip dimuat
                  </span>
                )}
              </div>
              )}

              {/* Platform Safe-Zone Overlay */}
              {safeZoneMode !== "off" && (
                <>
                  <div className="pointer-events-none absolute inset-x-0 top-0 z-20 h-11 border-b border-dashed border-amber-400/45 bg-amber-500/10 px-2 pt-1 text-[9px] font-medium uppercase tracking-wider text-amber-300">
                    {safeZoneMode} Top UI
                  </div>
                  <div
                    className={`pointer-events-none absolute bottom-16 right-0 top-11 z-20 ${safeZoneRightClass} border-l border-dashed border-amber-400/45 bg-amber-500/10`}
                  />
                  <div
                    className={`pointer-events-none absolute inset-x-0 bottom-0 z-20 ${safeZoneBottomClass} border-t border-dashed border-amber-400/45 bg-amber-500/10 px-2 pt-1 text-[9px] font-medium uppercase tracking-wider text-amber-300`}
                  >
                    {safeZoneMode} Caption &amp; CTA Safe-Zone
                  </div>
                </>
              )}
            </div>
          </div>

          {/* Sleek Transport Bar + Visual Timeline Strip */}
          <div className="mt-4 space-y-2.5 rounded-xl border border-white/[0.06] bg-[#09090B] p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={handleTogglePlay}
                  disabled={!clipState?.media_path}
                  aria-label={isPlaying ? "Jeda video" : "Putar video"}
                  className={`inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-lg bg-white text-zinc-950 transition-colors hover:bg-zinc-200 disabled:cursor-not-allowed disabled:opacity-40 ${FOCUS_RING}`}
                >
                  {isPlaying ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
                </button>
                <button
                  type="button"
                  onClick={handleSkipToStart}
                  disabled={!clipState}
                  aria-label="Kembali ke awal klip"
                  className={`inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-lg border border-white/[0.08] bg-zinc-900 text-zinc-300 transition-colors hover:bg-zinc-800 hover:text-white disabled:opacity-40 ${FOCUS_RING}`}
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => setIsMuted((m) => !m)}
                  disabled={!clipState?.media_path}
                  aria-label={isMuted ? "Aktifkan suara" : "Bisukan suara"}
                  className={`inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-lg border border-white/[0.08] bg-zinc-900 text-zinc-300 transition-colors hover:bg-zinc-800 hover:text-white disabled:opacity-40 ${FOCUS_RING}`}
                >
                  {isMuted ? (
                    <VolumeX className="h-3.5 w-3.5 text-rose-400" />
                  ) : (
                    <Volume2 className="h-3.5 w-3.5 text-zinc-200" />
                  )}
                </button>
              </div>

              <span className="font-mono text-xs font-medium tabular-nums text-zinc-200">
                {formatTimecode(elapsedClipSec)}{" "}
                <span className="text-zinc-600">/</span>{" "}
                <span className="text-zinc-400">{formatTimecode(clipDurationSec)}</span>
              </span>

              <div className="hidden items-center gap-1 text-[10px] text-zinc-500 sm:flex">
                <span className="rounded border border-white/[0.07] bg-zinc-900 px-1.5 py-0.5 font-mono">
                  Space
                </span>
                <span className="rounded border border-white/[0.07] bg-zinc-900 px-1.5 py-0.5 font-mono">
                  ←/→
                </span>
                <span className="rounded border border-white/[0.07] bg-zinc-900 px-1.5 py-0.5 font-mono">
                  Ctrl+S
                </span>
              </div>
            </div>

            {/* Range Scrubber */}
            <input
              type="range"
              aria-label="Timeline scrubber klip"
              min={clipState ? clipState.start_sec : 0}
              max={clipState ? Math.max(clipState.start_sec + 0.1, clipState.end_sec) : 30}
              step={0.05}
              value={currentSourceSec}
              disabled={!clipState}
              onChange={(e) => handleScrub(Number(e.target.value))}
              className={`h-1.5 w-full cursor-pointer accent-white disabled:opacity-40 ${FOCUS_RING}`}
            />

            {/* Visual Timeline Strip: Active segments (zinc-200), Cut gaps (rose-500/40), Overlay cues (violet-400) */}
            <div className="space-y-1.5">
              <div
                role="presentation"
                onClick={handleTimelineClick}
                title="Klik untuk lompat ke posisi timeline"
                className="relative h-6 w-full cursor-pointer overflow-hidden rounded-md border border-white/[0.07] bg-rose-500/40"
              >
                {/* Active Playback Segments */}
                {clipState && activePlaybackSegments.length > 0 ? (
                  activePlaybackSegments.map((seg, idx) => {
                    const leftPct = Math.max(
                      0,
                      ((seg.start - clipStartSec) / clipDurationSec) * 100,
                    );
                    const widthPct = Math.max(
                      0.5,
                      ((seg.end - seg.start) / clipDurationSec) * 100,
                    );
                    return (
                      <div
                        key={`seg-${idx}`}
                        style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                        className="absolute inset-y-0 bg-zinc-200/85"
                      />
                    );
                  })
                ) : (
                  <div className="absolute inset-0 bg-zinc-800/80" />
                )}

                {/* Overlay Cue Ticks */}
                {clipState &&
                  overlays.map((ov, idx) => {
                    const leftPct = Math.min(
                      99,
                      Math.max(0, ((ov.startSec - clipStartSec) / clipDurationSec) * 100),
                    );
                    const widthPct = Math.max(
                      1.5,
                      (ov.durationSec / clipDurationSec) * 100,
                    );
                    return (
                      <div
                        key={ov.id ?? `ov-tick-${idx}`}
                        style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                        title={`Overlay: ${ov.title} (${ov.startSec}s)`}
                        className="absolute bottom-0 h-1.5 rounded-sm bg-violet-400"
                      />
                    );
                  })}

                {/* Kinetic Beat Ticks */}
                {clipState &&
                  kineticBeats.map((beat) => {
                    const leftPct = Math.min(
                      99,
                      Math.max(0, ((beat.startSec - clipStartSec) / clipDurationSec) * 100),
                    );
                    const widthPct = Math.max(
                      1.5,
                      ((beat.endSec - beat.startSec) / clipDurationSec) * 100,
                    );
                    return (
                      <div
                        key={`kb-${beat.id}`}
                        style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                        title={`Kinetic (${beat.mode}): ${beat.heroWord ?? beat.topBadge ?? ""}`}
                        className="absolute top-0 h-1.5 rounded-sm bg-emerald-400"
                      />
                    );
                  })}

                {/* Playhead Indicator */}
                {clipState && (
                  <div
                    style={{ left: `${playheadPct}%` }}
                    className="pointer-events-none absolute inset-y-0 w-0.5 bg-white shadow-[0_0_6px_rgba(255,255,255,0.9)]"
                  />
                )}
              </div>

              <div className="flex items-center justify-between text-[10px] text-zinc-500">
                <div className="flex items-center gap-3">
                  <span className="inline-flex items-center gap-1">
                    <span className="h-2 w-2 rounded-sm bg-zinc-200" />
                    Aktif
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <span className="h-2 w-2 rounded-sm bg-rose-500/60" />
                    Cut
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <span className="h-2 w-2 rounded-sm bg-violet-400" />
                    Overlay ({overlays.length})
                  </span>
                  {kineticBeats.length > 0 && (
                    <span className="inline-flex items-center gap-1 text-emerald-400">
                      <span className="h-2 w-2 rounded-sm bg-emerald-400" />
                      Kinetic ({kineticBeats.length})
                    </span>
                  )}
                </div>
                <span className="font-mono tabular-nums">
                  {activePlaybackSegments.length} segmen
                </span>
              </div>
            </div>
          </div>
        </section>

        {/* RIGHT PANE: CapCut-style 4-Tab Contextual Inspector */}
        <section className="flex min-w-0 flex-col rounded-xl border border-white/[0.07] bg-[#111114]">
          {/* 4-Tab Bar */}
          <nav
            aria-label="Tab Inspector Studio"
            className="grid grid-cols-4 gap-1 border-b border-white/[0.06] p-2"
          >
            {(
              [
                { id: "caption" as const, label: "Caption", icon: Type },
                { id: "graphics" as const, label: "Graphics", icon: Layers },
                { id: "audio" as const, label: "Audio", icon: Music },
                { id: "export" as const, label: "Export", icon: Download },
              ] as const
            ).map((tab) => {
              const Icon = tab.icon;
              const isActive = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  className={`flex cursor-pointer flex-col items-center justify-center gap-1 rounded-lg px-2 py-2 text-[11px] font-medium transition-colors ${FOCUS_RING} ${
                    isActive
                      ? "bg-white/[0.1] text-white"
                      : "text-zinc-500 hover:bg-white/[0.04] hover:text-zinc-200"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  <span>{tab.label}</span>
                </button>
              );
            })}
          </nav>

          {/* Inspector Scrollable Body */}
          <div className="flex-1 space-y-4 overflow-y-auto p-3.5 xl:max-h-[calc(100vh-200px)]">
            {/* TAB 1: CAPTION */}
            {activeTab === "caption" && (
              <div className="space-y-3">
                <div>
                  <h2 className="text-xs font-semibold text-white">Preset Subtitle</h2>
                  <p className="mt-0.5 text-[11px] text-zinc-500">
                    Pilih gaya subtitle real-time untuk canvas 9:16 dan render NVENC.
                  </p>
                </div>

                <div className="space-y-2">
                  {SUBTITLE_PRESETS.map((preset) => {
                    const active = subtitlePreset === preset.id;
                    return (
                      <button
                        key={preset.id}
                        type="button"
                        onClick={() => updateSubtitlePresetWithUndo(preset.id)}
                        className={`w-full cursor-pointer rounded-xl border p-3 text-left transition-colors ${FOCUS_RING} ${
                          active
                            ? "border-violet-400/50 bg-violet-500/10"
                            : "border-white/[0.07] bg-zinc-900/60 hover:border-white/[0.16]"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-semibold text-white">
                            {preset.label}
                          </span>
                          {active && (
                            <span className="rounded bg-violet-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-violet-300">
                              Aktif
                            </span>
                          )}
                        </div>
                        <p className="mt-0.5 text-[11px] text-zinc-400">{preset.desc}</p>
                        {/* Visual Preview Pill */}
                        <div className="mt-2.5 flex items-center justify-center rounded-lg border border-white/[0.06] bg-[#09090B] py-2">
                          {preset.id === "hormozi" && (
                            <span className="text-xs font-black uppercase tracking-wide text-amber-300">
                              {preset.sample}
                            </span>
                          )}
                          {preset.id === "ali_abdaal" && (
                            <span className="rounded bg-white px-2 py-0.5 text-[11px] font-semibold text-zinc-950">
                              {preset.sample}
                            </span>
                          )}
                          {preset.id === "minimalis" && (
                            <span className="text-xs font-medium text-zinc-200">
                              {preset.sample}
                            </span>
                          )}
                          {preset.id === "karaoke" && (
                            <span className="text-xs font-extrabold text-emerald-400 underline decoration-emerald-400 decoration-2 underline-offset-4">
                              {preset.sample}
                            </span>
                          )}
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {/* TAB 2: GRAPHICS (Kinetic Motion Engine + 32 Templates + Lottie + B-Roll) */}
            {activeTab === "graphics" && (
              <div className="space-y-5">
                <KineticInspector
                  kineticTheme={kineticTheme}
                  kineticBeats={kineticBeats}
                  enableColorGrade={enableColorGrade}
                  clipStartSec={clipState ? clipState.start_sec : 0}
                  clipEndSec={clipState ? clipState.end_sec : 30}
                  currentSourceSec={currentSourceSec}
                  directing={directingKinetic}
                  disabled={!clipState}
                  onThemeChange={updateKineticThemeWithUndo}
                  onBeatsChange={updateKineticBeatsWithUndo}
                  onColorGradeChange={(enabled) => {
                    pushUndoSnapshot();
                    setEnableColorGrade(enabled);
                  }}
                  onAutoDirect={() => void handleAutoDirectKinetic()}
                  onSeek={handleScrub}
                />

                <OverlayInspector
                  overlays={overlays}
                  clipStartSec={clipState ? clipState.start_sec : 0}
                  clipEndSec={clipState ? clipState.end_sec : 30}
                  onChange={updateOverlaysWithUndo}
                />

                {/* Lottie JSON Overlays */}
                <div className="space-y-2.5 border-t border-white/[0.06] pt-4">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <Sparkles className="h-3.5 w-3.5 text-violet-400" />
                      <h3 className="text-xs font-semibold text-white">
                        Lottie Overlays ({lottieOverlays.length})
                      </h3>
                    </div>
                    <span className="text-[10px] text-zinc-500">
                      {lottieAssets.length} aset
                    </span>
                  </div>

                  {lottieAssets.length > 0 ? (
                    <div className="flex flex-wrap gap-1.5">
                      {lottieAssets.map((asset) => (
                        <button
                          key={asset.id}
                          type="button"
                          onClick={() => handleAddLottieOverlay(asset)}
                          className={`inline-flex cursor-pointer items-center gap-1 rounded-md border border-white/[0.08] bg-zinc-900 px-2 py-1 text-[11px] text-zinc-200 hover:border-violet-400/40 hover:text-white ${FOCUS_RING}`}
                        >
                          <Plus className="h-3 w-3 text-violet-400" />
                          {asset.name}
                        </button>
                      ))}
                    </div>
                  ) : (
                    <div className="text-[11px] text-zinc-500">
                      Belum ada aset Lottie. Tambahkan di Brand &amp; Aset.
                    </div>
                  )}

                  {lottieOverlays.length > 0 && (
                    <div className="space-y-2">
                      {lottieOverlays.map((item, idx) => (
                        <div
                          key={item.id ?? `lottie-${idx}`}
                          className="space-y-2 rounded-lg border border-white/[0.07] bg-[#09090B] p-2.5 text-xs"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="truncate font-mono text-[11px] text-violet-300">
                              {item.src.split(/[\\/]/).pop()}
                            </span>
                            <button
                              type="button"
                              onClick={() =>
                                updateLottieWithUndo(
                                  lottieOverlays.filter((_, i) => i !== idx),
                                )
                              }
                              aria-label="Hapus Lottie overlay"
                              className="cursor-pointer rounded p-1 text-rose-400 hover:bg-rose-500/15"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </div>
                          <div className="grid grid-cols-3 gap-1.5">
                            <label className="text-[10px] text-zinc-400">
                              Mulai (s)
                              <input
                                type="number"
                                step={0.5}
                                min={0}
                                value={item.startSec}
                                onChange={(e) =>
                                  updateLottieWithUndo(
                                    lottieOverlays.map((l, i) =>
                                      i === idx
                                        ? {
                                            ...l,
                                            startSec: Math.max(0, Number(e.target.value) || 0),
                                          }
                                        : l,
                                    ),
                                  )
                                }
                                className="mt-0.5 w-full rounded border border-white/[0.08] bg-zinc-900 px-1.5 py-1 text-[11px] tabular-nums text-white"
                              />
                            </label>
                            <label className="text-[10px] text-zinc-400">
                              Durasi (s)
                              <input
                                type="number"
                                step={0.5}
                                min={0.5}
                                value={item.durationSec}
                                onChange={(e) =>
                                  updateLottieWithUndo(
                                    lottieOverlays.map((l, i) =>
                                      i === idx
                                        ? {
                                            ...l,
                                            durationSec: Math.max(
                                              0.5,
                                              Number(e.target.value) || 1,
                                            ),
                                          }
                                        : l,
                                    ),
                                  )
                                }
                                className="mt-0.5 w-full rounded border border-white/[0.08] bg-zinc-900 px-1.5 py-1 text-[11px] tabular-nums text-white"
                              />
                            </label>
                            <label className="text-[10px] text-zinc-400">
                              Posisi
                              <select
                                value={item.position}
                                onChange={(e) =>
                                  updateLottieWithUndo(
                                    lottieOverlays.map((l, i) =>
                                      i === idx ? { ...l, position: e.target.value } : l,
                                    ),
                                  )
                                }
                                className="mt-0.5 w-full cursor-pointer rounded border border-white/[0.08] bg-zinc-900 px-1 py-1 text-[11px] text-white"
                              >
                                {LOTTIE_POSITIONS.map((pos) => (
                                  <option key={pos.id} value={pos.id}>
                                    {pos.label}
                                  </option>
                                ))}
                              </select>
                            </label>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Timed B-Roll Cutaways */}
                <div className="space-y-2.5 border-t border-white/[0.06] pt-4">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <Film className="h-3.5 w-3.5 text-zinc-300" />
                      <h3 className="text-xs font-semibold text-white">
                        B-Roll Cutaways ({brollCutaways.length})
                      </h3>
                    </div>
                    <span className="text-[10px] text-zinc-500">
                      {brollAssets.length} aset
                    </span>
                  </div>

                  {brollAssets.length > 0 ? (
                    <div className="flex flex-wrap gap-1.5">
                      {brollAssets.map((asset) => (
                        <button
                          key={asset.id}
                          type="button"
                          onClick={() => handleAddBrollCutaway(asset)}
                          className={`inline-flex cursor-pointer items-center gap-1 rounded-md border border-white/[0.08] bg-zinc-900 px-2 py-1 text-[11px] text-zinc-200 hover:border-white/[0.2] hover:text-white ${FOCUS_RING}`}
                        >
                          <Plus className="h-3 w-3 text-zinc-400" />
                          {asset.name}
                        </button>
                      ))}
                    </div>
                  ) : (
                    <div className="text-[11px] text-zinc-500">
                      Belum ada aset B-Roll. Unduh atau impor MP4 di Brand &amp; Aset.
                    </div>
                  )}

                  {brollCutaways.length > 0 && (
                    <div className="space-y-2">
                      {brollCutaways.map((item, idx) => (
                        <div
                          key={item.id ?? `broll-${idx}`}
                          className="space-y-2 rounded-lg border border-white/[0.07] bg-[#09090B] p-2.5 text-xs"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="truncate font-mono text-[11px] text-zinc-300">
                              {item.src.split(/[\\/]/).pop()}
                            </span>
                            <button
                              type="button"
                              onClick={() =>
                                updateBrollWithUndo(
                                  brollCutaways.filter((_, i) => i !== idx),
                                )
                              }
                              aria-label="Hapus B-Roll cutaway"
                              className="cursor-pointer rounded p-1 text-rose-400 hover:bg-rose-500/15"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </div>
                          <div className="grid grid-cols-2 gap-1.5">
                            <label className="text-[10px] text-zinc-400">
                              Mulai (s)
                              <input
                                type="number"
                                step={0.5}
                                min={0}
                                value={item.startSec}
                                onChange={(e) =>
                                  updateBrollWithUndo(
                                    brollCutaways.map((b, i) =>
                                      i === idx
                                        ? {
                                            ...b,
                                            startSec: Math.max(0, Number(e.target.value) || 0),
                                          }
                                        : b,
                                    ),
                                  )
                                }
                                className="mt-0.5 w-full rounded border border-white/[0.08] bg-zinc-900 px-1.5 py-1 text-[11px] tabular-nums text-white"
                              />
                            </label>
                            <label className="text-[10px] text-zinc-400">
                              Durasi (s)
                              <input
                                type="number"
                                step={0.5}
                                min={0.5}
                                value={item.durationSec}
                                onChange={(e) =>
                                  updateBrollWithUndo(
                                    brollCutaways.map((b, i) =>
                                      i === idx
                                        ? {
                                            ...b,
                                            durationSec: Math.max(
                                              0.5,
                                              Number(e.target.value) || 1,
                                            ),
                                          }
                                        : b,
                                    ),
                                  )
                                }
                                className="mt-0.5 w-full rounded border border-white/[0.08] bg-zinc-900 px-1.5 py-1 text-[11px] tabular-nums text-white"
                              />
                            </label>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* TAB 3: AUDIO & BRAND */}
            {activeTab === "audio" && (
              <div className="space-y-4">
                {/* Brand Profile 1-Click Applier */}
                <div className="space-y-2 rounded-xl border border-white/[0.06] bg-zinc-900/50 p-3">
                  <div className="flex items-center gap-1.5">
                    <Palette className="h-3.5 w-3.5 text-violet-400" />
                    <h3 className="text-xs font-semibold text-white">
                      Brand Profile (1-Klik)
                    </h3>
                  </div>

                  {brandProfiles.length === 0 ? (
                    <p className="text-[11px] text-zinc-500">
                      Belum ada Brand Profile. Buat di halaman Brand &amp; Aset.
                    </p>
                  ) : (
                    <div className="flex flex-wrap gap-1.5">
                      {brandProfiles.map((profile) => (
                        <button
                          key={profile.id}
                          type="button"
                          onClick={() => handleApplyBrandProfile(profile.id)}
                          className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-violet-400/25 bg-violet-500/10 px-2.5 py-1.5 text-xs font-medium text-violet-300 transition-colors hover:bg-violet-500/20 ${FOCUS_RING}`}
                        >
                          <Palette className="h-3 w-3" />
                          {profile.name}
                        </button>
                      ))}
                    </div>
                  )}
                </div>

                {/* Watermark & Custom BGM */}
                <div className="space-y-2.5">
                  <h3 className="flex items-center gap-1.5 text-xs font-semibold text-white">
                    <ImageIcon className="h-3.5 w-3.5 text-zinc-400" />
                    Watermark &amp; BGM
                  </h3>

                  <label className="block text-[11px] text-zinc-400">
                    Watermark Logo
                    <select
                      value={selectedWatermarkPath}
                      onChange={(e) => setSelectedWatermarkPath(e.target.value)}
                      className={`mt-1 w-full cursor-pointer rounded-lg border border-white/[0.08] bg-[#09090B] px-2.5 py-1.5 text-xs text-white ${FOCUS_RING}`}
                    >
                      <option value="">— Tanpa Watermark —</option>
                      {watermarks.map((wm) => (
                        <option key={wm.id} value={wm.file_path}>
                          {wm.name}
                        </option>
                      ))}
                    </select>
                  </label>

                  <label className="block text-[11px] text-zinc-400">
                    Custom BGM Musik
                    <select
                      value={selectedBgmPath}
                      onChange={(e) => setSelectedBgmPath(e.target.value)}
                      className={`mt-1 w-full cursor-pointer rounded-lg border border-white/[0.08] bg-[#09090B] px-2.5 py-1.5 text-xs text-white ${FOCUS_RING}`}
                    >
                      <option value="">— BGM Bawaan / Tanpa Custom BGM —</option>
                      {bgmAssets.map((bgm) => (
                        <option key={bgm.id} value={bgm.file_path}>
                          {bgm.name}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>

                {/* Audio Processing Toggles */}
                <div className="space-y-2 border-t border-white/[0.06] pt-3">
                  <h3 className="text-xs font-semibold text-white">Audio Mastering</h3>

                  {(
                    [
                      {
                        label: "Auto SFX Overlay (Whoosh/Pop/Ding)",
                        checked: soundDesign.enable_auto_sfx,
                        key: "enable_auto_sfx" as const,
                      },
                      {
                        label: "BGM Ducking (-18dB saat bicara)",
                        checked: soundDesign.enable_bgm_ducking,
                        key: "enable_bgm_ducking" as const,
                      },
                      {
                        label: "Auto-Bleep 1000Hz (Sensor Shadowban)",
                        checked: soundDesign.enable_auto_bleep,
                        key: "enable_auto_bleep" as const,
                      },
                      {
                        label: "Broadcast Normalize (-14 LUFS)",
                        checked: Boolean(soundDesign.enable_normalize),
                        key: "enable_normalize" as const,
                      },
                      {
                        label: "Voice Denoise (Redam Noise Latar)",
                        checked: Boolean(soundDesign.enable_denoise),
                        key: "enable_denoise" as const,
                      },
                    ] as const
                  ).map((item) => (
                    <label
                      key={item.key}
                      className="flex cursor-pointer items-center justify-between gap-2 rounded-lg border border-white/[0.06] bg-[#09090B] px-3 py-2 text-xs text-zinc-200"
                    >
                      <span>{item.label}</span>
                      <input
                        type="checkbox"
                        checked={item.checked}
                        onChange={(e) =>
                          setSoundDesign((prev) => ({
                            ...prev,
                            [item.key]: e.target.checked,
                          }))
                        }
                        className="h-3.5 w-3.5 shrink-0 cursor-pointer accent-violet-500"
                      />
                    </label>
                  ))}
                </div>
              </div>
            )}

            {/* TAB 4: EXPORT & COMPLIANCE */}
            {activeTab === "export" && (
              <div className="space-y-4">
                {/* Brief Compliance Checklist */}
                <div className="space-y-2.5 rounded-xl border border-white/[0.06] bg-zinc-900/50 p-3">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold text-white">
                      <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
                      Brief Compliance
                    </h3>
                    {complianceResult && (
                      <span
                        className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase ${
                          complianceResult.passed
                            ? "bg-emerald-500/15 text-emerald-400"
                            : "bg-amber-500/15 text-amber-400"
                        }`}
                      >
                        {complianceResult.passed ? "Lolos" : "Perlu Perbaikan"}
                      </span>
                    )}
                  </div>

                  <textarea
                    rows={2}
                    value={complianceBrief}
                    onChange={(e) => setComplianceBrief(e.target.value)}
                    className={`w-full rounded-lg border border-white/[0.08] bg-[#09090B] p-2 text-xs text-zinc-100 ${FOCUS_RING}`}
                  />

                  <button
                    type="button"
                    disabled={!clipState || checkingCompliance}
                    onClick={() => void handleCheckCompliance()}
                    className={`inline-flex w-full cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-white/[0.1] bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-200 transition-colors hover:bg-zinc-800 hover:text-white disabled:opacity-50 ${FOCUS_RING}`}
                  >
                    {checkingCompliance ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <ShieldCheck className="h-3.5 w-3.5" />
                    )}
                    Cek Brief Compliance
                  </button>

                  {complianceResult && (
                    <div className="space-y-1.5 rounded-lg border border-white/[0.06] bg-[#09090B] p-2.5 text-[11px]">
                      {complianceResult.checks.map((chk) => (
                        <div key={chk.id} className="flex items-start gap-2">
                          {chk.passed ? (
                            <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400" />
                          ) : (
                            <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-400" />
                          )}
                          <span className={chk.passed ? "text-zinc-300" : "text-rose-300"}>
                            {chk.message}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Render Status Card */}
                {renderJob && (
                  <div className="space-y-2 rounded-xl border border-white/[0.07] bg-[#09090B] p-3 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-zinc-300">
                        NVENC Job <code className="text-white">{renderJob.id.slice(0, 8)}</code>
                      </span>
                      <span className="font-mono text-[11px] tabular-nums text-zinc-300">
                        {Math.round(renderJob.progress * 100)}%
                      </span>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/[0.08]">
                      <div
                        className="h-full bg-white transition-all"
                        style={{ width: `${Math.round(renderJob.progress * 100)}%` }}
                      />
                    </div>
                    <div className="text-[10px] uppercase tracking-wide text-zinc-400">
                      Status: <strong className="text-white">{renderJob.status}</strong>
                    </div>
                    {renderJob.error && (
                      <div className="text-[11px] text-rose-400">{renderJob.error}</div>
                    )}
                  </div>
                )}

                {/* Inline Voiceover Audio Preview if present */}
                {clipState?.voiceover_path && (
                  <div className="space-y-2 rounded-xl border border-white/[0.07] bg-[#09090B] p-3 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 font-medium text-violet-300">
                        <Mic className="h-3.5 w-3.5" />
                        Voiceover Terpasang
                      </span>
                      <button
                        type="button"
                        onClick={() => void handleRevealPath(clipState.voiceover_path!)}
                        className={`inline-flex cursor-pointer items-center gap-1 rounded-md border border-white/[0.1] bg-zinc-900 px-2 py-1 text-[10px] text-zinc-200 hover:bg-zinc-800 hover:text-white ${FOCUS_RING}`}
                      >
                        <FolderOpen className="h-3 w-3" />
                        Buka Folder
                      </button>
                    </div>
                    <audio
                      controls
                      src={mediaStreamUrl(clipState.voiceover_path)}
                      className="h-8 w-full"
                    />
                  </div>
                )}

                {/* Rendered MP4 Output Preview */}
                {clipState?.render_output_path ? (
                  <div className="space-y-2.5 rounded-xl border border-emerald-400/25 bg-[#09090B] p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-emerald-400">
                        Output MP4 Terakhir
                      </span>
                      <button
                        type="button"
                        onClick={() => void handleRevealPath(clipState.render_output_path!)}
                        className={`inline-flex cursor-pointer items-center gap-1 rounded-md border border-white/[0.1] bg-zinc-900 px-2.5 py-1 text-[11px] font-medium text-zinc-200 hover:bg-zinc-800 hover:text-white ${FOCUS_RING}`}
                      >
                        <FolderOpen className="h-3 w-3" />
                        Buka Folder
                      </button>
                    </div>
                    <video
                      controls
                      preload="metadata"
                      src={mediaStreamUrl(clipState.render_output_path)}
                      className="max-h-64 w-full rounded-lg border border-white/[0.08] bg-black"
                    />
                    <div className="break-all font-mono text-[10px] text-zinc-500">
                      {clipState.render_output_path}
                    </div>
                  </div>
                ) : (
                  <div className="rounded-xl border border-dashed border-white/[0.08] bg-[#09090B] p-5 text-center text-[11px] text-zinc-500">
                    Klik <strong className="text-white">Export MP4</strong> di header atas untuk merender video 9:16 dengan NVENC.
                  </div>
                )}
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}

export default function StudioPage() {
  return (
    <Suspense
      fallback={
        <div className="py-12 text-center text-xs text-zinc-500">
          Memuat Reelo Studio...
        </div>
      }
    >
      <StudioWorkspaceInner />
    </Suspense>
  );
}
