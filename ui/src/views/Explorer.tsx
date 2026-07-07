import { MessageCircleQuestion, Search, Trash2, X } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Badge, Button, Card, EmptyState, Input } from "../components/ui";
import {
  call,
  type AskResult,
  type NoteDetail,
  type SearchHit,
} from "../lib/backend";

type Mode = "search" | "ask";

export default function Explorer() {
  const [mode, setMode] = useState<Mode>("search");
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [hits, setHits] = useState<SearchHit[] | null>(null);
  const [answer, setAnswer] = useState<AskResult | null>(null);
  const [detail, setDetail] = useState<NoteDetail | null>(null);

  const run = async (e?: FormEvent) => {
    e?.preventDefault();
    if (!query.trim()) return;
    setBusy(true);
    setError("");
    setDetail(null);
    try {
      if (mode === "search") {
        const r = await call<{ results: SearchHit[] }>("search", {
          query,
          top_k: 8,
        });
        setHits(r.results);
        setAnswer(null);
      } else {
        const r = await call<AskResult>("ask", { question: query });
        setAnswer(r);
        setHits(null);
      }
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  };

  const open = (noteId: string) =>
    call<NoteDetail>("get_note", { id: noteId })
      .then(setDetail)
      .catch((err) => setError(String(err)));

  const remove = async (noteId: string) => {
    if (!window.confirm("Delete this note permanently?")) return;
    await call("delete_note", { id: noteId }).catch(() => {});
    setDetail(null);
    setHits((h) => h?.filter((x) => x.note_id !== noteId) ?? null);
  };

  return (
    <div className="flex flex-col gap-5">
      <header>
        <h1 className="font-display text-[22px] font-semibold tracking-tight">Knowledge Base</h1>
        <p className="mt-1 text-sm text-ink-muted">
          Hybrid search over everything you've captured, or ask the local model a question.
        </p>
      </header>

      <div className="flex gap-1 rounded-lg border border-line bg-surface p-1 self-start" role="tablist">
        {(["search", "ask"] as Mode[]).map((m) => (
          <button
            key={m}
            role="tab"
            aria-selected={mode === m}
            onClick={() => setMode(m)}
            className={
              "flex cursor-pointer items-center gap-1.5 rounded-md px-3 py-1.5 text-sm transition-colors duration-150 " +
              (mode === m
                ? "bg-primary/12 font-medium text-primary-strong"
                : "text-ink-muted hover:text-ink")
            }
          >
            {m === "search" ? (
              <Search className="size-3.5" aria-hidden />
            ) : (
              <MessageCircleQuestion className="size-3.5" aria-hidden />
            )}
            {m === "search" ? "Search" : "Ask"}
          </button>
        ))}
      </div>

      <form onSubmit={run} className="flex gap-2">
        <Input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={
            mode === "search"
              ? "kubernetes rollout, pricing page, …"
              : "What did we decide about the beta launch?"
          }
          aria-label={mode === "search" ? "Search query" : "Question"}
        />
        <Button type="submit" variant="primary" busy={busy} disabled={!query.trim()}>
          {mode === "search" ? "Search" : "Ask"}
        </Button>
      </form>

      {error && (
        <p role="alert" className="text-xs text-danger">
          {error}
        </p>
      )}

      {detail ? (
        <Card>
          <div className="mb-2 flex items-start justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold">{detail.title}</h2>
              <time className="font-mono text-[11px] text-ink-muted">
                {detail.date.replace("T", " ").slice(0, 16)}
              </time>
            </div>
            <div className="flex gap-1">
              <Button
                variant="danger"
                className="h-8 px-2"
                aria-label="Delete note"
                onClick={() => remove(detail.id)}
              >
                <Trash2 className="size-4" aria-hidden />
              </Button>
              <Button
                variant="ghost"
                className="h-8 px-2"
                aria-label="Close note"
                onClick={() => setDetail(null)}
              >
                <X className="size-4" aria-hidden />
              </Button>
            </div>
          </div>
          {detail.tags.length > 0 && (
            <div className="mb-3 flex gap-1.5">
              {detail.tags.map((t) => (
                <Badge key={t}>{t}</Badge>
              ))}
            </div>
          )}
          <p className="whitespace-pre-wrap text-sm leading-relaxed">{detail.content}</p>
        </Card>
      ) : answer ? (
        <Card>
          <p className="whitespace-pre-wrap text-sm leading-relaxed">{answer.answer}</p>
          {answer.sources.length > 0 && (
            <div className="mt-3 border-t border-line pt-3">
              <p className="mb-1.5 text-[11px] font-medium uppercase tracking-wide text-ink-muted">
                Sources
              </p>
              <div className="flex flex-wrap gap-1.5">
                {answer.sources.map((s) => (
                  <button
                    key={s.note_id}
                    onClick={() => open(s.note_id)}
                    className="cursor-pointer"
                  >
                    <Badge tone="primary">{s.title}</Badge>
                  </button>
                ))}
              </div>
            </div>
          )}
        </Card>
      ) : hits ? (
        hits.length === 0 ? (
          <EmptyState title="No matches" hint="Try different words — search is hybrid (meaning + exact terms)." />
        ) : (
          <ul className="flex flex-col gap-2">
            {hits.map((h) => (
              <li key={h.note_id}>
                <button className="w-full cursor-pointer text-left" onClick={() => open(h.note_id)}>
                  <Card className="p-3 transition-colors duration-150 hover:border-primary/50">
                    <div className="flex items-baseline justify-between gap-3">
                      <p className="truncate text-sm font-medium">{h.title}</p>
                      <span className="shrink-0 text-[11px] tabular-nums text-ink-muted">
                        {h.score.toFixed(2)}
                      </span>
                    </div>
                    <p className="mt-1 line-clamp-2 text-xs text-ink-muted">{h.snippet}</p>
                  </Card>
                </button>
              </li>
            ))}
          </ul>
        )
      ) : (
        <EmptyState
          title={mode === "search" ? "Search your second brain" : "Ask your second brain"}
          hint="Results stay on this machine — retrieval and answers are fully local."
        />
      )}
    </div>
  );
}
