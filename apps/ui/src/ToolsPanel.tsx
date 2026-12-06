import { useState } from "react";

import { api, type Proposal, type QCReport, type Timeline } from "./api/client";
import { useI18n } from "./i18n";

interface Props {
  selectedClip: string | null;
  onTimeline: (timeline: Timeline) => void;
  onError: (message: string) => void;
}

function download(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}

/** QC, intercambio y propuestas de IA con revisión: nada se aplica sin pulsar «Aplicar». */
export function ToolsPanel({ selectedClip, onTimeline, onError }: Props) {
  const { t } = useI18n();
  const [report, setReport] = useState<QCReport | null>(null);
  const [proposal, setProposal] = useState<Proposal | null>(null);

  const guard = async (action: () => Promise<void>) => {
    try {
      await action();
    } catch (error) {
      onError(error instanceof Error ? error.message : t("unknownError"));
    }
  };

  return (
    <section aria-labelledby="herramientas">
      <h3 id="herramientas">{t("tools")}</h3>
      <p>{t("toolsHelp")}</p>
      <ul>
        <li>{t("qcHelp")}</li>
        <li>{t("edlHelp")}</li>
        <li>{t("fcpxmlHelp")}</li>
        <li>{t("otioHelp")}</li>
        <li>{t("silenceHelp")}</li>
      </ul>
      <button onClick={() => void guard(async () => setReport(await api.qc()))}>{t("qc")}</button>
      {(["edl", "fcpxml", "otio"] as const).map((format) => (
        <button
          key={format}
          onClick={() =>
            void guard(async () => {
              const file = await api.interchange(format);
              download(file.filename, file.text);
            })
          }
        >
          {t(format === "edl" ? "exportEdl" : format === "fcpxml" ? "exportFcpxml" : "exportOtio")}
        </button>
      ))}
      <button
        disabled={!selectedClip}
        title={selectedClip ? undefined : t("selectClipFirst")}
        onClick={() =>
          void guard(async () => {
            if (selectedClip) setProposal(await api.proposeSilence(selectedClip));
          })
        }
      >
        {t("suggestSilence")}
      </button>

      {report && (
        <div role="status">
          {report.issues.length === 0 ? (
            <p>{t("qcOk")}</p>
          ) : (
            <>
              <p>{t("qcIssues")}:</p>
              <ul>
                {report.issues.map((issue) => (
                  <li key={`${issue.code}-${issue.message}`}>
                    [{issue.severity}] {issue.message}
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}

      {proposal && (
        <div role="group" aria-label={t("proposal")}>
          <p>
            {proposal.title}: {t("proposalSaves")} {proposal.saved_frames} {t("frames")} ·{" "}
            {proposal.commands.length} {t("proposalCommands")}
          </p>
          <button
            onClick={() =>
              void guard(async () => {
                onTimeline(await api.applyProposal(proposal.id));
                setProposal(null);
              })
            }
          >
            {t("apply")}
          </button>
          <button onClick={() => setProposal(null)}>{t("discard")}</button>
        </div>
      )}
    </section>
  );
}
