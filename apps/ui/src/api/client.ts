import type { components } from "./schema";

export type Media = components["schemas"]["Media"];
export type Project = components["schemas"]["Project"];
export type Timeline = components["schemas"]["Timeline"];
export type ExportJob = components["schemas"]["Export"];
export type ExportProfile = components["schemas"]["ExportProfile"];
export type Proposal = components["schemas"]["Proposal"];
export type Plan = components["schemas"]["Plan"];
export type PlanStep = components["schemas"]["PlanStep"];
export type TranscriptWords = components["schemas"]["TranscriptWords"];
export type QCReport = components["schemas"]["QCReport"];
export type AIStatus = components["schemas"]["AIStatus"];
export type InterchangeFile = components["schemas"]["InterchangeFile"];

/** El token vive solo en memoria: se lee del fragmento (#token=...) y se borra de la URL. */
function takeToken(): string {
  const params = new URLSearchParams(window.location.hash.slice(1));
  const token = params.get("token") ?? "";
  if (token) window.history.replaceState(null, "", window.location.pathname);
  return token;
}

const token = takeToken();

export class ApiProblem extends Error {
  constructor(
    public readonly status: number,
    title: string,
    detail?: string,
  ) {
    super(detail ? `${title}: ${detail}` : title);
  }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await fetch(path, {
    method,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(body === undefined ? {} : { "Content-Type": "application/json" }),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const problem = (await response.json().catch(() => ({}))) as { title?: string; detail?: string };
    throw new ApiProblem(response.status, problem.title ?? response.statusText, problem.detail);
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

export const api = {
  hasToken: token !== "",
  startSession: () => call<undefined>("POST", "/v1/session"),
  createProject: (folder: string, name: string, fps: string) =>
    call<Project>("POST", "/v1/projects", { folder, name, fps }),
  openProject: (folder: string) => call<Project>("POST", "/v1/projects/open", { folder }),
  saveProject: () => call<undefined>("POST", "/v1/projects/current/save"),
  listMedia: () => call<Media[]>("GET", "/v1/media"),
  importMedia: (path: string) => call<Media>("POST", "/v1/media", { path }),
  uploadMedia: async (file: File): Promise<Media> => {
    const response = await fetch(`/v1/media/upload?name=${encodeURIComponent(file.name)}`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/octet-stream" },
      body: file,
    });
    if (!response.ok) {
      const problem = (await response.json().catch(() => ({}))) as { title?: string; detail?: string };
      throw new ApiProblem(response.status, problem.title ?? response.statusText, problem.detail);
    }
    return (await response.json()) as Media;
  },
  getTimeline: () => call<Timeline>("GET", "/v1/timeline"),
  command: (op: string, args: Record<string, unknown>) =>
    call<Timeline>("POST", "/v1/commands", { op, args }),
  undo: () => call<Timeline>("POST", "/v1/undo"),
  redo: () => call<Timeline>("POST", "/v1/redo"),
  profiles: () => call<ExportProfile[]>("GET", "/v1/export-profiles"),
  createExport: (profile: string, output: string, overwrite: boolean) =>
    call<ExportJob>("POST", "/v1/exports", { profile, output, overwrite }),
  getExport: (id: string) => call<ExportJob>("GET", `/v1/exports/${id}`),
  cancelExport: (id: string) => call<ExportJob>("DELETE", `/v1/exports/${id}`),
  qc: () => call<QCReport>("POST", "/v1/qc"),
  interchange: (format: "edl" | "fcpxml" | "otio") =>
    call<InterchangeFile>("GET", `/v1/interchange/${format}`),
  proposeSilence: (clipId: string) =>
    call<Proposal>("POST", "/v1/ai/silence-proposals", { clip_id: clipId }),
  applyProposal: (id: string) => call<Timeline>("POST", `/v1/ai/proposals/${id}/apply`),
  planEdit: (request: string) => call<Plan>("POST", "/v1/ai/plans", { request }),
  applyPlan: (id: string, through?: number) =>
    call<Timeline>("POST", `/v1/ai/plans/${id}/apply`, through === undefined ? {} : { through }),
  discardPlan: (id: string) => call<undefined>("DELETE", `/v1/ai/plans/${id}`),
  transcribeWords: (mediaId: string) =>
    call<TranscriptWords>("POST", "/v1/ai/transcript-words", { media_id: mediaId }),
  proposeTranscriptEdit: (
    clipId: string,
    wordCount: number,
    ranges: { first: number; last: number }[],
  ) =>
    call<Proposal>("POST", "/v1/ai/transcript-edit-proposals", {
      clip_id: clipId,
      word_count: wordCount,
      ranges,
    }),
  proposeFirstCut: (mediaIds: string[], targetSeconds: number) =>
    call<Proposal>("POST", "/v1/ai/first-cut-proposals", {
      media_ids: mediaIds,
      target_duration_s: targetSeconds,
    }),
  aiStatus: () => call<AIStatus>("GET", "/v1/ai/status"),
  searchVisual: (mediaId: string, query: string) =>
    call<{ hits: { seconds: number; score: number }[] }>("POST", "/v1/ai/visual-search", {
      media_id: mediaId,
      query,
    }),
  separateStems: (mediaId: string) =>
    call<{ files: string[] }>("POST", "/v1/ai/stems", { media_id: mediaId }),
  removeBackground: (mediaId: string) =>
    call<{ files: string[] }>("POST", "/v1/ai/background-removal", { media_id: mediaId }),
  synthesizeSpeech: (text: string) => call<{ files: string[] }>("POST", "/v1/ai/speech", { text }),
  waveformUrl: (id: string) => `/v1/media/${id}/waveform`,
  thumbnailUrl: (id: string) => `/v1/media/${id}/thumbnail`,
  streamUrl: (id: string, proxy = false) => `/v1/media/${id}/stream${proxy ? "?proxy=true" : ""}`,
  proxy: (id: string) => call<{ status: "unneeded" | "missing" | "running" | "ready" }>("POST", `/v1/media/${id}/proxy`),
  proxyStatus: (id: string) => call<{ status: "unneeded" | "missing" | "running" | "ready" }>("GET", `/v1/media/${id}/proxy`),
};
