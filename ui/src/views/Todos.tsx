import { clsx } from "clsx";
import { CalendarClock } from "lucide-react";
import { useEffect, useState } from "react";
import { Badge, Card, EmptyState } from "../components/ui";
import { call, type TaskItem } from "../lib/backend";

export default function Todos() {
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [showDone, setShowDone] = useState(false);

  const refresh = (includeDone: boolean) =>
    call<{ tasks: TaskItem[] }>("list_tasks", { include_done: includeDone })
      .then((r) => setTasks(r.tasks))
      .catch(() => {});

  useEffect(() => {
    refresh(showDone);
  }, [showDone]);

  const toggle = async (task: TaskItem) => {
    // Optimistic flip; reload settles the ordering/filtering.
    setTasks((ts) =>
      ts.map((t) => (t.id === task.id ? { ...t, done: !t.done } : t)),
    );
    try {
      await call("set_task_done", { id: task.id, done: !task.done });
    } finally {
      refresh(showDone);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <header className="flex items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-[22px] font-semibold tracking-tight">To-dos</h1>
          <p className="mt-1 text-sm text-ink-muted">
            Action items extracted from your meetings.
          </p>
        </div>
        <label className="flex cursor-pointer select-none items-center gap-2 text-xs text-ink-muted">
          <input
            type="checkbox"
            checked={showDone}
            onChange={(e) => setShowDone(e.target.checked)}
            className="size-4 accent-(--primary)"
          />
          Show completed
        </label>
      </header>

      {tasks.length === 0 ? (
        <EmptyState
          title="No open action items"
          hint="Tasks show up after a meeting is recorded or a transcript is uploaded."
        />
      ) : (
        <ul className="flex flex-col gap-2">
          {tasks.map((t) => (
            <li key={t.id}>
              <Card className="flex items-center gap-3 p-3">
                <input
                  type="checkbox"
                  checked={t.done}
                  onChange={() => toggle(t)}
                  aria-label={`Mark "${t.task}" ${t.done ? "not done" : "done"}`}
                  className="size-4 shrink-0 cursor-pointer accent-(--primary)"
                />
                <div className="min-w-0 flex-1">
                  <p
                    className={clsx(
                      "text-sm",
                      t.done && "text-ink-muted line-through",
                    )}
                  >
                    {t.task}
                  </p>
                  <p className="mt-0.5 truncate text-[11px] text-ink-muted">
                    {t.meeting_title}
                  </p>
                </div>
                {t.assignee && <Badge tone="primary">{t.assignee}</Badge>}
                {t.due_date && (
                  <Badge tone="accent">
                    <CalendarClock className="mr-1 size-3" aria-hidden />
                    {t.due_date}
                  </Badge>
                )}
              </Card>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
