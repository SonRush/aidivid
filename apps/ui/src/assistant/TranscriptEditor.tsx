import { useState } from "react";

import type { Proposal, Timeline, TranscriptWords } from "../api/client";
import "./assistant.css";
import { defaultClient, type AssistantClient } from "./client";
import { useAssistantText } from "./AssistantPanel";
import type { AssistantLang } from "./strings";

export interface TranscriptEditorProps {
  /** Clip de la línea de tiempo cuyo audio se edita por texto. */
  clipId: string;
  /** Medio de ese clip (se transcribe una vez; el servidor lo guarda en caché). */
  mediaId: string;
  onTimelineChange: (timeline: Timeline) => void;
  onError?: (message: string) => void;
  lang?: AssistantLang;
  client?: AssistantClient;
}

/** Edición estilo Descript: seleccionar palabras y borrarlas recorta el clip (un Deshacer). */
export function TranscriptEditor(props: TranscriptEditorProps) {
  const text = useAssistantText(props.lang);
  const client = props.client ?? defaultClient;
  const [words, setWords] = useState<TranscriptWords | null>(null);
  const [anchor, setAnchor] = useState<number | null>(null);
  const [range, setRange] = useState<[number, number] | null>(null);
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [busy, setBusy] = useState(false);

  const guarded = async (work: () => Promise<void>) => {
    setBusy(true);
    try {
      await work();
    } catch (error) {
      props.onError?.(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  };

  const pick = (index: number) => {
    if (anchor === null) {
      setAnchor(index);
      setRange([index, index]);
    } else {
      setRange([Math.min(anchor, index), Math.max(anchor, index)]);
      setAnchor(null);
    }
    setProposal(null);
  };

  return (
    <section className="aia-panel" aria-labelledby="aia-tx-title">
      <h3 id="aia-tx-title">{text("transcriptTitle")}</h3>
      <p>{text("transcriptHelp")}</p>
      <button
        type="button"
        disabled={busy}
        onClick={() =>
          void guarded(async () => {
            setWords(await client.transcribeWords(props.mediaId));
            setRange(null);
            setProposal(null);
          })
        }
      >
        {text("transcriptLoad")}
      </button>
      {busy && <p role="status">{text("thinking")}</p>}
      {words && words.words.length === 0 && <p>{text("transcriptEmpty")}</p>}
      {words && words.words.length > 0 && (
        <p className="aia-words">
          {words.words.map((w) => {
            const on = range !== null && w.index >= range[0] && w.index <= range[1];
            return (
              <button key={w.index} type="button" className="aia-word" aria-pressed={on} onClick={() => pick(w.index)}>
                {w.text}
              </button>
            );
          })}
        </p>
      )}
      {words && range && (
        <p>
          {text("transcriptSelected")}: {range[1] - range[0] + 1}{" "}
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              void guarded(async () => {
                setProposal(
                  await client.proposeTranscriptEdit(props.clipId, words.word_count, [
                    { first: range[0], last: range[1] },
                  ]),
                );
              })
            }
          >
            {text("transcriptDelete")}
          </button>
        </p>
      )}
      {proposal && (
        <div className="aia-card">
          <h4>{proposal.title}</h4>
          <p>
            {text("saves")} {proposal.saved_frames} {text("frames")}
          </p>
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              void guarded(async () => {
                props.onTimelineChange(await client.applyProposal(proposal.id));
                setProposal(null);
                setWords(null);
                setRange(null);
              })
            }
          >
            {text("applyAll")}
          </button>
          <button type="button" disabled={busy} onClick={() => setProposal(null)}>
            {text("discard")}
          </button>
        </div>
      )}
    </section>
  );
}
