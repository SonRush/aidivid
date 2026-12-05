import { useCallback, useEffect, useState } from "react";

import { api, type Media, type Project } from "./api/client";
import { TimelineEditor } from "./TimelineEditor";

export function App() {
  const [project, setProject] = useState<Project | null>(null);
  const [media, setMedia] = useState<Media[]>([]);
  const [selected, setSelected] = useState<Media | null>(null);
  const [message, setMessage] = useState("");
  const [folder, setFolder] = useState("");
  const [name, setName] = useState("Mi proyecto");
  const [path, setPath] = useState("");

  useEffect(() => {
    if (api.hasToken) void api.startSession().catch((e: Error) => setMessage(e.message));
  }, []);

  const run = useCallback(async (action: () => Promise<void>) => {
    setMessage("");
    try {
      await action();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Error desconocido");
    }
  }, []);

  const refresh = useCallback(async () => setMedia(await api.listMedia()), []);

  if (!api.hasToken) {
    return (
      <main>
        <h1>AIDivid</h1>
        <p role="alert">
          Falta el token de sesión. Abre la dirección que imprime <code>aidivid run</code>.
        </p>
      </main>
    );
  }

  return (
    <main>
      <h1>AIDivid</h1>
      <p aria-live="polite" role="status">
        {message}
      </p>

      <section aria-labelledby="proyecto">
        <h2 id="proyecto">Proyecto {project ? `— ${project.name}` : ""}</h2>
        <label>
          Carpeta del proyecto
          <input value={folder} onChange={(e) => setFolder(e.target.value)} />
        </label>
        <label>
          Nombre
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
          Crear
        </button>
        <button
          onClick={() =>
            void run(async () => {
              setProject(await api.openProject(folder));
              await refresh();
            })
          }
        >
          Abrir
        </button>
        <button disabled={!project} onClick={() => void run(() => api.saveProject())}>
          Guardar
        </button>
      </section>

      {project && (
        <section aria-labelledby="medios">
          <h2 id="medios">Medios</h2>
          <label>
            Ruta absoluta del archivo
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
            Importar
          </button>
          <ul>
            {media.map((m) => (
              <li key={m.id}>
                <button onClick={() => setSelected(m)}>
                  {m.kind !== "audio" && (
                    <img src={api.thumbnailUrl(m.id)} alt={`Miniatura de ${m.kind}`} width={160} />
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

      {project && <TimelineEditor key={project.id} media={media} selectedMedia={selected} onError={setMessage} />}

      {selected && (
        <section aria-labelledby="monitor">
          <h2 id="monitor">Monitor</h2>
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
