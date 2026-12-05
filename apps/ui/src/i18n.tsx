import { createContext, useContext, useState, type ReactNode } from "react";

export const LANGS = { es: "Español", en: "English" } as const;
export type Lang = keyof typeof LANGS;

const es = {
  appTitle: "AIDivid",
  missingToken: "Falta el token de sesión. Abre la dirección que imprime",
  project: "Proyecto",
  projectFolder: "Carpeta del proyecto",
  name: "Nombre",
  defaultName: "Mi proyecto",
  create: "Crear",
  open: "Abrir",
  save: "Guardar",
  media: "Medios",
  mediaPath: "Ruta absoluta del archivo",
  import: "Importar",
  thumbnailOf: "Miniatura de",
  monitor: "Monitor",
  language: "Idioma",
  unknownError: "Error desconocido",
  timeline: "Línea de tiempo",
  editing: "Edición",
  addVideoTrack: "+ Pista de vídeo",
  addAudioTrack: "+ Pista de audio",
  addSelectedMedia: "Añadir medio seleccionado",
  splitFrame: "Fotograma de corte",
  split: "Dividir",
  remove: "Eliminar",
  removeRipple: "Eliminar y cerrar hueco",
  undo: "Deshacer",
  redo: "Rehacer",
  duration: "Duración",
  frames: "fotogramas",
  tracks: "Pistas",
  track: "Pista",
  clip: "Clip",
  start: "inicio",
  clipDuration: "duración",
  addTrackFirst: "Añade primero una pista del tipo adecuado",
  export: "Exportar",
  profile: "Perfil",
  unavailable: "(no disponible en este ffmpeg)",
  outputFile: "Archivo de salida (ruta absoluta)",
  progress: "Progreso de exportación",
  cancel: "Cancelar",
  tools: "Herramientas",
  qc: "Comprobar calidad",
  qcOk: "Sin errores de calidad.",
  qcIssues: "Problemas encontrados",
  exportEdl: "Descargar EDL",
  exportFcpxml: "Descargar FCPXML",
  exportOtio: "Descargar OTIO",
  suggestSilence: "Proponer quitar silencios del clip",
  proposal: "Propuesta pendiente de revisión",
  proposalSaves: "Ahorra",
  proposalCommands: "comandos",
  apply: "Aplicar (un solo Deshacer)",
  discard: "Descartar",
  selectClipFirst: "Selecciona un clip primero",
  aiTools: "IA local",
  aiLocalNote: "Todo se procesa en este equipo; los resultados se guardan en la carpeta ai-output del proyecto.",
  aiNoModel: "Modelo no instalado (inicia con --models-dir)",
  selectMediaFirst: "Selecciona un medio primero",
  visualQuery: "Buscar en el video (texto)",
  visualSearch: "Buscar plano",
  visualResults: "Momentos encontrados",
  splitStems: "Separar voz y música",
  removeBackground: "Quitar fondo (imagen)",
  speechText: "Texto a voz",
  makeSpeech: "Generar voz",
  aiGenerated: "Archivos generados:",
  importResult: "Importar al proyecto",
} as const;

type Dict = Record<keyof typeof es, string>;

const en: Dict = {
  appTitle: "AIDivid",
  missingToken: "The session token is missing. Open the address printed by",
  project: "Project",
  projectFolder: "Project folder",
  name: "Name",
  defaultName: "My project",
  create: "Create",
  open: "Open",
  save: "Save",
  media: "Media",
  mediaPath: "Absolute file path",
  import: "Import",
  thumbnailOf: "Thumbnail of",
  monitor: "Monitor",
  language: "Language",
  unknownError: "Unknown error",
  timeline: "Timeline",
  editing: "Editing",
  addVideoTrack: "+ Video track",
  addAudioTrack: "+ Audio track",
  addSelectedMedia: "Add selected media",
  splitFrame: "Split frame",
  split: "Split",
  remove: "Delete",
  removeRipple: "Delete and close gap",
  undo: "Undo",
  redo: "Redo",
  duration: "Duration",
  frames: "frames",
  tracks: "Tracks",
  track: "Track",
  clip: "Clip",
  start: "start",
  clipDuration: "duration",
  addTrackFirst: "Add a track of the right type first",
  export: "Export",
  profile: "Profile",
  unavailable: "(not available in this ffmpeg)",
  outputFile: "Output file (absolute path)",
  progress: "Export progress",
  cancel: "Cancel",
  tools: "Tools",
  qc: "Check quality",
  qcOk: "No quality errors.",
  qcIssues: "Issues found",
  exportEdl: "Download EDL",
  exportFcpxml: "Download FCPXML",
  exportOtio: "Download OTIO",
  suggestSilence: "Suggest removing the clip's silences",
  proposal: "Proposal waiting for review",
  proposalSaves: "Saves",
  proposalCommands: "commands",
  apply: "Apply (single Undo)",
  discard: "Discard",
  selectClipFirst: "Select a clip first",
  aiTools: "Local AI",
  aiLocalNote: "Everything runs on this computer; results are saved in the project's ai-output folder.",
  aiNoModel: "Model not installed (start with --models-dir)",
  selectMediaFirst: "Select a media item first",
  visualQuery: "Search the video (text)",
  visualSearch: "Find shot",
  visualResults: "Moments found",
  splitStems: "Split voice and music",
  removeBackground: "Remove background (image)",
  speechText: "Text to speech",
  makeSpeech: "Generate voice",
  aiGenerated: "Generated files:",
  importResult: "Import into project",
};

const DICTS: Record<Lang, Dict> = { es, en };
export type Key = keyof typeof es;

interface Ctx {
  lang: Lang;
  setLang: (lang: Lang) => void;
  t: (key: Key) => string;
}

const I18n = createContext<Ctx>({ lang: "es", setLang: () => undefined, t: (k) => es[k] });

function initialLang(): Lang {
  const stored = window.localStorage.getItem("aidivid.lang");
  return stored === "en" || stored === "es" ? stored : "es";
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(initialLang);
  const setLang = (next: Lang) => {
    window.localStorage.setItem("aidivid.lang", next);
    document.documentElement.lang = next;
    setLangState(next);
  };
  const t = (key: Key) => DICTS[lang][key];
  return <I18n.Provider value={{ lang, setLang, t }}>{children}</I18n.Provider>;
}

export const useI18n = () => useContext(I18n);
