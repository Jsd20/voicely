import { Save } from "lucide-react";
import { useEffect, useState } from "react";
import { Button, Card, Input, Label, SectionTitle, Select } from "../components/ui";
import { call, reloadHotkeys, type AppConfig } from "../lib/backend";

const WHISPER_MODELS = ["tiny.en", "base.en", "small.en", "tiny", "base", "small", "medium"];

export default function Settings() {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    call<{ config: AppConfig }>("get_config")
      .then((r) => setConfig(r.config))
      .catch((err) => setMessage({ ok: false, text: String(err) }));
  }, []);

  if (!config) {
    return <p className="text-sm text-ink-muted">Loading settings…</p>;
  }

  const set = (key: keyof AppConfig, value: unknown) =>
    setConfig({ ...config, [key]: value });

  const save = async () => {
    setBusy(true);
    setMessage(null);
    try {
      await call("set_config", {
        values: {
          hotkey: config.hotkey,
          note_hotkey: config.note_hotkey,
          meeting_hotkey: config.meeting_hotkey,
          whisper_model: config.whisper_model,
          ollama_model: config.ollama_model,
          embed_model: config.embed_model,
          delivery_method: config.delivery_method,
          min_words_for_llm: Number(config.min_words_for_llm),
          save_dictations: config.save_dictations,
        },
      });
      const shortcuts = await reloadHotkeys();
      setMessage({
        ok: true,
        text: `Saved. Hotkeys active: ${shortcuts.join(", ")}. A changed STT model loads on next start.`,
      });
    } catch (err) {
      setMessage({ ok: false, text: String(err) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <header>
        <h1 className="font-display text-[22px] font-semibold tracking-tight">Settings</h1>
        <p className="mt-1 text-sm text-ink-muted">
          Everything runs locally — these settings only change what runs on this machine.
        </p>
      </header>

      <Card>
        <SectionTitle>Hotkeys</SectionTitle>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div>
            <Label htmlFor="hk-dictate">Dictate (hold)</Label>
            <Input
              id="hk-dictate"
              value={config.hotkey}
              onChange={(e) => set("hotkey", e.target.value)}
            />
          </div>
          <div>
            <Label htmlFor="hk-note">Voice note (hold)</Label>
            <Input
              id="hk-note"
              value={config.note_hotkey}
              onChange={(e) => set("note_hotkey", e.target.value)}
            />
          </div>
          <div>
            <Label htmlFor="hk-meeting">Meeting (toggle)</Label>
            <Input
              id="hk-meeting"
              value={config.meeting_hotkey}
              onChange={(e) => set("meeting_hotkey", e.target.value)}
            />
          </div>
        </div>
        <p className="mt-2 text-[11px] text-ink-muted">
          Format: modifiers + key, e.g. “control + shift + space”.
        </p>
      </Card>

      <Card>
        <SectionTitle>Models</SectionTitle>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div>
            <Label htmlFor="m-whisper">Speech-to-text (Whisper)</Label>
            <Select
              id="m-whisper"
              value={config.whisper_model}
              onChange={(e) => set("whisper_model", e.target.value)}
            >
              {WHISPER_MODELS.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </Select>
          </div>
          <div>
            <Label htmlFor="m-ollama">LLM (Ollama)</Label>
            <Input
              id="m-ollama"
              value={config.ollama_model}
              onChange={(e) => set("ollama_model", e.target.value)}
            />
          </div>
          <div>
            <Label htmlFor="m-embed">Embeddings (Ollama)</Label>
            <Input
              id="m-embed"
              value={config.embed_model}
              onChange={(e) => set("embed_model", e.target.value)}
            />
          </div>
        </div>
      </Card>

      <Card>
        <SectionTitle>Behavior</SectionTitle>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <Label htmlFor="b-delivery">Text insertion</Label>
            <Select
              id="b-delivery"
              value={config.delivery_method}
              onChange={(e) => set("delivery_method", e.target.value)}
            >
              <option value="clipboard">Clipboard paste (recommended)</option>
              <option value="sendinput">Simulated keystrokes</option>
            </Select>
          </div>
          <div>
            <Label htmlFor="b-minwords">Skip LLM cleanup under (words)</Label>
            <Input
              id="b-minwords"
              type="number"
              min={0}
              max={100}
              value={config.min_words_for_llm}
              onChange={(e) => set("min_words_for_llm", e.target.valueAsNumber || 0)}
            />
          </div>
        </div>
        <label className="mt-3 flex cursor-pointer select-none items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={config.save_dictations}
            onChange={(e) => set("save_dictations", e.target.checked)}
            className="size-4 accent-(--primary)"
          />
          Keep a copy of every dictation in the knowledge base
        </label>
      </Card>

      <div className="flex items-center gap-3">
        <Button variant="primary" busy={busy} onClick={save}>
          <Save className="size-4" aria-hidden /> Save settings
        </Button>
        {message && (
          <p
            role="status"
            className={"text-xs " + (message.ok ? "text-ok" : "text-danger")}
          >
            {message.text}
          </p>
        )}
      </div>
    </div>
  );
}
