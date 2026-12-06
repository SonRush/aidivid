import { useCallback, useEffect, useMemo, useState } from "react";

import { api, type Media, type Project, type Timeline } from "./api/client";
import { AssistantDock } from "./AssistantDock";
import { ExportDialog } from "./ExportDialog";
import { LANGS, useI18n, type Lang } from "./i18n";
import { newId } from "./ids";
import { Inspector } from "./Inspector";
import { MediaBin } from "./MediaBin";
import { Monitor } from "./Monitor";
import { TimelineView } from "./TimelineView";
import { ToolsDialog } from "./ToolsDialog";

interface Props {
  project: Project;
  onClose: () => void;
}

/** Pantalla única de edición: medios, monitor, línea de tiempo, propiedades y asistente. */
export function Editor({ project, onClose }: Props) {
  const { t, lang, setLang } = useI18n();
  const [media, setMedia] = useState<Media[]>([]);
  const [selectedMedia, setSelectedMedia] = useState<Media | null>(null);
  const [timeline, setTimeline] = useState<Timeline | null>(null);
  const [selectedClip, setSelectedClip] = useState<string | null>(null);
  const [playhead, setPlayhead] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [mode, setMode] = useState<"program" | "source">("program");
  const [dialog, setDialog] = useState<"export" | "tools" | null>(null);
  const [message, setMessage] = useState("");

  const fps = timeline ? timeline.fps.num / timeline.fps.den : 30;

  const fail = useCallback(
    (error: unknown) => setMessage(error instanceof Error ? error.message : typeof error === "string" ? error : t("unknownError")),
    [t],
  );

  const guard = useCallback(
    async (action: () => Promise<Timeline | undefined>) => {
      try {
        setMessage("");
        const result = await action();
        if (result) setTimeline(result);
      } catch (error) {
        fail(error);
      }
    },
    [fail],
  );

  const refreshMedia = useCallback(async () => {
    const list = await api.listMedia();
    setMedia(list);
    return list;
  }, []);

  useEffect(() => {
    void guard(() => api.getTimeline());
    refreshMedia().catch(fail);
  }, [guard, refreshMedia, fail]);

  const run = useCallback((op: string, args: Record<string, unknown>) => guard(() => api.command(op, args)), [guard]);
  const undo = useCallback(() => guard(() => api.undo()), [guard]);
  const redo = useCallback(() => guard(() => api.redo()), [guard]);

  const duration = timeline?.duration ?? 0;

  const seek = useCallback(
    (frame: number) => {
      setPlayhead(Math.max(0, Math.min(Math.round(frame), Math.max(duration, 0))));
      setMode("program");
    },
    [duration],
  );

  /** Inserta un medio en una pista (la crea si falta), por defecto al final. */
  const insertMedia = useCallback(
    async (m: Media, trackId?: string, frame?: number) => {
      if (!timeline) return;
      const kind = m.kind === "audio" ? "audio" : "video";
      const track = trackId ? timeline.tracks.find((tr) => tr.id === trackId) : timeline.tracks.find((tr) => tr.kind === kind);
      if (track && track.kind !== kind) {
        fail(t("wrongTrackKind"));
        return;
      }
      let id = track?.id;
      if (!track) {
        id = newId(kind === "audio" ? "A" : "V");
        await run("add_track", { id, kind });
      }
      const end = Math.max(0, ...(track?.clips ?? []).map((c) => c.start + c.duration));
      await run("insert_clip", {
        id: newId("clip"),
        track_id: id,
        media_id: m.id,
        start: frame ?? end,
        source_in: 0,
        duration: Math.max(1, Math.round((m.duration_s ?? 5) * fps)),
      });
      setMode("program");
    },
    [timeline, run, fail, fps, t],
  );

  const clipAtPlayhead = useMemo(() => {
    if (!timeline) return null;
    const all = timeline.tracks.flatMap((tr) => tr.clips);
    const inside = (c: { start: number; duration: number }) => playhead > c.start && playhead < c.start + c.duration;
    return all.find((c) => c.id === selectedClip && inside(c)) ?? all.find(inside) ?? null;
  }, [timeline, selectedClip, playhead]);

  const splitAtPlayhead = useCallback(
    () => (clipAtPlayhead ? run("split_clip", { clip_id: clipAtPlayhead.id, at: playhead, new_id: newId("clip") }) : undefined),
    [clipAtPlayhead, playhead, run],
  );

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      if (["INPUT", "SELECT", "TEXTAREA"].includes(target.tagName) && target.getAttribute("type") !== "range") return;
      if (target.closest("dialog")) return;
      const key = event.key.toLowerCase();
      const ctrl = event.ctrlKey || event.metaKey;
      if (ctrl && key === "z" && !event.shiftKey) {
        event.preventDefault();
        void undo();
      } else if (ctrl && (key === "y" || (key === "z" && event.shiftKey))) {
        event.preventDefault();
        void redo();
      } else if (ctrl || event.altKey) {
        return;
      } else if (event.key === "Delete" && selectedClip) {
        event.preventDefault();
        void run("delete_clip", { clip_id: selectedClip, ripple: event.shiftKey });
        setSelectedClip(null);
      } else if (key === "c") {
        void splitAtPlayhead();
      } else if (event.key === " " && (target.tagName !== "BUTTON" || target.closest(".transport, .tl-scroll"))) {
        event.preventDefault();
        if (mode === "program") setPlaying((p) => !p);
      }
    };
    const onKeyUp = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      if (event.key === " " && target.tagName === "BUTTON" && target.closest(".transport, .tl-scroll")) event.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("keyup", onKeyUp);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("keyup", onKeyUp);
    };
  });

  return (
    <div className="editor">
      <header className="topbar">
        <h1>{t("appTitle")}</h1>
        <span className="project-name" title={project.name}>
          {t("project")}: {project.name}
        </span>
        <div className="topbar-actions">
          <button onClick={() => void guard(async () => { await api.saveProject(); setMessage(t("saved")); return undefined; })}>{t("save")}</button>
          <button onClick={() => setDialog("tools")}>{t("toolsMenu")}</button>
          <button onClick={onClose}>{t("closeProject")}</button>
          <label className="inline">
            {t("language")}
            <select value={lang} onChange={(e) => setLang(e.target.value as Lang)}>
              {Object.entries(LANGS).map(([code, label]) => (
                <option key={code} value={code} lang={code}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <button className="primary" onClick={() => setDialog("export")}>
            {t("export")}
          </button>
        </div>
        <p className="statusline" role="status" aria-live="polite">
          {message}
        </p>
      </header>

      <MediaBin
        media={media}
        selected={selectedMedia}
        onSelect={(m) => {
          setSelectedMedia(m);
          setPlaying(false);
          setMode("source");
        }}
        onAdd={(m) => void insertMedia(m)}
        onImported={(m) => {
          setSelectedMedia(m);
          setPlaying(false);
          setMode("source");
          void refreshMedia();
        }}
        onError={fail}
      />

      <Monitor
        timeline={timeline}
        media={media}
        selectedMedia={selectedMedia}
        mode={mode}
        playhead={playhead}
        playing={playing}
        fps={fps}
        onPlayhead={setPlayhead}
        onPlaying={setPlaying}
        onSeek={seek}
        onBackToProgram={() => setMode("program")}
      />

      <TimelineView
        timeline={timeline}
        media={media}
        fps={fps}
        playhead={playhead}
        selectedClip={selectedClip}
        canCut={clipAtPlayhead !== null}
        onSelect={setSelectedClip}
        onSeek={seek}
        onCommand={(op, args) => void run(op, args)}
        onNewId={newId}
        onUndo={() => void undo()}
        onRedo={() => void redo()}
        onSplit={() => void splitAtPlayhead()}
        onDropMedia={(mediaId, trackId, frame) => {
          const m = media.find((x) => x.id === mediaId);
          if (m) void insertMedia(m, trackId, frame);
        }}
        onError={fail}
      />

      <aside className="rightcol">
        <Inspector timeline={timeline} media={media} clipId={selectedClip} fps={fps} onCommand={(op, args) => void run(op, args)} onDeselect={() => setSelectedClip(null)} />
        <AssistantDock timeline={timeline} media={media} selectedClip={selectedClip} onTimeline={setTimeline} onError={fail} />
      </aside>

      <ExportDialog open={dialog === "export"} duration={duration} onClose={() => setDialog(null)} onError={fail} />
      <ToolsDialog
        open={dialog === "tools"}
        selectedClip={selectedClip}
        selectedMedia={selectedMedia}
        onTimeline={setTimeline}
        onImported={(m) => {
          setSelectedMedia(m);
          void refreshMedia();
        }}
        onClose={() => setDialog(null)}
        onError={fail}
      />
    </div>
  );
}
