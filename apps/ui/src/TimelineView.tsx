import { useEffect, useRef, useState, type KeyboardEvent as ReactKeyboardEvent, type PointerEvent as ReactPointerEvent } from "react";

import { api, type Media, type Timeline } from "./api/client";
import { useI18n } from "./i18n";
import { MEDIA_MIME } from "./MediaBin";
import { timecode } from "./time";

type Track = Timeline["tracks"][number];
type Clip = Track["clips"][number];
type Handle = "move" | "start" | "end";

const HEAD = 72; // ancho de la columna de nombres de pista
const MIN_PPS = 8;
const MAX_PPS = 480;
const SNAP_PX = 8;

interface Props {
  timeline: Timeline | null;
  media: Media[];
  fps: number;
  playhead: number;
  selectedClip: string | null;
  canCut: boolean;
  onSelect: (clipId: string | null) => void;
  onSeek: (frame: number) => void;
  onCommand: (op: string, args: Record<string, unknown>) => void;
  onNewId: (prefix: string) => string;
  onUndo: () => void;
  onRedo: () => void;
  onSplit: () => void;
  onDropMedia: (mediaId: string, trackId: string, frame: number) => void;
  onError: (error: unknown) => void;
}

interface Drag {
  clip: Clip;
  track: Track;
  handle: Handle;
  x0: number;
  delta: number;
  target: string;
}

const STEPS = [0.1, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600];

/** Línea de tiempo visual: regla con zoom, cabezal, pistas, clips que se arrastran y recortan. */
export function TimelineView({
  timeline, media, fps, playhead, selectedClip, canCut, onSelect, onSeek, onCommand, onNewId, onUndo, onRedo, onSplit, onDropMedia,
}: Props) {
  const { t } = useI18n();
  const [pps, setPps] = useState(60); // píxeles por segundo
  const [drag, setDrag] = useState<Drag | null>(null);
  const [dropTrack, setDropTrack] = useState("");
  const scroller = useRef<HTMLDivElement>(null);
  const dragRef = useRef<Drag | null>(null);
  const ppf = pps / fps;

  // Ctrl+rueda = zoom (listener no pasivo para poder cancelar el zoom del navegador).
  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    const onWheel = (event: WheelEvent) => {
      if (!event.ctrlKey) return;
      event.preventDefault();
      setPps((p) => Math.max(MIN_PPS, Math.min(MAX_PPS, p * (event.deltaY < 0 ? 1.15 : 1 / 1.15))));
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [timeline === null]);

  // Mantiene visible el cabezal al reproducir.
  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    const x = playhead * ppf;
    if (x > el.scrollLeft + el.clientWidth - HEAD - 40 || x < el.scrollLeft) el.scrollLeft = Math.max(0, x - 120);
  }, [playhead, ppf]);

  if (!timeline) return null;

  const duration = timeline.duration;
  const width = Math.max(duration + 10 * fps, 30 * fps) * ppf;
  const clipsAll = timeline.tracks.flatMap((tr) => tr.clips);
  const mediaOf = (clip: Clip) => media.find((m) => m.id === clip.media_id);
  const empty = clipsAll.length === 0;

  const frameAt = (clientX: number) => {
    const rect = scroller.current?.getBoundingClientRect();
    if (!rect) return 0;
    return Math.max(0, Math.round((clientX - rect.left + (scroller.current?.scrollLeft ?? 0) - HEAD) / ppf));
  };

  // --- cabezal ---
  const scrub = (event: ReactPointerEvent) => {
    if (event.type === "pointerdown") event.currentTarget.setPointerCapture(event.pointerId);
    else if (event.buttons === 0) return;
    onSeek(frameAt(event.clientX));
  };
  const onRulerKey = (event: ReactKeyboardEvent) => {
    const step = event.shiftKey ? 10 : 1;
    if (event.key === "ArrowLeft") onSeek(playhead - step);
    else if (event.key === "ArrowRight") onSeek(playhead + step);
    else if (event.key === "Home") onSeek(0);
    else if (event.key === "End") onSeek(duration);
    else return;
    event.preventDefault();
  };

  // --- arrastrar / recortar ---
  const snapPoints = (clipId: string) => {
    const pts = [0, playhead];
    for (const c of clipsAll) if (c.id !== clipId) pts.push(c.start, c.start + c.duration);
    return pts;
  };
  const snapTo = (value: number, clipId: string) => {
    const limit = SNAP_PX / ppf;
    let best = value;
    let dist = limit;
    for (const p of snapPoints(clipId)) {
      if (Math.abs(p - value) < dist) {
        best = p;
        dist = Math.abs(p - value);
      }
    }
    return best;
  };

  const clampDelta = (d: Drag, raw: number) => {
    const { clip, handle } = d;
    if (handle === "move") {
      const start = snapTo(clip.start + raw, clip.id);
      const end = snapTo(clip.start + raw + clip.duration, clip.id);
      const s = Math.abs(start - (clip.start + raw)) <= Math.abs(end - (clip.start + raw + clip.duration)) ? start - clip.start : end - clip.duration - clip.start;
      return Math.max(-clip.start, Math.round(s));
    }
    if (handle === "start") {
      const snapped = snapTo(clip.start + raw, clip.id) - clip.start;
      return Math.round(Math.max(-Math.min(clip.source_in, clip.start), Math.min(clip.duration - 1, snapped)));
    }
    const snapped = snapTo(clip.start + clip.duration + raw, clip.id) - clip.start - clip.duration;
    const m = mediaOf(clip);
    const room = m?.kind === "image" || !m?.duration_s ? Infinity : Math.round(m.duration_s * fps) - clip.source_in - clip.duration;
    return Math.round(Math.max(-(clip.duration - 1), Math.min(room, snapped)));
  };

  const laneUnder = (x: number, y: number, kind: string) => {
    const lane = document.elementsFromPoint(x, y).find((el) => el instanceof HTMLElement && el.dataset.trackId && el.dataset.kind === kind);
    return lane instanceof HTMLElement ? (lane.dataset.trackId ?? "") : "";
  };

  const down = (event: ReactPointerEvent<HTMLButtonElement>, clip: Clip, track: Track) => {
    if (event.button !== 0) return;
    const handle = ((event.target as HTMLElement).dataset.handle as Handle | undefined) ?? "move";
    event.currentTarget.setPointerCapture(event.pointerId);
    onSelect(clip.id);
    const d: Drag = { clip, track, handle, x0: event.clientX, delta: 0, target: track.id };
    dragRef.current = d;
    setDrag(d);
  };
  const moveDrag = (event: ReactPointerEvent<HTMLButtonElement>) => {
    const d = dragRef.current;
    if (!d) return;
    const raw = Math.round((event.clientX - d.x0) / ppf);
    const target = d.handle === "move" ? laneUnder(event.clientX, event.clientY, d.track.kind) || d.target : d.track.id;
    const next = { ...d, delta: clampDelta(d, raw), target };
    dragRef.current = next;
    setDrag(next);
  };
  const up = (event: ReactPointerEvent<HTMLButtonElement>) => {
    const d = dragRef.current;
    dragRef.current = null;
    setDrag(null);
    if (!d) return;
    event.currentTarget.releasePointerCapture(event.pointerId);
    if (d.handle === "move") {
      if (d.delta !== 0 || d.target !== d.track.id) {
        onCommand("move_clip", { clip_id: d.clip.id, start: d.clip.start + d.delta, track_id: d.target });
      }
    } else if (d.delta !== 0) {
      onCommand("trim_clip", { clip_id: d.clip.id, edge: d.handle, delta: d.delta });
    }
  };

  const clipKey = (event: ReactKeyboardEvent, clip: Clip) => {
    const dir = event.key === "ArrowLeft" ? -1 : event.key === "ArrowRight" ? 1 : 0;
    if (!dir) return;
    event.preventDefault();
    const step = dir * (event.ctrlKey ? 10 : 1);
    if (event.altKey) onCommand("trim_clip", { clip_id: clip.id, edge: event.shiftKey ? "start" : "end", delta: step });
    else onCommand("move_clip", { clip_id: clip.id, start: Math.max(0, clip.start + step), track_id: timeline.tracks.find((tr) => tr.clips.some((c) => c.id === clip.id))?.id });
  };

  // --- regla ---
  const step = STEPS.find((s) => s * pps >= 70) ?? 600;
  const ticks: number[] = [];
  for (let s = 0; s * pps <= width; s += step) ticks.push(s);

  const zoom = (factor: number) => setPps((p) => Math.max(MIN_PPS, Math.min(MAX_PPS, p * factor)));

  return (
    <section className="panel timeline-panel" aria-labelledby="edicion">
      <div className="panel-head">
        <h2 id="edicion">{t("timeline")}</h2>
        <div role="toolbar" aria-label={t("editing")} className="tl-toolbar">
          <button onClick={() => onCommand("add_track", { id: onNewId("V"), kind: "video" })}>{t("addVideoTrack")}</button>
          <button onClick={() => onCommand("add_track", { id: onNewId("A"), kind: "audio" })}>{t("addAudioTrack")}</button>
          <button onClick={onSplit} disabled={!canCut} title={canCut ? undefined : t("nothingToCut")} aria-keyshortcuts="C">
            {t("splitAtPlayhead")}
          </button>
          <button disabled={!selectedClip} title={selectedClip ? undefined : t("selectClipFirst")} onClick={() => selectedClip && onCommand("delete_clip", { clip_id: selectedClip, ripple: false })}>
            {t("remove")}
          </button>
          <button disabled={!selectedClip} title={selectedClip ? undefined : t("selectClipFirst")} onClick={() => selectedClip && onCommand("delete_clip", { clip_id: selectedClip, ripple: true })}>
            {t("removeRipple")}
          </button>
          <button disabled={!timeline.can_undo} onClick={onUndo}>
            {t("undo")}
          </button>
          <button disabled={!timeline.can_redo} onClick={onRedo}>
            {t("redo")}
          </button>
          <button onClick={() => zoom(1 / 1.4)} aria-label={t("zoomOut")} title={t("zoomOut")}>
            −
          </button>
          <button onClick={() => zoom(1.4)} aria-label={t("zoomIn")} title={t("zoomIn")}>
            +
          </button>
        </div>
        <span className="hint tl-info">
          {t("duration")}: {timecode(duration, fps)} · {fps.toFixed(3)} fps
        </span>
      </div>
      {empty && <p className="hint">{t("timelineEmpty")}</p>}
      <div className="tl-scroll" ref={scroller} tabIndex={0} role="region" aria-label={t("tracks")}>
        <div className="tl-content" style={{ width: width + HEAD }}>
          <div className="ruler-row">
            <div className="lane-head" />
            <div
              className="ruler"
              style={{ width }}
              role="slider"
              tabIndex={0}
              aria-label={t("playhead")}
              aria-valuemin={0}
              aria-valuemax={Math.max(duration, 1)}
              aria-valuenow={playhead}
              aria-valuetext={timecode(playhead, fps)}
              onPointerDown={scrub}
              onPointerMove={scrub}
              onKeyDown={onRulerKey}
            >
              {ticks.map((s) => (
                <span key={s} className="tick" style={{ left: s * pps }} aria-hidden="true">
                  {timecode(s * fps, fps).replace(/:\d\d$/, "")}
                </span>
              ))}
            </div>
          </div>

          {timeline.tracks.length === 0 && (
            <div
              className="lane-empty"
              onDragOver={(e) => e.dataTransfer.types.includes(MEDIA_MIME) && e.preventDefault()}
              onDrop={(e) => {
                const id = e.dataTransfer.getData(MEDIA_MIME);
                if (id) {
                  e.preventDefault();
                  onDropMedia(id, "", frameAt(e.clientX));
                }
              }}
            >
              {t("tracksEmpty")}
            </div>
          )}

          {timeline.tracks.map((track) => (
            <div key={track.id} className={`lane ${track.kind}`} role="group" aria-label={`${t("track")} ${track.kind} ${track.id}`}>
              <div className="lane-head">
                <span className="lane-name">{track.kind === "video" ? "V" : "A"}</span>
                <span className="lane-id">{track.id}</span>
                {track.muted && <span title={t("muteTrack")}>🔇</span>}
              </div>
              <div
                className={dropTrack === track.id || drag?.target === track.id ? "lane-body drop" : "lane-body"}
                style={{ width }}
                data-track-id={track.id}
                data-kind={track.kind}
                onPointerDown={(e) => {
                  if (e.target === e.currentTarget) {
                    onSelect(null);
                    onSeek(frameAt(e.clientX));
                  }
                }}
                onDragOver={(e) => {
                  if (e.dataTransfer.types.includes(MEDIA_MIME)) {
                    e.preventDefault();
                    setDropTrack(track.id);
                  }
                }}
                onDragLeave={() => setDropTrack("")}
                onDrop={(e) => {
                  setDropTrack("");
                  const id = e.dataTransfer.getData(MEDIA_MIME);
                  if (id) {
                    e.preventDefault();
                    onDropMedia(id, track.id, frameAt(e.clientX));
                  }
                }}
              >
                {track.clips.map((clip) => {
                  const live = drag?.clip.id === clip.id ? drag : null;
                  const dStart = live && live.handle !== "end" ? live.delta : 0;
                  const dDur = live ? (live.handle === "start" ? -live.delta : live.handle === "end" ? live.delta : 0) : 0;
                  const start = clip.start + dStart;
                  const dur = clip.duration + dDur;
                  const m = mediaOf(clip);
                  const srcIn = clip.source_in + (live?.handle === "start" ? live.delta : 0);
                  const selected = clip.id === selectedClip;
                  return (
                    <button
                      key={clip.id}
                      className={`clip ${track.kind}${selected ? " selected" : ""}${live ? " dragging" : ""}`}
                      style={{ left: start * ppf, width: Math.max(4, dur * ppf) }}
                      aria-pressed={selected}
                      aria-label={`${t("clip")} ${clip.id}, ${t("start")} ${clip.start}, ${t("clipDuration")} ${clip.duration}`}
                      onPointerDown={(e) => down(e, clip, track)}
                      onPointerMove={moveDrag}
                      onPointerUp={up}
                      onPointerCancel={() => {
                        dragRef.current = null;
                        setDrag(null);
                      }}
                      onClick={() => onSelect(clip.id)}
                      onKeyDown={(e) => clipKey(e, clip)}
                    >
                      {m && track.kind === "video" && m.kind !== "audio" && (
                        <span className="thumbs" aria-hidden="true" style={{ backgroundImage: `url(${api.thumbnailUrl(m.id)})` }} />
                      )}
                      {m && track.kind === "audio" && m.duration_s && (
                        <img
                          className="wave"
                          src={api.waveformUrl(m.id)}
                          alt=""
                          draggable={false}
                          style={{ width: m.duration_s * pps, left: -(srcIn / fps) * pps }}
                        />
                      )}
                      <span className="clip-label">{m ? `${m.kind} · ${(dur / fps).toFixed(1)} s` : clip.id}</span>
                      <span className="handle start" data-handle="start" aria-hidden="true" />
                      <span className="handle end" data-handle="end" aria-hidden="true" />
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
          <div className="playhead" style={{ left: HEAD + playhead * ppf }} aria-hidden="true" />
        </div>
      </div>
      <p className="hint">{t("shortcuts")}</p>
    </section>
  );
}
