import type { Tone } from "../components/ui/tone";

export interface EntityType {
  code: string;
  label: string;
  tone: Tone;
}

export interface TokenRow {
  id?: number; // token id in the database (missing in demo data)
  text: string;
  tags: string[];
}

export interface Sentence {
  id: string;
  text: string;
  tokens: TokenRow[];
}

export interface ValidationError {
  sentenceId: string;
  tokenIndex: number;
  layer: number;
  message: string;
}
