import { useCallback, useEffect, useRef, useState } from "react";

import { api, type ExportJob, type ExportProfile, type Media, type Timeline } from "./api/client";

const newId = (prefix: string) => `${prefix}-${crypto.randomUUID().slice(0, 8)}`;

interface Props {
  media: Media[];
  selectedMedia: Media | null;
  onError: (message: string) => void;
}

export function TimelineEditor({ media, selectedMedia, onError }: Props) {
  const [timeline, setTimeline] = useState<Timeline | null>(null);
  const [selectedClip, setSelectedClip] = useState<string | null>(null);
  const [splitAt, setSplitAt] = useState(0);
  const [profiles, setProfiles] = useState<ExportProfile[]>([]);
  const [profile, setProfile] = useState("mp4-h264");
  const [output, setOutput] = useState("");
  const [job, setJob] = useState<ExportJob | null>(null);
  const timer = useRef<number | undefined>(undefined);

  const guard = useCallback(
    async (action: () => Promise<Timeline | undefined>) => {
      try {
        const result = await action();
        if (result) setTimeline(result);
      } catch (error) {
        onError(error instanceof Error ? error.message : "Error desconocido");
      }
    },
    [onError],
  );

  useEffect(() => {
    void guard(() => api.getTimeline());
    api.profiles().then(setProfiles).catch(() => undefined);
  }, [guard]);

  const run = (op: string, args: Record<string, unknown>) => guard(() => api.command(op, args));
  const undo = () => guard(() => api.undo());
  const redo = () => guard(() => api.redo());

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      if (["INPUT", "SELECT", "TEXTAREA"].includes(target.tagName)) return;
      const ctrl = event.ctrlKey || event.metaKey;
      if (ctrl && event.key.toLowerCase() === "z" && !event.shiftKey) {
        event.preventDefault();
        void undo();
      } else if (ctrl && (event.key.toLowerCase() === "y" || (event.key.toLowerCase() === "z" && event.shiftKey))) {
        event.preventDefault();
        void redo();
      } else if (event.key === "Delete" && selectedClip) {
        void run("delete_clip", { clip_id: selectedClip, ripple: event.shiftKey });
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  useEffect(() => () => window.clearInterval(timer.current), []);

  if (!timeline) return null;
  const fps = timeline.fps.num / timeline.fps.den;
  const total = Math.max(timeline.duration, 1);
  const firstVideo = timeline.tracks.find((t) => t.kind === "video");
  const firstAudio = timeline.tracks.find((t) => t.kind === "audio");

  const addMedia = (m: Media) => {
    const track = m.kind === "audio" ? firstAudio : firstVideo;
    if (!track) {
      onError("Añade primero una pista del tipo adecuado");
      return;
    }
    const end = Math.max(0, ...track.clips.map((c) => c.start + c.duration));
    const frames = Math.max(1, Math.round((m.duration_s ?? 5) * fps));
    void run("insert_clip", {
      id: newId("clip"),
      track_id: track.id,
      media_id: m.id,
      start: end,
      source_in: 0,
      duration: frames,
    });
  };

  const startExport = async () => {
    try {
      const created = await api.createExport(profile, output, false);
      setJob(created);
      window.clearInterval(timer.current);
      timer.current = window.setInterval(() => {
        void api.getExport(created.id).then((current) => {
          setJob(current);
          if (["done", "failed", "cancelled"].includes(current.status)) {
            window.clearInterval(timer.current);
          }
        });
      }, 500);
    } catch (error) {
      onError(error instanceof Error ? error.message : "Error desconocido");
    }
  };

  return (
    <section aria-labelledby="edicion">
      <h2 id="edicion">Línea de tiempo</h2>
      <div role="toolbar" aria-label="Edición">
        <button onClick={() => void run("add_track", { id: newId("V"), kind: "video" })}>+ Pista de vídeo</button>
        <button onClick={() => void run("add_track", { id: newId("A"), kind: "audio" })}>+ Pista de audio</button>
        <button disabled={!selectedMedia} onClick={() => selectedMedia && addMedia(selectedMedia)}>
          Añadir medio seleccionado
        </button>
        <label>
          Fotograma de corte
          <input type="number" min={0} value={splitAt} onChange={(e) => setSplitAt(Number(e.target.value))} />
        </label>
        <button
          disabled={!selectedClip}
          onClick={() => void run("split_clip", { clip_id: selectedClip, at: splitAt, new_id: newId("clip") })}
        >
          Dividir
        </button>
        <button disabled={!selectedClip} onClick={() => void run("delete_clip", { clip_id: selectedClip, ripple: false })}>
          Eliminar
        </button>
        <button disabled={!selectedClip} onClick={() => void run("delete_clip", { clip_id: selectedClip, ripple: true })}>
          Eliminar y cerrar hueco
        </button>
        <button disabled={!timeline.can_undo} onClick={() => void undo()}>
          Deshacer
        </button>
        <button disabled={!timeline.can_redo} onClick={() => void redo()}>
          Rehacer
        </button>
      </div>
      <p>
        Duración: {timeline.duration} fotogramas ({(timeline.duration / fps).toFixed(2)} s) · {fps.toFixed(3)} fps
      </p>
      <div className="timeline" role="group" aria-label="Pistas">
        {timeline.tracks.map((track) => (
          <div key={track.id} className="lane" role="group" aria-label={`Pista ${track.kind} ${track.id}`}>
            <span className="lane-name">{track.kind === "video" ? "V" : "A"}</span>
            <div className="lane-body">
              {track.clips.map((clip) => (
                <button
                  key={clip.id}
                  className={clip.id === selectedClip ? "clip selected" : "clip"}
                  style={{ left: `${(clip.start / total) * 100}%`, width: `${(clip.duration / total) * 100}%` }}
                  aria-pressed={clip.id === selectedClip}
                  aria-label={`Clip ${clip.id}, inicio ${clip.start}, duración ${clip.duration}`}
                  onClick={() => setSelectedClip(clip.id)}
                >
                  {media.find((m) => m.id === clip.media_id)?.kind ?? "clip"}
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>

      <h3>Exportar</h3>
      <label>
        Perfil
        <select value={profile} onChange={(e) => setProfile(e.target.value)}>
          {profiles.map((p) => (
            <option key={p.id} value={p.id} disabled={!p.available}>
              {p.label}
              {p.available ? "" : " (no disponible en este ffmpeg)"}
            </option>
          ))}
        </select>
      </label>
      <label>
        Archivo de salida (ruta absoluta)
        <input value={output} onChange={(e) => setOutput(e.target.value)} />
      </label>
      <button onClick={() => void startExport()} disabled={!output}>
        Exportar
      </button>
      {job && (
        <div role="status" aria-live="polite">
          <progress max={1} value={job.progress} aria-label="Progreso de exportación" /> {job.status}
          {job.error ? `: ${job.error}` : ""}
          {job.status === "running" && <button onClick={() => void api.cancelExport(job.id)}>Cancelar</button>}
        </div>
      )}
    </section>
  );
}
