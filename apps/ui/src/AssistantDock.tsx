import { useEffect, useState } from "react";

import { api, type Media, type Timeline } from "./api/client";
import { AssistantPanel, TranscriptEditor } from "./assistant";
import { useI18n } from "./i18n";

export interface AssistantDockProps {
  timeline: Timeline | null;
  media: Media[];
  selectedClip: string | null;
  /** Para aplicar una línea de tiempo nueva devuelta por la API. */
  onTimeline: (timeline: Timeline) => void;
  onError: (error: unknown) => void;
}

/** Chat del asistente de IA y edición por transcripción del clip seleccionado. */
export function AssistantDock({ timeline, media, selectedClip, onTimeline, onError }: AssistantDockProps) {
  const { t, lang } = useI18n();
  const [llm, setLlm] = useState<boolean | undefined>(undefined);

  useEffect(() => {
    void api.aiStatus().then((s) => setLlm(s.llm), () => setLlm(false));
  }, []);

  const clip = timeline?.tracks.flatMap((track) => track.clips).find((c) => c.id === selectedClip);

  return (
    <section className="panel assistant-dock" aria-labelledby="asistente">
      <div className="panel-head">
        <h2 id="asistente">{t("assistant")}</h2>
      </div>
      <AssistantPanel
        lang={lang}
        media={media}
        timeline={timeline}
        llmAvailable={llm}
        onTimelineChange={onTimeline}
        onError={onError}
      />
      {clip && (
        <TranscriptEditor
          key={clip.id}
          lang={lang}
          clipId={clip.id}
          mediaId={clip.media_id}
          onTimelineChange={onTimeline}
          onError={onError}
        />
      )}
    </section>
  );
}
