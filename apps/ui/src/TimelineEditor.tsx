import { useCallback, useEffect, useRef, useState } from "react";

import { useI18n } from "./i18n";
import { ToolsPanel } from "./ToolsPanel";
import { api, type ExportJob, type ExportProfile, type Media, type Timeline } from "./api/client";

const newId = (prefix: string) => `${prefix}-${crypto.randomUUID().slice(0, 8)}`;

interface Props {
  media: Media[];
  selectedMedia: Media | null;
  onError: (message: string) => void;
}

export function TimelineEditor({ media, selectedMedia, onError }: Props) {
  const { t } = useI18n();
  const [timeline, setTimeline] = useState<Timeline | null>(null);
  const [selectedClip, setSelectedClip] = useState<string | null>(null);
  const [splitSec, setSplitSec] = useState(0);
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
        onError(error instanceof Error ? error.message : t("unknownError"));
      }
    },
    [onError, t],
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

  const addMedia = async (m: Media) => {
    let track = m.kind === "audio" ? firstAudio : firstVideo;
    if (!track) {
      // Crea la pista que falte para que el botón funcione a la primera.
      const kind = m.kind === "audio" ? "audio" : "video";
      const id = newId(kind === "audio" ? "A" : "V");
      await run("add_track", { id, kind });
      track = { id, kind, clips: [] } as unknown as NonNullable<typeof firstVideo>;
    }
    const end = Math.max(0, ...track.clips.map((c) => c.start + c.duration));
    const frames = Math.max(1, Math.round((m.duration_s ?? 5) * fps));
    await run("insert_clip", {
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
      const created = await api.createExport(profile, output.trim(), false);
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
      onError(error instanceof Error ? error.message : t("unknownError"));
    }
  };

  return (
    <section aria-labelledby="edicion">
      <h2 id="edicion">{t("timeline")}</h2>
      <p>{t("timelineHelp")}</p>
      {!selectedMedia && <p>{t("selectMediaFirst")}</p>}
      <div role="toolbar" aria-label={t("editing")}>
        <button onClick={() => void run("add_track", { id: newId("V"), kind: "video" })}>{t("addVideoTrack")}</button>
        <button onClick={() => void run("add_track", { id: newId("A"), kind: "audio" })}>{t("addAudioTrack")}</button>
        <button disabled={!selectedMedia} onClick={() => selectedMedia && void addMedia(selectedMedia)}
          title={selectedMedia ? undefined : t("selectMediaFirst")}>
          {t("addSelectedMedia")}
        </button>
        <label>
          {t("splitFrame")}
          <input
            type="number"
            min={0}
            step={0.1}
            value={splitSec}
            onChange={(e) => setSplitSec(Number(e.target.value))}
          />
        </label>
        <button
          disabled={!selectedClip}
          onClick={() => void run("split_clip", { clip_id: selectedClip, at: Math.round(splitSec * fps), new_id: newId("clip") })}
        >
          {t("split")}
        </button>
        <button disabled={!selectedClip} onClick={() => void run("delete_clip", { clip_id: selectedClip, ripple: false })}>
          {t("remove")}
        </button>
        <button disabled={!selectedClip} onClick={() => void run("delete_clip", { clip_id: selectedClip, ripple: true })}>
          {t("removeRipple")}
        </button>
        <button disabled={!timeline.can_undo} onClick={() => void undo()}>
          {t("undo")}
        </button>
        <button disabled={!timeline.can_redo} onClick={() => void redo()}>
          {t("redo")}
        </button>
      </div>
      {timeline.tracks.every((tr) => tr.clips.length === 0) && <p>{t("timelineEmpty")}</p>}
      <p>
        {t("duration")}: {timeline.duration} {t("frames")} ({(timeline.duration / fps).toFixed(2)} s) · {fps.toFixed(3)} fps
      </p>
      <div className="timeline" role="group" aria-label={t("tracks")}>
        {timeline.tracks.map((track) => (
          <div key={track.id} className="lane" role="group" aria-label={`${t("track")} ${track.kind} ${track.id}`}>
            <span className="lane-name">{track.kind === "video" ? "V" : "A"}</span>
            <div className="lane-body">
              {track.clips.map((clip) => (
                <button
                  key={clip.id}
                  className={clip.id === selectedClip ? "clip selected" : "clip"}
                  style={{ left: `${(clip.start / total) * 100}%`, width: `${(clip.duration / total) * 100}%` }}
                  aria-pressed={clip.id === selectedClip}
                  aria-label={`${t("clip")} ${clip.id}, ${t("start")} ${clip.start}, ${t("clipDuration")} ${clip.duration}`}
                  onClick={() => setSelectedClip(clip.id)}
                >
                  {media.find((m) => m.id === clip.media_id)?.kind ?? "clip"}
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>

      <h3>{t("export")}</h3>
      <p>{t("exportHelp")}</p>
      <label>
        {t("profile")}
        <select value={profile} onChange={(e) => setProfile(e.target.value)}>
          {profiles.map((p) => (
            <option key={p.id} value={p.id} disabled={!p.available}>
              {p.label}
              {p.available ? "" : ` ${t("unavailable")}`}
            </option>
          ))}
        </select>
      </label>
      <label>
        {t("outputFile")}
        <input value={output} onChange={(e) => setOutput(e.target.value)} />
      </label>
      <button
        onClick={() => void startExport()}
        disabled={!output.trim() || timeline.duration === 0}
        title={timeline.duration === 0 ? t("exportNeedClips") : undefined}
      >
        {t("export")}
      </button>
      {job && (
        <div role="status" aria-live="polite">
          <progress max={1} value={job.progress} aria-label={t("progress")} /> {job.status}
          {job.error ? `: ${job.error}` : ""}
          {job.status === "done" && job.output ? ` — ${t("exportSaved")}: ${job.output}` : ""}
          {job.status === "running" && <button onClick={() => void api.cancelExport(job.id)}>{t("cancel")}</button>}
        </div>
      )}
      <ToolsPanel selectedClip={selectedClip} onTimeline={setTimeline} onError={onError} />
    </section>
  );
}
