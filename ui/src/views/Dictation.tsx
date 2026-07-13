import { FileText, Mic, NotebookPen, Radio, Square } from "lucide-react";
import { useEffect, useState } from "react";
import { clsx } from "clsx";
import { Ring } from "../components/Ring";
import { Badge, Button, Card, EmptyState, IconTile, SectionTitle } from "../components/ui";
import {
  call,
  type AppConfig,
  type NoteSummary,
  type Status,
} from "../lib/backend";

function Kbd({ children }: { children: string }) {
  return (
    <kbd className="rounded-md border border-line bg-surface-2 px-2 py-1 font-mono text-[11px] font-medium text-primary-strong">
      {children}
    </kbd>
  );
}

function HotkeyStat({ label, hotkey }: { label: string; hotkey: string }) {
  return (
    <div className="flex flex-col items-center gap-2">
      <span className="text-[11px] font-medium uppercase tracking-widest text-ink-muted">
        {label}
      </span>
      <Kbd>{hotkey}</Kbd>
    </div>
  );
}

/** Icon + tint for a note's primary tag, so captures read as a type at a glance. */
function noteIcon(tags: string[]): { icon: typeof Mic; tone: "primary" | "accent" | "neutral" } {
  if (tags.includes("meeting")) return { icon: FileText, tone: "accent" };
  if (tags.includes("note")) return { icon: NotebookPen, tone: "neutral" };
  return { icon: Mic, tone: "primary" };
}

function prettyHotkey(hotkey: string | undefined): string {
  if (!hotkey) return "—";
  return hotkey
    .split("+")
    .map((p) => p.trim().replace(/^./, (c) => c.toUpperCase()))
    .join(" + ");
}

export default function Dictation({
  status,
  ready,
  level = 0,
}: {
  status: Status;
  ready: boolean;
  level?: number;
}) {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [notes, setNotes] = useState<NoteSummary[]>([]);
  const [meetingOn, setMeetingOn] = useState(false);

  const refresh = () => {
    call<{ notes: NoteSummary[] }>("list_notes", { limit: 8 })
      .then((r) => setNotes(r.notes))
      .catch(() => {});
  };

  useEffect(() => {
    call<{ config: AppConfig }>("get_config")
      .then((r) => setConfig(r.config))
      .catch(() => {});
  }, []);

  // A finished dictation/note lands as a new note when we return to idle.
  useEffect(() => {
    if (status.state === "idle") refresh();
  }, [status.state]);

  const hold = (start: string, stop: string) => ({
    onPointerDown: () => void call(start).catch(() => {}),
    onPointerUp: () => void call(stop).catch(() => {}),
    onPointerLeave: () => void call(stop).catch(() => {}),
  });

  const toggleMeeting = () =>
    call<{ recording: boolean }>("meeting_toggle")
      .then((r) => setMeetingOn(r.recording))
      .catch(() => {});

  const recording = status.state === "recording";

  return (
    <div className="flex flex-col gap-6">
      <header>
        <h1 className="font-display text-[22px] font-semibold tracking-tight">Dictation</h1>
        <p className="mt-1 text-sm text-ink-muted">
          Hold the hotkey anywhere, speak, release — cleaned text is typed at your cursor.
        </p>
      </header>

      <Card elevated className="flex flex-col items-center gap-8 py-10">
        <div
          className={clsx(
            "relative flex size-28 items-center justify-center rounded-full transition-shadow duration-300",
            recording ? "mic-dial-live" : "mic-dial",
          )}
          aria-hidden
        >
          <div className="absolute inset-0">
            <Ring
              phase={
                recording
                  ? "listening"
                  : status.state === "transcribing"
                    ? "processing"
                    : "idle"
              }
              level={level}
              size={112}
              strokeWidth={3}
            />
          </div>
          <Mic className={clsx("size-9", recording ? "text-rec" : "text-ink-muted")} />
        </div>

        <div className="grid w-full max-w-md grid-cols-3 gap-4">
          <HotkeyStat label="Dictate" hotkey={prettyHotkey(config?.hotkey)} />
          <HotkeyStat label="Voice note" hotkey={prettyHotkey(config?.note_hotkey)} />
          <HotkeyStat label="Meeting" hotkey={prettyHotkey(config?.meeting_hotkey)} />
        </div>

        <div className="flex flex-wrap items-center justify-center gap-3">
          <Button
            variant="primary"
            pill
            className="h-11 px-6"
            disabled={!ready}
            {...hold("dictate_start", "dictate_stop")}
          >
            <Mic className="size-4" aria-hidden /> Hold to dictate
          </Button>
          <Button pill className="h-11 px-6" disabled={!ready} {...hold("note_start", "note_stop")}>
            <NotebookPen className="size-4" aria-hidden /> Hold for voice note
          </Button>
          <Button
            variant={meetingOn ? "danger" : "secondary"}
            pill
            className="h-11 px-6"
            disabled={!ready}
            onClick={toggleMeeting}
          >
            {meetingOn ? (
              <>
                <Square className="size-4" aria-hidden /> Stop meeting
              </>
            ) : (
              <>
                <Radio className="size-4" aria-hidden /> Record meeting
              </>
            )}
          </Button>
        </div>
      </Card>

      <section>
        <SectionTitle>Recent captures</SectionTitle>
        {notes.length === 0 ? (
          <EmptyState
            title="Nothing captured yet"
            hint="Dictations and voice notes will appear here."
          />
        ) : (
          <ul className="flex flex-col gap-2">
            {notes.map((n) => {
              const { icon, tone } = noteIcon(n.tags);
              const [date, time] = n.date.replace("T", " ").slice(0, 16).split(" ");
              return (
                <li key={n.id}>
                  <Card className="group flex items-start gap-3 p-3 transition-colors duration-150 hover:border-primary/40">
                    <IconTile icon={icon} tone={tone} />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-baseline justify-between gap-3">
                        <p className="truncate text-sm font-medium">{n.title}</p>
                        <div className="shrink-0 text-right">
                          <time className="block font-mono text-[11px] text-ink-muted">{date}</time>
                          <span className="block font-mono text-[11px] text-primary-strong/70">{time}</span>
                        </div>
                      </div>
                      <p className="mt-1 line-clamp-2 text-xs text-ink-muted">{n.preview}</p>
                      {n.tags.length > 0 && (
                        <div className="mt-2 flex gap-1.5">
                          {n.tags.map((t) => (
                            <Badge key={t} tone={t === "meeting" ? "accent" : "neutral"}>
                              {t}
                            </Badge>
                          ))}
                        </div>
                      )}
                    </div>
                  </Card>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}
