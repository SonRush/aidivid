import { useCallback, useEffect, useState } from "react";

import { api, type Media, type Project } from "./api/client";
import { AIPanel } from "./AIPanel";
import { LANGS, useI18n, type Lang } from "./i18n";
import { TimelineEditor } from "./TimelineEditor";

export function App() {
  const { t, lang, setLang } = useI18n();
  const [project, setProject] = useState<Project | null>(null);
  const [media, setMedia] = useState<Media[]>([]);
  const [selected, setSelected] = useState<Media | null>(null);
  const [message, setMessage] = useState("");
  const [folder, setFolder] = useState("");
  const [name, setName] = useState(t("defaultName"));
  const [path, setPath] = useState("");

  useEffect(() => {
    if (api.hasToken) void api.startSession().catch((e: Error) => setMessage(e.message));
  }, []);

  const run = useCallback(async (action: () => Promise<void>) => {
    setMessage("");
    try {
      await action();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("unknownError"));
    }
  }, [t]);

  const refresh = useCallback(async () => setMedia(await api.listMedia()), []);

  if (!api.hasToken) {
    return (
      <main>
        <h1>{t("appTitle")}</h1>
        <p role="alert">
          {t("missingToken")} <code>aidivid run</code>.
        </p>
      </main>
    );
  }

  return (
    <main>
      <h1>{t("appTitle")}</h1>
      <label>
        {t("language")}
        <select value={lang} onChange={(e) => setLang(e.target.value as Lang)}>
          {Object.entries(LANGS).map(([code, label]) => (
            <option key={code} value={code} lang={code}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <p aria-live="polite" role="status">
        {message}
      </p>

      <section aria-labelledby="proyecto">
        <h2 id="proyecto">{t("project")} {project ? `— ${project.name}` : ""}</h2>
        <label>
          {t("projectFolder")}
          <input value={folder} onChange={(e) => setFolder(e.target.value)} />
        </label>
        <label>
          {t("name")}
          <input value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <button
          onClick={() =>
            void run(async () => {
              setProject(await api.createProject(folder, name));
              await refresh();
            })
          }
        >
          {t("create")}
        </button>
        <button
          onClick={() =>
            void run(async () => {
              setProject(await api.openProject(folder));
              await refresh();
            })
          }
        >
          {t("open")}
        </button>
        <button disabled={!project} onClick={() => void run(() => api.saveProject())}>
          {t("save")}
        </button>
      </section>

      {project && (
        <section aria-labelledby="medios">
          <h2 id="medios">{t("media")}</h2>
          <label>
            {t("mediaPath")}
            <input value={path} onChange={(e) => setPath(e.target.value)} />
          </label>
          <button
            onClick={() =>
              void run(async () => {
                const imported = await api.importMedia(path);
                setSelected(imported);
                await refresh();
              })
            }
          >
            {t("import")}
          </button>
          <ul>
            {media.map((m) => (
              <li key={m.id}>
                <button onClick={() => setSelected(m)}>
                  {m.kind !== "audio" && (
                    <img src={api.thumbnailUrl(m.id)} alt={`${t("thumbnailOf")} ${m.kind}`} width={160} />
                  )}
                  <span>
                    {m.kind} · {m.duration_s?.toFixed(1) ?? "?"} s · {m.width ?? "-"}×{m.height ?? "-"}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {project && (
        <AIPanel
          selected={selected}
          onError={setMessage}
          onImported={(m) => {
            setSelected(m);
            void refresh();
          }}
        />
      )}

      {project && <TimelineEditor key={project.id} media={media} selectedMedia={selected} onError={setMessage} />}

      {selected && (
        <section aria-labelledby="monitor">
          <h2 id="monitor">{t("monitor")}</h2>
          {selected.kind === "audio" ? (
            <audio controls src={api.streamUrl(selected.id)} />
          ) : (
            <video controls width={640} src={api.streamUrl(selected.id)} />
          )}
        </section>
      )}
    </main>
  );
}
