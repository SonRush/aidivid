import { useEffect, useState } from "react";

import type { Timeline } from "./api/client";
import { useI18n } from "./i18n";

type Clip = Timeline["tracks"][number]["clips"][number];
type Params = Record<string, number>;

interface Props {
  clip: Clip;
  onCommand: (op: string, args: Record<string, unknown>) => void;
}

const DEFAULTS: Record<string, Params> = {
  brightness_contrast: { brightness: 0, contrast: 1 },
  saturation: { amount: 1 },
  hsl: { band: 0, hue: 0, saturation: 0, intensity: 0 },
  color_balance: Object.fromEntries(
    ["shadows", "mids", "highs"].flatMap((z) => ["r", "g", "b"].map((c) => [`${z}_${c}`, 0])),
  ),
};

function Slider({ label, value, min, max, step, onCommit }: { label: string; value: number; min: number; max: number; step: number; onCommit: (v: number) => void }) {
  const [v, setV] = useState(value);
  useEffect(() => setV(value), [value]);
  return (
    <label>
      {label} <output>{v.toFixed(2)}</output>
      <input type="range" min={min} max={max} step={step} value={v} aria-label={label} onChange={(e) => setV(Number(e.target.value))} onPointerUp={() => onCommit(v)} onKeyUp={() => onCommit(v)} />
    </label>
  );
}

/** Corrección de color del clip: pila de efectos en orden (cada uno es un «nodo» en serie). */
export function ColorControls({ clip, onCommand }: Props) {
  const { t } = useI18n();
  const effects = clip.effects ?? [];
  const current = (type: string): Params => ({
    ...DEFAULTS[type],
    ...((effects.find((e) => e.type === type)?.params ?? {}) as Params),
  });
  const set = (type: string, params: Params) => {
    const others = effects.filter((e) => e.type !== type);
    const neutral = Object.entries(DEFAULTS[type] ?? {}).every(([k, d]) => params[k] === d);
    onCommand("set_clip_effects", { clip_id: clip.id, effects: neutral ? others : [...others, { type, params }] });
  };
  const field = (type: string, key: string, label: string, min: number, max: number, step = 0.05) => (
    <Slider key={`${clip.id}-${type}-${key}`} label={label} value={current(type)[key] ?? 0} min={min} max={max} step={step} onCommit={(v) => set(type, { ...current(type), [key]: v })} />
  );
  const hsl = current("hsl");
  const bands = ["bandAll", "bandRed", "bandYellow", "bandGreen", "bandCyan", "bandBlue", "bandMagenta"] as const;
  const dirty = ["brightness_contrast", "saturation", "hsl", "color_balance"].some((x) => effects.some((e) => e.type === x));
  return (
    <fieldset className="color-controls">
      <legend>{t("color")}</legend>
      {field("brightness_contrast", "brightness", t("brightness"), -1, 1)}
      {field("brightness_contrast", "contrast", t("contrast"), 0, 4)}
      {field("saturation", "amount", t("saturation"), 0, 3)}
      <details>
        <summary>{t("hslQualifier")}</summary>
        <label>
          {t("colorBand")}
          <select value={hsl.band} onChange={(e) => set("hsl", { ...hsl, band: Number(e.target.value) })}>
            {bands.map((b, i) => (
              <option key={b} value={i}>
                {t(b)}
              </option>
            ))}
          </select>
        </label>
        {field("hsl", "hue", t("hue"), -180, 180, 1)}
        {field("hsl", "saturation", t("saturation"), -1, 1)}
        {field("hsl", "intensity", t("intensity"), -1, 1)}
      </details>
      <details>
        <summary>{t("colorBalance")}</summary>
        {(["shadows", "mids", "highs"] as const).map((zone) => (
          <div key={zone}>
            <strong>{t(zone)}</strong>
            {(["r", "g", "b"] as const).map((ch) => field("color_balance", `${zone}_${ch}`, ch.toUpperCase(), -1, 1))}
          </div>
        ))}
      </details>
      {dirty && (
        <button
          onClick={() =>
            onCommand("set_clip_effects", {
              clip_id: clip.id,
              effects: effects.filter((e) => !(e.type in DEFAULTS)),
            })
          }
        >
          {t("resetColor")}
        </button>
      )}
    </fieldset>
  );
}
