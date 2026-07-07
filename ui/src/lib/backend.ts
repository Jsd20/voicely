/** Bridge to the Python sidecar via the Tauri shell. */
import { invoke } from "@tauri-apps/api/core";
import { listen, type UnlistenFn } from "@tauri-apps/api/event";

export interface SearchHit {
  note_id: string;
  title: string;
  score: number;
  snippet: string;
}

export interface NoteSummary {
  id: string;
  title: string;
  date: string;
  tags: string[];
  preview: string;
}

export interface NoteDetail {
  id: string;
  title: string;
  date: string;
  tags: string[];
  participants: string[];
  content: string;
}

export interface TaskItem {
  id: number;
  meeting_id: string;
  meeting_title: string;
  assignee: string | null;
  task: string;
  due_date: string | null;
  done: boolean;
}

export interface MeetingSummary {
  id: string;
  title: string;
  date: string;
  participants: string[];
}

export interface AskResult {
  answer: string;
  sources: { note_id: string; title: string }[];
}

export interface AppConfig {
  whisper_model: string;
  whisper_device: string;
  hotkey: string;
  note_hotkey: string;
  meeting_hotkey: string;
  delivery_method: string;
  ollama_model: string;
  embed_model: string;
  min_words_for_llm: number;
  save_dictations: boolean;
  [key: string]: unknown;
}

export type StatusState = "starting" | "idle" | "recording" | "transcribing" | "error";

export interface Status {
  state: StatusState;
  detail: string;
}

/** Send one sidecar command and await its result. */
export function call<T>(cmd: string, args: Record<string, unknown> = {}): Promise<T> {
  return invoke<T>("sidecar_request", { cmd, args });
}

export function reloadHotkeys(): Promise<string[]> {
  return invoke<string[]>("reload_hotkeys");
}

/** Subscribe to unsolicited sidecar events (status changes). */
export function onStatus(handler: (status: Status) => void): Promise<UnlistenFn> {
  return listen<{ event: string; state?: StatusState; detail?: string }>(
    "sidecar-event",
    ({ payload }) => {
      if (payload.event === "status" && payload.state) {
        handler({ state: payload.state, detail: payload.detail ?? "" });
      }
    },
  );
}

/** Subscribe to live mic RMS levels (~31/sec while recording). */
export function onLevel(handler: (rms: number) => void): Promise<UnlistenFn> {
  return listen<{ event: string; rms?: number }>("sidecar-event", ({ payload }) => {
    if (payload.event === "level" && typeof payload.rms === "number") {
      handler(payload.rms);
    }
  });
}
