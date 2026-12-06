import { useRef, useState, type FormEvent } from "react";

import type { Media, Plan, PlanStep, Proposal, Timeline } from "../api/client";
import { useI18n } from "../i18n";
import "./assistant.css";
import { defaultClient, type AssistantClient } from "./client";
import { STRINGS, type AssistantKey, type AssistantLang } from "./strings";

export interface AssistantPanelProps {
  /** Se llama con la línea de tiempo resultante tras aplicar un plan o una propuesta. */
  onTimelineChange: (timeline: Timeline) => void;
  /** Errores del servidor (ya con texto legible). Si falta, se muestran en el chat. */
  onError?: (message: string) => void;
  /** Medios del proyecto: habilitan «primer corte automático». */
  media?: Media[];
  /** Línea de tiempo actual: solo se usa para mostrar duraciones en segundos. */
  timeline?: Timeline | null;
  /** `false` si no hay LLM local (ver `AIStatus.llm`): se muestra el motivo y se bloquea. */
  llmAvailable?: boolean;
  /** Idioma; por defecto el de la aplicación. */
  lang?: AssistantLang;
  /** Cliente de API; por defecto el de la aplicación. */
  client?: AssistantClient;
}

type Status = "pending" | "applied" | "discarded";

interface Message {
  id: number;
  role: "user" | "assistant";
  text?: string;
  plan?: Plan;
  proposal?: Proposal;
  status?: Status;
}

export function useAssistantText(lang?: AssistantLang) {
  const app = useI18n();
  const chosen: AssistantLang = lang ?? app.lang;
  return (key: AssistantKey) => STRINGS[chosen][key];
}

function message(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function Duration(props: { frames: number; timeline?: Timeline | null; text: (k: AssistantKey) => string }) {
  const fps = props.timeline ? props.timeline.fps.num / props.timeline.fps.den : null;
  return fps
    ? `${(props.frames / fps).toFixed(1)} ${props.text("seconds")}`
    : `${props.frames} ${props.text("frames")}`;
}

interface CardCommon {
  timeline?: Timeline | null;
  text: (k: AssistantKey) => string;
  busy: boolean;
}

function ProposalCard(
  props: CardCommon & {
    proposal: Proposal;
    status: Status;
    onApply: () => void;
    onDiscard: () => void;
  },
) {
  const { proposal: p, text, timeline } = props;
  return (
    <section className="aia-card" aria-label={p.title}>
      <h4>{p.title}</h4>
      <p>
        {text("before")}: <Duration frames={p.duration_before} timeline={timeline} text={text} /> →{" "}
        {text("after")}: <Duration frames={p.duration_after} timeline={timeline} text={text} /> (
        {text("saves")} <Duration frames={p.saved_frames} timeline={timeline} text={text} />)
      </p>
      <p className="aia-cmds">{p.commands.map((c) => c.op).join(" · ")}</p>
      {props.status === "pending" ? (
        <div className="aia-actions">
          <button type="button" onClick={props.onApply} disabled={props.busy}>
            {text("applyAll")}
          </button>
          <button type="button" onClick={props.onDiscard} disabled={props.busy}>
            {text("discard")}
          </button>
        </div>
      ) : (
        <p role="status">{props.status === "applied" ? text("applied") : text("discarded")}</p>
      )}
    </section>
  );
}

function OfferCard(props: { step: PlanStep; client: AssistantClient; text: (k: AssistantKey) => string; onError: (m: string) => void }) {
  const { step, text } = props;
  const [state, setState] = useState<"idle" | "running" | "done">("idle");
  const [files, setFiles] = useState<string[]>([]);
  const run = async () => {
    if (!step.offer) return;
    setState("running");
    try {
      setFiles(await props.client.runOffer(step.offer.action, step.offer.media_id ?? null, step.offer.text ?? null));
      setState("done");
    } catch (error) {
      props.onError(message(error));
      setState("idle");
    }
  };
  return (
    <li className="aia-step aia-offer">
      <strong>{step.title}</strong> — {text("offerTitle")}
      <div>
        {state === "idle" && (
          <button type="button" onClick={() => void run()}>
            {text("offerConfirm")}
          </button>
        )}
        {state === "running" && <span role="status">{text("offerRunning")}</span>}
        {state === "done" && (
          <div role="status">
            {text("offerDone")}
            <ul>
              {files.map((f) => (
                <li key={f}>{f}</li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </li>
  );
}

function PlanCard(
  props: CardCommon & {
    plan: Plan;
    status: Status;
    client: AssistantClient;
    onApply: (through?: number) => void;
    onDiscard: () => void;
    onError: (m: string) => void;
  },
) {
  const { plan, text, timeline } = props;
  const pending = props.status === "pending";
  return (
    <section className="aia-card" aria-label={text("stepsTitle")}>
      <h4>{text("stepsTitle")}</h4>
      {plan.warnings.map((w) => (
        <p key={w} className="aia-warning" role="alert">
          {text("warning")}: {w}
        </p>
      ))}
      <ol className="aia-steps">
        {plan.steps.map((step, index) =>
          step.kind === "offer" ? (
            <OfferCard key={index} step={step} client={props.client} text={text} onError={props.onError} />
          ) : (
            <li key={index} className="aia-step">
              <strong>{step.title}</strong>
              <div>{step.summary}</div>
              <div className="aia-dur">
                <Duration frames={step.duration_before} timeline={timeline} text={text} /> →{" "}
                <Duration frames={step.duration_after} timeline={timeline} text={text} />
              </div>
              {pending && plan.steps.length > 1 && index < plan.steps.length - 1 && (
                <button type="button" disabled={props.busy} onClick={() => props.onApply(index + 1)}>
                  {text("applyUpTo")}
                </button>
              )}
            </li>
          ),
        )}
      </ol>
      {plan.skipped.length > 0 && (
        <details>
          <summary>{text("skippedTitle")}</summary>
          <ul>
            {plan.skipped.map((s, i) => (
              <li key={i}>
                {s.tool}: {s.reason}
              </li>
            ))}
          </ul>
        </details>
      )}
      <p>
        {text("before")}: <Duration frames={plan.duration_before} timeline={timeline} text={text} /> →{" "}
        {text("after")}: <Duration frames={plan.duration_after} timeline={timeline} text={text} />
      </p>
      {pending ? (
        <div className="aia-actions">
          <button type="button" disabled={props.busy || plan.steps.every((s) => s.kind === "offer")} onClick={() => props.onApply()}>
            {text("applyAll")}
          </button>
          <button type="button" disabled={props.busy} onClick={props.onDiscard}>
            {text("discard")}
          </button>
        </div>
      ) : (
        <p role="status">{props.status === "applied" ? text("applied") : text("discarded")}</p>
      )}
    </section>
  );
}

/**
 * Chat del asistente de edición. Independiente: no toca el resto de la UI; el host lo monta
 * (p. ej. en `AssistantDock`) y recibe la línea de tiempo nueva por `onTimelineChange`.
 */
export function AssistantPanel(props: AssistantPanelProps) {
  const text = useAssistantText(props.lang);
  const client = props.client ?? defaultClient;
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [target, setTarget] = useState("60");
  const nextId = useRef(1);
  const blocked = props.llmAvailable === false ? text("noModel") : undefined;

  const push = (m: Omit<Message, "id">): number => {
    const id = nextId.current++;
    setMessages((all) => [...all, { ...m, id }]);
    return id;
  };
  const patch = (id: number, change: Partial<Message>) =>
    setMessages((all) => all.map((m) => (m.id === id ? { ...m, ...change } : m)));
  const fail = (error: unknown) => {
    const detail = message(error);
    if (props.onError) props.onError(detail);
    else push({ role: "assistant", text: `${text("errorPrefix")}: ${detail}` });
  };
  const guarded = async (work: () => Promise<void>) => {
    setBusy(true);
    try {
      await work();
    } catch (error) {
      fail(error);
    } finally {
      setBusy(false);
    }
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const request = draft.trim();
    if (!request || busy || blocked) return;
    setDraft("");
    push({ role: "user", text: request });
    void guarded(async () => {
      push({ role: "assistant", plan: await client.planEdit(request), status: "pending" });
    });
  };

  const applyPlan = (m: Message, through?: number) =>
    void guarded(async () => {
      if (!m.plan) return;
      props.onTimelineChange(await client.applyPlan(m.plan.id, through));
      patch(m.id, { status: "applied" });
    });
  const discardPlan = (m: Message) =>
    void guarded(async () => {
      if (!m.plan) return;
      await client.discardPlan(m.plan.id);
      patch(m.id, { status: "discarded" });
    });
  const applyProposal = (m: Message) =>
    void guarded(async () => {
      if (!m.proposal) return;
      props.onTimelineChange(await client.applyProposal(m.proposal.id));
      patch(m.id, { status: "applied" });
    });

  const firstCut = () => {
    const ids = (props.media ?? []).filter((x) => x.kind === "video").map((x) => x.id);
    const seconds = Number(target);
    if (ids.length === 0 || !(seconds >= 1) || busy) return;
    void guarded(async () => {
      push({ role: "assistant", proposal: await client.proposeFirstCut(ids, seconds), status: "pending" });
    });
  };

  return (
    <section className="aia-panel" aria-labelledby="aia-title">
      <h2 id="aia-title">{text("title")}</h2>
      <div className="aia-log" role="log" aria-live="polite">
        {messages.length === 0 && <p className="aia-intro">{text("intro")}</p>}
        {messages.map((m) => (
          <div key={m.id} className={`aia-msg aia-${m.role}`}>
            <strong>{m.role === "user" ? text("you") : text("assistant")}</strong>
            {m.text && <p>{m.text}</p>}
            {m.plan && m.status && (
              <PlanCard
                plan={m.plan}
                status={m.status}
                client={client}
                timeline={props.timeline}
                text={text}
                busy={busy}
                onApply={(through) => applyPlan(m, through)}
                onDiscard={() => discardPlan(m)}
                onError={fail}
              />
            )}
            {m.proposal && m.status && (
              <ProposalCard
                proposal={m.proposal}
                status={m.status}
                timeline={props.timeline}
                text={text}
                busy={busy}
                onApply={() => applyProposal(m)}
                onDiscard={() => patch(m.id, { status: "discarded" })}
              />
            )}
          </div>
        ))}
        {busy && (
          <p role="status" className="aia-progress">
            <span className="aia-spinner" aria-hidden="true" /> {text("thinking")}
          </p>
        )}
      </div>
      <form onSubmit={submit} className="aia-form" aria-busy={busy}>
        <label htmlFor="aia-input" className="aia-sr">
          {text("placeholder")}
        </label>
        <textarea
          id="aia-input"
          value={draft}
          maxLength={1000}
          rows={2}
          placeholder={text("placeholder")}
          disabled={busy || blocked !== undefined}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) submit(e);
          }}
        />
        <button type="submit" disabled={busy || !draft.trim() || blocked !== undefined}>
          {text("send")}
        </button>
        {blocked && <p className="aia-warning">{blocked}</p>}
      </form>
      {props.media !== undefined && (
        <details className="aia-quick">
          <summary>{text("quickTitle")}</summary>
          <p>{text("quickHelp")}</p>
          <label>
            {text("quickSeconds")}{" "}
            <input type="number" min={1} max={3600} value={target} onChange={(e) => setTarget(e.target.value)} />
          </label>
          <button type="button" onClick={firstCut} disabled={busy || props.media.every((x) => x.kind !== "video")}>
            {text("quickRun")}
          </button>
          {props.media.every((x) => x.kind !== "video") && <p className="aia-warning">{text("quickNoMedia")}</p>}
        </details>
      )}
    </section>
  );
}
