import { Mic, NotebookPen, Radio, Square } from "lucide-react";
import { useEffect, useState } from "react";
import { Ring } from "../components/Ring";
import { Badge, Button, Card, EmptyState, SectionTitle } from "../components/ui";
import {
  call,
  type AppConfig,
  type NoteSummary,
  type Status,
} from "../lib/backend";

function Kbd({ children }: { children: string }) {
  return (
    <kbd className="rounded-md border border-line bg-surface-2 px-1.5 py-0.5 font-mono text-[11px] text-ink-muted">
      {children}
    </kbd>
  );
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

      <Card className="flex flex-col items-center gap-4 py-8">
        <div className="relative flex size-20 items-center justify-center" aria-hidden>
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
              size={80}
              strokeWidth={3}
            />
          </div>
          <Mic className={recording ? "size-7 text-rec" : "size-7 text-ink-muted"} />
        </div>
        <div className="flex flex-wrap items-center justify-center gap-x-6 gap-y-2 text-sm text-ink-muted">
          <span>
            Dictate <Kbd>{prettyHotkey(config?.hotkey)}</Kbd>
          </span>
          <span>
            Voice note <Kbd>{prettyHotkey(config?.note_hotkey)}</Kbd>
          </span>
          <span>
            Meeting <Kbd>{prettyHotkey(config?.meeting_hotkey)}</Kbd>
          </span>
        </div>
        <div className="flex flex-wrap justify-center gap-2">
          <Button variant="primary" disabled={!ready} {...hold("dictate_start", "dictate_stop")}>
            <Mic className="size-4" aria-hidden /> Hold to dictate
          </Button>
          <Button disabled={!ready} {...hold("note_start", "note_stop")}>
            <NotebookPen className="size-4" aria-hidden /> Hold for voice note
          </Button>
          <Button
            variant={meetingOn ? "danger" : "secondary"}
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
            {notes.map((n) => (
              <li key={n.id}>
                <Card className="p-3">
                  <div className="flex items-baseline justify-between gap-3">
                    <p className="truncate text-sm font-medium">{n.title}</p>
                    <time className="shrink-0 font-mono text-[11px] text-ink-muted">
                      {n.date.replace("T", " ").slice(0, 16)}
                    </time>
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
                </Card>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
