import type { KeyboardEvent, MouseEvent } from "react";

/** Amplitude bars from server peaks. Clicking or using arrow keys seeks; the range marks one interaction. */
export function Waveform({
  peaks, progress, rangeStart, rangeEnd, onSeek, label,
}: {
  peaks: number[];
  progress: number;
  rangeStart?: number;
  rangeEnd?: number;
  onSeek: (fraction: number) => void;
  label: string;
}) {
  const seekFromPointer = (e: MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    onSeek(Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width)));
  };
  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "ArrowRight") onSeek(Math.min(1, progress + 0.02));
    if (e.key === "ArrowLeft") onSeek(Math.max(0, progress - 0.02));
  };
  const n = peaks.length || 1;
  return (
    <div
      role="slider"
      tabIndex={0}
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(progress * 100)}
      onClick={seekFromPointer}
      onKeyDown={onKey}
      style={{ position: "relative", display: "flex", alignItems: "center", gap: 2, height: 96, cursor: "pointer", padding: "0 4px" }}
    >
      {rangeStart !== undefined && rangeEnd !== undefined && (
        <div aria-hidden="true" style={{ position: "absolute", top: 0, bottom: 0, left: `${rangeStart * 100}%`, width: `${Math.max(0, rangeEnd - rangeStart) * 100}%`, background: "var(--mint-soft)", borderRadius: 8 }} />
      )}
      {peaks.map((p, i) => {
        const played = i / n < progress;
        return (
          <div
            key={i}
            style={{
              flex: 1, minWidth: 1, height: `${Math.max(4, p * 100)}%`, borderRadius: 2,
              background: played ? "var(--accent)" : "var(--border-strong)",
            }}
          />
        );
      })}
    </div>
  );
}
