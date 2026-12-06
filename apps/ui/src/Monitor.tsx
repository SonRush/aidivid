import { useEffect, useRef, useState } from "react";

import { api, type Media, type Timeline } from "./api/client";
import { useI18n } from "./i18n";
import { Scopes } from "./Scopes";
import { timecode } from "./time";

type Clip = Timeline["tracks"][number]["clips"][number];
type Track = Timeline["tracks"][number];

interface Props {
  timeline: Timeline | null;
  media: Media[];
  selectedMedia: Media | null;
  mode: "program" | "source";
  playhead: number;
  playing: boolean;
  fps: number;
  onPlayhead: (frame: number) => void;
  onPlaying: (playing: boolean) => void;
  onSeek: (frame: number) => void;
  onBackToProgram: () => void;
}

/** Último clip (pista superior) de un tipo que cubre el fotograma. */
function activeAt(timeline: Timeline | null, kind: "video" | "audio", frame: number): { clip: Clip; track: Track } | null {
  let found: { clip: Clip; track: Track } | null = null;
  for (const track of timeline?.tracks ?? []) {
    if (track.kind !== kind) continue;
    const clip = track.clips.find((c) => c.start <= frame && frame < c.start + c.duration);
    if (clip) found = { clip, track };
  }
  return found;
}

const linear = (db: number) => Math.max(0, Math.min(1, 10 ** (db / 20)));

/** Monitor: reproduce la línea de tiempo (modo programa) o un medio suelto (modo fuente). */
export function Monitor({ timeline, media, selectedMedia, mode, playhead, playing, fps, onPlayhead, onPlaying, onSeek, onBackToProgram }: Props) {
  const { t } = useI18n();
  const video = useRef<HTMLVideoElement>(null);
  const audio = useRef<HTMLAudioElement>(null);
  const pos = useRef(0);
  const head = useRef(playhead);
  const [loaded, setLoaded] = useState(0);
  const [proxied, setProxied] = useState<ReadonlySet<string>>(new Set());
  head.current = playhead;

  const duration = timeline?.duration ?? 0;
  const v = mode === "program" ? activeAt(timeline, "video", playhead) : null;
  const a = mode === "program" ? activeAt(timeline, "audio", playhead) : null;
  const vMedia = v ? media.find((m) => m.id === v.clip.media_id) : undefined;
  const aMedia = a ? media.find((m) => m.id === a.clip.media_id) : undefined;
  const shown = mode === "source" ? selectedMedia : vMedia;
  const showImage = shown?.kind === "image";
  const videoSrc = shown && !showImage ? api.streamUrl(shown.id, proxied.has(shown.id)) : undefined;
  const audioSrc = aMedia ? api.streamUrl(aMedia.id) : undefined;

  // Medios grandes (≥ 1080p): se pide un proxy ligero y, cuando está listo, el monitor lo usa.
  // La exportación siempre usa el original.
  const bigId = shown && shown.kind === "video" && (shown.height ?? 0) >= 1080 ? shown.id : null;
  useEffect(() => {
    if (!bigId || proxied.has(bigId)) return;
    let alive = true;
    let timer = 0;
    const poll = async () => {
      try {
        const s = await api.proxy(bigId);
        if (!alive) return;
        if (s.status === "ready") setProxied((old) => new Set(old).add(bigId));
        else if (s.status === "running" || s.status === "missing") timer = window.setTimeout(poll, 2500);
      } catch {
        /* sin proxy se sigue con el original */
      }
    };
    void poll();
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [bigId, proxied]);

  // Reloj de reproducción: avanza el cabezal a la velocidad real.
  useEffect(() => {
    if (!playing || mode !== "program") return;
    if (head.current >= duration) onPlayhead(0);
    pos.current = head.current >= duration ? 0 : head.current;
    let last = performance.now();
    let raf = 0;
    const tick = (now: number) => {
      if (Math.floor(pos.current) !== head.current) pos.current = head.current; // el usuario movió el cabezal
      pos.current += ((now - last) / 1000) * fps;
      last = now;
      if (pos.current >= duration) {
        onPlayhead(duration);
        onPlaying(false);
        return;
      }
      const next = Math.floor(pos.current);
      if (next !== head.current) {
        head.current = next;
        onPlayhead(next);
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing, mode, fps, duration, onPlayhead, onPlaying]);

  // Sincroniza los elementos de video y audio con el cabezal.
  useEffect(() => {
    const sync = (el: HTMLMediaElement | null, hit: { clip: Clip; track: Track } | null) => {
      if (!el || mode !== "program") return;
      if (!hit) {
        if (!el.paused) el.pause();
        return;
      }
      const speed = hit.clip.speed ?? 1;
      const target = (hit.clip.source_in + (playhead - hit.clip.start) * speed) / fps;
      if (el.playbackRate !== speed) el.playbackRate = speed;
      if (Math.abs(el.currentTime - target) > (playing ? 0.3 : 0.02)) el.currentTime = target;
      el.muted = hit.track.muted;
      el.volume = linear(hit.track.volume_db + hit.clip.gain_db);
      if (playing && el.paused) void el.play().catch(() => undefined);
      if (!playing && !el.paused) el.pause();
    };
    sync(video.current, v);
    sync(audio.current, a);
  });
  useEffect(() => {
    if (mode === "source" && video.current && playing) onPlaying(false);
  }, [mode, playing, onPlaying]);

  const toggle = () => onPlaying(!playing);

  return (
    <section className="panel monitor" aria-label={t("monitor")}>
      <div className="panel-head">
        <h2>{t("monitor")}</h2>
        <span className="mode">{mode === "source" ? t("sourceMode") : t("programMode")}</span>
        {mode === "source" && <button onClick={onBackToProgram}>{t("backToProgram")}</button>}
      </div>
      <div className="screen">
        {showImage && shown && <img src={api.streamUrl(shown.id)} alt="" />}
        <video
          ref={video}
          src={videoSrc}
          controls={mode === "source"}
          playsInline
          onLoadedData={() => setLoaded(loaded + 1)}
          className={showImage ? "hidden" : undefined}
        />
        <audio ref={audio} src={audioSrc} onLoadedData={() => setLoaded(loaded + 1)} />
        {mode === "program" &&
          (timeline?.captions ?? [])
            .filter((c) => c.start <= playhead && playhead < c.start + c.duration)
            .map((c) => (
              <div key={c.id} className={`caption-live ${c.style}`} data-testid="caption-live">
                {c.text}
              </div>
            ))}
      </div>
      <div className="transport" role="toolbar" aria-label={t("monitor")}>
        <button onClick={() => onSeek(0)} aria-label={t("toStart")} title={t("toStart")}>
          ⏮
        </button>
        <button className="primary" onClick={toggle} disabled={mode !== "program" || duration === 0} aria-label={playing ? t("pause") : t("play")} title={`${playing ? t("pause") : t("play")} (␣)`}>
          {playing ? "⏸" : "▶"}
        </button>
        <button onClick={() => onSeek(duration)} aria-label={t("toEnd")} title={t("toEnd")}>
          ⏭
        </button>
        <output className="timecode" aria-label={t("playhead")}>
          {timecode(playhead, fps)} / {timecode(duration, fps)}
        </output>
      </div>
      {mode === "program" && <Scopes frame={playhead} playing={playing} timeline={timeline} />}
    </section>
  );
}
