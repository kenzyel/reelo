import type { StudioWordItem } from "./api";

export interface ActiveSegment {
  start: number;
  end: number;
}

/**
 * Build sorted, merged active (non-deleted) playback segments for a clip.
 * - If `words` is empty, the entire clip `[clipStartSec, clipEndSec]` is active.
 * - If all words are deleted, returns an empty array.
 * - Adjacent active words within `gapToleranceSec` are merged into one continuous segment.
 */
export function buildActivePlaybackSegments(
  words: StudioWordItem[],
  clipStartSec: number,
  clipEndSec: number,
  gapToleranceSec = 0.35,
): ActiveSegment[] {
  const safeStart = Math.max(0, Number.isFinite(clipStartSec) ? clipStartSec : 0);
  const safeEnd = Math.max(safeStart, Number.isFinite(clipEndSec) ? clipEndSec : safeStart);

  if (words.length === 0) {
    return safeEnd > safeStart ? [{ start: safeStart, end: safeEnd }] : [];
  }

  const raw: ActiveSegment[] = [];
  for (const w of words) {
    if (w.deleted) continue;
    const s = Math.max(safeStart, Math.min(safeEnd, Number(w.start) || 0));
    const e = Math.max(s, Math.min(safeEnd, Number(w.end) || s));
    if (e > s) {
      raw.push({ start: s, end: e });
    }
  }

  if (raw.length === 0) {
    return [];
  }

  raw.sort((a, b) => a.start - b.start || a.end - b.end);

  const merged: ActiveSegment[] = [{ ...raw[0] }];
  for (let i = 1; i < raw.length; i += 1) {
    const prev = merged[merged.length - 1];
    const curr = raw[i];
    if (curr.start <= prev.end + gapToleranceSec) {
      prev.end = Math.max(prev.end, curr.end);
    } else {
      merged.push({ ...curr });
    }
  }

  return merged;
}

/**
 * Given the current playback time (in seconds) and sorted active segments:
 * - Returns `null` if `currentSec` is already inside an active segment, or if
 *   there are no later active segments to jump to.
 * - Returns the `start` time of the next active segment if `currentSec` is in a
 *   deleted-word gap before a future active segment.
 */
export function findNextActiveTime(
  currentSec: number,
  segments: ActiveSegment[],
): number | null {
  if (!Number.isFinite(currentSec) || segments.length === 0) {
    return null;
  }

  const eps = 0.02;
  for (const seg of segments) {
    if (currentSec >= seg.start - eps && currentSec < seg.end - eps) {
      return null;
    }
    if (seg.start > currentSec + eps) {
      return seg.start;
    }
  }

  return null;
}

/**
 * Returns true if `currentSec` has reached or passed the end of the last active segment.
 */
export function isPastActiveSegments(
  currentSec: number,
  segments: ActiveSegment[],
): boolean {
  if (segments.length === 0) return false;
  const last = segments[segments.length - 1];
  return currentSec >= last.end - 0.02;
}
