import { useRef, useState } from "react";

import { api, type Media } from "./api/client";
import { useI18n } from "./i18n";

export const MEDIA_MIME = "application/x-aidivid-media";

interface Props {
  media: Media[];
  selected: Media | null;
  onSelect: (media: Media) => void;
  onAdd: (media: Media) => void;
  onImported: (media: Media) => void;
  onError: (error: unknown) => void;
}

/** Biblioteca de medios: miniaturas, importar (botón o arrastrando archivos) y arrastrar a la línea de tiempo. */
export function MediaBin({ media, selected, onSelect, onAdd, onImported, onError }: Props) {
  const { t } = useI18n();
  const [uploading, setUploading] = useState("");
  const [over, setOver] = useState(false);
  const [path, setPath] = useState("");
  const input = useRef<HTMLInputElement>(null);

  const upload = async (files: File[]) => {
    for (const file of files) {
      setUploading(file.name);
      try {
        onImported(await api.uploadMedia(file));
      } catch (error) {
        onError(error);
      } finally {
        setUploading("");
      }
    }
  };

  const label = (m: Media) => `${m.kind} · ${m.duration_s?.toFixed(1) ?? "?"} s`;

  return (
    <section
      className={over ? "panel media dropzone over" : "panel media dropzone"}
      aria-labelledby="medios"
      onDragOver={(e) => {
        if (e.dataTransfer.types.includes("Files")) {
          e.preventDefault();
          setOver(true);
        }
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        setOver(false);
        if (e.dataTransfer.files.length > 0) {
          e.preventDefault();
          void upload(Array.from(e.dataTransfer.files));
        }
      }}
    >
      <div className="panel-head">
        <h2 id="medios">{t("mediaBin")}</h2>
        <button className="primary" disabled={uploading !== ""} onClick={() => input.current?.click()}>
          {t("importFiles")}
        </button>
        <input
          ref={input}
          type="file"
          multiple
          hidden
          aria-label={t("pickFiles")}
          accept="video/*,audio/*,image/*"
          onChange={(e) => {
            const chosen = Array.from(e.target.files ?? []);
            e.target.value = "";
            void upload(chosen);
          }}
        />
      </div>
      <p className="hint">{over ? t("dropActive") : media.length === 0 ? t("dropHint") : t("dragHint")}</p>
      {uploading && (
        <p role="status">
          {t("uploading")}: {uploading}…
        </p>
      )}
      <ul className="media-grid">
        {media.map((m) => (
          <li
            key={m.id}
            className={m.id === selected?.id ? "media-card selected" : "media-card"}
            draggable
            onDragStart={(e) => {
              e.dataTransfer.setData(MEDIA_MIME, m.id);
              e.dataTransfer.effectAllowed = "copy";
            }}
          >
            <button className="media-pick" aria-pressed={m.id === selected?.id} onClick={() => onSelect(m)} onDoubleClick={() => onAdd(m)}>
              {m.kind !== "audio" ? (
                <img src={api.thumbnailUrl(m.id)} alt={`${t("thumbnailOf")} ${m.kind}`} draggable={false} />
              ) : (
                <span className="audio-thumb" aria-hidden="true">
                  ♪
                </span>
              )}
              <span className="media-label">{label(m)}</span>
            </button>
            <button className="media-add" aria-label={`${t("addToTimeline")}: ${label(m)}`} title={t("addToTimeline")} onClick={() => onAdd(m)}>
              +
            </button>
          </li>
        ))}
      </ul>
      <details>
        <summary>{t("mediaAdvanced")}</summary>
        <label>
          {t("mediaPath")}
          <input value={path} onChange={(e) => setPath(e.target.value)} />
        </label>
        <button
          disabled={path.trim() === ""}
          onClick={() => {
            api
              .importMedia(path.trim())
              .then(onImported)
              .catch(onError);
          }}
        >
          {t("import")}
        </button>
      </details>
    </section>
  );
}
