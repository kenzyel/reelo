"use client";

import { useState } from "react";
import {
  Check,
  Clapperboard,
  Copy,
  Film,
  FolderOpen,
  Image as ImageIcon,
  Loader2,
  ShieldAlert,
  Sparkles,
  Type,
  Video,
  Volume2,
} from "lucide-react";
import {
  formatSceneCopyText,
  mediaStreamUrl,
  type SceneBlueprint,
  type VideoGenProvider,
} from "@/lib/api";

type SceneTab = "visual" | "vo" | "video";

export interface BlueprintSceneCardProps {
  scene: SceneBlueprint;
  videoDurationSec?: number;
  isGeneratingVideo?: boolean;
  generatingProvider?: VideoGenProvider | null;
  disableGenerateVideo?: boolean;
  generatedVideoPath?: string;
  onGenerateVideo?: (scene: SceneBlueprint, provider: VideoGenProvider) => void;
  onRevealVideo?: (videoPath: string) => void;
  onUseVideoInStudio?: (videoPath: string, sceneNumber: number) => void;
  defaultTab?: SceneTab;
}

const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/40";

export function BlueprintSceneCard({
  scene,
  videoDurationSec = 5,
  isGeneratingVideo = false,
  generatingProvider = null,
  disableGenerateVideo = false,
  generatedVideoPath,
  onGenerateVideo,
  onRevealVideo,
  onUseVideoInStudio,
  defaultTab = "visual",
}: BlueprintSceneCardProps) {
  const [activeTab, setActiveTab] = useState<SceneTab>(defaultTab);
  const [copiedMode, setCopiedMode] = useState<"prompt" | "full" | null>(null);

  async function copyText(text: string, mode: "prompt" | "full") {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedMode(mode);
      setTimeout(() => setCopiedMode(null), 1800);
    } catch {
      // Fallback ignored in restricted contexts
    }
  }

  return (
    <article className="flex flex-col rounded-xl border border-white/[0.07] bg-[#111114] transition-colors hover:border-white/[0.12]">
      {/* Compact Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.06] px-4 py-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center rounded-md bg-violet-500/15 px-2 py-0.5 text-xs font-semibold tabular-nums text-violet-300 ring-1 ring-violet-500/25">
            Adegan {scene.scene_number}
          </span>
          <span className="rounded-md border border-white/[0.06] bg-zinc-900/70 px-2 py-0.5 font-mono text-[11px] tabular-nums text-zinc-300">
            {scene.timing}
          </span>
          <span className="inline-flex items-center gap-1 rounded-md border border-white/[0.06] bg-zinc-900/70 px-2 py-0.5 text-[11px] font-medium tabular-nums text-zinc-400">
            <ImageIcon className="h-3 w-3 text-zinc-400" />
            Foto #{scene.reference_image_index}
          </span>
        </div>

        <button
          type="button"
          onClick={() => copyText(formatSceneCopyText(scene), "full")}
          title="Salin seluruh adegan"
          aria-label={`Salin seluruh Adegan ${scene.scene_number}`}
          className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-white/[0.08] bg-zinc-900 px-2.5 py-1 text-[11px] font-medium text-zinc-300 transition-colors hover:bg-zinc-800 hover:text-white ${FOCUS_RING}`}
        >
          {copiedMode === "full" ? (
            <>
              <Check className="h-3.5 w-3.5 text-emerald-400" />
              <span className="text-emerald-400">Disalin</span>
            </>
          ) : (
            <>
              <Copy className="h-3.5 w-3.5" />
              <span>Salin</span>
            </>
          )}
        </button>
      </div>

      {/* 3-Tab Switcher */}
      <div className="border-b border-white/[0.06] px-4 py-2">
        <div
          role="tablist"
          aria-label={`Tab Adegan ${scene.scene_number}`}
          className="grid grid-cols-3 gap-1 rounded-lg bg-[#09090B] p-1"
        >
          {(
            [
              { id: "visual" as const, label: "Visual Prompt", icon: Sparkles },
              { id: "vo" as const, label: "VO & CTA", icon: Volume2 },
              { id: "video" as const, label: "Video AI", icon: Video },
            ] as const
          ).map((tab) => {
            const Icon = tab.icon;
            const isSelected = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={isSelected}
                onClick={() => setActiveTab(tab.id)}
                className={`inline-flex cursor-pointer items-center justify-center gap-1.5 rounded-md px-2.5 py-1.5 text-[11px] font-medium transition-colors ${FOCUS_RING} ${
                  isSelected
                    ? "bg-zinc-800 text-white shadow-sm"
                    : "text-zinc-400 hover:text-zinc-200"
                }`}
              >
                <Icon
                  className={`h-3.5 w-3.5 ${
                    isSelected
                      ? tab.id === "visual"
                        ? "text-violet-400"
                        : tab.id === "vo"
                          ? "text-emerald-400"
                          : "text-white"
                      : "text-zinc-500"
                  }`}
                />
                <span className="truncate">{tab.label}</span>
                {tab.id === "video" && generatedVideoPath && (
                  <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-emerald-400" />
                )}
                {tab.id === "video" && isGeneratingVideo && !generatedVideoPath && (
                  <Loader2 className="h-3 w-3 shrink-0 animate-spin text-amber-400" />
                )}
              </button>
            );
          })}
        </div>
      </div>

      {/* Tab Content */}
      <div className="flex-1 p-4 text-xs">
        {activeTab === "visual" && (
          <div className="space-y-3">
            <div>
              <div className="mb-1.5 flex items-center justify-between gap-2">
                <span className="text-[11px] font-medium text-zinc-400">
                  Master Visual Prompt (EN)
                </span>
                <button
                  type="button"
                  onClick={() => copyText(scene.master_visual_prompt_en, "prompt")}
                  className={`inline-flex cursor-pointer items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium text-zinc-400 transition-colors hover:bg-zinc-800 hover:text-white ${FOCUS_RING}`}
                >
                  {copiedMode === "prompt" ? (
                    <>
                      <Check className="h-3 w-3 text-emerald-400" />
                      <span className="text-emerald-400">Disalin</span>
                    </>
                  ) : (
                    <>
                      <Copy className="h-3 w-3" />
                      <span>Salin Prompt</span>
                    </>
                  )}
                </button>
              </div>
              <p className="rounded-lg border border-white/[0.06] bg-zinc-900/70 p-3 font-mono text-[11.5px] leading-relaxed text-zinc-100">
                {scene.master_visual_prompt_en}
              </p>
            </div>

            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <div className="rounded-lg border border-white/[0.06] bg-zinc-900/70 p-3">
                <div className="mb-1 flex items-center gap-1.5 text-[11px] font-medium text-amber-400">
                  <ShieldAlert className="h-3.5 w-3.5 shrink-0" />
                  <span>Guardrails Fisika</span>
                </div>
                <p className="leading-relaxed text-zinc-300">
                  {scene.physics_guardrails || "—"}
                </p>
              </div>

              <div className="rounded-lg border border-white/[0.06] bg-zinc-900/70 p-3">
                <div className="mb-1 text-[11px] font-medium text-rose-400">
                  Negative Prompt
                </div>
                <p className="font-mono text-[11px] leading-relaxed text-zinc-400">
                  {scene.negative_prompt || "—"}
                </p>
              </div>
            </div>
          </div>
        )}

        {activeTab === "vo" && (
          <div className="space-y-3">
            <div className="rounded-lg border border-white/[0.06] bg-zinc-900/70 p-3.5">
              <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-medium text-emerald-400">
                <Volume2 className="h-3.5 w-3.5 shrink-0" />
                <span>Audio, SFX &amp; Voiceover (ID)</span>
              </div>
              <p className="leading-relaxed text-zinc-100">
                {scene.audio_sfx_vo_id || "—"}
              </p>
            </div>

            <div className="rounded-lg border border-white/[0.06] bg-zinc-900/70 p-3.5">
              <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-medium text-violet-400">
                <Type className="h-3.5 w-3.5 shrink-0" />
                <span>Teks Overlay &amp; CTA</span>
              </div>
              <p className="font-medium leading-relaxed text-zinc-100">
                {scene.text_overlay_cta || "—"}
              </p>
            </div>
          </div>
        )}

        {activeTab === "video" && (
          <div className="space-y-3">
            {generatedVideoPath ? (
              <div className="space-y-2.5 rounded-lg border border-emerald-500/25 bg-zinc-900/70 p-2.5">
                <video
                  controls
                  preload="metadata"
                  src={mediaStreamUrl(generatedVideoPath)}
                  className="max-h-56 w-full rounded-md bg-black"
                />
                <div className="flex flex-wrap items-center gap-2">
                  {onRevealVideo && (
                    <button
                      type="button"
                      onClick={() => onRevealVideo(generatedVideoPath)}
                      className={`inline-flex flex-1 cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-white/[0.1] bg-zinc-900 px-3 py-1.5 text-[11px] font-medium text-zinc-200 transition-colors hover:bg-zinc-800 hover:text-white ${FOCUS_RING}`}
                    >
                      <FolderOpen className="h-3.5 w-3.5" />
                      Buka Folder
                    </button>
                  )}
                  {onUseVideoInStudio && (
                    <button
                      type="button"
                      onClick={() =>
                        onUseVideoInStudio(generatedVideoPath, scene.scene_number)
                      }
                      className={`inline-flex flex-1 cursor-pointer items-center justify-center gap-1.5 rounded-lg bg-white px-3 py-1.5 text-[11px] font-semibold text-zinc-950 transition-colors hover:bg-zinc-200 ${FOCUS_RING}`}
                    >
                      <Clapperboard className="h-3.5 w-3.5" />
                      Pakai di Studio
                    </button>
                  )}
                </div>
              </div>
            ) : (
              <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-white/[0.08] bg-zinc-900/40 px-4 py-6 text-center">
                <Film className="mb-2 h-5 w-5 text-zinc-500" />
                <p className="text-xs font-medium text-zinc-300">
                  Belum ada video untuk Adegan {scene.scene_number}
                </p>
                <p className="mt-0.5 text-[11px] text-zinc-500">
                  Render klip 9:16 ({videoDurationSec}d) gratis dari Foto #{scene.reference_image_index}, atau pakai Fal.ai / Google Veo.
                </p>
              </div>
            )}

            {onGenerateVideo && (
              <div className="space-y-2">
                <button
                  type="button"
                  disabled={disableGenerateVideo || isGeneratingVideo}
                  onClick={() => onGenerateVideo(scene, "local_kenburns")}
                  className={`inline-flex w-full cursor-pointer items-center justify-center gap-1.5 rounded-lg bg-white px-3 py-2 text-xs font-semibold text-zinc-950 transition-colors hover:bg-zinc-200 disabled:cursor-not-allowed disabled:opacity-50 ${FOCUS_RING}`}
                >
                  {isGeneratingVideo && generatingProvider === "local_kenburns" ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Film className="h-3.5 w-3.5" />
                  )}
                  {isGeneratingVideo && generatingProvider === "local_kenburns"
                    ? "Merender Lokal Gratis..."
                    : "Render Lokal Gratis (Foto → Video)"}
                </button>

                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <button
                    type="button"
                    disabled={disableGenerateVideo || isGeneratingVideo}
                    onClick={() => onGenerateVideo(scene, "fal")}
                    className={`inline-flex cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-white/[0.1] bg-zinc-900 px-3 py-1.5 text-[11px] font-medium text-zinc-200 transition-colors hover:bg-zinc-800 hover:text-white disabled:cursor-not-allowed disabled:opacity-50 ${FOCUS_RING}`}
                  >
                    {isGeneratingVideo && generatingProvider === "fal" ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Video className="h-3.5 w-3.5 text-zinc-400" />
                    )}
                    {isGeneratingVideo && generatingProvider === "fal"
                      ? "Merender Fal.ai..."
                      : "Generate Fal.ai (API)"}
                  </button>

                  <button
                    type="button"
                    disabled={disableGenerateVideo || isGeneratingVideo}
                    onClick={() => onGenerateVideo(scene, "veo")}
                    className={`inline-flex cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-white/[0.1] bg-zinc-900 px-3 py-1.5 text-[11px] font-medium text-zinc-200 transition-colors hover:bg-zinc-800 hover:text-white disabled:cursor-not-allowed disabled:opacity-50 ${FOCUS_RING}`}
                  >
                    {isGeneratingVideo && generatingProvider === "veo" ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Sparkles className="h-3.5 w-3.5 text-violet-400" />
                    )}
                    {isGeneratingVideo && generatingProvider === "veo"
                      ? "Merender Veo..."
                      : "Generate Google Veo (API)"}
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </article>
  );
}
