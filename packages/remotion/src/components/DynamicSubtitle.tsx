import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { ClipWord, SubtitlePreset } from "../types";

export interface DynamicSubtitleProps {
  words: ClipWord[];
  currentSourceSec: number;
  preset: SubtitlePreset;
}

const WORDS_PER_GROUP = 4;

function groupActiveWords(words: ClipWord[]): ClipWord[][] {
  const active = words.filter((w) => !w.deleted && w.word.trim().length > 0);
  const groups: ClipWord[][] = [];
  for (let i = 0; i < active.length; i += WORDS_PER_GROUP) {
    groups.push(active.slice(i, i + WORDS_PER_GROUP));
  }
  return groups;
}

export const DynamicSubtitle: React.FC<DynamicSubtitleProps> = ({
  words,
  currentSourceSec,
  preset,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const groups = groupActiveWords(words);
  const activeGroup = groups.find((group) => {
    const first = group[0];
    const last = group[group.length - 1];
    return currentSourceSec >= first.startSec - 0.05 && currentSourceSec <= last.endSec + 0.12;
  });

  if (!activeGroup) {
    return null;
  }

  const pop = spring({
    frame: frame % Math.max(1, Math.round(fps * 0.5)),
    fps,
    config: { damping: 14, stiffness: 220, mass: 0.6 },
  });

  // Safe zone above TikTok/Reels bottom UI (caption, audio bar) and left of right-side action icons.
  const containerStyle: React.CSSProperties = {
    position: "absolute",
    bottom: 290,
    left: 64,
    right: 136,
    display: "flex",
    flexWrap: "wrap",
    justifyContent: "center",
    alignItems: "center",
    gap: preset === "minimalis" ? 12 : 14,
    pointerEvents: "none",
    zIndex: 30,
  };

  if (preset === "hormozi") {
    return (
      <div style={containerStyle}>
        {activeGroup.map((w, idx) => {
          const isCurrent =
            currentSourceSec >= w.startSec && currentSourceSec <= w.endSec + 0.05;
          const scale = isCurrent ? interpolate(pop, [0, 1], [1.0, 1.14]) : 1;
          return (
            <span
              key={`${w.startSec}-${idx}`}
              style={{
                fontFamily: "'Montserrat', 'Inter', system-ui, sans-serif",
                fontWeight: 900,
                fontSize: 64,
                lineHeight: 1.08,
                textTransform: "uppercase",
                letterSpacing: "-0.02em",
                color: isCurrent ? "#FACC15" : "#FFFFFF",
                transform: `scale(${scale})`,
                textShadow:
                  "-4px -4px 0 #000, 4px -4px 0 #000, -4px 4px 0 #000, 4px 4px 0 #000, 0 8px 18px rgba(0,0,0,0.85)",
              }}
            >
              {w.word}
            </span>
          );
        })}
      </div>
    );
  }

  if (preset === "ali_abdaal") {
    return (
      <div style={containerStyle}>
        <div
          style={{
            display: "inline-flex",
            flexWrap: "wrap",
            justifyContent: "center",
            gap: 12,
            backgroundColor: "rgba(18, 22, 30, 0.82)",
            border: "1px solid rgba(255, 255, 255, 0.16)",
            borderRadius: 24,
            padding: "18px 28px",
            boxShadow: "0 14px 36px rgba(0, 0, 0, 0.45)",
          }}
        >
          {activeGroup.map((w, idx) => {
            const isCurrent =
              currentSourceSec >= w.startSec && currentSourceSec <= w.endSec + 0.05;
            return (
              <span
                key={`${w.startSec}-${idx}`}
                style={{
                  fontFamily: "'Plus Jakarta Sans', 'Inter', system-ui, sans-serif",
                  fontWeight: isCurrent ? 800 : 600,
                  fontSize: 46,
                  lineHeight: 1.2,
                  color: isCurrent ? "#111827" : "#F8FAFC",
                  backgroundColor: isCurrent ? "#38BDF8" : "transparent",
                  borderRadius: 12,
                  padding: isCurrent ? "2px 12px" : "2px 4px",
                }}
              >
                {w.word}
              </span>
            );
          })}
        </div>
      </div>
    );
  }

  if (preset === "karaoke") {
    return (
      <div style={containerStyle}>
        <div
          style={{
            display: "inline-flex",
            flexWrap: "wrap",
            justifyContent: "center",
            gap: 12,
            backgroundColor: "rgba(9, 9, 11, 0.72)",
            borderRadius: 999,
            padding: "16px 32px",
            border: "2px solid rgba(34, 197, 94, 0.45)",
          }}
        >
          {activeGroup.map((w, idx) => {
            const isPast = currentSourceSec > w.endSec;
            const isCurrent =
              currentSourceSec >= w.startSec && currentSourceSec <= w.endSec;
            const color = isCurrent
              ? "#4ADE80"
              : isPast
                ? "#FFFFFF"
                : "rgba(255, 255, 255, 0.45)";
            return (
              <span
                key={`${w.startSec}-${idx}`}
                style={{
                  fontFamily: "'Inter', system-ui, sans-serif",
                  fontWeight: 800,
                  fontSize: 48,
                  lineHeight: 1.15,
                  color,
                }}
              >
                {w.word}
              </span>
            );
          })}
        </div>
      </div>
    );
  }

  // minimalis
  return (
    <div style={containerStyle}>
      {activeGroup.map((w, idx) => {
        const isCurrent =
          currentSourceSec >= w.startSec && currentSourceSec <= w.endSec + 0.05;
        return (
          <span
            key={`${w.startSec}-${idx}`}
            style={{
              fontFamily: "'Inter', system-ui, sans-serif",
              fontWeight: isCurrent ? 700 : 500,
              fontSize: 44,
              lineHeight: 1.25,
              color: "#FFFFFF",
              borderBottom: isCurrent ? "4px solid #38BDF8" : "4px solid transparent",
              paddingBottom: 4,
              textShadow: "0 3px 12px rgba(0, 0, 0, 0.85)",
            }}
          >
            {w.word}
          </span>
        );
      })}
    </div>
  );
};
