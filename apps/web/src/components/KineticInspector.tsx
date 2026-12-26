"use client";

import { useState } from "react";
import {
  ChevronDown,
  ChevronUp,
  Clapperboard,
  Loader2,
  Plus,
  Sparkles,
  Trash2,
  Wand2,
} from "lucide-react";
import type {
  KineticBeat,
  KineticBeatMode,
  KineticThemeId,
} from "@/lib/api";

interface KineticInspectorProps {
  kineticTheme: KineticThemeId;
  kineticBeats: KineticBeat[];
  enableColorGrade: boolean;
  clipStartSec: number;
  clipEndSec: number;
  currentSourceSec: number;
  directing: boolean;
  disabled: boolean;
  onThemeChange: (theme: KineticThemeId) => void;
  onBeatsChange: (beats: KineticBeat[]) => void;
  onColorGradeChange: (enabled: boolean) => void;
  onAutoDirect: () => void;
  onSeek: (sec: number) => void;
}

const KINETIC_THEMES: {
  id: KineticThemeId;
  label: string;
  dotClass: string;
  ringClass: string;
}[] = [
  {
    id: "green_smooth_bounce",
    label: "Green Bounce",
    dotClass: "bg-emerald-400",
    ringClass: "border-emerald-400/50 bg-emerald-500/10 text-emerald-300",
  },
  {
    id: "obsidian_violet",
    label: "Obsidian Violet",
    dotClass: "bg-violet-400",
    ringClass: "border-violet-400/50 bg-violet-500/10 text-violet-300",
  },
  {
    id: "amber_cinema",
    label: "Amber Cinema",
    dotClass: "bg-amber-400",
    ringClass: "border-amber-400/50 bg-amber-500/10 text-amber-300",
  },
];

const KINETIC_MODES: { id: KineticBeatMode; label: string; group: "Overlay" | "Fullscreen" }[] = [
  { id: "semantic_pill", label: "Semantic 3-Tier Pill", group: "Overlay" },
  { id: "behind_subject", label: "Giant Text Behind Subject", group: "Overlay" },
  { id: "ar_reticle", label: "AR Face Tracking Reticle", group: "Overlay" },
  { id: "punchline_kinetic", label: "Punchline Kinetic Slam", group: "Overlay" },
  { id: "fullscreen_race", label: "Fullscreen Race -> Trophy", group: "Fullscreen" },
  { id: "fullscreen_clock_cards", label: "Fullscreen Clock + Cards", group: "Fullscreen" },
  { id: "fullscreen_curve_slam", label: "Fullscreen Curve + Slam", group: "Fullscreen" },
  { id: "fullscreen_staircase", label: "Fullscreen 5-Step Stairs", group: "Fullscreen" },
];

const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/40";

export function KineticInspector({
  kineticTheme,
  kineticBeats,
  enableColorGrade,
  clipStartSec,
  clipEndSec,
  currentSourceSec,
  directing,
  disabled,
  onThemeChange,
  onBeatsChange,
  onColorGradeChange,
  onAutoDirect,
  onSeek,
}: KineticInspectorProps) {
  const [expandedId, setExpandedId] = useState<string | null>(null);

  function handleAddBeat() {
    const startSec = Number(
      Math.max(
        clipStartSec,
        Math.min(Math.max(clipStartSec, clipEndSec - 2), currentSourceSec),
      ).toFixed(1),
    );
    const endSec = Number(
      Math.min(Math.max(clipEndSec, startSec + 2), startSec + 3.0).toFixed(1),
    );
    const id = `beat-${Date.now()}-${kineticBeats.length}`;
    const nextBeat: KineticBeat = {
      id,
      startSec,
      endSec,
      mode: "semantic_pill",
      topBadge: "HIGHLIGHT",
      heroWord: "FOKUS",
      bottomPill: "Poin penting di sini",
      accentVariant: "primary",
      transitionIn: "bounce_pop",
      sfxIn: "pop",
    };
    onBeatsChange([...kineticBeats, nextBeat]);
    setExpandedId(id);
  }

  function handleUpdateBeat(idx: number, patch: Partial<KineticBeat>) {
    onBeatsChange(
      kineticBeats.map((b, i) => (i === idx ? { ...b, ...patch } : b)),
    );
  }

  function handleRemoveBeat(idx: number) {
    onBeatsChange(kineticBeats.filter((_, i) => i !== idx));
  }

  return (
    <div className="space-y-3 rounded-xl border border-emerald-400/20 bg-gradient-to-b from-emerald-500/[0.06] to-transparent p-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <Clapperboard className="h-3.5 w-3.5 text-emerald-400" />
          <h3 className="text-xs font-semibold text-white">
            Kinetic Motion Engine
          </h3>
        </div>
        <span
          className={`rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold ${
            kineticBeats.length > 0
              ? "bg-emerald-500/20 text-emerald-300"
              : "bg-white/[0.06] text-zinc-400"
          }`}
        >
          {kineticBeats.length > 0 ? "60 FPS AKTIF" : "30 FPS"}
        </span>
      </div>

      <p className="text-[11px] leading-relaxed text-zinc-400">
        Gaya motion-graphics 60fps smooth-bounce (tipografi 3-tier, AR reticle, &amp; adegan vektor fullscreen).
      </p>

      {/* Theme Picker */}
      <div className="grid grid-cols-3 gap-1.5">
        {KINETIC_THEMES.map((t) => {
          const active = kineticTheme === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => onThemeChange(t.id)}
              className={`flex cursor-pointer items-center justify-center gap-1.5 rounded-lg border px-2 py-1.5 text-[10px] font-medium transition-colors ${FOCUS_RING} ${
                active
                  ? t.ringClass
                  : "border-white/[0.07] bg-[#09090B] text-zinc-400 hover:border-white/[0.16] hover:text-zinc-200"
              }`}
            >
              <span className={`h-2 w-2 shrink-0 rounded-full ${t.dotClass}`} />
              <span className="truncate">{t.label}</span>
            </button>
          );
        })}
      </div>

      {/* Auto-Direct CTA + Color Grade Toggle */}
      <div className="flex items-center gap-1.5">
        <button
          type="button"
          onClick={onAutoDirect}
          disabled={disabled || directing}
          className={`inline-flex flex-1 cursor-pointer items-center justify-center gap-1.5 rounded-lg bg-white px-3 py-2 text-xs font-semibold text-zinc-950 transition-colors hover:bg-zinc-200 disabled:cursor-not-allowed disabled:opacity-45 ${FOCUS_RING}`}
        >
          {directing ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <Wand2 className="h-3.5 w-3.5" />
          )}
          {directing ? "Menyutradarai..." : "Auto-Direct 60fps"}
        </button>

        <button
          type="button"
          onClick={handleAddBeat}
          disabled={disabled}
          title="Tambah Beat Manual"
          className={`inline-flex h-8 w-8 shrink-0 cursor-pointer items-center justify-center rounded-lg border border-white/[0.1] bg-zinc-900 text-zinc-200 hover:bg-zinc-800 hover:text-white disabled:opacity-40 ${FOCUS_RING}`}
        >
          <Plus className="h-3.5 w-3.5" />
        </button>
      </div>

      <label className="flex cursor-pointer items-center justify-between gap-2 rounded-lg border border-white/[0.06] bg-[#09090B] px-2.5 py-1.5 text-[11px] text-zinc-300">
        <span>Color Grade + Radial Vignette</span>
        <input
          type="checkbox"
          checked={enableColorGrade}
          onChange={(e) => onColorGradeChange(e.target.checked)}
          className="h-3.5 w-3.5 shrink-0 cursor-pointer accent-emerald-400"
        />
      </label>

      {/* Storyboard Beat List */}
      {kineticBeats.length > 0 ? (
        <div className="space-y-1.5">
          <div className="flex items-center justify-between text-[10px] text-zinc-400">
            <span className="inline-flex items-center gap-1 font-medium">
              <Sparkles className="h-3 w-3 text-emerald-400" />
              Storyboard ({kineticBeats.length} beat)
            </span>
            <button
              type="button"
              onClick={() => onBeatsChange([])}
              className="cursor-pointer text-zinc-500 hover:text-rose-400"
            >
              Reset
            </button>
          </div>

          <div className="max-h-72 space-y-1.5 overflow-y-auto pr-0.5">
            {kineticBeats.map((beat, idx) => {
              const isExpanded = expandedId === beat.id;
              const isFullscreen = beat.mode.startsWith("fullscreen_");
              const isCurrent =
                currentSourceSec >= beat.startSec &&
                currentSourceSec <= beat.endSec;

              return (
                <div
                  key={beat.id}
                  className={`rounded-lg border transition-colors ${
                    isCurrent
                      ? "border-emerald-400/50 bg-emerald-500/[0.08]"
                      : "border-white/[0.07] bg-[#09090B]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-1.5 px-2.5 py-2">
                    <button
                      type="button"
                      onClick={() => {
                        onSeek(beat.startSec);
                        setExpandedId(isExpanded ? null : beat.id);
                      }}
                      className="min-w-0 flex-1 cursor-pointer text-left"
                    >
                      <div className="flex items-center gap-1.5">
                        <span className="font-mono text-[10px] tabular-nums text-zinc-500">
                          {beat.startSec.toFixed(1)}s–{beat.endSec.toFixed(1)}s
                        </span>
                        <span
                          className={`rounded px-1 py-0.5 text-[9px] font-semibold uppercase ${
                            isFullscreen
                              ? "bg-emerald-500/20 text-emerald-300"
                              : "bg-white/[0.08] text-zinc-300"
                          }`}
                        >
                          {beat.mode.replace("fullscreen_", "FS:")}
                        </span>
                      </div>
                      <div className="mt-0.5 truncate text-[11px] font-semibold text-white">
                        {beat.heroWord || beat.topBadge || beat.bottomPill || "Untitled Beat"}
                      </div>
                    </button>

                    <div className="flex items-center gap-0.5">
                      <button
                        type="button"
                        onClick={() => setExpandedId(isExpanded ? null : beat.id)}
                        aria-label="Toggle detail beat"
                        className="cursor-pointer rounded p-1 text-zinc-400 hover:bg-white/[0.06] hover:text-white"
                      >
                        {isExpanded ? (
                          <ChevronUp className="h-3.5 w-3.5" />
                        ) : (
                          <ChevronDown className="h-3.5 w-3.5" />
                        )}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleRemoveBeat(idx)}
                        aria-label="Hapus beat"
                        className="cursor-pointer rounded p-1 text-rose-400 hover:bg-rose-500/15"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  </div>

                  {isExpanded && (
                    <div className="space-y-2 border-t border-white/[0.06] px-2.5 py-2.5 text-[11px]">
                      <label className="block text-[10px] text-zinc-400">
                        Mode Adegan
                        <select
                          value={beat.mode}
                          onChange={(e) =>
                            handleUpdateBeat(idx, {
                              mode: e.target.value as KineticBeatMode,
                            })
                          }
                          className="mt-0.5 w-full cursor-pointer rounded border border-white/[0.08] bg-zinc-900 px-1.5 py-1 text-[11px] text-white"
                        >
                          {KINETIC_MODES.map((m) => (
                            <option key={m.id} value={m.id}>
                              [{m.group}] {m.label}
                            </option>
                          ))}
                        </select>
                      </label>

                      <div className="grid grid-cols-2 gap-1.5">
                        <label className="text-[10px] text-zinc-400">
                          Mulai (s)
                          <input
                            type="number"
                            step={0.2}
                            min={0}
                            value={beat.startSec}
                            onChange={(e) =>
                              handleUpdateBeat(idx, {
                                startSec: Math.max(0, Number(e.target.value) || 0),
                              })
                            }
                            className="mt-0.5 w-full rounded border border-white/[0.08] bg-zinc-900 px-1.5 py-1 text-[11px] tabular-nums text-white"
                          />
                        </label>
                        <label className="text-[10px] text-zinc-400">
                          Selesai (s)
                          <input
                            type="number"
                            step={0.2}
                            min={0.5}
                            value={beat.endSec}
                            onChange={(e) =>
                              handleUpdateBeat(idx, {
                                endSec: Math.max(
                                  beat.startSec + 0.5,
                                  Number(e.target.value) || beat.startSec + 2,
                                ),
                              })
                            }
                            className="mt-0.5 w-full rounded border border-white/[0.08] bg-zinc-900 px-1.5 py-1 text-[11px] tabular-nums text-white"
                          />
                        </label>
                      </div>

                      <div className="grid grid-cols-2 gap-1.5">
                        <label className="text-[10px] text-zinc-400">
                          Top Badge
                          <input
                            type="text"
                            value={beat.topBadge ?? ""}
                            onChange={(e) =>
                              handleUpdateBeat(idx, { topBadge: e.target.value })
                            }
                            placeholder="CONTOH: FAKTA"
                            className="mt-0.5 w-full rounded border border-white/[0.08] bg-zinc-900 px-1.5 py-1 text-[11px] text-white"
                          />
                        </label>
                        <label className="text-[10px] text-zinc-400">
                          Hero Word
                          <input
                            type="text"
                            value={beat.heroWord ?? ""}
                            onChange={(e) =>
                              handleUpdateBeat(idx, { heroWord: e.target.value })
                            }
                            placeholder="KONSISTEN"
                            className="mt-0.5 w-full rounded border border-white/[0.08] bg-zinc-900 px-1.5 py-1 text-[11px] text-white"
                          />
                        </label>
                      </div>

                      <label className="block text-[10px] text-zinc-400">
                        Bottom Pill / Sub-Headline
                        <input
                          type="text"
                          value={beat.bottomPill ?? beat.subHeadline ?? ""}
                          onChange={(e) =>
                            handleUpdateBeat(idx, {
                              bottomPill: e.target.value,
                              subHeadline: e.target.value,
                            })
                          }
                          placeholder="Teks pendukung singkat"
                          className="mt-0.5 w-full rounded border border-white/[0.08] bg-zinc-900 px-1.5 py-1 text-[11px] text-white"
                        />
                      </label>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      ) : (
        <div className="rounded-lg border border-dashed border-white/[0.08] bg-[#09090B]/60 px-3 py-2.5 text-center text-[11px] text-zinc-500">
          Klik <strong className="text-zinc-200">Auto-Direct 60fps</strong> untuk membuat storyboard adegan otomatis dari transkrip.
        </div>
      )}
    </div>
  );
}
