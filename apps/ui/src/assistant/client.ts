import { api, type Media, type Plan, type Proposal, type Timeline, type TranscriptWords } from "../api/client";

/** Lo mínimo que el asistente necesita del servidor; se puede sustituir en pruebas. */
export interface AssistantClient {
  planEdit(request: string): Promise<Plan>;
  applyPlan(id: string, through?: number): Promise<Timeline>;
  discardPlan(id: string): Promise<void>;
  applyProposal(id: string): Promise<Timeline>;
  proposeFirstCut(mediaIds: string[], targetSeconds: number): Promise<Proposal>;
  transcribeWords(mediaId: string): Promise<TranscriptWords>;
  proposeTranscriptEdit(
    clipId: string,
    wordCount: number,
    ranges: { first: number; last: number }[],
  ): Promise<Proposal>;
  /** Ofertas que generan archivos: solo se llaman tras confirmar en la tarjeta. */
  runOffer(action: string, mediaId: string | null, text: string | null): Promise<string[]>;
}

export const defaultClient: AssistantClient = {
  planEdit: api.planEdit,
  applyPlan: api.applyPlan,
  discardPlan: async (id) => {
    await api.discardPlan(id);
  },
  applyProposal: api.applyProposal,
  proposeFirstCut: api.proposeFirstCut,
  transcribeWords: api.transcribeWords,
  proposeTranscriptEdit: api.proposeTranscriptEdit,
  runOffer: async (action, mediaId, text) => {
    if (action === "separate_voice" && mediaId) return (await api.separateStems(mediaId)).files;
    if (action === "remove_background" && mediaId) return (await api.removeBackground(mediaId)).files;
    if (action === "synthesize_speech" && text) return (await api.synthesizeSpeech(text)).files;
    throw new Error("offer");
  },
};

export type { Media };
