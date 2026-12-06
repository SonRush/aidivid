import { useEffect, useState } from "react";

import type { Media, Timeline } from "./api/client";
import { useI18n } from "./i18n";
import { ColorControls } from "./ColorControls";
import { newId } from "./ids";
import { timecode } from "./time";

interface Props {
  timeline: Timeline | null;
  media: Media[];
  clipId: string | null;
  fps: number;
  onCommand: (op: string, args: Record<string, unknown>) => void;
  onDeselect: () => void;
}

const SPEEDS = [0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4];

/** Campo numérico que confirma el valor al salir o con Enter. */
function NumberField({ label, value, min, max, step = 1, onCommit }: { label: string; value: number; min: number; max: number; step?: number; onCommit: (v: number) => void }) {
  const [text, setText] = useState(String(value));
  useEffect(() => setText(String(value)), [value]);
  const commit = () => {
    const n = Number(text);
    if (Number.isFinite(n) && n !== value) onCommit(Math.max(min, Math.min(max, n)));
    else setText(String(value));
  };
  return (
    <label>
      {label}
      <input
        type="number"
        min={min}
        max={max}
        step={step}
        value={text}
        onChange={(e) => setText(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => e.key === "Enter" && commit()}
      />
    </label>
  );
}

/** Propiedades del clip seleccionado (solo lo que ya soportan los comandos del núcleo). */
export function Inspector({ timeline, media, clipId, fps, onCommand, onDeselect }: Props) {
  const { t } = useI18n();
  const [ramp, setRamp] = useState({ from: 1, to: 4 });
  const track = timeline?.tracks.find((tr) => tr.clips.some((c) => c.id === clipId));
  const clip = track?.clips.find((c) => c.id === clipId);
  const m = clip ? media.find((x) => x.id === clip.media_id) : undefined;

  useEffect(() => {
    if (clipId && timeline && !clip) onDeselect();
  }, [clipId, timeline, clip, onDeselect]);

  if (!clip || !track) {
    return (
      <section className="panel inspector" aria-labelledby="propiedades">
        <div className="panel-head">
          <h2 id="propiedades">{t("properties")}</h2>
        </div>
        <p className="hint">{t("noClipSelected")}</p>
      </section>
    );
  }

  type FadeType = "fade_in" | "fade_out" | "crossfade";
  const fade = (type: FadeType) => clip.effects?.find((e) => e.type === type)?.params.frames;
  const setFade = (type: FadeType, frames: number) => {
    const others = (clip.effects ?? []).filter((e) => e.type !== type);
    const effects = frames > 0 ? [...others, { type, params: { frames: Math.round(frames) } }] : others;
    onCommand("set_clip_effects", { clip_id: clip.id, effects });
  };

  return (
    <section className="panel inspector" aria-labelledby="propiedades">
      <div className="panel-head">
        <h2 id="propiedades">{t("properties")}</h2>
      </div>
      <dl className="props">
        <dt>{t("track")}</dt>
        <dd>
          {track.kind} · {track.id}
        </dd>
        {m && (
          <>
            <dt>{t("media")}</dt>
            <dd>
              {m.kind} · {m.width ? `${m.width}×${m.height} · ` : ""}
              {m.duration_s?.toFixed(1) ?? "?"} s
            </dd>
          </>
        )}
        <dt>{t("timeStart")}</dt>
        <dd>{timecode(clip.start, fps)}</dd>
        <dt>{t("duration")}</dt>
        <dd>
          {timecode(clip.duration, fps)} ({clip.duration} {t("frames")})
        </dd>
        <dt>{t("sourceStart")}</dt>
        <dd>{timecode(clip.source_in, fps)}</dd>
      </dl>

      <NumberField label={t("clipVolume")} value={clip.gain_db} min={-60} max={24} step={1} onCommit={(v) => onCommand("set_clip_gain", { clip_id: clip.id, gain_db: v })} />
      {clip.gain_db !== 0 && <button onClick={() => onCommand("set_clip_gain", { clip_id: clip.id, gain_db: 0 })}>{t("resetVolume")}</button>}
      <label>
        {t("speed")}
        <select value={String(clip.speed ?? 1)} onChange={(e) => onCommand("set_clip_speed", { clip_id: clip.id, speed: Number(e.target.value) })}>
          {SPEEDS.map((v) => (
            <option key={v} value={String(v)}>
              {v}×
            </option>
          ))}
        </select>
      </label>
      <p className="hint">{t("speedHelp")}</p>
      <details>
        <summary>{t("speedRamp")}</summary>
        <label>
          {t("rampFrom")}
          <select value={ramp.from} onChange={(e) => setRamp({ ...ramp, from: Number(e.target.value) })}>
            {SPEEDS.map((v) => (
              <option key={v} value={v}>
                {v}×
              </option>
            ))}
          </select>
        </label>
        <label>
          {t("rampTo")}
          <select value={ramp.to} onChange={(e) => setRamp({ ...ramp, to: Number(e.target.value) })}>
            {SPEEDS.map((v) => (
              <option key={v} value={v}>
                {v}×
              </option>
            ))}
          </select>
        </label>
        <button onClick={() => onCommand("speed_ramp", { clip_id: clip.id, from_speed: ramp.from, to_speed: ramp.to, steps: 8 })}>{t("applyRamp")}</button>
        <p className="hint">{t("rampHelp")}</p>
      </details>
      <NumberField label={t("fadeIn")} value={Number(fade("fade_in") ?? 0)} min={0} max={600} onCommit={(v) => setFade("fade_in", v)} />
      <NumberField label={t("fadeOut")} value={Number(fade("fade_out") ?? 0)} min={0} max={600} onCommit={(v) => setFade("fade_out", v)} />
      <NumberField label={t("crossfade")} value={Number(fade("crossfade") ?? 0)} min={0} max={300} onCommit={(v) => setFade("crossfade", v)} />
      <p className="hint">{t("crossfadeHelp")}</p>
      {track.kind === "video" && <ColorControls clip={clip} onCommand={onCommand} />}
      <NumberField label={t("trackVolume")} value={track.volume_db} min={-60} max={24} onCommit={(v) => onCommand("set_track_audio", { track_id: track.id, volume_db: v })} />
      <label className="check">
        <input type="checkbox" checked={track.muted} onChange={(e) => onCommand("set_track_audio", { track_id: track.id, muted: e.target.checked })} />
        {t("muteTrack")}
      </label>
      <div className="row">
        <button onClick={() => onCommand("duplicate_clip", { clip_id: clip.id, new_id: newId("clip") })}>{t("duplicate")}</button>
        <button onClick={() => onCommand("delete_clip", { clip_id: clip.id, ripple: false })}>{t("remove")}</button>
      </div>
    </section>
  );
}
