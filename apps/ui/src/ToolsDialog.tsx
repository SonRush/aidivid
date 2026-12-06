import { useState } from "react";

import type { Media, Timeline } from "./api/client";
import { AIPanel } from "./AIPanel";
import { useI18n } from "./i18n";
import { ToolsPanel } from "./ToolsPanel";
import { useDialog } from "./useDialog";

interface Props {
  open: boolean;
  selectedClip: string | null;
  selectedMedia: Media | null;
  onTimeline: (timeline: Timeline) => void;
  onImported: (media: Media) => void;
  onClose: () => void;
  onError: (error: unknown) => void;
}

/** Menú de herramientas: revisar/compartir (QC, EDL, FCPXML, OTIO, silencios) e IA local. */
export function ToolsDialog({ open, selectedClip, selectedMedia, onTimeline, onImported, onClose, onError }: Props) {
  const { t } = useI18n();
  const ref = useDialog(open);
  const [tab, setTab] = useState<"share" | "ai">("share");
  const fail = (m: string) => onError(m);
  return (
    <dialog ref={ref} className="dialog wide" aria-labelledby="tools-title" onClose={onClose}>
      <div className="dialog-head">
        <h2 id="tools-title">{t("toolsMenu")}</h2>
        <button onClick={onClose}>{t("closeDialog")}</button>
      </div>
      <div role="tablist" aria-label={t("toolsMenu")} className="tabs">
        <button role="tab" id="tab-share" aria-selected={tab === "share"} aria-controls="panel-share" onClick={() => setTab("share")}>
          {t("tools")}
        </button>
        <button role="tab" id="tab-ai" aria-selected={tab === "ai"} aria-controls="panel-ai" onClick={() => setTab("ai")}>
          {t("aiTools")}
        </button>
      </div>
      <div role="tabpanel" id="panel-share" aria-labelledby="tab-share" hidden={tab !== "share"}>
        <ToolsPanel selectedClip={selectedClip} onTimeline={onTimeline} onError={fail} />
      </div>
      <div role="tabpanel" id="panel-ai" aria-labelledby="tab-ai" hidden={tab !== "ai"}>
        <AIPanel selected={selectedMedia} onImported={onImported} onError={fail} />
      </div>
    </dialog>
  );
}
