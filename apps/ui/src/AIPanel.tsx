import { useEffect, useState, type ReactNode } from "react";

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

/** Texto claro para cada archivo que genera la separación de voz. */
function fileLabel(path: string): Key | null {
  if (path.endsWith("-solo-voz.mp4")) return "fileVideoVoice";
  if (path.endsWith("-sin-voz.mp4")) return "fileVideoRest";
  if (path.endsWith("-voz.wav")) return "fileVoice";
  if (path.endsWith("-otros.wav")) return "fileRest";
  return null;
}

interface ToolProps {
  id: string;
  title: Key;
  help: Key;
  /** Razón visible por la que no se puede usar ahora (o `undefined` si está lista). */
  blocked: string | undefined;
  children: ReactNode;
}

function Tool({ id, title, help, blocked, children }: ToolProps) {
  const { t } = useI18n();
  return (
    <div role="group" aria-labelledby={id} className="tool">
      <h3 id={id}>{t(title)}</h3>
      <p>{t(help)}</p>
      {children}
      {blocked && <p className="blocked">{blocked}</p>}
    </div>
  );
}

/** Herramientas de IA local: cada una explica qué hace y por qué no está lista si no lo está. */
export function AIPanel({ selected, onImported, onError }: Props) {
  const { t } = useI18n();
  const [status, setStatus] = useState<AIStatus | null>(null);
  const [query, setQuery] = useState("");
  const [text, setText] = useState("");
  const [hits, setHits] = useState<Hit[]>([]);
  const [files, setFiles] = useState<string[]>([]);
  const [busy, setBusy] = useState("");

  useEffect(() => {
    void api.aiStatus().then(setStatus, () => setStatus(null));
  }, []);

  const guard = async (name: string, action: () => Promise<void>) => {
    setBusy(name);
    try {
      await action();
    } catch (error) {
      onError(error instanceof Error ? error.message : t("unknownError"));
    } finally {
      setBusy("");
    }
  };

  const noModel = t("aiNoModel");
  const needMedia = selected ? undefined : t("selectMediaFirst");
  const isImage = selected?.kind === "image";

  const searchBlocked = !status?.visual_search
    ? noModel
    : needMedia ?? (query.trim() === "" ? t("aiNeedQuery") : undefined);
  const stemsBlocked = !status?.stems ? noModel : needMedia;
  const bgBlocked = !status?.background_removal
    ? noModel
    : needMedia ?? (isImage ? undefined : t("aiNeedImage"));
  const speechBlocked = !status?.speech
    ? t("aiNoPiper")
    : text.trim() === ""
      ? t("aiNeedText")
      : undefined;

  return (
    <section aria-labelledby="ia-local">
      <h2 id="ia-local">{t("aiTools")}</h2>
      <p>{t("aiLocalNote")}</p>
      {selected ? (
        <p>
          {t("selectedMedia")}: {selected.kind} · {selected.duration_s?.toFixed(1) ?? "?"} s
        </p>
      ) : (
        <p>{t("selectMediaHint")}</p>
      )}

      <Tool id="t-buscar" title="visualSearch" help="visualHelp" blocked={searchBlocked}>
        <label>
          {t("visualQuery")}
          <input value={query} maxLength={200} onChange={(e) => setQuery(e.target.value)} />
        </label>
        <button
          disabled={busy !== "" || !!searchBlocked}
          onClick={() =>
            void guard("search", async () => {
              if (selected) setHits((await api.searchVisual(selected.id, query.trim())).hits);
            })
          }
        >
          {t("visualSearch")}
        </button>
        {hits.length > 0 && (
          <ol aria-label={t("visualResults")}>
            {hits.map((h) => (
              <li key={h.seconds}>
                {t("visualAt")} {h.seconds.toFixed(1)} s ({(h.score * 100).toFixed(0)} %)
              </li>
            ))}
          </ol>
        )}
      </Tool>

      <Tool id="t-stems" title="splitStems" help="stemsHelp" blocked={stemsBlocked}>
        <button
          disabled={busy !== "" || !!stemsBlocked}
          onClick={() =>
            void guard("stems", async () => {
              if (selected) setFiles((await api.separateStems(selected.id)).files);
            })
          }
        >
          {busy === "stems" ? t("working") : t("splitStems")}
        </button>
      </Tool>

      <Tool id="t-fondo" title="removeBackground" help="bgHelp" blocked={bgBlocked}>
        <button
          disabled={busy !== "" || !!bgBlocked}
          onClick={() =>
            void guard("bg", async () => {
              if (selected) setFiles((await api.removeBackground(selected.id)).files);
            })
          }
        >
          {busy === "bg" ? t("working") : t("removeBackground")}
        </button>
      </Tool>

      <Tool id="t-voz" title="makeSpeech" help="speechHelp" blocked={speechBlocked}>
        <label>
          {t("speechText")}
          <textarea rows={3} value={text} maxLength={5000} onChange={(e) => setText(e.target.value)} />
        </label>
        <button
          disabled={busy !== "" || !!speechBlocked}
          onClick={() =>
            void guard("speech", async () => {
              setFiles((await api.synthesizeSpeech(text.trim())).files);
            })
          }
        >
          {busy === "speech" ? t("working") : t("makeSpeech")}
        </button>
      </Tool>

      {files.length > 0 && (
        <div role="status">
          <p>{t("aiGenerated")}</p>
          <ul>
            {files.map((file) => (
              <li key={file}>
                {fileLabel(file) ? <strong>{t(fileLabel(file) as Key)}</strong> : null}{" "}
                <code>{shortName(file)}</code>{" "}
                <button
                  disabled={busy !== ""}
                  onClick={() =>
                    void guard("import", async () => onImported(await api.importMedia(file)))
                  }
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
