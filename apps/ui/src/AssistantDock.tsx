import type { Timeline } from "./api/client";
import { useI18n } from "./i18n";

export interface AssistantDockProps {
  timeline: Timeline | null;
  selectedClip: string | null;
  /** Para aplicar una línea de tiempo nueva devuelta por la API. */
  onTimeline: (timeline: Timeline) => void;
  onError: (error: unknown) => void;
}

/**
 * HUECO PARA EL CHAT DE IA (copiloto).
 *
 * Otra sesión entregará aquí el componente de chat. Para integrarlo basta con
 * REEMPLAZAR EL CONTENIDO DE ESTE ARCHIVO (mantén el nombre `AssistantDock` y las props);
 * `Editor.tsx` no necesita cambios.
 */
export function AssistantDock(props: AssistantDockProps) {
  void props; // las props son el contrato con el chat que lo reemplace
  const { t } = useI18n();
  return (
    <section className="panel assistant-dock" aria-labelledby="asistente" data-assistant-dock="placeholder">
      <div className="panel-head">
        <h2 id="asistente">{t("assistant")}</h2>
      </div>
      <p className="hint">{t("assistantSoon")}</p>
    </section>
  );
}
