import { useEffect, useState } from "react";
import type { Timeline } from "./api/client";
import { useI18n } from "./i18n";

type Kind = "off" | "waveform" | "vectorscope" | "histogram";

interface Props {
  frame: number;
  playing: boolean;
  timeline: Timeline | null;
}

/** Osciloscopios del fotograma renderizado (con correcciones); se refrescan al parar el cabezal. */
export function Scopes({ frame, playing, timeline }: Props) {
  const { t } = useI18n();
  const [kind, setKind] = useState<Kind>("off");
  const [shown, setShown] = useState(frame);
  const [revision, setRevision] = useState(0);

  useEffect(() => setRevision((r) => r + 1), [timeline]);

  useEffect(() => {
    if (playing) return;
    const id = window.setTimeout(() => setShown(frame), 300);
    return () => window.clearTimeout(id);
  }, [frame, playing]);

  return (
    <div className="scopes">
      <label>
        {t("scopes")}{" "}
        <select value={kind} onChange={(e) => setKind(e.target.value as Kind)} aria-label={t("scopes")}>
          <option value="off">{t("scopesOff")}</option>
          <option value="waveform">{t("scopeWaveform")}</option>
          <option value="vectorscope">{t("scopeVectorscope")}</option>
          <option value="histogram">{t("scopeHistogram")}</option>
        </select>
      </label>
      {kind !== "off" && (
        <img
          className="scope-image"
          data-testid="scope-image"
          alt={t("scopes")}
          src={`/v1/scopes?kind=${kind}&frame=${shown}&r=${revision}`}
        />
      )}
    </div>
  );
}
