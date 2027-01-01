import type { Tone } from "../components/ui/tone";

export type NerMode = "flat" | "nested";

export interface Annotator {
  id: number;
  name: string;
  initials: string;
  tone: Tone;
}

export interface Project {
  id: number;
  name: string;
  mode: NerMode;
  layers: number;
  tokenizer: string;
  language: string;
  description: string;
  stats: { sentences: number; batches: number; entityTypes: number };
  completion: number;
  annotators: Annotator[];
  role: string | null; // current user's role in the project
}

export interface User {
  name: string;
  initials: string;
  role?: string; // project role; not shown where there is no project
}
