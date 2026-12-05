import { useEffect, useState } from "react";

import { api, type AIStatus, type Media } from "./api/client";
import { useI18n, type Key } from "./i18n";

interface Props {
  selected: Media | null;
  onImported: (media: Media) => void;
  onError: (message: string) => void;
}

interface Hit {
  seconds: number;
  score: number;
}

const BACKSLASH = String.fromCharCode(92);

/** Últimos dos tramos de una ruta (Windows o POSIX), para mostrarla corta. */
function shortName(path: string): string {
  return path.split(BACKSLASH).join("/").split("/").slice(-2).join("/");
}

/** Herramientas de IA local: cada una se desactiva con una razón si falta su modelo. */
export function AIPanel({ selected, onImported, onError }: Props) {
  const { t } = useI18n();
  const [status, setStatus] = useState<AIStatus | null>(null);
  const [query, setQuery] = useState("");
  const [text, setText] = useState("");
  const [hits, setHits] = useState<Hit[]>([]);
  const [files, setFiles] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void api.aiStatus().then(setStatus, () => setStatus(null));
  }, []);

  const guard = async (action: () => Promise<void>) => {
    setBusy(true);
    try {
      await action();
    } catch (error) {
      onError(error instanceof Error ? error.message : t("unknownError"));
    } finally {
      setBusy(false);
    }
  };

  const reason = (available: boolean | undefined, needsMedia: boolean): string | undefined => {
    if (!available) return t("aiNoModel");
    if (needsMedia && !selected) return t("selectMediaFirst");
    return undefined;
  };
  const button = (
    label: Key,
    available: boolean | undefined,
    needsMedia: boolean,
    extra: boolean,
    action: () => Promise<void>,
  ) => {
    const why = reason(available, needsMedia);
    return (
      <button disabled={busy || !!why || !extra} title={why} onClick={() => void guard(action)}>
        {t(label)}
      </button>
    );
  };

  return (
    <section aria-labelledby="ia-local">
      <h2 id="ia-local">{t("aiTools")}</h2>
      <p>{t("aiLocalNote")}</p>

      <label>
        {t("visualQuery")}
        <input value={query} maxLength={200} onChange={(e) => setQuery(e.target.value)} />
      </label>
      {button("visualSearch", status?.visual_search, true, query.trim() !== "", async () => {
        if (!selected) return;
        setHits((await api.searchVisual(selected.id, query.trim())).hits);
      })}
      {hits.length > 0 && (
        <ol aria-label={t("visualResults")}>
          {hits.map((h) => (
            <li key={h.seconds}>
              {h.seconds.toFixed(1)} s · {(h.score * 100).toFixed(0)} %
            </li>
          ))}
        </ol>
      )}

      {button("splitStems", status?.stems, true, true, async () => {
        if (selected) setFiles((await api.separateStems(selected.id)).files);
      })}
      {button("removeBackground", status?.background_removal, true, selected?.kind === "image", async () => {
        if (selected) setFiles((await api.removeBackground(selected.id)).files);
      })}

      <label>
        {t("speechText")}
        <textarea value={text} maxLength={5000} onChange={(e) => setText(e.target.value)} />
      </label>
      {button("makeSpeech", status?.speech, false, text.trim() !== "", async () => {
        setFiles((await api.synthesizeSpeech(text.trim())).files);
      })}

      {files.length > 0 && (
        <div role="status">
          <p>{t("aiGenerated")}</p>
          <ul>
            {files.map((file) => (
              <li key={file}>
                <code>{shortName(file)}</code>{" "}
                <button
                  disabled={busy}
                  onClick={() => void guard(async () => onImported(await api.importMedia(file)))}
                >
                  {t("importResult")}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
