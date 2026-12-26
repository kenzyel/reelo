"use client";

import { useMemo, useState } from "react";
import { RotateCcw, Scissors, Search, Users, X } from "lucide-react";
import type { StudioWordItem } from "@/lib/api";

interface StudioTextEditorProps {
  words: StudioWordItem[];
  onChange: (nextWords: StudioWordItem[]) => void;
  currentSourceSec?: number;
  onSeek?: (sec: number) => void;
}

const SPEAKER_BADGE_STYLES = [
  "border-violet-400/25 bg-violet-500/10 text-violet-300",
  "border-emerald-400/25 bg-emerald-500/10 text-emerald-300",
  "border-amber-400/25 bg-amber-500/10 text-amber-300",
  "border-white/[0.12] bg-zinc-800 text-zinc-300",
];

function getSpeakerBadgeStyle(speaker: string): string {
  const match = speaker.match(/(\d+)/);
  const idx = match ? Number(match[1]) % SPEAKER_BADGE_STYLES.length : 0;
  return SPEAKER_BADGE_STYLES[idx] ?? SPEAKER_BADGE_STYLES[0];
}

export function StudioTextEditor({
  words,
  onChange,
  currentSourceSec,
  onSeek,
}: StudioTextEditorProps) {
  const [editingIndex, setEditingIndex] = useState<number | null>(null);
  const [draftText, setDraftText] = useState("");
  const [searchQuery, setSearchQuery] = useState("");

  const activeCount = words.filter((w) => !w.deleted).length;
  const deletedCount = words.length - activeCount;
  const speakers = useMemo(
    () =>
      Array.from(
        new Set(words.map((w) => w.speaker).filter((s): s is string => Boolean(s))),
      ),
    [words],
  );

  const normalizedQuery = searchQuery.trim().toLowerCase();
  const matchCount = useMemo(() => {
    if (!normalizedQuery) return 0;
    return words.filter((w) => w.word.toLowerCase().includes(normalizedQuery)).length;
  }, [words, normalizedQuery]);

  function handleWordClick(index: number) {
    const target = words[index];
    if (target && onSeek) {
      onSeek(target.start);
    }
    const next = words.map((item, idx) =>
      idx === index ? { ...item, deleted: !item.deleted } : item,
    );
    onChange(next);
  }

  function startEdit(index: number) {
    setEditingIndex(index);
    setDraftText(words[index]?.word ?? "");
  }

  function commitEdit(index: number) {
    const trimmed = draftText.trim();
    if (trimmed.length > 0) {
      const next = words.map((item, idx) =>
        idx === index ? { ...item, word: trimmed } : item,
      );
      onChange(next);
    }
    setEditingIndex(null);
    setDraftText("");
  }

  function restoreAll() {
    onChange(words.map((item) => ({ ...item, deleted: false })));
  }

  return (
    <div className="flex h-full flex-col rounded-xl border border-white/[0.07] bg-[#111114]">
      {/* Transcript Header */}
      <div className="space-y-2.5 border-b border-white/[0.06] p-3.5">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-zinc-300">
            Transkrip
          </h2>
          <div className="flex items-center gap-1.5 text-[11px] tabular-nums">
            {speakers.length > 0 && (
              <span className="inline-flex items-center gap-1 rounded border border-white/[0.08] bg-zinc-900 px-1.5 py-0.5 text-zinc-300">
                <Users className="h-3 w-3 text-violet-400" />
                {speakers.length}
              </span>
            )}
            <span className="rounded border border-white/[0.08] bg-zinc-900 px-1.5 py-0.5 text-zinc-400">
              <strong className="text-emerald-400">{activeCount}</strong> aktif
            </span>
            {deletedCount > 0 && (
              <span className="rounded border border-rose-500/25 bg-rose-500/10 px-1.5 py-0.5 text-rose-400">
                {deletedCount} cut
              </span>
            )}
          </div>
        </div>

        {/* Search Input */}
        <div className="relative flex items-center">
          <Search className="pointer-events-none absolute left-2.5 h-3.5 w-3.5 text-zinc-500" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Cari kata di transkrip..."
            aria-label="Cari kata di transkrip"
            className="w-full rounded-lg border border-white/[0.08] bg-[#09090B] py-1.5 pl-8 pr-7 text-xs text-zinc-100 placeholder-zinc-500 focus:border-white/[0.2] focus:outline-none"
          />
          {searchQuery && (
            <button
              type="button"
              onClick={() => setSearchQuery("")}
              aria-label="Hapus pencarian"
              className="absolute right-2 cursor-pointer rounded p-0.5 text-zinc-500 hover:text-zinc-200"
            >
              <X className="h-3 w-3" />
            </button>
          )}
        </div>

        <div className="flex items-center justify-between gap-2 text-[11px] text-zinc-500">
          <span>
            {normalizedQuery
              ? `${matchCount} kata cocok`
              : "Klik: seek & potong · 2x klik: edit typo"}
          </span>
          {deletedCount > 0 && (
            <button
              type="button"
              onClick={restoreAll}
              className="inline-flex cursor-pointer items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium text-zinc-300 transition-colors hover:bg-white/[0.06] hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/40"
            >
              <RotateCcw className="h-3 w-3" />
              Pulihkan
            </button>
          )}
        </div>
      </div>

      {/* Document Word Flow */}
      <div className="flex-1 overflow-y-auto p-3.5 xl:max-h-[calc(100vh-230px)]">
        {words.length === 0 ? (
          <div className="flex h-48 items-center justify-center rounded-lg border border-dashed border-white/[0.08] bg-[#09090B] p-6 text-center text-xs text-zinc-500">
            Pilih klip di header atas untuk memuat transkrip.
          </div>
        ) : (
          <div className="flex flex-wrap items-baseline gap-x-1 gap-y-1.5 leading-relaxed">
            {words.map((item, idx) => {
              const prevSpeaker = idx > 0 ? words[idx - 1]?.speaker : null;
              const showSpeakerTag = Boolean(item.speaker) && item.speaker !== prevSpeaker;
              const isMatch =
                normalizedQuery.length > 0 &&
                item.word.toLowerCase().includes(normalizedQuery);
              const isDimmed = normalizedQuery.length > 0 && !isMatch;
              const isSpoken =
                typeof currentSourceSec === "number" &&
                !item.deleted &&
                currentSourceSec >= item.start &&
                currentSourceSec <= item.end;

              if (editingIndex === idx) {
                return (
                  <input
                    key={`${item.start}-${idx}`}
                    type="text"
                    value={draftText}
                    autoFocus
                    onChange={(e) => setDraftText(e.target.value)}
                    onBlur={() => commitEdit(idx)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        commitEdit(idx);
                      } else if (e.key === "Escape") {
                        setEditingIndex(null);
                      }
                    }}
                    className="w-24 rounded border border-white/40 bg-[#09090B] px-1.5 py-0.5 text-xs text-white outline-none"
                  />
                );
              }

              return (
                <span
                  key={`${item.start}-${idx}`}
                  className={showSpeakerTag ? "mt-2 flex basis-full flex-wrap items-center gap-1.5 first:mt-0" : "inline-flex items-center"}
                >
                  {showSpeakerTag && item.speaker && (
                    <button
                      type="button"
                      onClick={() => onSeek?.(item.start)}
                      className={`mr-0.5 cursor-pointer rounded border px-1.5 py-0.5 font-mono text-[9px] font-semibold uppercase tracking-wide ${getSpeakerBadgeStyle(
                        item.speaker,
                      )}`}
                    >
                      {item.speaker}
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => handleWordClick(idx)}
                    onDoubleClick={(e) => {
                      e.preventDefault();
                      startEdit(idx);
                    }}
                    title={`${item.start.toFixed(2)}s – ${item.end.toFixed(2)}s${item.speaker ? ` · ${item.speaker}` : ""} · Klik: seek & potong · 2x klik: edit typo`}
                    className={`inline-flex cursor-pointer items-center gap-1 rounded px-1.5 py-0.5 text-xs transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/40 ${
                      isDimmed ? "opacity-30" : ""
                    } ${
                      item.deleted
                        ? "bg-rose-500/15 text-rose-400 line-through hover:bg-rose-500/25"
                        : isSpoken
                          ? "bg-white text-zinc-950 font-semibold"
                          : isMatch
                            ? "bg-violet-500/25 text-violet-200 ring-1 ring-violet-400/50"
                            : "text-zinc-200 hover:bg-white/[0.08] hover:text-white"
                    }`}
                  >
                    <span>{item.word}</span>
                    {item.deleted && <Scissors className="h-2.5 w-2.5 text-rose-400" />}
                  </button>
                </span>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
