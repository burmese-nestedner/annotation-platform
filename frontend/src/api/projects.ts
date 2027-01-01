import { api } from "./client";
import { toneForColor } from "@/components/ui/tone";
import { TOKENIZER_NAMES } from "@/data/createProject";
import type { Project } from "@/types/project";

// Shapes returned by the backend (camelCase JSON).

export interface MemberOut {
  id: number;
  name: string;
  initials: string;
  role: string;
}

export interface ProjectOut {
  id: number;
  name: string;
  description: string;
  mode: "flat" | "nested";
  layers: number;
  tokenizer: string;
  language: string;
  stats: { sentences: number; batches: number; entityTypes: number };
  completion: number;
  annotators: MemberOut[];
  role: string | null;
  createdAt: string;
}

export interface BatchOut {
  id: number;
  name: string;
  purpose: string;
  sentenceCount: number;
  access: "edit" | "view";
  createdAt: string;
}

export interface EntityTypeOut {
  id: number;
  code: string;
  label: string;
  group: string | null;
  color: string | null;
  nestable: boolean;
}

export interface CatalogTypeOut {
  id: number;
  code: string;
  label: string;
  group: string | null;
  color: string | null;
}

export interface TokenOut {
  id: number;
  position: number;
  text: string;
  tags: string[];
}

export interface SentenceOut {
  id: number;
  documentId: number;
  position: number;
  text: string;
  tokens: TokenOut[];
}

export interface SentencePage {
  items: SentenceOut[];
  total: number;
  page: number;
  pageSize: number;
  layers: number;
}

export interface TagChange {
  tokenId: number;
  layer: number; // 1-based
  tag: string;
}

export interface SaveOut {
  savedAt: string;
  created: number;
  updated: number;
  unchanged: number;
}

export interface ImportSentenceIn {
  sourceId?: string;
  text?: string;
  tokens: { text: string; tags: string[] }[];
}

export interface ProjectCreateIn {
  name: string;
  description?: string;
  language: string;
  tokenizer: string;
  mode: "flat" | "nested";
  layers: number;
  entityTypes: { code: string; label: string; group?: string | null; color?: string | null; nestable: boolean }[];
  document: { name: string; format: "csv" | "conll"; columnMapping: Record<string, string> };
  sentences: ImportSentenceIn[];
}

export const listProjects = () => api.get<ProjectOut[]>("/projects").then((r) => r.data);

export const getProject = (id: number) => api.get<ProjectOut>(`/projects/${id}`).then((r) => r.data);

export const listBatches = (projectId: number) =>
  api.get<BatchOut[]>(`/projects/${projectId}/batches`).then((r) => r.data);

export const listEntityTypes = (projectId: number) =>
  api.get<EntityTypeOut[]>(`/projects/${projectId}/entity-types`).then((r) => r.data);

export const listCatalog = () => api.get<CatalogTypeOut[]>("/entity-type-catalog").then((r) => r.data);

export const addCatalogType = (body: { code: string; label: string; color?: string | null }) =>
  api.post<CatalogTypeOut>("/entity-type-catalog", body).then((r) => r.data);

export const tokenize = (tokenizer: string, sentences: { id: string; text: string }[]) =>
  api
    .post<{ tokenizer: string; sentences: { id: string; tokens: string[] }[] }>("/tokenize", { tokenizer, sentences })
    .then((r) => r.data.sentences);

export const createProject = (body: ProjectCreateIn) =>
  api.post<ProjectOut & { defaultBatchId: number }>("/projects", body).then((r) => r.data);

export const getSentences = (batchId: number, page: number, pageSize: number) =>
  api
    .get<SentencePage>(`/batches/${batchId}/sentences`, { params: { page, pageSize } })
    .then((r) => r.data);

export const saveAnnotations = (batchId: number, changes: TagChange[]) =>
  api.put<SaveOut>(`/batches/${batchId}/annotations`, { changes }).then((r) => r.data);

/** API project -> the shape the UI components use (avatars get a tone by position). */
export const toProject = (p: ProjectOut): Project => ({
  id: p.id,
  name: p.name,
  mode: p.mode,
  layers: p.layers,
  tokenizer: TOKENIZER_NAMES[p.tokenizer] ?? p.tokenizer,
  language: p.language,
  description: p.description,
  stats: p.stats,
  completion: p.completion,
  annotators: p.annotators.map((a, i) => ({ id: a.id, name: a.name, initials: a.initials, tone: toneForColor(null, i + 1) })),
  role: p.role,
});
