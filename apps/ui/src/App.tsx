import { useEffect, useState } from "react";

import { api, type Project } from "./api/client";
import { Editor } from "./Editor";
import { LANGS, useI18n, type Lang } from "./i18n";

/** Pantalla de inicio (crear/abrir proyecto). Con un proyecto abierto solo se ve el editor. */
export function App() {
  const { t, lang, setLang } = useI18n();
  const [project, setProject] = useState<Project | null>(null);
  const [message, setMessage] = useState("");
  const [folder, setFolder] = useState("");
  const [name, setName] = useState(t("defaultName"));
  const [fps, setFps] = useState("30");

  useEffect(() => {
    if (api.hasToken) void api.startSession().catch((e: Error) => setMessage(e.message));
  }, []);

  const run = async (action: () => Promise<Project>) => {
    setMessage("");
    try {
      setProject(await action());
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("unknownError"));
    }
  };

  if (!api.hasToken) {
    return (
      <main className="start">
        <h1>{t("appTitle")}</h1>
        <p role="alert">
          {t("missingToken")} <code>aidivid run</code>.
        </p>
      </main>
    );
  }

  if (project) return <Editor key={project.id} project={project} onClose={() => setProject(null)} />;

  return (
    <main className="start">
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
      <h2>{t("startTitle")}</h2>
      <p>{t("startHelp")}</p>
      <p>{t("howTo")}</p>
      <p aria-live="polite" role="status" className="error-text">
        {message}
      </p>
      <label>
        {t("projectFolder")}
        <input value={folder} onChange={(e) => setFolder(e.target.value)} aria-describedby="ayuda-carpeta" />
      </label>
      <small id="ayuda-carpeta">{t("projectFolderHelp")}</small>
      <label>
        {t("name")}
        <input value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      <label>
        {t("fpsLabel")}
        <select value={fps} onChange={(e) => setFps(e.target.value)} aria-describedby="ayuda-fps">
          {["23.976", "24", "25", "29.97", "30", "50", "59.94", "60"].map((v) => (
            <option key={v} value={v}>
              {v}
            </option>
          ))}
        </select>
      </label>
      <small id="ayuda-fps">{t("fpsHelp")}</small>
      <div className="row">
        <button className="primary" onClick={() => void run(() => api.createProject(folder, name, fps))}>
          {t("create")}
        </button>
        <button onClick={() => void run(() => api.openProject(folder))}>{t("open")}</button>
      </div>
    </main>
  );
}
