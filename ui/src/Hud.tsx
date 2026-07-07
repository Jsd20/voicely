/** Recording overlay HUD: transparent, always-on-top, click-through window
 * shown by the Rust shell while dictating. Animates on live RMS levels from
 * the sidecar (a scalar per ~32 ms — never raw audio).
 *
 * listening (ring glows, bars pulse) -> processing (ring sweeps) ->
 * done (sage flash; the shell hides the window ~1.1s later). */
import { useEffect, useRef, useState } from "react";
import { Ring, type RingPhase } from "./components/Ring";
import { onLevel, onStatus } from "./lib/backend";

const BAR_COUNT = 17;

const LABEL: Record<RingPhase, string> = {
  idle: "STANDBY",
  listening: "LISTENING",
  processing: "PROCESSING",
  done: "DONE",
  error: "ERROR",
};

const LABEL_COLOR: Record<RingPhase, string> = {
  idle: "text-ink-muted",
  listening: "text-primary-strong",
  processing: "text-primary-strong",
  done: "text-ok",
  error: "text-danger",
};

/** Map raw RMS (speech is typically 0.02-0.3) onto 0..1 for the visuals. */
function normalize(rms: number): number {
  return Math.min(1, rms * 9);
}

export default function Hud() {
  const [phase, setPhase] = useState<RingPhase>("listening");
  const [level, setLevel] = useState(0);
  const [bars, setBars] = useState<number[]>(() => Array(BAR_COUNT).fill(0));
  const smoothed = useRef(0);

  useEffect(() => {
    const unlisteners: Promise<() => void>[] = [
      onStatus(({ state }) => {
        if (state === "recording") {
          smoothed.current = 0;
          setBars(Array(BAR_COUNT).fill(0));
          setLevel(0);
          setPhase("listening");
        } else if (state === "transcribing") {
          setPhase("processing");
        } else if (state === "error") {
          setPhase("error");
        } else if (state === "idle") {
          setPhase("done");
        }
      }),
      onLevel((rms) => {
        // Fast attack, slow decay — bars feel alive without jittering.
        const next = normalize(rms);
        smoothed.current = Math.max(next, smoothed.current * 0.82);
        setLevel(smoothed.current);
        setBars((prev) => [...prev.slice(1), next]);
      }),
    ];
    return () => {
      unlisteners.forEach((p) => p.then((fn) => fn()));
    };
  }, []);

  const live = phase === "listening";

  return (
    <div className="flex h-full items-center justify-center">
      <div className="flex h-[72px] w-[356px] items-center gap-3.5 rounded-2xl border border-line bg-surface/95 px-4 shadow-[0_8px_24px_rgba(0,0,0,0.45)]">
        <Ring phase={phase} level={level} size={44} strokeWidth={3} />
        <div className="flex h-9 flex-1 items-center gap-[3px]" aria-hidden>
          {bars.map((b, i) => (
            <span
              key={i}
              className="flex-1 rounded-full"
              style={{
                height: `${Math.round(4 + (live ? b : 0) * 30)}px`,
                background: "var(--rec)",
                opacity: live ? 0.35 + b * 0.65 : 0.18,
                transition: "height 50ms linear, opacity 50ms linear",
              }}
            />
          ))}
        </div>
        <span
          className={`w-[92px] shrink-0 text-right font-mono text-[10px] font-medium tracking-[0.14em] ${LABEL_COLOR[phase]}`}
          role="status"
        >
          {LABEL[phase]}
        </span>
      </div>
    </div>
  );
}
