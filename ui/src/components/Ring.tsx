/** The signature instrument ring: dormant track when idle, brass glow that
 * follows the live mic level while listening, a sweeping arc while
 * processing, sage on done. Used large in the HUD overlay and mini in the
 * main window's status bar. */

export type RingPhase = "idle" | "listening" | "processing" | "done" | "error";

export function Ring({
  phase,
  level = 0,
  size = 48,
  strokeWidth = 3,
}: {
  phase: RingPhase;
  level?: number;
  size?: number;
  strokeWidth?: number;
}) {
  const r = (size - strokeWidth * 2) / 2;
  const c = size / 2;
  const circumference = 2 * Math.PI * r;
  const glow = Math.min(1, level);

  return (
    <svg
      width={size}
      height={size}
      viewBox={`0 0 ${size} ${size}`}
      aria-hidden
      className="shrink-0"
    >
      <circle
        cx={c}
        cy={c}
        r={r}
        fill="none"
        stroke="var(--border)"
        strokeWidth={strokeWidth}
      />
      {phase === "listening" && (
        <circle
          cx={c}
          cy={c}
          r={r}
          fill="none"
          stroke="var(--rec)"
          strokeWidth={strokeWidth}
          opacity={0.3 + glow * 0.7}
          style={{
            filter: `drop-shadow(0 0 ${2 + glow * 6}px var(--rec))`,
            transition: "opacity 60ms linear",
          }}
        />
      )}
      {phase === "processing" && (
        <circle
          cx={c}
          cy={c}
          r={r}
          fill="none"
          stroke="var(--primary)"
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeDasharray={`${circumference * 0.25} ${circumference * 0.75}`}
          className="animate-ring-sweep"
        />
      )}
      {(phase === "done" || phase === "error") && (
        <circle
          cx={c}
          cy={c}
          r={r}
          fill="none"
          stroke={phase === "done" ? "var(--ok)" : "var(--danger)"}
          strokeWidth={strokeWidth}
          style={{ filter: `drop-shadow(0 0 4px ${phase === "done" ? "var(--ok)" : "var(--danger)"})` }}
        />
      )}
      <circle
        cx={c}
        cy={c}
        r={strokeWidth}
        fill={
          phase === "idle"
            ? "var(--text-muted)"
            : phase === "done"
              ? "var(--ok)"
              : phase === "error"
                ? "var(--danger)"
                : "var(--rec)"
        }
        opacity={phase === "listening" ? 0.5 + glow * 0.5 : 0.9}
      />
    </svg>
  );
}
