import { clsx } from "clsx";
import {
  AudioLines,
  BookOpenText,
  ListChecks,
  Mic,
  Settings as SettingsIcon,
  Upload,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Ring, type RingPhase } from "./components/Ring";
import TitleBar from "./components/TitleBar";
import { call, onLevel, onStatus, type Status } from "./lib/backend";
import Dictation from "./views/Dictation";
import Explorer from "./views/Explorer";
import Meetings from "./views/Meetings";
import Settings from "./views/Settings";
import Todos from "./views/Todos";

type ViewId = "dictation" | "meetings" | "todos" | "explorer" | "settings";

const NAV: { id: ViewId; label: string; icon: typeof Mic }[] = [
  { id: "dictation", label: "Dictation", icon: Mic },
  { id: "meetings", label: "Meetings", icon: Upload },
  { id: "todos", label: "To-dos", icon: ListChecks },
  { id: "explorer", label: "Knowledge Base", icon: BookOpenText },
  { id: "settings", label: "Settings", icon: SettingsIcon },
];

/** Mini version of the HUD's signature ring, living in the status bar. */
function StatusPill({ status, level }: { status: Status; level: number }) {
  const styles: Record<Status["state"], { phase: RingPhase; cls: string; label: string }> = {
    starting: { phase: "processing", cls: "text-ink-muted", label: "LOADING" },
    idle: { phase: "idle", cls: "text-ok", label: "READY" },
    recording: { phase: "listening", cls: "text-primary-strong", label: "LISTENING" },
    transcribing: { phase: "processing", cls: "text-primary-strong", label: "PROCESSING" },
    error: { phase: "error", cls: "text-danger", label: "ERROR" },
  };
  const s = styles[status.state];
  return (
    <div
      className="flex items-center gap-2.5 rounded-lg border border-line bg-surface-2 px-3 py-2"
      role="status"
      aria-live="polite"
    >
      <Ring phase={s.phase} level={level} size={18} strokeWidth={2} />
      <div className="min-w-0">
        <p className={clsx("font-mono text-[10px] font-medium leading-tight tracking-[0.12em]", s.cls)}>
          {s.label}
        </p>
        {status.detail && (
          <p className="truncate text-[11px] leading-tight text-ink-muted" title={status.detail}>
            {status.detail}
          </p>
        )}
      </div>
    </div>
  );
}

export default function App() {
  const [view, setView] = useState<ViewId>("dictation");
  const [status, setStatus] = useState<Status>({ state: "starting", detail: "" });
  const [ready, setReady] = useState(false);
  const [level, setLevel] = useState(0);
  const smoothed = useRef(0);

  useEffect(() => {
    const unlisteners: (() => void)[] = [];
    let cancelled = false;
    onStatus(setStatus).then((fn) => {
      if (cancelled) fn();
      else unlisteners.push(fn);
    });
    onLevel((rms) => {
      smoothed.current = Math.max(Math.min(1, rms * 9), smoothed.current * 0.82);
      setLevel(smoothed.current);
    }).then((fn) => {
      if (cancelled) fn();
      else unlisteners.push(fn);
    });
    // Load the STT model + refresh the index once at startup.
    call<{ reindexed: number }>("startup")
      .then(() => {
        setReady(true);
        setStatus((s) => (s.state === "starting" ? { state: "idle", detail: "ready" } : s));
      })
      .catch((err) => setStatus({ state: "error", detail: String(err) }));
    return () => {
      cancelled = true;
      unlisteners.forEach((fn) => fn());
    };
  }, []);

  const View = {
    dictation: <Dictation status={status} ready={ready} level={level} />,
    meetings: <Meetings />,
    todos: <Todos />,
    explorer: <Explorer />,
    settings: <Settings />,
  }[view];

  return (
    <div className="flex h-full flex-col">
      <TitleBar />
      <div className="flex min-h-0 flex-1">
        <aside className="flex w-52 shrink-0 flex-col border-r border-line bg-surface p-3">
          <div className="mb-4 flex items-center gap-2 px-1.5 pt-1">
            <div className="flex size-7 items-center justify-center rounded-lg bg-primary text-on-primary shadow-pop">
              <AudioLines className="size-4" aria-hidden />
            </div>
            <span className="font-display text-[16px] font-semibold tracking-tight">Voicely</span>
          </div>
          <nav className="flex flex-col gap-0.5" aria-label="Main">
            {NAV.map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                onClick={() => setView(id)}
                aria-current={view === id ? "page" : undefined}
                className={clsx(
                  "flex h-9 cursor-pointer items-center gap-2.5 rounded-lg border px-2.5 text-sm transition-colors duration-150",
                  view === id
                    ? "border-primary/25 bg-primary/15 font-semibold text-primary-strong"
                    : "border-transparent text-ink-muted hover:bg-surface-2 hover:text-ink",
                )}
              >
                <Icon className="size-4 shrink-0" aria-hidden />
                {label}
              </button>
            ))}
          </nav>
          <div className="mt-auto">
            <StatusPill status={status} level={level} />
          </div>
        </aside>
        <main className="min-w-0 flex-1 overflow-y-auto">
          <div className="mx-auto max-w-3xl p-6">{View}</div>
        </main>
      </div>
    </div>
  );
}
