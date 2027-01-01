// Turns the wizard's file + choices into the sentences POST /api/projects expects.
import { tokenize, type ImportSentenceIn } from "@/api/projects";
import { charClusters } from "@/utils/burmese";
import { parseCsv, type ImportedSentence } from "@/utils/importFile";

interface BuildOptions {
  file: File;
  mode: string;
  layers: number;
  mapping: Record<string, string>; // file column -> "token" | "layerN"
  tokenizer: string;
  sentences: ImportedSentence[]; // parsed on step 1
  pipes: Record<string, number[]>; // pipe tokenizer edits
}

interface TokenRows {
  columns: string[];
  groups: { id: string; rows: string[][] }[];
}

/** CoNLL: blank line between sentences, "#" comments, columns named column_1, column_2, … */
function conllRows(text: string): TokenRows {
  const groups: TokenRows["groups"] = [];
  let rows: string[][] = [];
  let width = 0;
  const flush = () => {
    if (rows.length) groups.push({ id: String(groups.length + 1), rows });
    rows = [];
  };
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line) flush();
    else if (!line.startsWith("#")) {
      const cols = line.split("\t");
      width = Math.max(width, cols.length);
      rows.push(cols);
    }
  }
  flush();
  return { columns: Array.from({ length: width }, (_, i) => `column_${i + 1}`), groups };
}

/** Token-per-row CSV: grouped by a sentence id column, else a blank row ends a sentence. */
function csvTokenRows(header: string[], body: string[][]): TokenRows {
  const lower = header.map((h) => h.trim().toLowerCase());
  const idCol = lower.findIndex((c) => c === "sentence_id" || c === "sentence" || c === "sent_id");
  const groups: TokenRows["groups"] = [];
  if (idCol >= 0) {
    const byId = new Map<string, string[][]>();
    for (const r of body) {
      if (r.length === 0) continue;
      const id = r[idCol];
      if (!byId.has(id)) byId.set(id, []);
      byId.get(id)!.push(r);
    }
    for (const [id, rows] of byId) groups.push({ id, rows });
  } else {
    let rows: string[][] = [];
    const flush = () => {
      if (rows.length) groups.push({ id: String(groups.length + 1), rows });
      rows = [];
    };
    for (const r of body) {
      if (r.length === 0) flush();
      else rows.push(r);
    }
    flush();
  }
  return { columns: header.map((h) => h.trim()), groups };
}

function fromTokenRows({ columns, groups }: TokenRows, opts: BuildOptions): ImportSentenceIn[] {
  const colOf = (target: string) => columns.findIndex((c) => opts.mapping[c] === target);
  const tokenCol = colOf("token");
  if (tokenCol < 0) throw new Error("Map one column to Token on the Column Map step.");
  const layerCount = opts.mode === "flat" ? 1 : opts.layers;
  const tagCols = Array.from({ length: layerCount }, (_, k) => colOf(`layer${k + 1}`));
  const hasTags = tagCols.some((c) => c >= 0);

  return groups
    .map(({ id, rows }) => ({
      sourceId: id,
      tokens: rows
        .map((r) => ({
          text: (r[tokenCol] ?? "").trim(),
          tags: hasTags ? tagCols.map((c) => (c >= 0 && r[c]?.trim()) || "O") : [],
        }))
        .filter((t) => t.text),
    }))
    .filter((s) => s.tokens.length > 0);
}

/** Pipe tokenizer: cut the sentence's character clusters after each pipe. */
function splitAtPipes(text: string, pipes: number[]): string[] {
  const clusters = charClusters(text);
  const cuts = new Set(pipes);
  const tokens: string[] = [];
  let cur = "";
  clusters.forEach((c, i) => {
    cur += c;
    if (cuts.has(i)) {
      tokens.push(cur);
      cur = "";
    }
  });
  if (cur) tokens.push(cur);
  return tokens.map((t) => t.trim()).filter(Boolean);
}

async function fromSentences(opts: BuildOptions): Promise<ImportSentenceIn[]> {
  const tokensById = new Map<string, string[]>();
  const pending: { id: string; text: string }[] = [];
  for (const s of opts.sentences) {
    if (s.tokens) tokensById.set(s.id, s.tokens);
    else if (opts.tokenizer === "pipe") tokensById.set(s.id, splitAtPipes(s.text, opts.pipes[s.id] ?? []));
    else if (opts.tokenizer === "none") tokensById.set(s.id, s.text.split(/\s+/).filter(Boolean));
    else pending.push({ id: s.id, text: s.text });
  }
  if (pending.length) {
    for (const s of await tokenize(opts.tokenizer, pending)) tokensById.set(s.id, s.tokens);
  }
  return opts.sentences
    .map((s) => ({
      sourceId: s.id,
      text: s.text,
      tokens: (tokensById.get(s.id) ?? []).map((t) => ({ text: t, tags: [] })),
    }))
    .filter((s) => s.tokens.length > 0);
}

export async function buildImport(opts: BuildOptions): Promise<{ format: "csv" | "conll"; sentences: ImportSentenceIn[] }> {
  const text = await opts.file.text();
  if (opts.file.name.toLowerCase().endsWith(".conll")) {
    return { format: "conll", sentences: fromTokenRows(conllRows(text), opts) };
  }
  const [header = [], ...body] = parseCsv(text.replace(/^﻿/, ""), true);
  // same rule as step 1: a "token" column means one token per row
  const tokenLevel = header.some((h) => h.trim().toLowerCase() === "token");
  return {
    format: "csv",
    sentences: tokenLevel ? fromTokenRows(csvTokenRows(header, body), opts) : await fromSentences(opts),
  };
}
