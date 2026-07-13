/** Custom window chrome: the native title bar is disabled (see
 * tauri.conf.json's `main` window, decorations: false) so the app reads as
 * one instrument panel instead of a white OS banner over a dark app. The
 * empty bar area is a Tauri drag region; the three controls are real
 * buttons and must sit outside it. */
import { AudioLines, Minus, Square, X } from "lucide-react";
import { getCurrentWindow } from "@tauri-apps/api/window";

const appWindow = getCurrentWindow();

export default function TitleBar() {
  return (
    <div
      data-tauri-drag-region
      className="flex h-9 shrink-0 items-center justify-between border-b border-line bg-surface pl-3 select-none"
    >
      <div data-tauri-drag-region className="flex items-center gap-2">
        <AudioLines className="size-3.5 text-primary" aria-hidden />
        <span className="font-display text-[12px] font-semibold tracking-tight text-ink-muted">
          Voicely
        </span>
      </div>
      <div className="flex h-full items-stretch">
        <button
          type="button"
          aria-label="Minimize"
          onClick={() => appWindow.minimize()}
          className="inline-flex w-11 cursor-pointer items-center justify-center text-ink-muted transition-colors duration-150 hover:bg-surface-2 hover:text-ink"
        >
          <Minus className="size-3.5" aria-hidden />
        </button>
        <button
          type="button"
          aria-label="Maximize"
          onClick={() => appWindow.toggleMaximize()}
          className="inline-flex w-11 cursor-pointer items-center justify-center text-ink-muted transition-colors duration-150 hover:bg-surface-2 hover:text-ink"
        >
          <Square className="size-3" aria-hidden />
        </button>
        <button
          type="button"
          aria-label="Close"
          onClick={() => appWindow.close()}
          className="inline-flex w-11 cursor-pointer items-center justify-center text-ink-muted transition-colors duration-150 hover:bg-danger/20 hover:text-danger"
        >
          <X className="size-3.5" aria-hidden />
        </button>
      </div>
    </div>
  );
}
