import { useEffect, useRef, useState } from "react";

import { api, type ExportJob, type ExportProfile } from "./api/client";
import { useI18n } from "./i18n";
import { useDialog } from "./useDialog";

interface Props {
  open: boolean;
  duration: number;
  onClose: () => void;
  onError: (error: unknown) => void;
}

/** Diálogo de exportación: nombre de archivo y perfil; la salida va a `<proyecto>/exports/`. */
export function ExportDialog({ open, duration, onClose, onError }: Props) {
  const { t } = useI18n();
  const ref = useDialog(open);
  const timer = useRef<number | undefined>(undefined);
  const [profiles, setProfiles] = useState<ExportProfile[]>([]);
  const [profile, setProfile] = useState("mp4-h264");
  const [output, setOutput] = useState("");
  const [job, setJob] = useState<ExportJob | null>(null);

  useEffect(() => {
    api.profiles().then(setProfiles).catch(() => undefined);
    return () => window.clearInterval(timer.current);
  }, []);

  const start = async () => {
    try {
      const created = await api.createExport(profile, output.trim(), false);
      setJob(created);
      window.clearInterval(timer.current);
      timer.current = window.setInterval(() => {
        void api.getExport(created.id).then((current) => {
          setJob(current);
          if (["done", "failed", "cancelled"].includes(current.status)) window.clearInterval(timer.current);
        });
      }, 500);
    } catch (error) {
      onError(error);
    }
  };

  return (
    <dialog ref={ref} className="dialog" aria-labelledby="export-title" onClose={onClose}>
      <h2 id="export-title">{t("exportDialogTitle")}</h2>
      <p>{t("exportHelp")}</p>
      <label>
        {t("profile")}
        <select value={profile} onChange={(e) => setProfile(e.target.value)}>
          {profiles.map((p) => (
            <option key={p.id} value={p.id} disabled={!p.available}>
              {p.label}
              {p.available ? "" : ` ${t("unavailable")}`}
            </option>
          ))}
        </select>
      </label>
      <label>
        {t("outputFile")}
        <input value={output} onChange={(e) => setOutput(e.target.value)} />
      </label>
      {duration === 0 && <p className="blocked">{t("exportNeedClips")}</p>}
      <div className="row">
        <button className="primary" onClick={() => void start()} disabled={!output.trim() || duration === 0} title={duration === 0 ? t("exportNeedClips") : undefined}>
          {t("export")}
        </button>
        <button onClick={onClose}>{t("closeDialog")}</button>
      </div>
      {job && (
        <div role="status" aria-live="polite">
          <progress max={1} value={job.progress} aria-label={t("progress")} /> {job.status}
          {job.error ? `: ${job.error}` : ""}
          {job.status === "done" && job.output ? ` — ${t("exportSaved")}: ${job.output}` : ""}
          {job.status === "running" && <button onClick={() => void api.cancelExport(job.id)}>{t("cancel")}</button>}
        </div>
      )}
    </dialog>
  );
}
