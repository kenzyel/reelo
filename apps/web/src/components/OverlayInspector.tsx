"use client";

import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import type { OverlayTemplate, StudioOverlayItem } from "@/lib/api";
import {
  getMotionTemplate,
  getTemplatesByNiche,
  MOTION_TEMPLATE_NICHES,
  MOTION_TEMPLATES,
  type OverlayNiche,
} from "@/lib/templates";

export const OVERLAY_TEMPLATE_CATALOG = MOTION_TEMPLATES.map((item) => ({
  template: item.id,
  niche: item.niche,
  label: item.label,
  desc: item.description,
  defaultTitle: item.defaultTitle,
  defaultValue: item.defaultValue,
  defaultColor: item.defaultAccent,
}));

interface OverlayInspectorProps {
  overlays: StudioOverlayItem[];
  clipStartSec: number;
  clipEndSec: number;
  onChange: (nextOverlays: StudioOverlayItem[]) => void;
}

const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/40";

export function OverlayInspector({
  overlays,
  clipStartSec,
  clipEndSec,
  onChange,
}: OverlayInspectorProps) {
  const [activeNiche, setActiveNiche] = useState<OverlayNiche>("trading");
  const visibleTemplates = getTemplatesByNiche(activeNiche);

  function handleAdd(template: OverlayTemplate) {
    const spec = getMotionTemplate(template) ?? MOTION_TEMPLATES[0];
    const maxStart = Math.max(clipStartSec, clipEndSec - 1);
    const startSec = Number(
      Math.min(maxStart, Math.max(clipStartSec, clipStartSec + overlays.length * 3)).toFixed(1),
    );
    const nextItem: StudioOverlayItem = {
      id: `ov-${Date.now()}-${overlays.length}`,
      template: spec.id,
      startSec,
      durationSec: 3,
      title: spec.defaultTitle,
      value: spec.defaultValue,
      subtitle: "",
      accentColor: spec.defaultAccent,
    };
    onChange([...overlays, nextItem]);
  }

  function handleUpdate(index: number, patch: Partial<StudioOverlayItem>) {
    onChange(
      overlays.map((item, idx) => (idx === index ? { ...item, ...patch } : item)),
    );
  }

  function handleRemove(index: number) {
    onChange(overlays.filter((_, idx) => idx !== index));
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h3 className="text-xs font-semibold text-white">
            Motion Overlays (32 Template)
          </h3>
          <p className="text-[11px] text-zinc-500">
            Pilih niche lalu klik template untuk menambahkan ke timeline.
          </p>
        </div>
        <span className="rounded-md border border-violet-400/25 bg-violet-500/10 px-2 py-0.5 text-[10px] font-semibold tabular-nums text-violet-300">
          {overlays.length} aktif
        </span>
      </div>

      {/* Niche Filter Tabs */}
      <div className="grid grid-cols-2 gap-1.5">
        {MOTION_TEMPLATE_NICHES.map((niche) => {
          const isActive = activeNiche === niche.id;
          return (
            <button
              key={niche.id}
              type="button"
              onClick={() => setActiveNiche(niche.id)}
              className={`cursor-pointer truncate rounded-lg border px-2.5 py-1.5 text-[11px] font-medium transition-colors ${FOCUS_RING} ${
                isActive
                  ? "border-white bg-white text-zinc-950 font-semibold"
                  : "border-white/[0.08] bg-zinc-900 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200"
              }`}
            >
              {niche.label}
            </button>
          );
        })}
      </div>

      {/* 8 Templates for Active Niche */}
      <div className="grid grid-cols-1 gap-1.5">
        {visibleTemplates.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => handleAdd(item.id)}
            title={item.description}
            className={`flex cursor-pointer items-center justify-between gap-2 rounded-lg border border-white/[0.06] bg-zinc-900/70 px-2.5 py-2 text-left text-xs font-medium text-zinc-200 transition-colors hover:border-violet-400/35 hover:bg-zinc-900 hover:text-white ${FOCUS_RING}`}
          >
            <div className="flex min-w-0 items-center gap-2">
              <span
                className="h-2 w-2 shrink-0 rounded-full"
                style={{ backgroundColor: item.defaultAccent }}
              />
              <span className="truncate">{item.label}</span>
            </div>
            <Plus className="h-3.5 w-3.5 shrink-0 text-violet-400" />
          </button>
        ))}
      </div>

      {/* Active Overlays List */}
      {overlays.length === 0 ? (
        <div className="rounded-lg border border-dashed border-white/[0.08] bg-[#09090B] p-4 text-center text-[11px] text-zinc-500">
          Belum ada overlay aktif. Klik salah satu template di atas.
        </div>
      ) : (
        <div className="space-y-2.5 border-t border-white/[0.06] pt-3">
          {overlays.map((ov, idx) => (
            <div
              key={ov.id ?? `${ov.template}-${idx}`}
              className="rounded-lg border border-white/[0.07] bg-[#09090B] p-3"
            >
              <div className="mb-2 flex items-center justify-between gap-2">
                <div className="flex min-w-0 items-center gap-1.5">
                  <span
                    className="h-2 w-2 shrink-0 rounded-full"
                    style={{ backgroundColor: ov.accentColor || "#a78bfa" }}
                  />
                  <select
                    value={ov.template}
                    onChange={(e) =>
                      handleUpdate(idx, { template: e.target.value as OverlayTemplate })
                    }
                    className={`min-w-0 flex-1 cursor-pointer rounded-md border border-white/[0.08] bg-zinc-900 px-2 py-1 text-[11px] font-medium text-zinc-100 ${FOCUS_RING}`}
                  >
                    {MOTION_TEMPLATE_NICHES.map((niche) => (
                      <optgroup key={niche.id} label={niche.label}>
                        {getTemplatesByNiche(niche.id).map((opt) => (
                          <option key={opt.id} value={opt.id}>
                            {opt.label}
                          </option>
                        ))}
                      </optgroup>
                    ))}
                  </select>
                </div>
                <button
                  type="button"
                  onClick={() => handleRemove(idx)}
                  aria-label="Hapus overlay"
                  className={`inline-flex shrink-0 cursor-pointer items-center rounded-md p-1 text-rose-400 transition-colors hover:bg-rose-500/15 ${FOCUS_RING}`}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>

              <div className="space-y-2">
                <label className="block text-[10px] text-zinc-400">
                  Judul Overlay
                  <input
                    type="text"
                    value={ov.title}
                    onChange={(e) => handleUpdate(idx, { title: e.target.value })}
                    className={`mt-1 w-full rounded-md border border-white/[0.08] bg-zinc-900 px-2 py-1 text-xs text-zinc-100 ${FOCUS_RING}`}
                  />
                </label>

                <label className="block text-[10px] text-zinc-400">
                  Nilai / Highlight
                  <input
                    type="text"
                    value={ov.value ?? ""}
                    onChange={(e) => handleUpdate(idx, { value: e.target.value })}
                    placeholder="cth: +45% atau Rp 150rb"
                    className={`mt-1 w-full rounded-md border border-white/[0.08] bg-zinc-900 px-2 py-1 text-xs text-zinc-100 placeholder-zinc-600 ${FOCUS_RING}`}
                  />
                </label>

                <div className="grid grid-cols-3 gap-1.5">
                  <label className="block text-[10px] tabular-nums text-zinc-400">
                    Mulai (s)
                    <input
                      type="number"
                      min={clipStartSec}
                      max={clipEndSec}
                      step={0.5}
                      value={ov.startSec}
                      onChange={(e) => {
                        const parsed = Number(e.target.value);
                        const clamped = Number.isFinite(parsed)
                          ? Math.min(clipEndSec, Math.max(clipStartSec, parsed))
                          : clipStartSec;
                        handleUpdate(idx, { startSec: Number(clamped.toFixed(1)) });
                      }}
                      className={`mt-1 w-full rounded-md border border-white/[0.08] bg-zinc-900 px-2 py-1 text-xs tabular-nums text-zinc-100 ${FOCUS_RING}`}
                    />
                  </label>
                  <label className="block text-[10px] text-zinc-400">
                    Durasi (s)
                    <input
                      type="number"
                      min={0.5}
                      step={0.5}
                      value={ov.durationSec}
                      onChange={(e) =>
                        handleUpdate(idx, {
                          durationSec: Math.max(0.5, Number(e.target.value) || 1),
                        })
                      }
                      className={`mt-1 w-full rounded-md border border-white/[0.08] bg-zinc-900 px-2 py-1 text-xs tabular-nums text-zinc-100 ${FOCUS_RING}`}
                    />
                  </label>
                  <label className="block text-[10px] text-zinc-400">
                    Aksen
                    <input
                      type="color"
                      value={ov.accentColor || "#a78bfa"}
                      onChange={(e) => handleUpdate(idx, { accentColor: e.target.value })}
                      className={`mt-1 h-[26px] w-full cursor-pointer rounded-md border border-white/[0.08] bg-zinc-900 p-0.5 ${FOCUS_RING}`}
                    />
                  </label>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
