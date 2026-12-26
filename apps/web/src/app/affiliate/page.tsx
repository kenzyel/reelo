"use client";

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  Clapperboard,
  Copy,
  Eye,
  Film,
  FolderOpen,
  ImagePlus,
  Link2,
  Loader2,
  MessageSquareText,
  Mic,
  Save,
  ShieldCheck,
  Sparkles,
  Upload,
  UserCheck,
  Wand2,
} from "lucide-react";
import {
  api,
  formatBlueprintCopyText,
  mediaStreamUrl,
  pollJobUntilDone,
  revealInFolder,
  type AffiliateBlueprint,
  type AffiliateComplianceResult,
  type AffiliateItem,
  type AffiliateVoiceoverResult,
  type CharacterProfile,
  type EngineModes,
  type HookOption,
  type MarketingAngle,
  type Project,
  type ReviewMiningResult,
  type SceneBlueprint,
  type VideoGenProvider,
} from "@/lib/api";
import { BlueprintSceneCard } from "@/components/BlueprintSceneCard";

type AffiliateStep = 1 | 2 | 3;

const ANGLE_META: { angle: MarketingAngle; shortLabel: string }[] = [
  { angle: "Pain-Point / Relatable Problem", shortLabel: "Pain-Point" },
  { angle: "Visual Curiosity / Pattern Interrupt", shortLabel: "Visual Curiosity" },
  { angle: "Social Proof & Skeptic Flip", shortLabel: "Social Proof" },
  { angle: "Direct Comparison", shortLabel: "Direct Comparison" },
];

const VIDEO_STYLES = [
  "UGC Handheld Honest Review",
  "Aesthetic ASMR Desk Showcase",
  "Fast-Paced Problem-Solution Demo",
  "Cinematic B-Roll Commercial",
  "Split-Screen Before/After Comparison",
];

const TARGET_GENERATORS = [
  "Kling AI 1.6 / 2.0",
  "Google Veo 3",
  "Runway Gen-3 Alpha",
  "Sora",
  "Luma Dream Machine",
];

const EDGE_TTS_VOICES = [
  { id: "id-ID-GadisNeural", label: "id-ID-GadisNeural (Wanita Indonesia — Natural)" },
  { id: "id-ID-ArdiNeural", label: "id-ID-ArdiNeural (Pria Indonesia — Natural)" },
];

const STEPS: { id: AffiliateStep; label: string }[] = [
  { id: 1, label: "1. Produk & Foto" },
  { id: 2, label: "2. Hook & Script" },
  { id: 3, label: "3. Storyboard & Video" },
];

const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/40";
const SURFACE = "rounded-xl border border-white/[0.07] bg-[#111114]";
const SUB_SURFACE = "rounded-lg border border-white/[0.06] bg-zinc-900/70";
const INPUT_CLS = `rounded-lg border border-white/[0.08] bg-[#09090B] text-xs text-zinc-100 placeholder-zinc-500 ${FOCUS_RING}`;
const PRIMARY_BTN = `inline-flex cursor-pointer items-center justify-center gap-1.5 rounded-lg bg-white text-xs font-semibold text-zinc-950 transition-colors hover:bg-zinc-200 disabled:cursor-not-allowed disabled:opacity-50 ${FOCUS_RING}`;
const SECONDARY_BTN = `inline-flex cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-white/[0.1] bg-zinc-900 text-xs font-medium text-zinc-200 transition-colors hover:bg-zinc-800 hover:text-white disabled:cursor-not-allowed disabled:opacity-50 ${FOCUS_RING}`;

function AffiliateWorkspaceInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const initialProjectId = searchParams.get("projectId") ?? "";

  const [activeStep, setActiveStep] = useState<AffiliateStep>(1);
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState(initialProjectId);

  const [sourceUrl, setSourceUrl] = useState("");
  const [usePlaywright, setUsePlaywright] = useState(false);
  const [manualNotice, setManualNotice] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [price, setPrice] = useState("");
  const [description, setDescription] = useState("");
  const [reviewsText, setReviewsText] = useState("");

  const [reviewMining, setReviewMining] = useState<ReviewMiningResult | null>(null);
  const [item, setItem] = useState<AffiliateItem | null>(null);
  const [blueprints, setBlueprints] = useState<AffiliateBlueprint[]>([]);

  const [characters, setCharacters] = useState<CharacterProfile[]>([]);
  const [selectedCharacterId, setSelectedCharacterId] = useState("");

  const [selectedHook, setSelectedHook] = useState("");
  const [videoStyle, setVideoStyle] = useState(VIDEO_STYLES[0]);
  const [targetGenerator, setTargetGenerator] = useState(TARGET_GENERATORS[0]);

  // Step 3: Direct AI Video Generation (Veo / Fal.ai) per scene
  const [videoDurationSec, setVideoDurationSec] = useState<number>(5);
  const [generatingSceneNum, setGeneratingSceneNum] = useState<number | null>(null);
  const [generatingProvider, setGeneratingProvider] = useState<VideoGenProvider | null>(null);
  const [generatedVideos, setGeneratedVideos] = useState<Record<number, string>>({});

  // Compliance, Voiceover & Send to Studio
  const [scriptText, setScriptText] = useState("");
  const [complianceResult, setComplianceResult] = useState<AffiliateComplianceResult | null>(null);
  const [ttsMode, setTtsMode] = useState<EngineModes["tts"]>("local");
  const [voiceInput, setVoiceInput] = useState("id-ID-GadisNeural");
  const [customElevenLabsVoice, setCustomElevenLabsVoice] = useState("");
  const [voiceoverResult, setVoiceoverResult] = useState<AffiliateVoiceoverResult | null>(null);
  const [studioFiles, setStudioFiles] = useState<File[]>([]);
  const [studioMediaPath, setStudioMediaPath] = useState("");

  const [busyMessage, setBusyMessage] = useState<string | null>(null);
  const [copiedBlueprint, setCopiedBlueprint] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const hasAutoSelectedRef = useRef(Boolean(initialProjectId));
  const loadedProjectIdRef = useRef<string>("");

  const clearProjectState = useCallback(() => {
    setItem(null);
    setBlueprints([]);
    setSourceUrl("");
    setManualNotice(null);
    setTitle("");
    setPrice("");
    setDescription("");
    setReviewsText("");
    setSelectedHook("");
    setReviewMining(null);
    setComplianceResult(null);
    setVoiceoverResult(null);
    setScriptText("");
    setStudioFiles([]);
    setStudioMediaPath("");
    setGeneratedVideos({});
    setNotice(null);
  }, []);

  const loadProjects = useCallback(async () => {
    try {
      const [list, charRes, settingsRes] = await Promise.all([
        api.listProjects(),
        api.listCharacters().catch(() => ({ characters: [] })),
        api.getSettings().catch(() => null),
      ]);
      const affProjects = list.filter((p) => p.type === "affiliate");
      setProjects(affProjects);
      setCharacters(charRes.characters);
      if (settingsRes?.modes?.tts) {
        setTtsMode(settingsRes.modes.tts);
      }
      if (!hasAutoSelectedRef.current && affProjects.length > 0) {
        hasAutoSelectedRef.current = true;
        setSelectedProjectId((prev) => prev || affProjects[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memuat daftar proyek Affiliate.");
    }
  }, []);

  const loadAffiliateState = useCallback(
    async (projectId: string, options?: { resetHook?: boolean }) => {
      if (!projectId) return;
      setError(null);
      if (options?.resetHook) {
        setReviewMining(null);
        setComplianceResult(null);
        setVoiceoverResult(null);
        setStudioFiles([]);
        setStudioMediaPath("");
        setGeneratedVideos({});
        setManualNotice(null);
      }
      try {
        const res = await api.affiliateGetProject(projectId);
        setItem(res.item);
        setBlueprints(res.blueprints);
        const latestBp = res.blueprints.find((bp) => bp.scenes.length > 0);
        const combinedVo = latestBp
          ? latestBp.scenes
              .map((s) => s.audio_sfx_vo_id)
              .filter(Boolean)
              .join(" ")
          : "";
        if (options?.resetHook) {
          setScriptText(combinedVo);
        } else if (combinedVo) {
          setScriptText((prev) => prev || combinedVo);
        }
        if (res.item) {
          const loadedItem = res.item;
          setSourceUrl(loadedItem.source_url ?? "");
          setTitle(loadedItem.title ?? "");
          setPrice(loadedItem.price ?? "");
          setDescription(loadedItem.description ?? "");
          setReviewsText(loadedItem.reviews_text ?? "");
          if (options?.resetHook) {
            setSelectedHook(loadedItem.hooks[0]?.hook_text ?? "");
          } else {
            setSelectedHook((prev) => prev || (loadedItem.hooks[0]?.hook_text ?? ""));
          }
        } else if (options?.resetHook) {
          setSourceUrl("");
          setManualNotice(null);
          setTitle("");
          setPrice("");
          setDescription("");
          setReviewsText("");
          setSelectedHook("");
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Gagal memuat data proyek Affiliate.");
      }
    },
    [],
  );

  useEffect(() => {
    void loadProjects();
  }, [loadProjects]);

  useEffect(() => {
    if (!selectedProjectId) {
      loadedProjectIdRef.current = "";
      clearProjectState();
      return;
    }
    const isProjectSwitch = loadedProjectIdRef.current !== selectedProjectId;
    loadedProjectIdRef.current = selectedProjectId;
    void loadAffiliateState(selectedProjectId, { resetHook: isProjectSwitch });
  }, [selectedProjectId, loadAffiliateState, clearProjectState]);

  async function ensureProjectId(): Promise<string> {
    if (selectedProjectId) return selectedProjectId;
    const created = await api.createProject({
      name: title.trim() || `Affiliate ${new Date().toLocaleTimeString("id-ID")}`,
      type: "affiliate",
    });
    loadedProjectIdRef.current = created.id;
    setProjects((prev) => [created, ...prev]);
    setSelectedProjectId(created.id);
    return created.id;
  }

  async function handleFetchUrl(e: React.FormEvent) {
    e.preventDefault();
    if (!sourceUrl.trim()) return;
    setError(null);
    setManualNotice(null);
    setBusyMessage(
      usePlaywright
        ? "Membuka halaman marketplace via Playwright..."
        : "Mengambil metadata produk dari URL...",
    );
    try {
      const meta = await api.affiliateFetchUrl(sourceUrl.trim(), usePlaywright);
      if (meta.status === "manual_required") {
        setManualNotice(
          meta.message ||
            "Situs memblokir pengambilan otomatis. Silakan tempel judul, harga, deskripsi, dan ulasan secara manual.",
        );
      } else {
        setTitle(meta.title || title);
        setPrice(meta.price || price);
        setDescription(meta.description || description);
        setReviewsText(meta.reviews_text || reviewsText);
      }
    } catch (err) {
      setManualNotice(
        err instanceof Error
          ? `Fetch gagal (${err.message}). Silakan isi detail produk secara manual.`
          : "Fetch gagal. Silakan isi detail produk secara manual.",
      );
    } finally {
      setBusyMessage(null);
    }
  }

  async function handleReviewMining() {
    setError(null);
    setNotice(null);
    setBusyMessage("Menjalankan Review Mining (ekstrak Keluhan & Pujian pembeli)...");
    try {
      const projectId = await ensureProjectId();
      if (usePlaywright && sourceUrl.trim()) {
        const saved = await api.affiliateUpsertItem(projectId, {
          source_url: sourceUrl.trim(),
          title: title.trim(),
          price: price.trim(),
          description: description.trim(),
          reviews_text: reviewsText.trim(),
        });
        setItem(saved);
      }
      const result = await api.affiliateReviewMining(projectId, {
        reviews_text: reviewsText.trim() || null,
        use_playwright: usePlaywright,
      });
      setReviewMining(result);
      if (result.status === "manual_required" && result.message) {
        setManualNotice(result.message);
      } else if (result.raw_reviews.length > 0 && !reviewsText.trim()) {
        setReviewsText(result.raw_reviews.join("\n"));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menjalankan Review Mining.");
    } finally {
      setBusyMessage(null);
    }
  }

  async function handleSaveProduct(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusyMessage("Menyimpan detail produk...");
    try {
      const projectId = await ensureProjectId();
      const saved = await api.affiliateUpsertItem(projectId, {
        source_url: sourceUrl.trim() || null,
        title: title.trim(),
        price: price.trim(),
        description: description.trim(),
        reviews_text: reviewsText.trim(),
      });
      setItem(saved);
      setNotice("Detail produk tersimpan.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menyimpan detail produk.");
    } finally {
      setBusyMessage(null);
    }
  }

  async function handlePhotoUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const selected = Array.from(e.target.files ?? []).slice(0, 5);
    if (selected.length === 0) return;
    setError(null);
    setBusyMessage(`Mengunggah ${selected.length} foto produk...`);
    try {
      const projectId = await ensureProjectId();
      const res = await api.affiliateUploadPhotos(projectId, selected, false);
      setItem(res.item);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal mengunggah foto produk.");
    } finally {
      setBusyMessage(null);
      e.target.value = "";
    }
  }

  async function handleRunGrounding() {
    if (!selectedProjectId) return;
    setError(null);
    setBusyMessage("Menjalankan Visual Grounding (Qwen2.5-VL / Cloud Vision)...");
    try {
      const { job_id } = await api.affiliateRunGrounding(selectedProjectId);
      const done = await pollJobUntilDone(job_id);
      if (done.status === "failed") {
        throw new Error(done.error || "Visual Grounding gagal.");
      }
      await loadAffiliateState(selectedProjectId);
      setNotice("Visual Grounding selesai! Profil visual produk terkunci.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menjalankan Visual Grounding.");
    } finally {
      setBusyMessage(null);
    }
  }

  async function handleGenerateHooks() {
    if (!selectedProjectId) return;
    setError(null);
    setBusyMessage("Membuat 5–10 variasi hook berdasarkan 4 sudut marketing...");
    try {
      const { job_id } = await api.affiliateGenerateHooks(selectedProjectId);
      const done = await pollJobUntilDone(job_id);
      if (done.status === "failed") {
        throw new Error(done.error || "Gagal membuat variasi hook.");
      }
      await loadAffiliateState(selectedProjectId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal membuat variasi hook.");
    } finally {
      setBusyMessage(null);
    }
  }

  async function handleGenerateBlueprint(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedProjectId || !selectedHook.trim()) return;
    setError(null);
    setBusyMessage(`Menyusun Storyboard untuk ${targetGenerator}...`);
    try {
      const { job_id } = await api.affiliateGenerateBlueprint(selectedProjectId, {
        chosen_hook: selectedHook.trim(),
        video_style: videoStyle,
        target_generator: targetGenerator,
        character_id: selectedCharacterId || null,
      });
      const done = await pollJobUntilDone(job_id);
      if (done.status === "failed") {
        throw new Error(done.error || "Gagal menyusun Storyboard.");
      }
      await loadAffiliateState(selectedProjectId);
      setNotice("Storyboard selesai! Render Video AI atau buat Voiceover di bawah.");
      setActiveStep(3);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menyusun Storyboard.");
    } finally {
      setBusyMessage(null);
    }
  }

  async function handleGenerateSceneVideo(
    scene: SceneBlueprint,
    provider: VideoGenProvider,
  ) {
    if (!selectedProjectId) return;
    setGeneratingSceneNum(scene.scene_number);
    setGeneratingProvider(provider);
    setError(null);
    setNotice(null);
    try {
      const refIdx =
        scene.reference_image_index > 0 ? scene.reference_image_index - 1 : 0;
      const { job_id } = await api.affiliateGenerateSceneVideo(selectedProjectId, {
        scene_number: scene.scene_number,
        prompt_en: scene.master_visual_prompt_en,
        negative_prompt: scene.negative_prompt,
        provider,
        reference_image_index: item && item.photos.length > 0 ? refIdx : null,
        duration_sec: videoDurationSec,
      });
      const done = await pollJobUntilDone(job_id, { intervalMs: 2000 });
      if (done.status === "failed" || done.status === "cancelled") {
        throw new Error(done.error || `Generate video Adegan ${scene.scene_number} gagal.`);
      }
      const videoPath =
        done.result && typeof done.result.video_path === "string"
          ? done.result.video_path
          : "";
      if (videoPath) {
        setGeneratedVideos((prev) => ({ ...prev, [scene.scene_number]: videoPath }));
        if (!studioMediaPath) {
          setStudioMediaPath(videoPath);
        }
        setNotice(
          provider === "local_kenburns"
            ? `Video Lokal Gratis Adegan ${scene.scene_number} berhasil dirender dari Foto #${scene.reference_image_index}!`
            : `Video AI Adegan ${scene.scene_number} berhasil dibuat via ${provider.toUpperCase()}!`,
        );
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : `Gagal generate video Adegan ${scene.scene_number}.`,
      );
    } finally {
      setGeneratingSceneNum(null);
      setGeneratingProvider(null);
    }
  }

  async function handleRenderAllLocalScenes() {
    if (!selectedProjectId || !latestBlueprint || latestBlueprint.scenes.length === 0) return;
    if (!item || item.photos.length === 0) {
      setError("Unggah minimal 1 foto produk di Langkah 1 untuk Render Lokal Gratis.");
      return;
    }
    setError(null);
    setNotice(null);
    let renderedCount = 0;
    let firstPath = studioMediaPath;
    for (const scene of latestBlueprint.scenes) {
      setGeneratingSceneNum(scene.scene_number);
      setGeneratingProvider("local_kenburns");
      setBusyMessage(
        `Merender Adegan ${scene.scene_number}/${latestBlueprint.scenes.length} secara lokal gratis (Ken Burns 9:16)...`,
      );
      try {
        const refIdx =
          scene.reference_image_index > 0 ? scene.reference_image_index - 1 : 0;
        const { job_id } = await api.affiliateGenerateSceneVideo(selectedProjectId, {
          scene_number: scene.scene_number,
          prompt_en: scene.master_visual_prompt_en,
          negative_prompt: scene.negative_prompt,
          provider: "local_kenburns",
          reference_image_index: refIdx,
          duration_sec: videoDurationSec,
        });
        const done = await pollJobUntilDone(job_id, { intervalMs: 1200 });
        if (done.status === "failed" || done.status === "cancelled") {
          throw new Error(done.error || `Render lokal Adegan ${scene.scene_number} gagal.`);
        }
        const videoPath =
          done.result && typeof done.result.video_path === "string"
            ? done.result.video_path
            : "";
        if (videoPath) {
          renderedCount += 1;
          setGeneratedVideos((prev) => ({ ...prev, [scene.scene_number]: videoPath }));
          if (!firstPath) {
            firstPath = videoPath;
            setStudioMediaPath(videoPath);
          }
        }
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : `Gagal render lokal Adegan ${scene.scene_number}.`,
        );
        break;
      }
    }
    setGeneratingSceneNum(null);
    setGeneratingProvider(null);
    setBusyMessage(null);
    if (renderedCount > 0) {
      setNotice(
        `${renderedCount} adegan selesai dirender gratis secara lokal! Scroll ke bawah lalu klik "Kirim ke Reelo Studio" untuk menggabungkan semua adegan otomatis.`,
      );
    }
  }

  async function handleCheckAffiliateCompliance() {
    if (!scriptText.trim()) return;
    setError(null);
    setNotice(null);
    try {
      const result = await api.affiliateComplianceCheck(scriptText);
      setComplianceResult(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memeriksa kepatuhan naskah.");
    }
  }

  function handleApplySafeScript() {
    if (!complianceResult) return;
    setScriptText(complianceResult.safe_script);
    setComplianceResult({
      passed: true,
      violations: [],
      safe_script: complianceResult.safe_script,
    });
    setNotice("Naskah aman diterapkan! Siap dibuatkan Voiceover.");
  }

  async function handleGenerateVoiceover() {
    if (!scriptText.trim()) return;
    setError(null);
    setNotice(null);
    setBusyMessage("Membuat Voiceover via Edge-TTS / ElevenLabs...");
    try {
      const projectId = await ensureProjectId();
      const effectiveVoice =
        ttsMode === "elevenlabs"
          ? customElevenLabsVoice.trim() || null
          : voiceInput.trim() || "id-ID-GadisNeural";
      const res = await api.affiliateGenerateVoiceover(projectId, {
        text: scriptText.trim(),
        voice: effectiveVoice,
      });
      setVoiceoverResult(res);
      setNotice(`Voiceover berhasil dibuat (${res.mode} • ${res.voice}).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal membuat Voiceover.");
    } finally {
      setBusyMessage(null);
    }
  }

  async function handleRevealPath(filePath: string) {
    setError(null);
    try {
      await revealInFolder(filePath);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal membuka folder file.");
    }
  }

  async function handleSendToStudio() {
    const orderedGeneratedPaths = Object.entries(generatedVideos)
      .sort(([a], [b]) => Number(a) - Number(b))
      .map(([, p]) => p)
      .filter((p) => Boolean(p && p.trim()));

    if (
      studioFiles.length === 0 &&
      orderedGeneratedPaths.length === 0 &&
      !studioMediaPath.trim()
    ) {
      setError(
        "Render adegan secara lokal gratis, unggah klip video, atau isi path lokal terlebih dahulu.",
      );
      return;
    }
    setError(null);
    setBusyMessage(
      orderedGeneratedPaths.length >= 2 && studioFiles.length === 0
        ? `Menggabungkan ${orderedGeneratedPaths.length} adegan & mengirim ke Reelo Studio...`
        : "Mengirim paket Affiliate ke Reelo Studio...",
    );
    try {
      const projectId = await ensureProjectId();
      const useGeneratedBatch =
        studioFiles.length === 0 && orderedGeneratedPaths.length >= 2;
      const res = await api.affiliateSendToStudio(projectId, {
        files: studioFiles.length > 0 ? studioFiles : undefined,
        media_paths: useGeneratedBatch ? orderedGeneratedPaths : undefined,
        media_path:
          studioFiles.length === 0 && !useGeneratedBatch
            ? (studioMediaPath.trim() || orderedGeneratedPaths[0] || null)
            : null,
        voiceover_path: voiceoverResult?.audio_path ?? null,
        title: title.trim() || "Affiliate Clip",
        script_text: scriptText.trim(),
        price_badge: price.trim() || null,
      });
      router.push(res.studio_url || `/studio?clipId=${encodeURIComponent(res.clip_id)}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal mengirim ke Reelo Studio.");
    } finally {
      setBusyMessage(null);
    }
  }

  const latestBlueprint = blueprints.find((bp) => bp.scenes.length > 0) ?? null;
  const hooks: HookOption[] = item?.hooks ?? [];

  async function handleCopyFullBlueprint() {
    if (!latestBlueprint) return;
    try {
      await navigator.clipboard.writeText(
        formatBlueprintCopyText(latestBlueprint.scenes, {
          chosenHook: latestBlueprint.selected_hook,
          videoStyle: latestBlueprint.metadata?.video_style,
          targetGenerator: latestBlueprint.metadata?.target_generator,
        }),
      );
      setCopiedBlueprint(true);
      setTimeout(() => setCopiedBlueprint(false), 1800);
    } catch {
      // Clipboard may be unavailable
    }
  }

  return (
    <div className="space-y-6">
      {/* Clean Top Bar */}
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-white">
            Affiliate Ad Lab
          </h1>
          <p className="mt-1 text-xs text-zinc-400">
            Ubah URL &amp; foto produk menjadi iklan video UGC lengkap dengan Storyboard, Video AI, dan Voiceover.
          </p>
        </div>

        <select
          aria-label="Pilih proyek Affiliate"
          value={selectedProjectId}
          onChange={(e) => setSelectedProjectId(e.target.value)}
          className={`max-w-[260px] cursor-pointer px-3 py-2 ${INPUT_CLS}`}
        >
          <option value="">— Proyek Baru / Pilih Proyek —</option>
          {projects.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name} ({p.status})
            </option>
          ))}
        </select>
      </header>

      {/* Sleek Horizontal 3-Step Segmented Bar */}
      <nav
        aria-label="Langkah Affiliate Ad Lab"
        className="grid grid-cols-1 gap-1 rounded-xl border border-white/[0.07] bg-[#111114] p-1 sm:grid-cols-3"
      >
        {STEPS.map((step) => {
          const isActive = activeStep === step.id;
          const isCompleted =
            (step.id === 1 && Boolean(item?.title)) ||
            (step.id === 2 && Boolean(latestBlueprint)) ||
            (step.id === 3 &&
              Boolean(voiceoverResult || Object.keys(generatedVideos).length > 0));
          return (
            <button
              key={step.id}
              type="button"
              onClick={() => setActiveStep(step.id)}
              className={`flex cursor-pointer items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-xs transition-colors ${FOCUS_RING} ${
                isActive
                  ? "bg-white font-semibold text-zinc-950"
                  : "font-medium text-zinc-400 hover:bg-zinc-900 hover:text-zinc-100"
              }`}
            >
              {isCompleted && !isActive && (
                <Check className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
              )}
              <span className="truncate">{step.label}</span>
            </button>
          );
        })}
      </nav>

      {busyMessage && (
        <div className="flex items-center gap-2.5 rounded-xl border border-amber-500/25 bg-amber-500/10 px-4 py-3 text-xs text-amber-300">
          <Loader2 className="h-4 w-4 shrink-0 animate-spin text-amber-400" />
          <span>{busyMessage}</span>
        </div>
      )}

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

      {/* STEP 1: PRODUK & FOTO */}
      {activeStep === 1 && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
            {/* Left: URL Fetch + Product Fields */}
            <section className={`${SURFACE} p-5 lg:col-span-7`}>
              <h2 className="mb-3.5 text-sm font-semibold text-white">
                Informasi Produk &amp; Marketplace Fetch
              </h2>

              <form onSubmit={handleFetchUrl} className="mb-4 space-y-2.5">
                <div className="flex gap-2">
                  <div className="relative flex-1">
                    <Link2 className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-zinc-500" />
                    <input
                      type="url"
                      value={sourceUrl}
                      onChange={(e) => setSourceUrl(e.target.value)}
                      placeholder="https://shopee.co.id/... atau link Tokopedia/TikTok Shop"
                      className={`w-full py-2 pl-9 pr-3 ${INPUT_CLS}`}
                    />
                  </div>
                  <button
                    type="submit"
                    disabled={Boolean(busyMessage) || !sourceUrl.trim()}
                    className={`${PRIMARY_BTN} px-3.5 py-2`}
                  >
                    Ambil Info
                  </button>
                </div>

                <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-zinc-400 hover:text-zinc-200">
                  <input
                    type="checkbox"
                    checked={usePlaywright}
                    onChange={(e) => setUsePlaywright(e.target.checked)}
                    className="h-3.5 w-3.5 cursor-pointer accent-white"
                  />
                  Gunakan Playwright Browser (untuk halaman dinamis)
                </label>
              </form>

              {manualNotice && (
                <div className="mb-4 flex items-start gap-2.5 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-300">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
                  <div>
                    <div className="font-semibold text-amber-200">Input Manual Diperlukan</div>
                    <p className="mt-0.5 text-amber-300/90">{manualNotice}</p>
                  </div>
                </div>
              )}

              <form onSubmit={handleSaveProduct} className="space-y-3">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <label className="block text-xs text-zinc-400 sm:col-span-2">
                    Nama Produk
                    <input
                      type="text"
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                      placeholder="cth: Tumbler Keramik Matte Sage 500ml"
                      className={`mt-1 w-full px-3 py-2 ${INPUT_CLS}`}
                    />
                  </label>
                  {studioFiles.length === 0 && Object.keys(generatedVideos).length >= 2 && (
                  <div className="flex items-center gap-2 rounded-lg border border-emerald-500/25 bg-emerald-500/10 px-3 py-2 text-xs font-medium text-emerald-300">
                    <Film className="h-4 w-4 shrink-0 text-emerald-400" />
                    <span>
                      {Object.keys(generatedVideos).length} klip adegan siap digabung otomatis (stitch 1080×1920)
                    </span>
                  </div>
                )}

                <label className="block text-xs text-zinc-400">
                    Harga
                    <input
                      type="text"
                      value={price}
                      onChange={(e) => setPrice(e.target.value)}
                      placeholder="Rp 149.000"
                      className={`mt-1 w-full px-3 py-2 ${INPUT_CLS}`}
                    />
                  </label>
                </div>

                {studioFiles.length === 0 && Object.keys(generatedVideos).length >= 2 && (
                  <div className="flex items-center gap-2 rounded-lg border border-emerald-500/25 bg-emerald-500/10 px-3 py-2 text-xs font-medium text-emerald-300">
                    <Film className="h-4 w-4 shrink-0 text-emerald-400" />
                    <span>
                      {Object.keys(generatedVideos).length} klip adegan siap digabung otomatis (stitch 1080×1920)
                    </span>
                  </div>
                )}

                <label className="block text-xs text-zinc-400">
                  Deskripsi &amp; Keunggulan Produk
                  <textarea
                    rows={3}
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                    placeholder="Tempel deskripsi produk, bahan, fitur utama, garansi..."
                    className={`mt-1 w-full p-2.5 ${INPUT_CLS}`}
                  />
                </label>

                {studioFiles.length === 0 && Object.keys(generatedVideos).length >= 2 && (
                  <div className="flex items-center gap-2 rounded-lg border border-emerald-500/25 bg-emerald-500/10 px-3 py-2 text-xs font-medium text-emerald-300">
                    <Film className="h-4 w-4 shrink-0 text-emerald-400" />
                    <span>
                      {Object.keys(generatedVideos).length} klip adegan siap digabung otomatis (stitch 1080×1920)
                    </span>
                  </div>
                )}

                <label className="block text-xs text-zinc-400">
                  Ulasan Pembeli (1 ulasan per baris)
                  <textarea
                    rows={3}
                    value={reviewsText}
                    onChange={(e) => setReviewsText(e.target.value)}
                    placeholder="Dingin tahan 12 jam beneran!"
                    className={`mt-1 w-full p-2.5 ${INPUT_CLS}`}
                  />
                </label>

                <button
                  type="submit"
                  disabled={Boolean(busyMessage)}
                  className={`${PRIMARY_BTN} px-4 py-2`}
                >
                  <Save className="h-3.5 w-3.5" />
                  Simpan Data Produk
                </button>
              </form>
            </section>

            {/* Right: Photo Gallery + Visual Grounding + Review Mining */}
            <div className="space-y-5 lg:col-span-5">
              {/* Photo Gallery & Visual Grounding */}
              <section className={`${SURFACE} space-y-4 p-5`}>
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-semibold text-white">
                    Foto Produk &amp; Visual Grounding
                  </h2>
                  <span className="font-mono text-xs tabular-nums text-zinc-400">
                    {item?.photos.length ?? 0}/5
                  </span>
                </div>

                <label className="flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-dashed border-white/[0.12] bg-[#09090B]/80 px-4 py-3.5 text-xs text-zinc-300 transition-colors hover:border-white/30 hover:text-white">
                  <ImagePlus className="h-4 w-4 text-zinc-400" />
                  <span>Unggah 1–5 Foto Produk (.jpg, .png, .webp)</span>
                  <input
                    type="file"
                    accept=".jpg,.jpeg,.png,.webp"
                    multiple
                    onChange={handlePhotoUpload}
                    disabled={Boolean(busyMessage)}
                    className="hidden"
                  />
                </label>

                {item && item.photos.length > 0 && (
                  <div className="grid grid-cols-3 gap-2">
                    {item.photos.map((photoPath, idx) => (
                      <div
                        key={photoPath}
                        className="relative overflow-hidden rounded-lg border border-white/[0.08] bg-[#09090B]"
                      >
                        <img
                          src={mediaStreamUrl(photoPath)}
                          alt={`Foto produk #${idx + 1}`}
                          className="h-20 w-full object-cover"
                        />
                        <span className="absolute left-1.5 top-1.5 rounded bg-black/80 px-1.5 py-0.5 text-[10px] font-semibold text-white">
                          Foto #{idx + 1}
                        </span>
                      </div>
                    ))}
                  </div>
                )}

                <button
                  type="button"
                  onClick={handleRunGrounding}
                  disabled={Boolean(busyMessage) || !item || item.photos.length === 0}
                  className={`${SECONDARY_BTN} w-full px-4 py-2`}
                >
                  <Eye className="h-3.5 w-3.5 text-violet-400" />
                  Jalankan Visual Grounding
                </button>

                {item?.visual_profile && (
                  <div className="space-y-2 rounded-lg border border-emerald-500/25 bg-emerald-500/[0.05] p-3 text-xs">
                    <div className="flex items-center gap-1.5 font-semibold text-emerald-400">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Profil Visual Terkunci
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {item.visual_profile.accurate_colors.length > 0 && (
                        <span className="rounded-md bg-zinc-900 px-2 py-1 text-[11px] text-zinc-200 ring-1 ring-white/[0.07]">
                          <span className="text-zinc-500">Warna:</span>{" "}
                          {item.visual_profile.accurate_colors.join(", ")}
                        </span>
                      )}
                      {item.visual_profile.materials.length > 0 && (
                        <span className="rounded-md bg-zinc-900 px-2 py-1 text-[11px] text-zinc-200 ring-1 ring-white/[0.07]">
                          <span className="text-zinc-500">Material:</span>{" "}
                          {item.visual_profile.materials.join(", ")}
                        </span>
                      )}
                      {item.visual_profile.hand_proportion && (
                        <span className="rounded-md bg-zinc-900 px-2 py-1 text-[11px] text-zinc-200 ring-1 ring-white/[0.07]">
                          <span className="text-zinc-500">Proporsi:</span>{" "}
                          {item.visual_profile.hand_proportion}
                        </span>
                      )}
                      {item.visual_profile.logo_placement && (
                        <span className="rounded-md bg-zinc-900 px-2 py-1 text-[11px] text-zinc-200 ring-1 ring-white/[0.07]">
                          <span className="text-zinc-500">Logo:</span>{" "}
                          {item.visual_profile.logo_placement}
                        </span>
                      )}
                    </div>
                  </div>
                )}
              </section>

              {/* Review Mining Card */}
              <section className={`${SURFACE} space-y-3.5 p-5`}>
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <MessageSquareText className="h-4 w-4 text-violet-400" />
                    <h2 className="text-sm font-semibold text-white">Review Mining</h2>
                  </div>
                  <button
                    type="button"
                    disabled={Boolean(busyMessage)}
                    onClick={() => void handleReviewMining()}
                    className={`${SECONDARY_BTN} px-3 py-1.5`}
                  >
                    Ekstrak Ulasan
                  </button>
                </div>

                {reviewMining &&
                (reviewMining.complaints.length > 0 || reviewMining.praises.length > 0) ? (
                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                    <div className={`${SUB_SURFACE} p-3 text-xs`}>
                      <div className="mb-1.5 text-[11px] font-semibold text-rose-400">
                        Keluhan ({reviewMining.complaints.length})
                      </div>
                      <ul className="list-disc space-y-1 pl-4 text-[11px] text-zinc-300">
                        {reviewMining.complaints.map((c, idx) => (
                          <li key={`comp-${idx}`}>{c}</li>
                        ))}
                      </ul>
                    </div>
                    <div className={`${SUB_SURFACE} p-3 text-xs`}>
                      <div className="mb-1.5 text-[11px] font-semibold text-emerald-400">
                        Pujian ({reviewMining.praises.length})
                      </div>
                      <ul className="list-disc space-y-1 pl-4 text-[11px] text-zinc-300">
                        {reviewMining.praises.map((p, idx) => (
                          <li key={`praise-${idx}`}>{p}</li>
                        ))}
                      </ul>
                    </div>
                  </div>
                ) : (
                  <p className="text-xs text-zinc-500">
                    Ekstrak keluhan &amp; pujian pembeli otomatis dari ulasan untuk menghasilkan hook yang lebih tajam.
                  </p>
                )}
              </section>
            </div>
          </div>

          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => setActiveStep(2)}
              className={`${PRIMARY_BTN} px-5 py-2.5`}
            >
              Lanjut ke Hook &amp; Script
              <ArrowRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}

      {/* STEP 2: HOOK & SCRIPT */}
      {activeStep === 2 && (
        <div className="space-y-5">
          {/* Psychology-Grouped Hook Cards */}
          <section className={`${SURFACE} p-5`}>
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-white">
                  Variasi Hook Psikologi (4 Sudut Marketing)
                </h2>
                <p className="mt-0.5 text-xs text-zinc-400">
                  Klik salah satu hook untuk menjadikannya fondasi Storyboard iklan Anda.
                </p>
              </div>
              <button
                type="button"
                onClick={handleGenerateHooks}
                disabled={Boolean(busyMessage) || !item}
                className={`${PRIMARY_BTN} px-4 py-2`}
              >
                <Sparkles className="h-3.5 w-3.5 text-violet-600" />
                Generate Hook (5–10 Opsi)
              </button>
            </div>

            {hooks.length === 0 ? (
              <div className="rounded-lg border border-dashed border-white/[0.08] bg-zinc-900/40 py-10 text-center text-xs text-zinc-500">
                Belum ada hook. Simpan data produk di Langkah 1, lalu klik{" "}
                <strong className="text-zinc-200">Generate Hook</strong>.
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {ANGLE_META.map(({ angle, shortLabel }) => {
                  const angleHooks = hooks.filter((h) => h.angle === angle);
                  return (
                    <div key={angle} className={`${SUB_SURFACE} p-3.5`}>
                      <div className="mb-2.5 flex items-center justify-between">
                        <span className="text-[11px] font-semibold uppercase tracking-wide text-violet-400">
                          {shortLabel}
                        </span>
                        <span className="rounded bg-zinc-800 px-1.5 py-0.5 text-[10px] tabular-nums text-zinc-400">
                          {angleHooks.length}
                        </span>
                      </div>

                      {angleHooks.length === 0 ? (
                        <div className="py-2 text-[11px] text-zinc-500">
                          Tidak ada hook pada sudut ini.
                        </div>
                      ) : (
                        <div className="space-y-2">
                          {angleHooks.map((hook, idx) => {
                            const isSelected = selectedHook === hook.hook_text;
                            return (
                              <button
                                key={`${angle}-${idx}`}
                                type="button"
                                onClick={() => setSelectedHook(hook.hook_text)}
                                className={`w-full cursor-pointer rounded-lg border p-3 text-left transition-colors ${FOCUS_RING} ${
                                  isSelected
                                    ? "border-violet-400/70 bg-violet-500/10"
                                    : "border-white/[0.06] bg-[#111114] hover:border-white/[0.15]"
                                }`}
                              >
                                <div className="flex items-start justify-between gap-2">
                                  <span className="text-xs font-medium text-white">
                                    “{hook.hook_text}”
                                  </span>
                                  {isSelected && (
                                    <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-violet-400" />
                                  )}
                                </div>
                                <div className="mt-1 text-[11px] leading-relaxed text-zinc-400">
                                  {hook.why_it_works}
                                </div>
                              </button>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </section>

          {/* Compact Storyboard Configuration Bar */}
          <section className={`${SURFACE} p-5`}>
            <h2 className="mb-3.5 text-sm font-semibold text-white">
              Konfigurasi Storyboard &amp; Character Lock
            </h2>

            <form
              onSubmit={handleGenerateBlueprint}
              className="grid grid-cols-1 gap-3 md:grid-cols-12"
            >
              <label className="block text-xs text-zinc-400 md:col-span-4">
                Hook Terpilih
                <input
                  type="text"
                  required
                  value={selectedHook}
                  onChange={(e) => setSelectedHook(e.target.value)}
                  placeholder="Pilih hook di atas atau tulis manual..."
                  className={`mt-1 w-full px-3 py-2 ${INPUT_CLS}`}
                />
              </label>

              <label className="block text-xs text-zinc-400 md:col-span-2">
                <span className="inline-flex items-center gap-1">
                  <UserCheck className="h-3 w-3 text-violet-400" />
                  Character Lock
                </span>
                <select
                  value={selectedCharacterId}
                  onChange={(e) => setSelectedCharacterId(e.target.value)}
                  className={`mt-1 w-full cursor-pointer px-2.5 py-2 ${INPUT_CLS}`}
                >
                  <option value="">— Tanpa Lock —</option>
                  {characters.map((ch) => (
                    <option key={ch.id} value={ch.id}>
                      {ch.name}
                    </option>
                  ))}
                </select>
              </label>

              <label className="block text-xs text-zinc-400 md:col-span-2">
                Gaya Video
                <select
                  value={videoStyle}
                  onChange={(e) => setVideoStyle(e.target.value)}
                  className={`mt-1 w-full cursor-pointer px-2.5 py-2 ${INPUT_CLS}`}
                >
                  {VIDEO_STYLES.map((style) => (
                    <option key={style} value={style}>
                      {style}
                    </option>
                  ))}
                </select>
              </label>

              <label className="block text-xs text-zinc-400 md:col-span-2">
                Target Generator
                <select
                  value={targetGenerator}
                  onChange={(e) => setTargetGenerator(e.target.value)}
                  className={`mt-1 w-full cursor-pointer px-2.5 py-2 ${INPUT_CLS}`}
                >
                  {TARGET_GENERATORS.map((gen) => (
                    <option key={gen} value={gen}>
                      {gen}
                    </option>
                  ))}
                </select>
              </label>

              <div className="flex items-end md:col-span-2">
                <button
                  type="submit"
                  disabled={Boolean(busyMessage) || !item || !selectedHook.trim()}
                  className={`${PRIMARY_BTN} w-full px-3 py-2`}
                >
                  <Wand2 className="h-3.5 w-3.5" />
                  Generate Storyboard
                </button>
              </div>
            </form>

            <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.06] pt-4">
              <button
                type="button"
                onClick={() => setActiveStep(1)}
                className={`${SECONDARY_BTN} px-4 py-2`}
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                Kembali
              </button>
              <button
                type="button"
                onClick={() => setActiveStep(3)}
                className={`${SECONDARY_BTN} px-4 py-2`}
              >
                Lihat Storyboard &amp; Video
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </section>
        </div>
      )}

      {/* STEP 3: STORYBOARD & VIDEO */}
      {activeStep === 3 && (
        <div className="space-y-6">
          {/* Storyboard Header + 2-Column BlueprintSceneCard Grid */}
          <section className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-white">
                  Storyboard Adegan ({latestBlueprint?.scenes.length ?? 0} Adegan)
                </h2>
                <p className="mt-0.5 text-xs text-zinc-400">
                  Beralih tab di setiap kartu untuk melihat Visual Prompt, VO &amp; CTA, atau render Video AI langsung.
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <select
                  aria-label="Durasi Video AI"
                  value={videoDurationSec}
                  onChange={(e) => setVideoDurationSec(Number(e.target.value))}
                  className={`cursor-pointer px-3 py-1.5 tabular-nums ${INPUT_CLS}`}
                >
                  <option value={5}>Durasi AI: 5 detik</option>
                  <option value={8}>Durasi AI: 8 detik</option>
                  <option value={10}>Durasi AI: 10 detik</option>
                </select>

                {latestBlueprint && (
                  <>
                    <button
                      type="button"
                      disabled={generatingSceneNum !== null || Boolean(busyMessage)}
                      onClick={() => void handleRenderAllLocalScenes()}
                      className={`${PRIMARY_BTN} px-3.5 py-1.5`}
                    >
                      <Film className="h-3.5 w-3.5" />
                      Render Semua Lokal (Gratis)
                    </button>

                    <button
                      type="button"
                      onClick={handleCopyFullBlueprint}
                      className={`${SECONDARY_BTN} px-3 py-1.5`}
                    >
                      {copiedBlueprint ? (
                        <Check className="h-3.5 w-3.5 text-emerald-400" />
                      ) : (
                        <Copy className="h-3.5 w-3.5" />
                      )}
                      {copiedBlueprint ? "Disalin" : "Salin Semua Adegan"}
                    </button>
                  </>
                )}
              </div>
            </div>

            {!latestBlueprint ? (
              <div className={`${SURFACE} py-12 text-center text-xs text-zinc-500`}>
                Belum ada Storyboard. Kembali ke{" "}
                <button
                  type="button"
                  onClick={() => setActiveStep(2)}
                  className="cursor-pointer font-medium text-white underline underline-offset-4"
                >
                  Langkah 2 (Hook &amp; Script)
                </button>{" "}
                lalu klik <strong className="text-zinc-200">Generate Storyboard</strong>.
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                {latestBlueprint.scenes.map((scene) => (
                  <BlueprintSceneCard
                    key={scene.scene_number}
                    scene={scene}
                    videoDurationSec={videoDurationSec}
                    isGeneratingVideo={generatingSceneNum === scene.scene_number}
                    generatingProvider={
                      generatingSceneNum === scene.scene_number ? generatingProvider : null
                    }
                    disableGenerateVideo={
                      generatingSceneNum !== null || Boolean(busyMessage)
                    }
                    generatedVideoPath={generatedVideos[scene.scene_number]}
                    onGenerateVideo={(sc, provider) =>
                      void handleGenerateSceneVideo(sc, provider)
                    }
                    onRevealVideo={(path) => void handleRevealPath(path)}
                    onUseVideoInStudio={(path, sceneNum) => {
                      setStudioMediaPath(path);
                      setNotice(`Video Adegan ${sceneNum} dipilih untuk Reelo Studio.`);
                    }}
                  />
                ))}
              </div>
            )}
          </section>

          {/* Bottom Action Dock: Compliance + Voiceover + Send to Studio */}
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
            <section className={`${SURFACE} space-y-4 p-5 lg:col-span-7`}>
              <div className="flex items-center justify-between gap-2">
                <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
                  <ShieldCheck className="h-4 w-4 text-emerald-400" />
                  Affiliate Compliance Checker &amp; Voiceover
                </h2>
                {complianceResult && (
                  <span
                    className={`rounded-md px-2 py-0.5 text-[10px] font-semibold uppercase ${
                      complianceResult.passed
                        ? "bg-emerald-500/15 text-emerald-400"
                        : "bg-amber-500/15 text-amber-400"
                    }`}
                  >
                    {complianceResult.passed
                      ? "Aman TikTok/Shopee"
                      : `${complianceResult.violations.length} Pelanggaran`}
                  </span>
                )}
              </div>

              <label className="block text-xs text-zinc-400">
                Naskah Voiceover / Script Affiliate
                <textarea
                  rows={4}
                  value={scriptText}
                  onChange={(e) => setScriptText(e.target.value)}
                  placeholder="Tempel naskah VO dari Storyboard atau tulis narasi produk..."
                  className={`mt-1.5 w-full p-2.5 ${INPUT_CLS}`}
                />
              </label>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  disabled={!scriptText.trim()}
                  onClick={() => void handleCheckAffiliateCompliance()}
                  className={`${SECONDARY_BTN} px-3.5 py-2`}
                >
                  <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
                  Cek Kepatuhan Naskah
                </button>

                {complianceResult && !complianceResult.passed && (
                  <button
                    type="button"
                    onClick={handleApplySafeScript}
                    className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-amber-400 px-3.5 py-2 text-xs font-semibold text-zinc-950 transition-colors hover:bg-amber-300 ${FOCUS_RING}`}
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Terapkan Naskah Aman
                  </button>
                )}
              </div>

              {complianceResult && !complianceResult.passed && (
                <div className="space-y-1.5 rounded-lg border border-amber-500/25 bg-amber-500/10 p-3 text-xs">
                  {complianceResult.violations.map((v, idx) => (
                    <div key={`viol-${idx}`} className="text-amber-200">
                      <span className="font-semibold text-rose-400">“{v.matched_phrase}”</span>{" "}
                      — {v.reason}{" "}
                      <span className="text-emerald-400">
                        → Saran: “{v.suggested_replacement}”
                      </span>
                    </div>
                  ))}
                </div>
              )}

              <div className="flex flex-wrap items-end gap-2 border-t border-white/[0.06] pt-4">
                {ttsMode === "elevenlabs" ? (
                  <label className="min-w-[200px] flex-1 text-xs text-zinc-400">
                    ElevenLabs Voice ID (BYOK)
                    <input
                      type="text"
                      value={customElevenLabsVoice}
                      onChange={(e) => setCustomElevenLabsVoice(e.target.value)}
                      placeholder="cth: 21m00Tcm4TlvDq8ikWAM"
                      className={`mt-1 w-full px-3 py-2 ${INPUT_CLS}`}
                    />
                  </label>
                ) : (
                  <label className="min-w-[220px] flex-1 text-xs text-zinc-400">
                    Suara Edge-TTS (Bahasa Indonesia)
                    <select
                      value={voiceInput}
                      onChange={(e) => setVoiceInput(e.target.value)}
                      className={`mt-1 w-full cursor-pointer px-3 py-2 ${INPUT_CLS}`}
                    >
                      {EDGE_TTS_VOICES.map((v) => (
                        <option key={v.id} value={v.id}>
                          {v.label}
                        </option>
                      ))}
                    </select>
                  </label>
                )}

                <button
                  type="button"
                  disabled={Boolean(busyMessage) || !scriptText.trim()}
                  onClick={() => void handleGenerateVoiceover()}
                  className={`${SECONDARY_BTN} px-4 py-2`}
                >
                  <Mic className="h-3.5 w-3.5 text-violet-400" />
                  Generate Voiceover
                </button>
              </div>

              {voiceoverResult && (
                <div className="rounded-lg border border-emerald-500/25 bg-zinc-900/70 p-3 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="font-medium text-emerald-400">
                      Voiceover Siap ({voiceoverResult.mode} • {voiceoverResult.voice})
                    </div>
                    <button
                      type="button"
                      onClick={() => void handleRevealPath(voiceoverResult.audio_path)}
                      className={`${SECONDARY_BTN} px-2.5 py-1 text-[11px]`}
                    >
                      <FolderOpen className="h-3.5 w-3.5" />
                      Buka Folder
                    </button>
                  </div>
                  <audio
                    controls
                    src={mediaStreamUrl(voiceoverResult.audio_path)}
                    className="mt-2.5 w-full"
                  />
                </div>
              )}
            </section>

            {/* Send to Reelo Studio */}
            <section className={`${SURFACE} flex flex-col justify-between space-y-4 p-5 lg:col-span-5`}>
              <div className="space-y-4">
                <div>
                  <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
                    <Clapperboard className="h-4 w-4 text-zinc-300" />
                    Kirim ke Reelo Studio
                  </h2>
                  <p className="mt-1 text-xs text-zinc-400">
                    Unggah klip video AI atau gunakan video yang dirender di atas untuk langsung diedit dengan subtitle, voiceover, &amp; badge harga.
                  </p>
                </div>

                <label className="flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-dashed border-white/[0.12] bg-[#09090B]/80 px-4 py-4 text-xs text-zinc-300 transition-colors hover:border-white/30 hover:text-white">
                  <Upload className="h-4 w-4 text-zinc-400" />
                  <span>
                    {studioFiles.length > 0
                      ? `${studioFiles.length} video siap dikirim`
                      : "Pilih Video Klip AI (.mp4, .mov, .webm)"}
                  </span>
                  <input
                    type="file"
                    accept=".mp4,.mov,.webm,.mkv"
                    multiple
                    onChange={(e) => setStudioFiles(Array.from(e.target.files ?? []))}
                    className="hidden"
                  />
                </label>

                {studioFiles.length >= 2 && (
                  <div className="flex items-center gap-2 rounded-lg border border-violet-500/25 bg-violet-500/10 px-3 py-2 text-xs font-medium text-violet-300">
                    <Film className="h-4 w-4 shrink-0 text-violet-400" />
                    <span>
                      {studioFiles.length} klip akan otomatis digabung (stitch 1080×1920)
                    </span>
                  </div>
                )}

                {studioFiles.length === 0 && Object.keys(generatedVideos).length >= 2 && (
                  <div className="flex items-center gap-2 rounded-lg border border-emerald-500/25 bg-emerald-500/10 px-3 py-2 text-xs font-medium text-emerald-300">
                    <Film className="h-4 w-4 shrink-0 text-emerald-400" />
                    <span>
                      {Object.keys(generatedVideos).length} klip adegan siap digabung otomatis (stitch 1080×1920)
                    </span>
                  </div>
                )}

                <label className="block text-xs text-zinc-400">
                  Atau Path Video Lokal / Hasil Video AI
                  <input
                    type="text"
                    value={studioMediaPath}
                    onChange={(e) => setStudioMediaPath(e.target.value)}
                    placeholder="Otomatis terisi saat Generate Video AI..."
                    className={`mt-1 w-full px-3 py-2 font-mono ${INPUT_CLS}`}
                  />
                </label>
              </div>

              <div className="space-y-2 pt-2">
                <button
                  type="button"
                  disabled={
                    Boolean(busyMessage) ||
                    (studioFiles.length === 0 &&
                      Object.keys(generatedVideos).length === 0 &&
                      !studioMediaPath.trim())
                  }
                  onClick={() => void handleSendToStudio()}
                  className={`${PRIMARY_BTN} w-full px-4 py-2.5`}
                >
                  <Clapperboard className="h-4 w-4" />
                  Kirim ke Reelo Studio
                </button>

                <button
                  type="button"
                  onClick={() => setActiveStep(2)}
                  className={`${SECONDARY_BTN} w-full px-4 py-2`}
                >
                  <ArrowLeft className="h-3.5 w-3.5" />
                  Kembali ke Hook &amp; Script
                </button>
              </div>
            </section>
          </div>
        </div>
      )}
    </div>
  );
}

export default function AffiliatePage() {
  return (
    <Suspense
      fallback={
        <div className="py-12 text-center text-xs text-zinc-400">
          Memuat Affiliate Ad Lab...
        </div>
      }
    >
      <AffiliateWorkspaceInner />
    </Suspense>
  );
}
