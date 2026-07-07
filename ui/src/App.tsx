import { clsx } from "clsx";
import {
  AudioLines,
  BookOpenText,
  CircleCheck,
  ListChecks,
  Loader2,
  Mic,
  Settings as SettingsIcon,
  TriangleAlert,
  Upload,
} from "lucide-react";
import { useEffect, useState } from "react";
import { call, onStatus, type Status } from "./lib/backend";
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

function StatusPill({ status }: { status: Status }) {
  const styles: Record<Status["state"], { icon: typeof Mic; cls: string; label: string }> = {
    starting: { icon: Loader2, cls: "text-ink-muted", label: "Loading model…" },
    idle: { icon: CircleCheck, cls: "text-ok", label: "Ready" },
    recording: { icon: Mic, cls: "text-rec animate-rec", label: "Recording" },
    transcribing: { icon: AudioLines, cls: "text-primary", label: "Transcribing" },
    error: { icon: TriangleAlert, cls: "text-danger", label: "Error" },
  };
  const s = styles[status.state];
  const Icon = s.icon;
  return (
    <div
      className="flex items-center gap-2 rounded-lg border border-line bg-surface-2 px-3 py-2"
      role="status"
      aria-live="polite"
    >
      <Icon
        className={clsx("size-4 shrink-0", s.cls, status.state === "starting" && "animate-spin")}
        aria-hidden
      />
      <div className="min-w-0">
        <p className="text-xs font-medium leading-tight">{s.label}</p>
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

  useEffect(() => {
    let unlisten: (() => void) | undefined;
    let cancelled = false;
    onStatus(setStatus).then((fn) => {
      if (cancelled) fn();
      else unlisten = fn;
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
      unlisten?.();
    };
  }, []);

  const View = {
    dictation: <Dictation status={status} ready={ready} />,
    meetings: <Meetings />,
    todos: <Todos />,
    explorer: <Explorer />,
    settings: <Settings />,
  }[view];

  return (
    <div className="flex h-full">
      <aside className="flex w-52 shrink-0 flex-col border-r border-line bg-surface p-3">
        <div className="mb-4 flex items-center gap-2 px-1.5 pt-1">
          <div className="flex size-7 items-center justify-center rounded-lg bg-primary text-on-primary">
            <AudioLines className="size-4" aria-hidden />
          </div>
          <span className="text-[15px] font-semibold tracking-tight">Voicely</span>
        </div>
        <nav className="flex flex-col gap-0.5" aria-label="Main">
          {NAV.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              onClick={() => setView(id)}
              aria-current={view === id ? "page" : undefined}
              className={clsx(
                "flex h-9 cursor-pointer items-center gap-2.5 rounded-lg px-2.5 text-sm transition-colors duration-150",
                view === id
                  ? "bg-primary/12 font-medium text-primary-strong"
                  : "text-ink-muted hover:bg-surface-2 hover:text-ink",
              )}
            >
              <Icon className="size-4 shrink-0" aria-hidden />
              {label}
            </button>
          ))}
        </nav>
        <div className="mt-auto">
          <StatusPill status={status} />
        </div>
      </aside>
      <main className="min-w-0 flex-1 overflow-y-auto">
        <div className="mx-auto max-w-3xl p-6">{View}</div>
      </main>
    </div>
  );
}
