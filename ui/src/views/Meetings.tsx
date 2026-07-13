import { FileText, Upload } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  IconTile,
  Input,
  Label,
  SectionTitle,
  Textarea,
} from "../components/ui";
import { call, type MeetingSummary, type TaskItem } from "../lib/backend";

interface UploadResult {
  note_id: string;
  title: string;
  tasks: Pick<TaskItem, "assignee" | "task" | "due_date">[];
  warning?: string | null;
}

export default function Meetings() {
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<UploadResult | null>(null);
  const [meetings, setMeetings] = useState<MeetingSummary[]>([]);
  const fileRef = useRef<HTMLInputElement>(null);

  const refresh = () =>
    call<{ meetings: MeetingSummary[] }>("list_meetings")
      .then((r) => setMeetings(r.meetings))
      .catch(() => {});

  useEffect(() => {
    refresh();
  }, []);

  const onFile = async (file: File | undefined) => {
    if (!file) return;
    setText(await file.text());
    if (!title) setTitle(file.name.replace(/\.[^.]+$/, ""));
  };

  const submit = async () => {
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const r = await call<UploadResult>("upload_transcript", {
        title: title.trim(),
        text,
      });
      setResult(r);
      setTitle("");
      setText("");
      if (fileRef.current) fileRef.current.value = "";
      refresh();
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <header>
        <h1 className="font-display text-[22px] font-semibold tracking-tight">Meetings</h1>
        <p className="mt-1 text-sm text-ink-muted">
          Upload a transcript — Voicely cleans it, extracts action items, and indexes it.
        </p>
      </header>

      <Card className="flex flex-col gap-3">
        <div>
          <Label htmlFor="meeting-title">Title</Label>
          <Input
            id="meeting-title"
            value={title}
            placeholder="Sprint planning — optional, defaults to date"
            onChange={(e) => setTitle(e.target.value)}
          />
        </div>
        <div>
          <Label htmlFor="meeting-text">Transcript</Label>
          <Textarea
            id="meeting-text"
            rows={8}
            value={text}
            placeholder="Paste the transcript here, or pick a file below…"
            onChange={(e) => setText(e.target.value)}
          />
        </div>
        <div className="flex items-center justify-between gap-3">
          <input
            ref={fileRef}
            type="file"
            accept=".txt,.md,.vtt,.srt"
            aria-label="Transcript file"
            className="text-xs text-ink-muted file:mr-2 file:cursor-pointer file:rounded-lg file:border file:border-line file:bg-surface-2 file:px-3 file:py-1.5 file:text-xs file:text-ink"
            onChange={(e) => onFile(e.target.files?.[0])}
          />
          <Button variant="primary" busy={busy} disabled={!text.trim()} onClick={submit}>
            <Upload className="size-4" aria-hidden /> Process transcript
          </Button>
        </div>
        {error && (
          <p role="alert" className="text-xs text-danger">
            {error} — is the transcript non-empty and the backend running?
          </p>
        )}
        {result && (
          <div className="rounded-lg border border-ok/30 bg-ok/10 p-3 text-sm">
            <p className="font-medium">Saved “{result.title}”</p>
            {result.tasks.length > 0 ? (
              <ul className="mt-1.5 list-inside list-disc text-xs text-ink-muted">
                {result.tasks.map((t, i) => (
                  <li key={i}>
                    {t.assignee ? `${t.assignee}: ` : ""}
                    {t.task}
                    {t.due_date ? ` (${t.due_date})` : ""}
                  </li>
                ))}
              </ul>
            ) : result.warning ? null : (
              <p className="mt-1 text-xs text-ink-muted">No action items found.</p>
            )}
          </div>
        )}
        {result?.warning && (
          <p role="alert" className="rounded-lg border border-danger/30 bg-danger/10 p-3 text-xs text-danger">
            Couldn’t extract action items — {result.warning} The transcript was still
            saved; try again, or raise the Ollama timeout in Settings.
          </p>
        )}
      </Card>

      <section>
        <SectionTitle>Past meetings</SectionTitle>
        {meetings.length === 0 ? (
          <EmptyState
            title="No meetings yet"
            hint="Record with the meeting hotkey or upload a transcript."
          />
        ) : (
          <ul className="flex flex-col gap-2">
            {meetings.map((m) => (
              <li key={m.id}>
                <Card className="group flex items-center gap-3 p-3 transition-colors duration-150 hover:border-primary/40">
                  <IconTile icon={FileText} tone="accent" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">{m.title}</p>
                    <time className="font-mono text-[11px] text-ink-muted">
                      {m.date.replace("T", " ").slice(0, 16)}
                    </time>
                  </div>
                  {m.participants.length > 0 && (
                    <Badge>{m.participants.join(", ")}</Badge>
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
